"""
Spacex.py

Async client for the public SpaceX v3 API.
Includes a simple in-memory TTL cache to avoid hammering the external API.
"""
import time
from typing import Optional

import httpx

from Config import SPACEX_BASE_URL, SPACEX_CACHE_TTL

# Simple in-memory cache: { cache_key: (timestamp, data) }
# Note: this cache is per-process. With multiple Uvicorn workers each
# worker maintains its own cache — use Redis for multi-worker setups.
_cache: dict[str, tuple[float, object]] = {}


async def _fetch(path: str, params: dict | None = None) -> object:
    """Check cache first, then call the SpaceX API if stale or missing."""
    cache_key = path + str(sorted(params.items()) if params else "")

    if cache_key in _cache:
        cached_at, data = _cache[cache_key]
        if time.monotonic() - cached_at < SPACEX_CACHE_TTL:
            return data

    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{SPACEX_BASE_URL}{path}", params=params)
        response.raise_for_status()
        data = response.json()

    _cache[cache_key] = (time.monotonic(), data)
    return data


def _slim(raw: dict) -> dict:
    """Trim a raw SpaceX launch object to the fields we care about."""
    return {
        "flight_number":   raw.get("flight_number"),
        "mission_name":    raw.get("mission_name"),
        "launch_date_utc": raw.get("launch_date_utc"),
        "launch_year":     raw.get("launch_year"),
        "launch_success":  raw.get("launch_success"),
        "upcoming":        raw.get("upcoming"),
        "rocket":          raw.get("rocket", {}).get("rocket_name"),
        "launch_site":     raw.get("launch_site", {}).get("site_name_long"),
        "details":         raw.get("details"),
        "links": {
            "video":     raw.get("links", {}).get("video_link"),
            "patch":     raw.get("links", {}).get("mission_patch_small"),
            "wikipedia": raw.get("links", {}).get("wikipedia"),
        },
    }


async def get_all_launches(
    limit: int = 20,
    offset: int = 0,
    upcoming: Optional[bool] = None,
    success: Optional[bool] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> list[dict]:
    """Fetch a page of SpaceX launches with optional filters.
    start_date / end_date accept ISO-8601 strings: e.g. '2020-01-01' or '2020-06-30T23:59:59Z'
    The SpaceX v3 API maps these to its `start` / `end` query params.
    """
    params: dict = {"limit": limit, "offset": offset}
    if upcoming is not None:
        params["upcoming"] = str(upcoming).lower()
    if success is not None:
        params["launch_success"] = str(success).lower()
    if start_date is not None:
        params["start"] = start_date
    if end_date is not None:
        params["end"] = end_date

    raw_list = await _fetch("/launches", params)
    return [_slim(item) for item in raw_list]


async def get_launch(flight_number: int) -> Optional[dict]:
    """Fetch a single launch by flight number. Returns None if not found (404)."""
    try:
        raw = await _fetch(f"/launches/{flight_number}")
        return _slim(raw)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None
        raise


async def get_latest_launch() -> dict:
    """Fetch the most recent SpaceX launch (highest flight number)."""
    raw_list = await _fetch("/launches", {"order": "desc", "sort": "flight_number", "limit": 1})
    if not raw_list:
        raise ValueError("SpaceX API returned no launches")
    return _slim(raw_list[0])
