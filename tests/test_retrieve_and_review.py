"""Tests for interactive item type review."""

from __future__ import annotations
import asyncio
from typing import TYPE_CHECKING
from typing import Any
import pandas as pd
import pytest
from nlesc_impact_dashboard import retrieve_and_review

if TYPE_CHECKING:
    from _pytest.monkeypatch import MonkeyPatch


def test_complete_missing_item_types_accepts_replaces_and_skips():
    """Review only missing values and do not mutate the retrieved frame."""
    frame = pd.DataFrame(
        {
            "item_type": ["journalArticle", None, "", None, "preprint"],
            "title": ["Known", "Accept", "Replace", "Skip", "Already typed"],
        },
    )
    suggestions = iter(["preprint", "dataset", "report"])
    answers = iter(["", "poster", "s"])
    prompts = []
    suggested_contexts = []
    messages = []

    async def suggest(context: dict[str, Any], options: tuple[str, ...]) -> str:
        assert context["title"] in {"Accept", "Replace", "Skip"}
        assert "preprint" in options
        suggested_contexts.append(context)
        return next(suggestions)

    result = asyncio.run(
        retrieve_and_review.complete_missing_item_types(
            frame,
            suggest,
            input_fn=lambda prompt: (prompts.append(prompt), next(answers))[1],
            output_fn=messages.append,
        ),
    )

    assert result["item_type"].iloc[:3].tolist() == ["journalArticle", "preprint", "poster"]
    assert pd.isna(result.loc[3, "item_type"])
    assert result.loc[4, "item_type"] == "preprint"
    assert pd.isna(frame.loc[1, "item_type"])
    assert frame.loc[2, "item_type"] == ""
    assert len(prompts) == len(suggested_contexts)
    assert any("LLM suggestion" in message for message in messages)


def test_other_item_type_is_treated_as_missing():
    """The placeholder "other" item type needs review like an empty value."""
    assert retrieve_and_review._is_missing("other")
    assert retrieve_and_review._is_missing(" Other ")
    assert not retrieve_and_review._is_missing("report")


def test_fill_missing_urls_uses_doi_and_keeps_existing_urls():
    """Derive missing urls from the DOI without touching existing ones or the input frame."""
    frame = pd.DataFrame(
        {
            "doi": ["10.1/abc", "10.2/def", None],
            "url": [None, "https://example.org/x", None],
        },
    )
    result = retrieve_and_review.fill_missing_urls(frame)
    assert result["url"].tolist()[:2] == ["https://doi.org/10.1/abc", "https://example.org/x"]
    assert pd.isna(result.loc[2, "url"])
    assert pd.isna(frame.loc[0, "url"])
    assert "url" in retrieve_and_review.fill_missing_urls(pd.DataFrame({"doi": ["10.1/abc"]})).columns


def test_json_default_serializes_pandas_values():
    """Numpy scalars and timestamps from DataFrame rows must be JSON serializable."""
    import json

    import numpy as np

    payload = {"year": np.int64(2024), "when": pd.Timestamp("2024-01-02"), "ids": np.array([1, 2])}
    text = json.dumps(payload, default=retrieve_and_review._json_default)
    assert json.loads(text) == {"year": 2024, "when": "2024-01-02T00:00:00", "ids": [1, 2]}


def test_complete_missing_item_types_shows_url_and_llm_comment():
    """Show a URL instead of the bare DOI and the LLM's explanation."""
    frame = pd.DataFrame(
        {
            "item_type": [None, "other"],
            "title": ["With DOI", "OpenAlex only"],
            "doi": ["10.1/abc", None],
            "openalex_id": ["W1", "W2"],
        },
    )
    answers = iter(["", "s"])
    messages = []

    async def suggest(_context: dict[str, Any], _options: tuple[str, ...]) -> str:
        return '```json\n{"item_type": "Report", "reason": "Title says technical report."}\n```'

    result = asyncio.run(
        retrieve_and_review.complete_missing_item_types(
            frame,
            suggest,
            input_fn=lambda _prompt: next(answers),
            output_fn=messages.append,
        ),
    )

    assert result.loc[0, "item_type"] == "report"
    assert "\nWith DOI (https://doi.org/10.1/abc)" in messages
    assert "\nOpenAlex only (https://openalex.org/W2)" in messages
    assert "LLM comment: Title says technical report." in messages


