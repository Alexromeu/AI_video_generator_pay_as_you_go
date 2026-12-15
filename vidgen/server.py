"""Local web app: one server for the UI, the media library and generation jobs.

Binds to 127.0.0.1 only (personal use).
"""

from dataclasses import asdict
import shutil
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import editing, media
from .catalog import MODELS, ValidationError, get_model, validate
from .config import settings
from .jobs import Job, JobRunner, JobStore
from .providers import ProviderError

STATIC = Path(__file__).parent / "static"

store = JobStore(settings.jobs_file)
runner = JobRunner(store)

app = FastAPI(title="vidgen")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/uploads", StaticFiles(directory=settings.uploads_dir), name="uploads")


@app.on_event("startup")
def _resume() -> None:
    runner.resume_pending()


def job_json(job: Job) -> dict:
    return {**asdict(job), "video": f"/api/jobs/{job.id}/video" if job.file else None}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/models")
def models():
    return [m.to_dict() for m in MODELS.values()]


@app.get("/api/settings")
def app_settings():
    return {"output_dir": str(settings.output_dir), "data_dir": str(settings.data_dir)}


# ---- media library ---------------------------------------------------------

@app.get("/api/uploads")
def uploads():
    return media.list_uploads()


@app.post("/api/uploads")
async def upload(files: list[UploadFile]):
    saved = []
    for f in files:
        if not media.media_type(f.filename or ""):
            raise HTTPException(400, f"Unsupported file type: {f.filename}")
        name = media.safe_name(f.filename)
        media.upload_path(name).write_bytes(await f.read())
        saved.append(name)
    return {"saved": saved}


class TrimRequest(BaseModel):
    start: float
    end: float


@app.post("/api/uploads/{name}/trim")
def trim_upload(name: str, req: TrimRequest):
    """Cut a library video to [start, end] seconds as a new library file (the original is kept)."""
    src = media.upload_path(name)
    if not src.is_file() or media.media_type(name) != "video":
        raise HTTPException(404, "Video not found")
    out = media.safe_name(f"{src.stem}-trim{req.start:g}-{req.end:g}.mp4")
    try:
        editing.trim(src, media.upload_path(out), req.start, req.end)
    except editing.EditingError as e:
        raise HTTPException(400, str(e))
    return {"name": out}


@app.delete("/api/uploads/{name}")
def delete_upload(name: str):
    path = media.upload_path(name)
    if not path.is_file():
        raise HTTPException(404, "Not found")
    path.unlink()
    return {"deleted": name}


# ---- jobs ------------------------------------------------------------------

class GenerateRequest(BaseModel):
    model: str
    params: dict[str, Any] = {}


@app.post("/api/jobs")
def create_job(req: GenerateRequest):
    try:
        spec = get_model(req.model)
        params = validate(spec, req.params)
    except ValidationError as e:
        raise HTTPException(422, str(e))
    return job_json(runner.start(spec, params))


@app.get("/api/jobs")
def list_jobs():
    return [job_json(j) for j in store.all()]


def _job(job_id: str) -> Job:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    return job_json(_job(job_id))


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    try:
        runner.cancel(_job(job_id))
    except ProviderError as e:
        raise HTTPException(409, str(e))
    return {"ok": True}


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    """Remove from history. The saved video file is kept."""
    if _job(job_id).active:
        raise HTTPException(409, "Job is still running")
    store.remove(job_id)
    return {"ok": True}


@app.post("/api/jobs/{job_id}/to-library")
def job_to_library(job_id: str):
    """Copy a finished video into the media library, e.g. to edit it again."""
    job = _job(job_id)
    if not job.file or not Path(job.file).is_file():
        raise HTTPException(404, "Video not available")
    name = media.safe_name(Path(job.file).name)
    shutil.copyfile(job.file, media.upload_path(name))
    return {"name": name}


@app.get("/api/jobs/{job_id}/video")
def job_video(job_id: str):
    job = _job(job_id)
    if not job.file or not Path(job.file).is_file():
        raise HTTPException(404, "Video not available")
    return FileResponse(job.file, filename=Path(job.file).name)
