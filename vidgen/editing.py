"""Local video operations with ffmpeg (free, nothing is sent to the provider)."""

import shutil
import subprocess
from functools import cache
from pathlib import Path


class EditingError(RuntimeError):
    pass


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise EditingError(f"{tool} not found: install ffmpeg to trim videos")
    return path


def duration(path: Path) -> float:
    out = subprocess.run(
        [_require("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise EditingError(f"Could not read video duration: {out.stderr.strip()}") from None


@cache
def _video_codec_args() -> list[str]:
    """Best available H.264 encoder. Fedora's ffmpeg ships libopenh264, not libx264.

    Re-encoding makes cuts frame-accurate; plain stream copy (the last resort)
    can only cut on keyframes, so the clip may start slightly early.
    """
    encoders = subprocess.run([_require("ffmpeg"), "-hide_banner", "-encoders"],
                              capture_output=True, text=True).stdout
    if " libx264 " in encoders:
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    if " libopenh264 " in encoders:
        return ["-c:v", "libopenh264", "-b:v", "8M", "-pix_fmt", "yuv420p"]
    return ["-c:v", "copy"]


def trim(src: Path, dst: Path, start: float, end: float) -> None:
    """Cut [start, end] seconds of `src` into `dst` (H.264/AAC mp4)."""
    total = duration(src)
    if not (0 <= start < end):
        raise EditingError("Start must be before end")
    if start >= total:
        raise EditingError(f"Start is past the end of the video ({total:.1f} s)")
    end = min(end, total)

    result = subprocess.run(
        [_require("ffmpeg"), "-y", "-loglevel", "error",
         "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{end - start:.3f}",
         *_video_codec_args(),
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        dst.unlink(missing_ok=True)
        raise EditingError(f"ffmpeg failed: {result.stderr.strip()[-500:]}")
