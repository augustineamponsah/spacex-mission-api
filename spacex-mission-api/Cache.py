"""
Cache.py

Redis caching layer.
  - Redis survives restarts and is shared across ALL workers/processes
  - Redis lets you set expiry times on keys automatically
graceful degradation:
  If Redis is down, the app still works — it just skips caching and
  calls SpaceX directly every time. We never crash because of Redis.
"""

import json
import redis
from typing import Optional
from Config import REDIS_HOST, REDIS_PORT, REDIS_PASSWORD, REDIS_DB


# Redis client 
# decode_responses=True - Redis returns strings instead of raw bytes
_redis_client: Optional[redis.Redis] = None


def get_redis() -> Optional[redis.Redis]:
    """
    Returns the Redis client, or None if Redis is unavailable.
    Uses a module-level singleton so we reuse the same connection pool.
    """
    global _redis_client

    if _redis_client is not None:
        return _redis_client

    try:
        client = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            db=REDIS_DB,
            decode_responses=True,   # return str, not bytes
            socket_connect_timeout=2, # don't hang if Redis is slow to connect
        )
        client.ping()                # test the connection right away
        _redis_client = client
        print("✅ Redis connected")
        return _redis_client

    except (redis.ConnectionError, redis.TimeoutError) as e:
        print(f"⚠️  Redis unavailable — caching disabled ({e})")
        return None


def cache_get(key: str) -> Optional[object]:
    """
    Try to get a value from Redis by key.
    Returns the Python object (list/dict) if found, or None on miss/error.
    """
    client = get_redis()
    if client is None:
        return None   # Redis is down — skip cache

    try:
        raw = client.get(key)
        if raw is None:
            return None                  # cache miss
        return json.loads(raw)           # deserialise JSON - Python object
    except Exception as e:
        print(f"⚠️  Redis GET error for key '{key}': {e}")
        return None


def cache_set(key: str, value: object, ttl: int) -> None:
    """
    Store a value in Redis with an expiry time (TTL = time to live).
    After `ttl` seconds, Redis automatically deletes the key.
    """
    client = get_redis()
    if client is None:
        return   # Redis is down — silently skip caching

    try:
        client.setex(
            name=key,
            time=ttl,
            value=json.dumps(value),   # serialise Python object - JSON string
        )
    except Exception as e:
        print(f"⚠️  Redis SET error for key '{key}': {e}")


def cache_delete(pattern: str) -> int:
    """
    Delete all Redis keys matching a pattern.
    Used to invalidate stale cache when data changes.
    It can wipe single or all cached items.
    """
    client = get_redis()
    if client is None:
        return 0

    try:
        keys = client.keys(pattern)       # find all matching keys
        if keys:
            return client.delete(*keys)   # delete them all at once
        return 0
    except Exception as e:
        print(f"⚠️  Redis DELETE error for pattern '{pattern}': {e}")
        return 0


def cache_status() -> dict:
    """
    Returns Redis connection info — used by the /health endpoint
    so you can see cache stats in the API response.
    """
    client = get_redis()
    if client is None:
        return {"connected": False, "message": "Redis unavailable — caching disabled"}

    try:
        info = client.info()
        return {
            "connected":        True,
            "redis_version":    info.get("redis_version"),
            "used_memory_human":info.get("used_memory_human"),
            "connected_clients":info.get("connected_clients"),
            "uptime_in_seconds":info.get("uptime_in_seconds"),
            "keyspace_hits":    info.get("keyspace_hits"),
            "keyspace_misses":  info.get("keyspace_misses"),
        }
    except Exception as e:
        return {"connected": False, "error": str(e)}
