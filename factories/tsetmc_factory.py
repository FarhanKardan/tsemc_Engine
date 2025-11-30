from clients.tsetmc_client import TsetmcClient


class TsetmcFactory:
    """Non-singleton factory: returns a new `TsetmcClient` on every call."""

    @staticmethod
    def create_client() -> TsetmcClient:
        """Create and return a fresh `TsetmcClient` instance."""
        return TsetmcClient()


class SingletonTsetmcFactory:
    """Singleton factory: returns the same `TsetmcClient` instance on every call."""

    _client: TsetmcClient | None = None

    @classmethod
    def get_client(cls) -> TsetmcClient:
        if cls._client is None:
            cls._client = TsetmcClient()
        return cls._client


def create_client(singleton: bool = False) -> TsetmcClient:
    """Module-level factory function.

    Args:
        singleton: If True, return a shared `TsetmcClient` instance. If False,
            return a fresh `TsetmcClient` on each call.
    """
    if singleton:
        return SingletonTsetmcFactory.get_client()
    return TsetmcFactory.create_client()