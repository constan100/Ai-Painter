from __future__ import annotations

import re
import sys
from importlib import resources
from pathlib import Path
from typing import Any, Callable, Iterable, TextIO

from .config import Settings
from .llm import LLMError, LocalLLM, extract_json_object
from .runlog import RunLogger
from .util import utc_now, write_json


class IdeaError(RuntimeError):
    pass


class IdeaValidationError(IdeaError):
    pass


class IdeaSelectionCancelled(IdeaError):
    pass


_QUERY_OPERATOR_RE = re.compile(r"\b(?:site|filetype|intitle|inurl|allintitle|allinurl):", re.I)


def _read_prompt(name: str) -> str:
    return resources.files("painter_pipeline.prompts").joinpath(name).read_text(encoding="utf-8")


def _clean_text(value: Any) -> str:
    return " ".join(str(value).split()) if isinstance(value, (str, int, float)) else ""


def build_idea_prompts(count: int) -> tuple[str, str]:
    system = _read_prompt("idea_system.txt").strip()
    user = _read_prompt("idea_user.txt").replace("<<IDEA_COUNT>>", str(count)).strip()
    return system, user


def validate_ideas(payload: dict[str, Any], count: int) -> list[dict[str, Any]]:
    raw_ideas = payload.get("ideas")
    if not isinstance(raw_ideas, list):
        raise IdeaValidationError("response must contain an 'ideas' list")
    if len(raw_ideas) < count:
        raise IdeaValidationError(f"expected {count} ideas but only {len(raw_ideas)} were supplied")
    ideas: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    seen_queries: set[str] = set()
    for index, raw in enumerate(raw_ideas[:count], start=1):
        if not isinstance(raw, dict):
            raise IdeaValidationError(f"idea {index} is not an object")
        title = _clean_text(raw.get("title"))
        description = _clean_text(raw.get("description"))
        why = _clean_text(raw.get("why_paintable"))
        query = _clean_text(raw.get("search_query"))
        if not title or len(title) > 120:
            raise IdeaValidationError(f"idea {index} has a missing or overlong title")
        if len(description) < 15 or len(description) > 800:
            raise IdeaValidationError(f"idea {index} needs a 15-800 character description")
        if len(why) < 10 or len(why) > 800:
            raise IdeaValidationError(f"idea {index} needs a 10-800 character why_paintable field")
        if len(query) < 3 or len(query) > 120:
            raise IdeaValidationError(f"idea {index} needs a 3-120 character search_query")
        if _QUERY_OPERATOR_RE.search(query):
            raise IdeaValidationError(f"idea {index} search_query contains a forbidden search operator")
        raw_difficulty = raw.get("difficulty")
        if isinstance(raw_difficulty, bool):
            raise IdeaValidationError(f"idea {index} difficulty must be an integer from 1 to 5")
        try:
            difficulty = int(raw_difficulty)
        except (TypeError, ValueError) as exc:
            raise IdeaValidationError(f"idea {index} difficulty must be an integer from 1 to 5") from exc
        if str(raw_difficulty).strip() not in {str(difficulty), f"{difficulty}.0"}:
            raise IdeaValidationError(f"idea {index} difficulty must be an integer from 1 to 5")
        if not 1 <= difficulty <= 5:
            raise IdeaValidationError(f"idea {index} difficulty must be from 1 to 5")
        if title.lower() in seen_titles:
            raise IdeaValidationError(f"idea {index} repeats an earlier title")
        if query.lower() in seen_queries:
            raise IdeaValidationError(f"idea {index} repeats an earlier search_query")
        seen_titles.add(title.lower())
        seen_queries.add(query.lower())
        ideas.append(
            {
                "number": index,
                "title": title,
                "description": description,
                "why_paintable": why,
                "difficulty": difficulty,
                "search_query": query,
            }
        )
    return ideas


def format_ideas_for_console(ideas: Iterable[dict[str, Any]]) -> str:
    lines = ["", "Photo ideas for your next painting:"]
    for idea in ideas:
        lines.extend(
            [
                "",
                f"  {idea['number']}. {idea['title']}  (difficulty {idea['difficulty']}/5)",
                f"     Scene: {idea['description']}",
                f"     Why it paints well: {idea['why_paintable']}",
                f"     Search query: {idea['search_query']}",
            ]
        )
    return "\n".join(lines)


