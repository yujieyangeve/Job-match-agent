import json
import logging
import os
import time
from pathlib import Path
from html import unescape
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv

from .jobs import JOBS

load_dotenv()

logger = logging.getLogger(__name__)

JOB_SOURCE = os.environ.get("JOB_SOURCE", "static").strip().lower()
JOB_SOURCE_TIMEOUT_SEC = float(os.environ.get("JOB_SOURCE_TIMEOUT_SEC", "10"))
JOB_SOURCE_CACHE_TTL_SEC = int(os.environ.get("JOB_SOURCE_CACHE_TTL_SEC", "900"))
JOB_SOURCE_URL = os.environ.get("JOB_SOURCE_URL", "").strip()
GREENHOUSE_BOARD_TOKEN = os.environ.get("GREENHOUSE_BOARD_TOKEN", "").strip()
LEVER_COMPANY = os.environ.get("LEVER_COMPANY", "").strip()
SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY", "").strip()
JOB_SEARCH_QUERY = os.environ.get("JOB_SEARCH_QUERY", "software engineer").strip()
JOB_SEARCH_LOCATION = os.environ.get("JOB_SEARCH_LOCATION", "").strip()
JOB_SEARCH_LIMIT = int(os.environ.get("JOB_SEARCH_LIMIT", "20"))
JOB_SOURCE_CACHE_FILE = os.environ.get("JOB_SOURCE_CACHE_FILE", "data/job_search_cache.json").strip()

_jobs_cache: Dict[Tuple[str, str, str, int], List[Dict[str, Any]]] = {}
_jobs_cache_expires_at: Dict[Tuple[str, str, str, int], float] = {}


