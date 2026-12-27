import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache():
    """Login rate limits live in the cache and must not leak between tests."""
    cache.clear()
