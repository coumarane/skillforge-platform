"""Valkey-backed counters for public authentication routes."""

from __future__ import annotations

from functools import lru_cache

import redis

from skillforge.config import get_settings
from skillforge.errors import RateLimited, Unavailable
from skillforge.ids import hash_secret

WINDOW_SECONDS = 60


@lru_cache
def _client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=1)


def reset_client() -> None:
    _client.cache_clear()


def hit(route: str, material: str, limit: int) -> None:
    key = f"rl:{route}:{hash_secret(material)}"
    try:
        client = _client()
        count = int(client.incr(key))
        if count == 1:
            client.expire(key, WINDOW_SECONDS)
        ttl = int(client.ttl(key))
    except redis.RedisError as exc:
        raise Unavailable("The rate-limit store is unavailable.") from exc
    if count > limit:
        raise RateLimited("Too many requests.", retry_after=max(ttl, 1))


def client_ip(host: str | None) -> str:
    return host or "unknown"
