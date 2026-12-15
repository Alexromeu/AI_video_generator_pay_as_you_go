"""Provider registry. To add a provider (fal.ai, Replicate, ...): subclass
`Provider`, register it in `get_provider`, and set `provider=` on its ModelSpecs."""

from functools import cache

from .base import Provider, ProviderError, RemoteStatus


@cache
def get_provider(name: str) -> Provider:
    if name == "higgsfield":
        from .higgsfield import HiggsfieldProvider
        return HiggsfieldProvider()
    raise ProviderError(f"Unknown provider '{name}'")


__all__ = ["Provider", "ProviderError", "RemoteStatus", "get_provider"]