def test_complete_missing_item_types_fills_journal_for_journal_articles():
    """Use the LLM journal suggestion or prompt the user when journalArticle is chosen."""
    frame = pd.DataFrame({"item_type": [None, None, None, None], "title": ["A", "B", "C", "D"]})
    suggestions = iter(
        [
            '{"item_type": "journalArticle", "journal": "Proceedings of ICML", "reason": "Conference."}',
            '{"item_type": "journalArticle", "journal": "Nature", "reason": "Journal."}',
            "report",
            "report",
        ],
    )
    answers = iter(["", "", "", "", "journalarticle", "Journal of Typed Names", "journalArticle", ""])
    prompts = []
    messages = []

    async def suggest(_context: dict[str, Any], _options: tuple[str, ...]) -> str:
        return next(suggestions)

    result = asyncio.run(
        retrieve_and_review.complete_missing_item_types(
            frame,
            suggest,
            input_fn=lambda prompt: (prompts.append(prompt), next(answers))[1],
            output_fn=messages.append,
        ),
    )

    assert result["item_type"].tolist() == ["journalArticle"] * 4
    assert result["journal"].tolist()[:3] == ["Proceedings of ICML", "Nature", "Journal of Typed Names"]
    assert pd.isna(result.loc[3, "journal"])
    assert "LLM journal: Proceedings of ICML" in messages
    assert prompts[-1] == "Journal name: "
    assert "journal" not in frame.columns


def test_complete_missing_item_types_rejects_unknown_llm_suggestion():
    """Reject model output outside the supported item-type choices."""
    frame = pd.DataFrame({"item_type": [None], "title": ["Untyped output"]})

    async def suggest(context: dict[str, Any], options: tuple[str, ...]) -> str:
        assert context["title"] == "Untyped output"
        assert "other" in options
        return "madeUpType"

    with pytest.raises(ValueError, match="unknown item_type"):
        asyncio.run(
            retrieve_and_review.complete_missing_item_types(
                frame,
                suggest,
            ),
        )


def test_retrieve_and_review_uses_environment_provider_and_model(monkeypatch: MonkeyPatch):
    """Select the LLM backend and model from environment variables."""
    frame = pd.DataFrame({"item_type": [None]})
    calls = []

    retrieve_calls = []

    def fake_retrieve(_year: int, *, openalex_api_key: str | None) -> pd.DataFrame:
        retrieve_calls.append((_year, openalex_api_key))
        return frame

    monkeypatch.setattr(retrieve_and_review, "retrieve", fake_retrieve)
    monkeypatch.setenv("ITEM_TYPE_LLM_PROVIDER", "CoPilot")
    monkeypatch.setenv("ITEM_TYPE_LLM_MODEL", "custom-model")

    async def fake_review(outputs: pd.DataFrame, provider: str, model: str | None) -> pd.DataFrame:
        calls.append((provider, model))
        return outputs

    monkeypatch.setattr(retrieve_and_review, "_review_with_llm", fake_review)
    retrieve_and_review.retrieve_and_review(2026)
    assert calls == [("copilot", "custom-model")]
    assert retrieve_calls == [(2026, None)]


def test_retrieve_and_review_defaults_to_openai(monkeypatch: MonkeyPatch):
    """Use OpenAI when no provider is configured."""
    frame = pd.DataFrame({"item_type": [None]})
    calls = []

    retrieve_calls = []

    def fake_retrieve(_year: int, *, openalex_api_key: str | None) -> pd.DataFrame:
        retrieve_calls.append((_year, openalex_api_key))
        return frame

    monkeypatch.setattr(retrieve_and_review, "retrieve", fake_retrieve)
    monkeypatch.delenv("ITEM_TYPE_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("ITEM_TYPE_LLM_MODEL", raising=False)

    async def fake_review(outputs: pd.DataFrame, provider: str, model: str | None) -> pd.DataFrame:
        calls.append((provider, model))
        return outputs

    monkeypatch.setattr(retrieve_and_review, "_review_with_llm", fake_review)
    retrieve_and_review.retrieve_and_review(2026)
    assert calls == [("openai", None)]
    assert retrieve_calls == [(2026, None)]
