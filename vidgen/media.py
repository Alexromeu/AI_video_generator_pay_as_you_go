"""Local media library (data/uploads) and resolving media references to provider URLs."""

import mimetypes
import re
import secrets
from pathlib import Path
from urllib.parse import urlparse

from .config import settings
from .providers import Provider

MEDIA_TYPES = ("image", "video", "audio")


def media_type(name: str) -> str | None:
    mime, _ = mimetypes.guess_type(name)
    kind = (mime or "").split("/")[0]
    return kind if kind in MEDIA_TYPES else None


def safe_name(original: str) -> str:
    """Unique, filesystem-safe name for an uploaded file, keeping its extension."""
    p = Path(original)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", p.stem).strip("-")[:40] or "file"
    return f"{stem}-{secrets.token_hex(3)}{p.suffix.lower()}"


def upload_path(name: str) -> Path:
    path = (settings.uploads_dir / Path(name).name).resolve()
    if path.parent != settings.uploads_dir:
        raise ValueError("Invalid file name")
    return path


def list_uploads() -> list[dict]:
    files = [f for f in settings.uploads_dir.iterdir() if f.is_file() and media_type(f.name)]
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    return [{"name": f.name, "type": media_type(f.name), "size": f.stat().st_size} for f in files]


def resolve(ref: str, provider: Provider) -> str:
    """Turn a media reference into a URL the provider can download.

    Accepts a public http(s) URL (passed through), a local file path, or the
    name of a file in the uploads library (both uploaded to the provider).
    """
    ref = ref.strip()
    if urlparse(ref).scheme in ("http", "https"):
        return ref
    for candidate in (Path(ref).expanduser(), settings.uploads_dir / Path(ref).name):
        if candidate.is_file():
            return provider.upload(candidate)
    raise FileNotFoundError(f"Media not found: {ref}")
