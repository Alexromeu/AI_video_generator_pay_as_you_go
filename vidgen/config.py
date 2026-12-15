"""App settings, read once from the environment / .env file.

Every value can be overridden in .env:

    HF_KEY=key_id:key_secret          # Higgsfield credentials (or HF_API_KEY + HF_API_SECRET)
    VIDGEN_OUTPUT_DIR=~/Downloads     # where finished videos are saved
    VIDGEN_DATA_DIR=./data            # uploads + job history
    VIDGEN_PORT=8000
    VIDGEN_POLL_SECONDS=3
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")


def _path(name: str, default: str | Path) -> Path:
    return Path(os.path.expanduser(os.getenv(name, str(default)))).resolve()


@dataclass(frozen=True)
class Settings:
    output_dir: Path
    data_dir: Path
    port: int
    poll_seconds: float

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def jobs_file(self) -> Path:
        return self.data_dir / "jobs.json"


settings = Settings(
    output_dir=_path("VIDGEN_OUTPUT_DIR", Path.home() / "Downloads"),
    data_dir=_path("VIDGEN_DATA_DIR", PROJECT_DIR / "data"),
    port=int(os.getenv("VIDGEN_PORT", "8000")),
    poll_seconds=float(os.getenv("VIDGEN_POLL_SECONDS", "3")),
)

for d in (settings.output_dir, settings.uploads_dir):
    d.mkdir(parents=True, exist_ok=True)
