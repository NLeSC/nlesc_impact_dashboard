"""Retrieve yearly outputs and interactively review missing item types."""

from __future__ import annotations
import argparse
import asyncio
import json
import os
import sys
from collections.abc import Awaitable
from collections.abc import Callable
from pathlib import Path
from typing import Any
import pandas as pd
from nlesc_impact_dashboard.retrieval import retrieve

DEFAULT_ITEM_TYPES = (
    "blogPost",
    "book",
    "bookSection",
    "computerProgram",
    "conferencePaper",
    "dataset",
    "journalArticle",
    "magazineArticle",
    "newspaperArticle",
    "other",
    "poster",
    "preprint",
    "presentation",
    "report",
    "supplementary material",
    "thesis",
    "workshop",
)
LLM_INSTRUCTIONS = (
    "Classify the research output using one of the supplied item_type values. "
    "Use its title and metadata, not assumptions. "
    'Return only a JSON object {"item_type": "<exact item_type value>", "journal": "<journal name or null>", '
    '"reason": "<one short sentence explaining which evidence led to this choice>"}. '
    "Map conference papers and conference proceedings to journalArticle. "
    "When item_type is journalArticle, set journal to the journal name; for a conference paper use the "
    'conference name and for proceedings use "Proceedings of <conference name>". Otherwise set journal to null.'
)
JOURNAL_ARTICLE = "journalArticle"
CONTEXT_COLUMNS = ("title", "doi", "url", "authors", "publisher", "publication_year", "source", "journal")
Suggestion = Callable[[dict[str, Any], tuple[str, ...]], Awaitable[str]]


def _row_url(row: pd.Series) -> str | None:
    doi = row.get("doi")
    if isinstance(doi, str) and doi.strip():
        return f"https://doi.org/{doi.strip()}"
    openalex_id = row.get("openalex_id")
    if isinstance(openalex_id, str) and openalex_id.strip():
        return f"https://openalex.org/{openalex_id.strip()}"
    return None


def fill_missing_urls(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy where missing url values are derived from the row's DOI."""
    result = frame.copy()
    if "url" not in result.columns:
        result["url"] = None
    result["url"] = result["url"].astype(object)
    for index, value in result["url"].items():
        if isinstance(value, str) and value.strip():
            continue
        derived = _row_url(result.loc[index])
        if derived is not None:
            result.loc[index, "url"] = derived
    return result


def _clean_text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _parse_suggestion(raw: str, options: tuple[str, ...]) -> tuple[str, str | None, str | None]:
    """Split an LLM answer into a validated item type, an optional journal and an optional explanation."""
    text = raw.strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            payload = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("item_type"), str):
            item_type = _normalize_suggestion(payload["item_type"], options)
            journal = _clean_text(payload.get("journal")) if item_type == JOURNAL_ARTICLE else None
            return item_type, journal, _clean_text(payload.get("reason"))
    return _normalize_suggestion(raw, options), None, None


def _is_missing(value: object) -> bool:
    if isinstance(value, str):
        # "other" is a placeholder item_type that still needs specification through review
        return not value.strip() or value.strip().casefold() == "other"
    return value is None or bool(pd.isna(value))


def _missing_indices(frame: pd.DataFrame) -> list[Any]:
    if "item_type" not in frame.columns:
        msg = "The retrieved DataFrame must contain an item_type column"
        raise ValueError(msg)
    return [index for index, value in frame["item_type"].items() if _is_missing(value)]


def _item_type_options(frame: pd.DataFrame) -> tuple[str, ...]:
    observed = {str(value).strip() for value in frame["item_type"].dropna() if isinstance(value, str) and value.strip()}
    return tuple(sorted(set(DEFAULT_ITEM_TYPES) | observed))


def _normalize_suggestion(suggestion: str, options: tuple[str, ...]) -> str:
    value = suggestion.strip().strip("`'\"").strip()
    match = next((option for option in options if option.casefold() == value.casefold()), None)
    if match is None:
        msg = f"The LLM returned an unknown item_type: {suggestion!r}"
        raise ValueError(msg)
    return match


def _json_default(value: object) -> Any:
    """Serialize pandas/numpy values such as int64 that the json module rejects."""
    if hasattr(value, "tolist"):
        return value.tolist()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _row_context(row: pd.Series) -> dict[str, Any]:
    context: dict[str, Any] = {}
    for column in CONTEXT_COLUMNS:
        value = row.get(column)
        context[column] = None if _is_missing(value) else value
    return context


def _ask_journal(reader: Callable[[str], str], suggested: str | None) -> str | None:
    """Prompt for a journal name, offering the LLM suggestion as the default."""
    if suggested:
        answer = reader(f"Journal name (Enter to accept '{suggested}'): ").strip()
        return answer or suggested
    return reader("Journal name: ").strip() or None


