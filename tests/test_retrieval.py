"""Tests for output retrieval from the RSD and OpenAlex."""

import csv
import io
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from uuid import UUID
import pytest
from nlesc_impact_dashboard import retrieval


def test_retrieve_keeps_output_of_older_parents_and_adds_openalex_only_works(monkeypatch):
    """Outputs of older projects and releases are retained; known OpenAlex works are not duplicated."""
    data = {
        "organisation": [{"id": "org"}],
        "project_for_organisation": [{"project": "p1"}, {"project": "p2"}],
        "software_for_organisation": [{"software": "s1"}],
        "software_for_project": [{"project": "p2", "software": "s2", "status": "approved"}],
        "output_for_project": [{"project": "p2", "mention": "m1"}, {"project": "p1", "mention": "m2"}],
        "release_version": [{"release_id": "s2", "mention_id": "m3"}],
        "mention": [
            {"id": "m1", "publication_year": 2024, "doi": "10.1/example", "openalex_id": None},
            {"id": "m2", "publication_year": 2023},
            {"id": "m3", "publication_year": 2024, "openalex_id": "https://openalex.org/W3"},
        ],
    }

    def fake_rows(endpoint, params=None):
        rows = data.get(endpoint, [])
        if endpoint == "mention":
            return [row for row in rows if row["publication_year"] == 2024]
        return rows

    works = [
        {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1/Example"},
        {"id": "https://openalex.org/W3"},
        {
            "id": "https://openalex.org/W4",
            "doi": "https://doi.org/10.1/new",
            "title": "New",
            "publication_year": 2024,
            "authorships": [{"author": {"display_name": "A"}}, {"author": {"display_name": "B"}}],
        },
    ]
    monkeypatch.setattr(retrieval, "_rsd_rows", fake_rows)
    monkeypatch.setattr(retrieval, "_openalex_works", lambda year, api_key: works)
    result = retrieval.retrieve(2024)

    assert result["id"].dropna().tolist() == ["m1", "m3"]
    assert result["source"].tolist() == ["rsd", "rsd", "openalex"]
    new = result.iloc[2]
    assert (new["openalex_id"], new["doi"], new["title"], new["authors"]) == ("W4", "10.1/new", "New", "A, B")


def test_item_types_from_arxiv_datacite_zenodo_and_openalex(monkeypatch):
    """ArXiv DOIs are preprints; Zenodo DOIs use DataCite, then Zenodo; other works use the OpenAlex type."""
    datacite = {
        "10.5281/zenodo.1": {"resourceType": "", "resourceTypeGeneral": "Software"},
        "10.5281/zenodo.2": {"resourceType": "Presentation", "resourceTypeGeneral": "Text"},
        "10.5281/zenodo.3": {"resourceType": "Project deliverable", "resourceTypeGeneral": "Text"},
        "10.5281/zenodo.4": {"resourceType": "", "resourceTypeGeneral": "Other"},
    }
    zenodo = {"4": {"metadata": {"resource_type": {"type": "publication", "subtype": "report"}}}}
    bases = []

    def fake_get(base, endpoint, params):
        bases.append(base)
        if base == retrieval.DATACITE_URL:
            doi = endpoint.removeprefix("dois/")
            if doi == "10.5281/zenodo.5":
                msg = "unavailable"
                raise retrieval.RetrievalError(msg)
            return {"data": {"attributes": {"types": datacite[doi]}}}
        return zenodo[endpoint.rsplit("/", 1)[-1]]

    monkeypatch.setattr(retrieval, "_get_json", fake_get)
    zenodo["5"] = {"metadata": {"resource_type": {"type": "presentation"}}}
    types = [
        retrieval._openalex_item_type({"doi": doi, "type": kind, **extra})
        for doi, kind, extra in [
            ("https://doi.org/10.48550/arXiv.2401.1", "article", {}),
            ("https://doi.org/10.5281/zenodo.1", "dataset", {}),
            ("https://doi.org/10.5281/zenodo.2", "other", {}),
            ("https://doi.org/10.5281/zenodo.3", "other", {}),
            ("https://doi.org/10.5281/zenodo.4", "other", {}),
            ("https://doi.org/10.5281/zenodo.5", "other", {}),
            ("https://doi.org/10.1/a", "article", {"primary_location": {"source": {"type": "conference"}}}),
            ("https://doi.org/10.1/b", "book-chapter", {"primary_location": None}),
            ("https://doi.org/10.5194/egusphere-egu26-13118", "other", {}),
            ("https://doi.org/10.5194/egusphere-2025-4561-ac1", "peer-review", {}),
            ("https://doi.org/10.1/c", "conference-abstract", {}),
            (None, "unknown", {}),
        ]
    ]
    assert types == [
        "preprint",
        "computerProgram",
        "presentation",
        "report",
        "report",
        "presentation",
        "conferencePaper",
        "bookSection",
        "presentation",
        "other",
        "presentation",
        "other",
    ]
    assert bases.count(retrieval.ZENODO_URL) == 2


def test_retrieve_renames_type_and_corrects_arxiv(monkeypatch):
    """RSD mention types become item types, corrected for arXiv DOIs and conference abstracts."""
    data = {
        "organisation": [{"id": "org"}],
        "project_for_organisation": [{"project": "p1"}],
        "output_for_project": [{"project": "p1", "mention": f"m{i}"} for i in range(1, 6)],
        "mention": [
            {
                "id": "m1",
                "publication_year": 2024,
                "mention_type": "other",
                "image_url": "x",
                "scraped_at": "t",
                "doi": "10.48550/arxiv.2401.1",
            },
            {"id": "m2", "publication_year": 2024, "mention_type": "journalArticle"},
            {"id": "m3", "publication_year": 2024, "mention_type": "other", "doi": "10.5194/egusphere-egu26-1"},
            {"id": "m4", "publication_year": 2024, "mention_type": "poster", "doi": "10.5194/ems2026-1"},
            {"id": "m5", "publication_year": 2024, "mention_type": "other", "publisher": "openRxiv"},
        ],
    }
    monkeypatch.setattr(retrieval, "_rsd_rows", lambda endpoint, params=None: data.get(endpoint, []))
    monkeypatch.setattr(retrieval, "_openalex_works", lambda year, api_key: [])
    result = retrieval.retrieve(2024)
    assert not {"mention_type", *retrieval.DROPPED_COLUMNS} & set(result.columns)
    assert result["item_type"].tolist() == ["preprint", "journalArticle", "presentation", "poster", "preprint"]


def test_openalex_scan_follows_pages(monkeypatch):
    """Every page of institution works is retrieved."""
    pages = []

    def fake_get(base, endpoint, params):
        pages.append(params["page"])
        assert "authorships.institutions.id:I4210095242" in params["filter"]
        assert "publication_year:2024" in params["filter"]
        count = 100 if params["page"] == 1 else 1
        return {"results": [{"id": f"https://openalex.org/W{params['page']}-{i}"} for i in range(count)]}

    monkeypatch.setattr(retrieval, "_get_json", fake_get)
    assert len(retrieval._openalex_works(2024, None)) == 101
    assert pages == [1, 2]


def test_rsd_pagination_and_failure(monkeypatch):
    """Retrieve every page and reject malformed service responses."""
    monkeypatch.setattr(retrieval, "PAGE_SIZE", 2)
    monkeypatch.setattr(
        retrieval,
        "_get_json",
        lambda base, endpoint, params: [{"id": 1}, {"id": 2}] if params["offset"] == 0 else [],
    )
    assert len(retrieval._rsd_rows("project")) == 2
    monkeypatch.setattr(retrieval, "_get_json", lambda base, endpoint, params: {"error": "failed"})
    with pytest.raises(retrieval.RetrievalError, match="Unexpected response"):
        retrieval._rsd_rows("project")


def test_get_json_retries_transient_http_errors(monkeypatch):
    """Retry 5xx responses, then give up with a RetrievalError."""
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        if len(calls) < 3:
            raise HTTPError(request.full_url, 500, "error", None, None)
        return io.BytesIO(b'{"ok": true}')

    monkeypatch.setattr(retrieval, "urlopen", fake_urlopen)
    monkeypatch.setattr(retrieval.time, "sleep", lambda seconds: None)
    assert retrieval._get_json("https://x", "e", {}) == {"ok": True}
    assert len(calls) == 3

    calls.clear()
    monkeypatch.setattr(
        retrieval,
        "urlopen",
        lambda request, timeout: (_ for _ in ()).throw(HTTPError(request.full_url, 404, "missing", None, None)),
    )
    with pytest.raises(retrieval.RetrievalError, match="HTTP 404"):
        retrieval._get_json("https://x", "e", {})


@pytest.mark.parametrize("year", [True, 0, 10000, "2024"])
def test_rejects_invalid_year(year):
    """Reject invalid years before making network requests."""
    with pytest.raises(ValueError, match="year must be"):
        retrieval.retrieve(year)


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_RETRIEVAL_TEST") != "1",
    reason="Set RUN_LIVE_RETRIEVAL_TEST=1 to compare the CSV snapshot with the live APIs",
)
def test_2024_csv_snapshot_against_live_retrieval():
    """Compare snapshot UUIDs with live results without treating new records as errors."""
    csv_dir = Path(__file__).resolve().parents[1] / "data" / "csv"
    expected = {}
    rows_by_file = {}
    raw_without_uuid = []
    for path in sorted(csv_dir.glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header = stream.readline()
            stream.seek(0)
            delimiter = "," if header.count(",") > header.count("|") else "|"
            reader = csv.DictReader(stream, delimiter=delimiter)
            if not {"year", "RSD UUID"}.issubset(reader.fieldnames or []):
                continue
            rows = [row for row in reader if row["year"].strip() == "2024"]
            rows_by_file[path.name] = len(rows)
            for row in rows:
                try:
                    identifier = str(UUID(row["RSD UUID"].strip()))
                except ValueError:
                    if path.name == "raw.csv":
                        raw_without_uuid.append(row)
                    continue
                expected.setdefault(identifier, []).append(row)

    assert "raw.csv" in rows_by_file, "data/csv/raw.csv is required for the integration comparison"
    assert expected, "No 2024 CSV records with valid RSD UUIDs found"

    data = retrieval.retrieve(2024, openalex_api_key=os.getenv("OPENALEX_API_KEY"))
    outputs = data[data["source"] == "rsd"].to_dict("records")
    actual = {row["id"]: row for row in outputs}
    expected_ids = set(expected)
    actual_ids = set(actual)
    matched = expected_ids & actual_ids
    missing = expected_ids - actual_ids
    extra = actual_ids - expected_ids

    print("\nCSV rows by file:", rows_by_file)
    print("Distinct valid CSV RSD UUIDs:", len(expected_ids))
    print("CSV raw rows without valid UUID:", len(raw_without_uuid))
    print("Live outputs:", len(actual_ids))
    print("Matched UUIDs:", len(matched), "CSV-only UUIDs:", len(missing), "live-only UUIDs:", len(extra))
    print("Live-only output types:", data[data["id"].isin(extra)]["item_type"].value_counts().to_dict())
    print("OpenAlex-only works:", int((data["source"] == "openalex").sum()))

    type_matches = sum(
        any(row["type"] == actual[identifier]["item_type"] for row in expected[identifier]) for identifier in matched
    )
    comparable_dois = {
        identifier
        for identifier in matched
        if retrieval._doi(actual[identifier].get("doi"))
        and any(retrieval._doi(row.get("DOI")) for row in expected[identifier])
    }
    doi_matches = sum(
        any(
            retrieval._doi(row.get("DOI")) == retrieval._doi(actual[identifier].get("doi"))
            for row in expected[identifier]
        )
        for identifier in comparable_dois
    )
    print("Matched UUIDs with matching type:", type_matches, "/", len(matched))
    print("Matched UUIDs with matching DOI:", doi_matches, "/", len(comparable_dois))

    doi_to_ids = {}
    for row in outputs:
        doi = retrieval._doi(row.get("doi"))
        if doi:
            doi_to_ids.setdefault(doi, set()).add(row["id"])
    candidate_rows = sum(bool(doi_to_ids.get(retrieval._doi(row.get("DOI")))) for row in raw_without_uuid)
    print("Raw rows without UUID with a live DOI candidate:", candidate_rows, "/", len(raw_without_uuid))

    def normalized_url(url):
        parsed = urlsplit(url.strip())
        return (parsed.netloc + parsed.path.rstrip("/")).lower() if parsed.netloc else ""

    with (csv_dir / "blog.csv").open(encoding="utf-8-sig", newline="") as stream:
        blogs = [row for row in csv.DictReader(stream, delimiter="|") if row["date"].startswith("2024")]
    blog_urls = {normalized_url(row["url"]) for row in blogs} - {""}
    output_urls = {normalized_url(row["url"] or "") for row in outputs} - {""}
    print("Blog URLs matched:", len(blog_urls & output_urls), "/", len(blog_urls))

    assert all(row["publication_year"] == 2024 for row in outputs)
    assert not missing, f"{len(missing)} CSV UUIDs absent from the live 2024 outputs: {sorted(missing)}"