def get_jobs(
    force_refresh: bool = False,
    search_query: str = "",
    location: str = "",
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    global _jobs_cache, _jobs_cache_expires_at

    resolved_query = (search_query or JOB_SEARCH_QUERY).strip()
    resolved_location = (location or JOB_SEARCH_LOCATION).strip()
    resolved_limit = max(1, int(limit or JOB_SEARCH_LIMIT))
    cache_key = (JOB_SOURCE, resolved_query, resolved_location, resolved_limit)
    now = time.time()
    if (
        not force_refresh
        and cache_key in _jobs_cache
        and now < _jobs_cache_expires_at.get(cache_key, 0.0)
    ):
        logger.debug("Returning cached jobs from source=%s", JOB_SOURCE)
        return _jobs_cache[cache_key]

    if not force_refresh:
        cached_jobs = _load_jobs_from_file(cache_key, now)
        if cached_jobs is not None:
            _jobs_cache[cache_key] = cached_jobs
            logger.info("Loaded %s jobs from local cache file for source=%s", len(cached_jobs), JOB_SOURCE)
            return cached_jobs

    logger.info("Loading jobs from source=%s", JOB_SOURCE)
    jobs = _load_jobs(
        search_query=resolved_query,
        location=resolved_location,
        limit=resolved_limit,
    )
    _jobs_cache[cache_key] = jobs
    _jobs_cache_expires_at[cache_key] = now + JOB_SOURCE_CACHE_TTL_SEC
    _store_jobs_to_file(
        cache_key=cache_key,
        jobs=jobs,
        fetched_at=now,
        expires_at=_jobs_cache_expires_at[cache_key],
        search_query=resolved_query,
        location=resolved_location,
        limit=resolved_limit,
    )
    logger.info("Loaded %s jobs from source=%s", len(jobs), JOB_SOURCE)
    return jobs


def get_job_text(job: Dict[str, Any]) -> str:
    skills = ", ".join(job.get("skills", []))
    parts = [
        job.get("title", ""),
        job.get("company", ""),
        job.get("location", ""),
        job.get("description", ""),
    ]
    text = ". ".join(part.strip() for part in parts if part and part.strip())
    if skills:
        text = f"{text} Skills: {skills}."
    return text.strip()


def get_cache_file_path() -> Path:
    return Path(JOB_SOURCE_CACHE_FILE)


def clear_cache() -> None:
    global _jobs_cache, _jobs_cache_expires_at
    _jobs_cache = {}
    _jobs_cache_expires_at = {}


def _cache_key_to_string(cache_key: Tuple[str, str, str, int]) -> str:
    source, search_query, location, limit = cache_key
    return f"{source}::{search_query}::{location}::{limit}"


def _read_cache_file() -> Dict[str, Any]:
    cache_path = get_cache_file_path()
    if not cache_path.exists():
        return {"entries": {}}

    try:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Failed to read job cache file %s: %s", cache_path, exc)
        return {"entries": {}}


def _write_cache_file(payload: Dict[str, Any]) -> None:
    cache_path = get_cache_file_path()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")


def _load_jobs_from_file(cache_key: Tuple[str, str, str, int], now: float) -> Optional[List[Dict[str, Any]]]:
    payload = _read_cache_file()
    entry = payload.get("entries", {}).get(_cache_key_to_string(cache_key))
    if not isinstance(entry, dict):
        return None

    expires_at = float(entry.get("expires_at", 0.0) or 0.0)
    if now >= expires_at:
        logger.debug("Local cache entry expired for key=%s", _cache_key_to_string(cache_key))
        return None

    jobs = entry.get("jobs", [])
    if not isinstance(jobs, list):
        return None

    _jobs_cache_expires_at[cache_key] = expires_at
    return jobs


def _store_jobs_to_file(
    cache_key: Tuple[str, str, str, int],
    jobs: List[Dict[str, Any]],
    fetched_at: float,
    expires_at: float,
    search_query: str,
    location: str,
    limit: int,
) -> None:
    payload = _read_cache_file()
    entries = payload.setdefault("entries", {})
    entries[_cache_key_to_string(cache_key)] = {
        "source": cache_key[0],
        "search_query": search_query,
        "location": location,
        "limit": limit,
        "fetched_at": fetched_at,
        "expires_at": expires_at,
        "jobs": jobs,
    }
    _write_cache_file(payload)


def _load_jobs(search_query: str, location: str, limit: int) -> List[Dict[str, Any]]:
    if JOB_SOURCE == "static":
        return [_normalize_job(job, source="static") for job in JOBS]
    if JOB_SOURCE == "json_url":
        if not JOB_SOURCE_URL:
            raise RuntimeError("JOB_SOURCE_URL must be set when JOB_SOURCE=json_url.")
        payload = _fetch_json(JOB_SOURCE_URL)
        items = payload.get("jobs") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            raise RuntimeError("JOB_SOURCE_URL must return a JSON array or an object with a 'jobs' array.")
        return [_normalize_job(item, source="json_url") for item in items[:limit]]
    if JOB_SOURCE == "greenhouse":
        if not GREENHOUSE_BOARD_TOKEN:
            raise RuntimeError("GREENHOUSE_BOARD_TOKEN must be set when JOB_SOURCE=greenhouse.")
        url = (
            f"https://boards-api.greenhouse.io/v1/boards/{GREENHOUSE_BOARD_TOKEN}/jobs"
            "?content=true"
        )
        payload = _fetch_json(url)
        items = payload.get("jobs", [])
        return [_normalize_greenhouse_job(item) for item in items[:limit]]
    if JOB_SOURCE == "lever":
        if not LEVER_COMPANY:
            raise RuntimeError("LEVER_COMPANY must be set when JOB_SOURCE=lever.")
        query = urlencode({"mode": "json"})
        url = f"https://api.lever.co/v0/postings/{LEVER_COMPANY}?{query}"
        items = _fetch_json(url)
        if not isinstance(items, list):
            raise RuntimeError("Lever jobs endpoint returned an unexpected payload.")
        return [_normalize_lever_job(item) for item in items[:limit]]
    if JOB_SOURCE == "serpapi_google_jobs":
        if not SERPAPI_API_KEY:
            raise RuntimeError("SERPAPI_API_KEY must be set when JOB_SOURCE=serpapi_google_jobs.")
        query_params = {
            "engine": "google_jobs",
            "api_key": SERPAPI_API_KEY,
            "q": search_query,
        }
        if location:
            query_params["location"] = location
        url = f"https://serpapi.com/search.json?{urlencode(query_params)}"
        payload = _fetch_json(url)
        items = payload.get("jobs_results", [])
        if not isinstance(items, list):
            raise RuntimeError("SerpApi Google Jobs returned an unexpected payload.")
        return [_normalize_serpapi_job(item) for item in items[:limit]]
    raise RuntimeError(
        "Unsupported JOB_SOURCE. Use one of: static, json_url, greenhouse, lever, serpapi_google_jobs."
    )


def _fetch_json(url: str) -> Any:
    logger.info("Fetching jobs from %s", url)
    start_time = time.time()
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "flask-api-job-matcher/1.0",
        },
    )
    try:
        with urlopen(request, timeout=JOB_SOURCE_TIMEOUT_SEC) as response:
            body = response.read().decode("utf-8")
        elapsed = time.time() - start_time
        logger.info("Fetched jobs payload in %.2fs", elapsed)
        return json.loads(body)
    except Exception as exc:
        elapsed = time.time() - start_time
        logger.error("Job source request failed after %.2fs: %s", elapsed, exc)
        raise RuntimeError(f"Unable to load jobs from configured source: {exc}") from exc


