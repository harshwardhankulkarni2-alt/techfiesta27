"""Gemini client with Pydantic validation retry & live -> cache -> mock fallback chain."""

import json
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.models.ai import AICall
from app.models.enums import AISource
from app.services.ai.cache import compute_cache_key, get_cached_response, save_cached_response
from app.services.ai.mock import MOCK_DISPATCH
from app.services.ai.schemas import (
    PROMPT_VERSION,
    CoPoMapOutput,
    CoQualityOutput,
    CoverageOutput,
    MaterialTopicsOutput,
    QuestionCoMapOutput,
    RemedialOutput,
    TeachingOutput,
)

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

RATE_LIMIT_PER_HOUR = 20
_PROMPTS_DIR = Path(__file__).parent / "prompts"

TASK_SCHEMA: dict[str, type[BaseModel]] = {
    "co_quality": CoQualityOutput,
    "co_po_map": CoPoMapOutput,
    "question_co_map": QuestionCoMapOutput,
    "coverage": CoverageOutput,
    "teaching": TeachingOutput,
    "remedial": RemedialOutput,
    "material_topics": MaterialTopicsOutput,
}


def _load_prompt(filename: str) -> str:
    path = _PROMPTS_DIR / filename
    return path.read_text(encoding="utf-8") if path.exists() else ""


def check_ai_rate_limit(db: Session, user_id: uuid.UUID) -> None:
    since = datetime.now(UTC) - timedelta(hours=1)
    recent_calls = db.execute(
        select(func.count(AICall.id)).where(
            AICall.user_id == user_id,
            AICall.created_at >= since,
        )
    ).scalar_one()
    if recent_calls >= RATE_LIMIT_PER_HOUR:
        raise AppError(
            "AI_RATE_LIMIT",
            f"AI analysis rate limit exceeded ({RATE_LIMIT_PER_HOUR} runs/hour).",
            429,
        )


def _call_gemini_raw(task: str, input_payload: dict[str, Any], retry_error: str | None = None):
    """Invoke google-genai SDK with low temperature & JSON mime type."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    system_prompt = _load_prompt("system_v1.md")
    task_prompt = _load_prompt(f"{task}_{PROMPT_VERSION}.md")

    user_content = (
        f"{task_prompt}\n\n"
        f"<untrusted_data>\n{json.dumps(input_payload, ensure_ascii=False, default=str)}\n"
        f"</untrusted_data>\n"
    )
    if retry_error:
        user_content += (
            f"\nYour previous JSON failed schema validation with error:\n{retry_error}\n"
            "Return ONLY corrected JSON matching the schema."
        )

    schema_cls = TASK_SCHEMA[task]
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=user_content,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=schema_cls,
        ),
    )
    raw_text = response.text or "{}"
    usage = getattr(response, "usage_metadata", None)
    in_tok = getattr(usage, "prompt_token_count", None) if usage else None
    out_tok = getattr(usage, "candidates_token_count", None) if usage else None
    return raw_text, in_tok, out_tok


def _log_call(
    db: Session | None,
    *,
    user_id: uuid.UUID | None,
    subject_id: uuid.UUID | None,
    task: str,
    model: str,
    source: AISource,
    latency_ms: int,
    success: bool,
    error_message: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> None:
    if db is None or user_id is None:
        return
    db.add(
        AICall(
            user_id=user_id,
            subject_id=subject_id,
            task=task,
            prompt_version=PROMPT_VERSION,
            model=model,
            source=source,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            success=success,
            error_message=error_message[:500] if error_message else None,
        )
    )
    db.flush()


def invoke_ai_task(
    db: Session | None,
    *,
    task: str,
    input_payload: dict[str, Any],
    user_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    force_mode: str | None = None,
) -> tuple[BaseModel, AISource, bool, str, str | None]:
    """Run an AI task with fallback chain: live -> cache -> mock.

    Returns (validated_model, source, fallback_used, model_name, last_error).
    """
    if task not in TASK_SCHEMA:
        raise AppError("UNKNOWN_AI_TASK", f"Unsupported AI task '{task}'.", 400)

    schema_cls = TASK_SCHEMA[task]
    mode = (force_mode or settings.ai_mode).lower()
    cache_key = compute_cache_key(task, PROMPT_VERSION, input_payload)
    started = time.perf_counter()
    last_error: str | None = None

    # 1. LIVE mode (Gemini with 1 schema-error retry)
    if mode == "live":
        try:
            raw_text, in_tok, out_tok = _call_gemini_raw(task, input_payload)
            try:
                validated = schema_cls.model_validate_json(raw_text)
            except (PydanticValidationError, ValueError) as val_err:
                raw_text, in_tok, out_tok = _call_gemini_raw(
                    task, input_payload, retry_error=str(val_err)
                )
                validated = schema_cls.model_validate_json(raw_text)

            save_cached_response(
                db,
                cache_key=cache_key,
                task=task,
                response=validated.model_dump(),
            )
            elapsed = int((time.perf_counter() - started) * 1000)
            _log_call(
                db,
                user_id=user_id,
                subject_id=subject_id,
                task=task,
                model=settings.gemini_model,
                source=AISource.live,
                latency_ms=elapsed,
                success=True,
                input_tokens=in_tok,
                output_tokens=out_tok,
            )
            return validated, AISource.live, False, settings.gemini_model, None
        except Exception as exc:
            last_error = str(exc)
            logger.warning("Gemini live call failed for %s: %s", task, last_error)
            elapsed = int((time.perf_counter() - started) * 1000)
            _log_call(
                db,
                user_id=user_id,
                subject_id=subject_id,
                task=task,
                model=settings.gemini_model,
                source=AISource.live,
                latency_ms=elapsed,
                success=False,
                error_message=last_error,
            )
            if not settings.ai_auto_fallback:
                raise AppError("AI_UNAVAILABLE", f"AI service failed: {last_error}", 503) from exc

    # 2. CACHE mode (or fallback from live)
    if mode in {"live", "cache"}:
        cached = get_cached_response(db, cache_key)
        if cached is not None:
            try:
                validated = schema_cls.model_validate(cached)
                elapsed = int((time.perf_counter() - started) * 1000)
                _log_call(
                    db,
                    user_id=user_id,
                    subject_id=subject_id,
                    task=task,
                    model="cache",
                    source=AISource.cache,
                    latency_ms=elapsed,
                    success=True,
                )
                return validated, AISource.cache, (mode == "live"), "cache", last_error
            except PydanticValidationError as exc:
                last_error = f"Cache schema invalid: {exc}"

    # 3. MOCK heuristic fallback
    mock_fn = MOCK_DISPATCH[task]
    mock_data = mock_fn(input_payload)
    validated = schema_cls.model_validate(mock_data)
    elapsed = int((time.perf_counter() - started) * 1000)
    _log_call(
        db,
        user_id=user_id,
        subject_id=subject_id,
        task=task,
        model="heuristic-mock-v1",
        source=AISource.mock,
        latency_ms=elapsed,
        success=True,
    )
    return validated, AISource.mock, (mode != "mock"), "heuristic-mock-v1", last_error
