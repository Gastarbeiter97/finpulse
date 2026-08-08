import json
from typing import Any

import redis

from app.config import settings

_client: redis.Redis | None = None


def get_client() -> redis.Redis:
    """Redis client-i bir dəfə yaradır və təkrar istifadə edir."""
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    return _client


def cache_get(key: str) -> Any | None:
    raw = get_client().get(key)
    if raw is None:
        return None
    return json.loads(raw)

def cache_set(key: str, value: Any, ttl: int) -> None:
    get_client().setex(key, ttl, json.dumps(value, default=str))

def cache_delete_prefix(prefix: str) -> int:
    """Verilmiş prefikslə başlayan bütün açarları silir."""
    client = get_client()
    deleted = 0
    for key in client.scan_iter(match=f"{prefix}*", count=100):
        client.delete(key)
        deleted += 1
    return deleted