def _normalize_greenhouse_job(job: Dict[str, Any]) -> Dict[str, Any]:
    location = ""
    if isinstance(job.get("location"), dict):
        location = job["location"].get("name", "")

    metadata_values = []
    for item in job.get("metadata", []) or []:
        if isinstance(item, dict):
            value = item.get("value")
            if value:
                metadata_values.append(str(value))

    return _normalize_job(
        {
            "id": job.get("id"),
            "title": job.get("title"),
            "description": _strip_html(job.get("content", "")),
            "skills": metadata_values,
            "location": location,
            "company": GREENHOUSE_BOARD_TOKEN,
            "url": job.get("absolute_url"),
        },
        source="greenhouse",
    )


def _normalize_lever_job(job: Dict[str, Any]) -> Dict[str, Any]:
    categories = job.get("categories") or {}
    location = ""
    if isinstance(categories, dict):
        location = categories.get("location", "")

    tags = []
    for key in ("team", "commitment", "department"):
        value = categories.get(key) if isinstance(categories, dict) else None
        if value:
            tags.append(str(value))

    return _normalize_job(
        {
            "id": job.get("id"),
            "title": job.get("text"),
            "description": _strip_html(job.get("descriptionPlain", "") or job.get("description", "")),
            "skills": tags,
            "location": location,
            "company": LEVER_COMPANY,
            "url": job.get("hostedUrl") or job.get("applyUrl"),
        },
        source="lever",
    )


def _normalize_job(job: Dict[str, Any], source: str) -> Dict[str, Any]:
    if not isinstance(job, dict):
        raise RuntimeError("Job payload items must be JSON objects.")

    title = str(job.get("title", "")).strip()
    description = str(job.get("description", "")).strip()
    skills = job.get("skills") or []
    if isinstance(skills, str):
        skills = [skills]
    if not isinstance(skills, list):
        skills = [str(skills)]

    normalized = {
        "id": str(job.get("id") or title or f"{source}-job"),
        "title": title,
        "description": description,
        "skills": [str(skill).strip() for skill in skills if str(skill).strip()],
        "company": str(job.get("company", "")).strip(),
        "location": str(job.get("location", "")).strip(),
        "url": str(job.get("url", "")).strip(),
        "source": source,
    }
    return normalized


def _normalize_serpapi_job(job: Dict[str, Any]) -> Dict[str, Any]:
    extensions = job.get("extensions") or []
    if not isinstance(extensions, list):
        extensions = [str(extensions)]

    description = job.get("description", "")
    if not description:
        description = " ".join(str(item) for item in extensions if str(item).strip())

    return _normalize_job(
        {
            "id": job.get("job_id") or job.get("share_link") or job.get("title"),
            "title": job.get("title"),
            "description": description,
            "skills": extensions,
            "company": job.get("company_name"),
            "location": job.get("location"),
            "url": job.get("share_link") or job.get("apply_options", [{}])[0].get("link", ""),
        },
        source="serpapi_google_jobs",
    )


def _strip_html(value: str) -> str:
    text = unescape(value or "")
    for needle in ("<br>", "<br/>", "<br />", "</p>", "</li>"):
        text = text.replace(needle, "\n")
    cleaned = []
    inside_tag = False
    for char in text:
        if char == "<":
            inside_tag = True
            continue
        if char == ">":
            inside_tag = False
            continue
        if not inside_tag:
            cleaned.append(char)
    return " ".join("".join(cleaned).split())