async def complete_missing_item_types(
    frame: pd.DataFrame,
    suggest: Suggestion,
    *,
    input_fn: Callable[[str], str] | None = None,
    output_fn: Callable[[str], None] | None = None,
) -> pd.DataFrame:
    """Return a copy with missing item types reviewed by the user."""
    reader = input if input_fn is None else input_fn
    writer = print if output_fn is None else output_fn
    result = frame.copy()
    indices = _missing_indices(result)
    if indices:
        result["journal"] = result["journal"].astype(object) if "journal" in result.columns else None
    options = _item_type_options(result)

    for index in indices:
        row = result.loc[index]
        context = _row_context(row)
        suggestion, suggested_journal, reason = _parse_suggestion(await suggest(context, options), options)
        title = context.get("title") or "(untitled output)"
        url = context.get("url") or _row_url(row) or "no URL"
        writer(f"\n{title} ({url})")
        writer(f"LLM suggestion: {suggestion}")
        if suggested_journal:
            writer(f"LLM journal: {suggested_journal}")
        if reason:
            writer(f"LLM comment: {reason}")
        writer(f"Known item types: {', '.join(options)}")

        while True:
            answer = reader("Enter to accept, type a replacement, or 's' to skip: ").strip()
            if answer.casefold() in {"s", "skip"}:
                break
            chosen = answer or suggestion
            if chosen.casefold() == JOURNAL_ARTICLE.casefold():
                chosen = JOURNAL_ARTICLE
                journal = _ask_journal(reader, suggested_journal)
                if journal:
                    result.loc[index, "journal"] = journal
            result.loc[index, "item_type"] = chosen
            break

    return result


async def _review_with_llm(frame: pd.DataFrame, provider: str, model: str | None) -> pd.DataFrame:
    if provider == "openai":
        try:
            from openai import AsyncOpenAI  # type: ignore[reportMissingImports]
        except ImportError as exc:
            msg = "Install the OpenAI extra with `pip install '.[openai]'`"
            raise RuntimeError(msg) from exc

        client = AsyncOpenAI()

        async def suggest(context: dict[str, Any], allowed: tuple[str, ...]) -> str:
            response = await client.responses.create(
                model=model or "gpt-4o-mini",
                instructions=LLM_INSTRUCTIONS,
                input=json.dumps(
                    {"metadata": context, "allowed_item_types": allowed},
                    ensure_ascii=False,
                    default=_json_default,
                ),
                max_output_tokens=200,
            )
            return response.output_text

        try:
            return await complete_missing_item_types(frame, suggest)
        finally:
            await client.close()

    if provider == "copilot":
        try:
            from copilot import CopilotClient  # type: ignore[reportMissingImports]
            from copilot.session_events import AssistantMessageData  # type: ignore[reportMissingImports]
        except ImportError as exc:
            msg = "Install the Copilot SDK extra with `pip install '.[copilot]'`"
            raise RuntimeError(msg) from exc

        # "empty" mode needs explicit storage and would not reuse the logged-in user's ~/.copilot credentials
        async with CopilotClient(mode="coding-agent") as client:
            session_options: dict[str, Any] = {"tools": {"available_tools": []}}
            if model:
                session_options["model"] = model
            async with await client.create_session(**session_options) as session:

                async def suggest(context: dict[str, Any], allowed: tuple[str, ...]) -> str:
                    prompt = json.dumps(
                        {
                            "instructions": LLM_INSTRUCTIONS,
                            "metadata": context,
                            "allowed_item_types": allowed,
                        },
                        ensure_ascii=False,
                        default=_json_default,
                    )
                    response = await session.send_and_wait(prompt)
                    if response is None or not isinstance(response.data, AssistantMessageData):
                        msg = "Copilot returned no assistant message for the item_type suggestion"
                        raise RuntimeError(msg)
                    return response.data.content

                return await complete_missing_item_types(frame, suggest)

    msg = f"Unsupported ITEM_TYPE_LLM_PROVIDER {provider!r}; choose 'openai' or 'copilot'"
    raise ValueError(msg)


def retrieve_and_review(year: int) -> pd.DataFrame:
    """Retrieve outputs for a year and interactively fill missing item types."""
    provider = os.getenv("ITEM_TYPE_LLM_PROVIDER", "openai").strip().casefold()
    if provider not in {"openai", "copilot"}:
        msg = f"Unsupported ITEM_TYPE_LLM_PROVIDER {provider!r}; choose 'openai' or 'copilot'"
        raise ValueError(msg)

    frame = fill_missing_urls(retrieve(year, openalex_api_key=os.getenv("OPENALEX_API_KEY")))
    if not _missing_indices(frame):
        return frame

    configured_model = os.getenv("ITEM_TYPE_LLM_MODEL")
    model = configured_model.strip() if configured_model and configured_model.strip() else None
    return asyncio.run(_review_with_llm(frame, provider, model))


def main(argv: list[str] | None = None) -> None:
    """Run retrieval and optionally save the reviewed DataFrame to a CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, help="Publication year to retrieve")
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional output CSV path; no file is written unless this is provided",
    )
    args = parser.parse_args(argv)

    frame = retrieve_and_review(args.year)
    missing_count = len(_missing_indices(frame))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(args.output, index=False)
        sys.stdout.write(f"Wrote {len(frame)} rows to {args.output} ({missing_count} missing item types remain)\n")
    else:
        sys.stdout.write(
            f"Reviewed {len(frame)} rows ({missing_count} missing item types remain); no CSV was written.\n",
        )


if __name__ == "__main__":
    main()
