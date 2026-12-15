"""Provider interface. A provider runs pay-per-generation jobs on some API."""

from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path
from typing import Any


class RemoteStatus(str, Enum):
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    NSFW = "nsfw"
    CANCELED = "canceled"

    @property
    def terminal(self) -> bool:
        return self not in (RemoteStatus.QUEUED, RemoteStatus.IN_PROGRESS)


class ProviderError(RuntimeError):
    pass


class Provider(ABC):
    name: str

    @abstractmethod
    def upload(self, path: Path) -> str:
        """Upload a local file and return a URL the provider can read."""

    @abstractmethod
    def submit(self, model_id: str, arguments: dict[str, Any]) -> str:
        """Start a generation and return its request id. This is what spends credits."""

    @abstractmethod
    def status(self, request_id: str) -> RemoteStatus: ...

    @abstractmethod
    def video_url(self, request_id: str) -> str:
        """URL of the finished video (call once status is COMPLETED)."""

    @abstractmethod
    def cancel(self, request_id: str) -> None:
        """Cancel a request that has not started processing yet."""

    def failure_reason(self, request_id: str) -> str | None:
        """Provider's explanation for a failed request, if it gives one."""
        return None