def prompt_for_idea(
    ideas: list[dict[str, Any]],
    *,
    input_func: Callable[[], str] = input,
    output: TextIO | None = None,
) -> dict[str, Any]:
    stream = output if output is not None else sys.stdout
    while True:
        print(f"\nType the number of the idea you want to paint (1-{len(ideas)}):", file=stream, flush=True)
        try:
            raw = input_func()
        except (EOFError, KeyboardInterrupt) as exc:
            print("", file=stream, flush=True)
            raise IdeaSelectionCancelled("idea selection was cancelled before a number was entered") from exc
        text = str(raw).strip()
        if text.isdigit():
            number = int(text)
            if 1 <= number <= len(ideas):
                return ideas[number - 1]
        print(f"Please enter a whole number from 1 to {len(ideas)}.", file=stream, flush=True)


def generate_ideas(
    settings: Settings,
    llm: LocalLLM,
    run_dir: Path,
    logger: RunLogger,
    *,
    count: int,
) -> list[dict[str, Any]]:
    if count < 1:
        raise ValueError("idea count must be at least 1")
    if settings.idea_attempts < 1:
        raise ValueError("idea attempts must be at least 1")
    system, user = build_idea_prompts(count)
    (run_dir / "ideas_prompt.txt").write_text(
        "=== SYSTEM ===\n" + system + "\n\n=== USER ===\n" + user + "\n",
        encoding="utf-8",
    )
    feedback: str | None = None
    last_error: Exception | None = None
    for attempt in range(1, settings.idea_attempts + 1):
        attempt_user = user if not feedback else user + "\n\n" + feedback
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": attempt_user},
        ]
        (run_dir / f"ideas_prompt_attempt{attempt}.txt").write_text(
            "=== SYSTEM ===\n" + system + "\n\n=== USER ===\n" + attempt_user + "\n",
            encoding="utf-8",
        )
        max_tokens = min(8192, settings.idea_max_tokens * (2 ** (attempt - 1)))
        logger.event(
            "idea_llm_request",
            f"attempt={attempt} model={settings.text_model} count={count} max_tokens={max_tokens} temperature={settings.idea_temperature}",
            attempt=attempt,
            model=settings.text_model,
            max_tokens=max_tokens,
            temperature=settings.idea_temperature,
        )
        try:
            result = llm.chat(
                messages,
                model=settings.text_model,
                max_tokens=max_tokens,
                temperature=settings.idea_temperature,
                timeout=settings.llm_timeout_s,
            )
        except LLMError as exc:
            last_error = exc
            logger.event("idea_llm_request_failed", f"attempt={attempt}: {exc}", attempt=attempt, error=str(exc))
            break
        write_json(run_dir / f"ideas_response_attempt{attempt}.json", result.raw)
        logger.event(
            "idea_llm_response",
            f"attempt={attempt} elapsed_s={result.elapsed_s} finish_reason={result.finish_reason} "
            f"content_chars={len(result.content)} reasoning_chars={len(result.reasoning)}",
            attempt=attempt,
            elapsed_s=result.elapsed_s,
            finish_reason=result.finish_reason,
            content_chars=len(result.content),
            reasoning_chars=len(result.reasoning),
            usage=result.usage,
            raw_response_path=f"ideas_response_attempt{attempt}.json",
        )
        try:
            if not result.content.strip():
                if result.finish_reason == "length":
                    raise IdeaValidationError("model exhausted max_tokens before producing final content")
                raise IdeaValidationError("model returned empty content")
            payload = extract_json_object(result.content)
            repair_notes = payload.pop("_json_repair_notes", None)
            if repair_notes:
                logger.event(
                    "ideas_json_repaired",
                    f"attempt={attempt} repairs={' ; '.join(repair_notes)}",
                    attempt=attempt,
                    repairs=repair_notes,
                )
            ideas = validate_ideas(payload, count)
            write_json(
                run_dir / "ideas.json",
                {
                    "schema": "painter_ideas_v1",
                    "created_at": utc_now(),
                    "model": settings.text_model,
                    "temperature": settings.idea_temperature,
                    "requested_count": count,
                    "ideas": ideas,
                },
            )
            logger.event(
                "ideas_generated",
                f"count={len(ideas)} model={settings.text_model} titles={[idea['title'] for idea in ideas]}",
                count=len(ideas),
                ideas=ideas,
                prompt_path="ideas_prompt.txt",
            )
            return ideas
        except (IdeaValidationError, LLMError) as exc:
            last_error = exc
            logger.event("idea_attempt_rejected", f"attempt={attempt}: {exc}", attempt=attempt, error=str(exc))
            feedback = (
                f"Your previous reply could not be used: {exc}. "
                "Return only one valid JSON object with an 'ideas' list of exactly the requested length. "
                "Every idea needs title, description, why_paintable, integer difficulty 1-5, and a plain search_query."
            )
    raise IdeaError(f"local LLM idea generation failed after {attempt} attempt(s): {last_error}")
