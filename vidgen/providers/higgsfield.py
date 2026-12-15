"""Higgsfield API (https://docs.higgsfield.ai): pay-as-you-go balance, charged per generation.

Failed and NSFW-rejected requests are not charged.
"""

from pathlib import Path
from typing import Any

import higgsfield_client as hf
import httpx
from higgsfield_client.auth import get_credential_key

from .base import Provider, ProviderError, RemoteStatus

_STATUS = {
    hf.Queued: RemoteStatus.QUEUED,
    hf.InProgress: RemoteStatus.IN_PROGRESS,
    hf.Completed: RemoteStatus.COMPLETED,
    hf.Failed: RemoteStatus.FAILED,
    hf.NSFW: RemoteStatus.NSFW,
    hf.Cancelled: RemoteStatus.CANCELED,
}


def _wrap(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except hf.CredentialsMissedError as e:
        raise ProviderError("Higgsfield credentials missing: set HF_KEY=key_id:key_secret in .env") from e
    except hf.HiggsfieldClientError as e:
        raise ProviderError(f"Higgsfield: {e}") from e


class HiggsfieldProvider(Provider):
    name = "higgsfield"

    def __init__(self) -> None:
        self.client = hf.SyncClient()

    def upload(self, path: Path) -> str:
        return _wrap(self.client.upload_file, str(path))

    def submit(self, model_id: str, arguments: dict[str, Any]) -> str:
        return _wrap(self.client.submit, model_id, arguments).request_id

    def status(self, request_id: str) -> RemoteStatus:
        return _STATUS[type(_wrap(self.client.status, request_id))]

    def video_url(self, request_id: str) -> str:
        result = _wrap(self.client.result, request_id)
        url = (result.get("video") or {}).get("url")
        if not url:
            raise ProviderError(f"Completed but no video URL in response: {result}")
        return url

    def cancel(self, request_id: str) -> None:
        _wrap(self.client.cancel, request_id)

    def failure_reason(self, request_id: str) -> str | None:
        # The client's status() drops the error text, so read the raw status response.
        try:
            r = httpx.get(f"{self.client.base_url}/requests/{request_id}/status",
                          headers={"Authorization": f"Key {get_credential_key()}"}, timeout=30)
            data = r.json()
            return data.get("error") or data.get("detail") or data.get("message")
        except Exception:  # noqa: BLE001 - the reason is a nice-to-have
            return None
