"""Generation jobs: persisted history + background runner.

Job lifecycle:  uploading -> queued -> in_progress -> downloading -> done
                 (or failed / nsfw / canceled at any point)

Jobs are saved to data/jobs.json after every change. If the app stops while a
job is running remotely, it is resumed on the next start, so a paid
generation is never lost.
"""

import json
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import httpx

from . import media
from .catalog import ModelSpec, get_model, media_params
from .config import settings
from .providers import ProviderError, RemoteStatus, get_provider

ACTIVE = ("uploading", "queued", "in_progress", "downloading")
MESSAGES = {
    "uploading": "Uploading reference media...",
    "queued": "Waiting in queue (can still be canceled).",
    "in_progress": "Generating...",
    "downloading": "Downloading video...",
    "done": "Video ready.",
    "failed": "Generation failed (not charged).",
    "nsfw": "Rejected by content moderation (not charged).",
    "canceled": "Canceled.",
}


@dataclass
class Job:
    model: str
    params: dict[str, Any]
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    status: str = "uploading"
    message: str = MESSAGES["uploading"]
    request_id: str | None = None
    remote_video_url: str | None = None
    file: str | None = None
    error: str | None = None

    @property
    def active(self) -> bool:
        return self.status in ACTIVE


class JobStore:
    """Thread-safe job history backed by a JSON file."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.RLock()
        self.jobs: dict[str, Job] = {}
        if path.exists():
            for d in json.loads(path.read_text() or "[]"):
                job = Job(**d)
                self.jobs[job.id] = job

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(j) for j in self.jobs.values()], indent=2))
        tmp.replace(self.path)

    def add(self, job: Job) -> Job:
        with self.lock:
            self.jobs[job.id] = job
            self._save()
        return job

    def update(self, job: Job, **changes) -> None:
        with self.lock:
            for k, v in changes.items():
                setattr(job, k, v)
            if "status" in changes and "message" not in changes:
                job.message = MESSAGES.get(job.status, job.status)
            self._save()

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def all(self) -> list[Job]:
        with self.lock:
            return sorted(self.jobs.values(), key=lambda j: j.created, reverse=True)

    def remove(self, job_id: str) -> None:
        with self.lock:
            self.jobs.pop(job_id, None)
            self._save()


def output_name(job: Job) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(job.params.get("prompt", job.model)).lower()).strip("-")[:40]
    ext = job.params.get("output_format", "mp4")
    return f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{slug or job.model}_{job.id[:6]}.{ext}"


class JobRunner:
    def __init__(self, store: JobStore, on_change: Callable[[Job], None] | None = None):
        self.store = store
        self.on_change = on_change

    def _set(self, job: Job, **changes) -> None:
        self.store.update(job, **changes)
        if self.on_change:
            self.on_change(job)

    def start(self, spec: ModelSpec, params: dict[str, Any], background: bool = True) -> Job:
        """Create a job for already-validated params and run it."""
        job = self.store.add(Job(model=spec.key, params=params))
        self._launch(job, background)
        return job

    def resume_pending(self) -> None:
        """Pick up jobs interrupted by a restart."""
        for job in self.store.all():
            if not job.active:
                continue
            if job.request_id:
                self._launch(job, background=True)
            else:
                self._set(job, status="failed", error="Interrupted before it was submitted (not charged).")

    def cancel(self, job: Job) -> None:
        if job.status != "queued" or not job.request_id:
            raise ProviderError("Only queued jobs can be canceled.")
        get_provider(get_model(job.model).provider).cancel(job.request_id)

    def _launch(self, job: Job, background: bool) -> None:
        if background:
            threading.Thread(target=self._run, args=(job,), daemon=True).start()
        else:
            self._run(job)

    def _run(self, job: Job) -> None:
        try:
            spec = get_model(job.model)
            provider = get_provider(spec.provider)

            if not job.request_id:
                args = self._resolve_media(spec, job.params, provider)
                job.request_id = provider.submit(spec.id, args)
                self._set(job, status="queued")

            status = self._wait(job, provider)
            if status != RemoteStatus.COMPLETED:
                reason = provider.failure_reason(job.request_id)
                changes = {"status": status.value, "error": reason}
                if reason:
                    changes["message"] = f"{MESSAGES[status.value]} {reason}"
                self._set(job, **changes)
                return

            if not job.remote_video_url:
                self._set(job, remote_video_url=provider.video_url(job.request_id))
            self._set(job, status="downloading")
            path = settings.output_dir / output_name(job)
            _download(job.remote_video_url, path)
            self._set(job, status="done", file=str(path))
        except Exception as e:  # noqa: BLE001 - any failure ends the job with a readable error
            self._set(job, status="failed", error=str(e),
                      message=f"Failed: {e}" + ("" if job.request_id else " (not charged)"))

    def _resolve_media(self, spec: ModelSpec, params: dict, provider) -> dict:
        args = dict(params)
        for p in media_params(spec):
            if p.name in args:
                v = args[p.name]
                args[p.name] = [media.resolve(r, provider) for r in v] if isinstance(v, list) \
                    else media.resolve(v, provider)
        return args

    def _wait(self, job: Job, provider) -> RemoteStatus:
        errors = 0
        while True:
            try:
                status = provider.status(job.request_id)
                errors = 0
            except ProviderError:
                errors += 1  # transient network/API hiccups: keep polling a while
                if errors >= 10:
                    raise
                time.sleep(settings.poll_seconds * 2)
                continue
            if status.terminal:
                return status
            if status.value != job.status:
                self._set(job, status=status.value)
            time.sleep(settings.poll_seconds)


def _download(url: str, path: Path) -> None:
    tmp = path.with_suffix(path.suffix + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
    tmp.replace(path)
