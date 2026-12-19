"""Deterministic SHA-256 AI response cache backed by DB + file mirror (docs/06 §2)."""

import hashlib
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai import AICache


def compute_cache_key(task: str, prompt_version: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"task": task, "prompt_version": prompt_version, "input": payload},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_cached_response(db: Session | None, cache_key: str) -> dict[str, Any] | None:
    if db is not None:
        row = db.execute(select(AICache).where(AICache.cache_key == cache_key)).scalar_one_or_none()
        if row is not None:
            return dict(row.response)

    cache_file = Path(settings.ai_cache_dir) / f"{cache_key}.json"
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            return None
    return None


def save_cached_response(
    db: Session | None,
    *,
    cache_key: str,
    task: str,
    response: dict[str, Any],
) -> None:
    if db is not None:
        existing = db.execute(
            select(AICache).where(AICache.cache_key == cache_key)
        ).scalar_one_or_none()
        if existing is None:
            db.add(AICache(cache_key=cache_key, task=task, response=response))
        else:
            existing.response = response
        db.flush()

    try:
        cache_dir = Path(settings.ai_cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{cache_key}.json").write_text(
            json.dumps(response, indent=2, default=str),
            encoding="utf-8",
        )
    except OSError:
        pass
