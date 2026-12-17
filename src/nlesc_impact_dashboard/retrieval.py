"""Retrieve the outputs of the Netherlands eScience Center from the RSD and OpenAlex."""

from __future__ import annotations
import json
import re
import time
from typing import Any
from typing import Iterable
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request
from urllib.request import urlopen
import pandas as pd

RSD_URL = "https://research-software-directory.org/api/v2"
OPENALEX_URL = "https://api.openalex.org"
ORGANISATION = "netherlands-escience-center"
OPENALEX_INSTITUTION = "I4210095242"
PAGE_SIZE = 500
BATCH_SIZE = 50
ATTEMPTS = 4
RETRY_STATUSES = (429, 500, 502, 503, 504)
ORDER = {
    "project_for_organisation": "organisation,project",
    "software_for_organisation": "organisation,software",
    "software_for_project": "project,software",
    "output_for_project": "project,mention",
    "impact_for_project": "project,mention",
    "mention_for_software": "software,mention",
    "reference_paper_for_software": "software,mention",
    "release_version": "release_id,mention_id",
}
DATACITE_URL = "https://api.datacite.org"
ZENODO_URL = "https://zenodo.org/api"
DROPPED_COLUMNS = ("image_url", "citations_scraped_at", "scraped_at", "created_at", "updated_at")
OUTPUT_COLUMNS = ("id", "doi", "title", "authors", "publication_year", "openalex_id", "item_type", "source")
OPENALEX_ITEM_TYPES = {
    "article": "journalArticle",
    "review": "journalArticle",
    "preprint": "preprint",
    "book": "book",
    "book-chapter": "bookSection",
    "dataset": "dataset",
    "dissertation": "thesis",
    "report": "report",
    "conference-abstract": "presentation",
}
DATACITE_GENERAL_ITEM_TYPES = {
    "software": "computerProgram",
    "dataset": "dataset",
    "event": "workshop",
    "journalarticle": "journalArticle",
    "preprint": "preprint",
    "conferencepaper": "conferencePaper",
    "book": "book",
    "bookchapter": "bookSection",
    "dissertation": "thesis",
    "report": "report",
}
# Free-text DataCite resource types, in order of precedence; Zenodo puts its own subtype here.
DATACITE_KEYWORD_ITEM_TYPES = (
    ("presentation", "presentation"),
    ("poster", "poster"),
    ("conference paper", "conferencePaper"),
    ("preprint", "preprint"),
    ("journal article", "journalArticle"),
    ("book chapter", "bookSection"),
    ("book section", "bookSection"),
    ("thesis", "thesis"),
    ("report", "report"),
    ("deliverable", "report"),
    ("milestone", "report"),
    ("technical note", "report"),
    ("working paper", "report"),
    ("software", "computerProgram"),
    ("dataset", "dataset"),
)
ZENODO_ITEM_TYPES = {
    "software": "computerProgram",
    "presentation": "presentation",
    "poster": "poster",
    "dataset": "dataset",
    "event": "workshop",
}
ZENODO_PUBLICATION_ITEM_TYPES = {
    "article": "journalArticle",
    "book": "book",
    "section": "bookSection",
    "conferencepaper": "conferencePaper",
    "preprint": "preprint",
    "report": "report",
    "technicalnote": "report",
    "deliverable": "report",
    "milestone": "report",
    "workingpaper": "report",
    "thesis": "thesis",
}


class RetrievalError(RuntimeError):
    """A remote service returned an error or an unexpected response."""


def _get_json(base: str, endpoint: str, params: dict[str, Any]) -> Any:
    url = f"{base}/{endpoint}?{urlencode(params)}"
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "nlesc-impact-dashboard/0.1"})
    for attempt in range(ATTEMPTS):
        try:
            with urlopen(request, timeout=60) as response:
                return json.load(response)
        except HTTPError as exc:
            if exc.code in RETRY_STATUSES and attempt < ATTEMPTS - 1:
                time.sleep(2**attempt)
                continue
            msg = f"{base}/{endpoint} returned HTTP {exc.code}"
            raise RetrievalError(msg) from None
        except (URLError, TimeoutError, ValueError) as exc:
            if not isinstance(exc, ValueError) and attempt < ATTEMPTS - 1:
                time.sleep(2**attempt)
                continue
            msg = f"Could not retrieve valid JSON from {base}/{endpoint}: {type(exc).__name__}"
            raise RetrievalError(msg) from None
    raise AssertionError  # pragma: no cover


def _rsd_rows(endpoint: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        query = dict(params or {})
        query.update({"limit": PAGE_SIZE, "offset": offset, "order": ORDER.get(endpoint, "id")})
        page = _get_json(RSD_URL, endpoint, query)
        if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
            msg = f"Unexpected response from RSD {endpoint}"
            raise RetrievalError(msg)
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        offset += len(page)


def _batches(values: Iterable[str], size: int = BATCH_SIZE) -> Iterable[list[str]]:
    ordered = sorted(set(values))
    for start in range(0, len(ordered), size):
        yield ordered[start : start + size]


def _related(endpoint: str, column: str, ids: Iterable[str], **filters: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for batch in _batches(ids):
        rows.extend(_rsd_rows(endpoint, {column: f"in.({','.join(batch)})", **filters}))
    return rows


def _doi(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    result = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value.strip(), flags=re.IGNORECASE)
    return result.lower() if result.startswith("10.") else None


def _openalex_short_id(value: Any) -> str | None:
    if isinstance(value, str) and re.fullmatch(r"(?:https://openalex\.org/)?W\d+", value, re.IGNORECASE):
        return value.rsplit("/", 1)[-1].upper()
    return None


def _work_dois(work: dict[str, Any]) -> set[str]:
    values = {_doi(work.get("doi"))}
    for location in work.get("locations") or []:
        if isinstance(location, dict):
            values.add(_doi(location.get("landing_page_url")))
    return {value for value in values if value}


def _is_arxiv_doi(doi: str | None) -> bool:
    return bool(doi) and doi.startswith("10.48550/arxiv.")


def _is_meeting_abstract_doi(doi: str | None) -> bool:
    """Detect Copernicus Meetings abstracts (EGU, EMS, EPSC), e.g. 10.5194/egusphere-egu26-13118."""
    return bool(doi) and re.fullmatch(r"10\.5194/(?:egusphere-)?(?:egu|ems|epsc(?:-dps)?)\d{2,4}-\d+", doi) is not None


def _zenodo_item_type(doi: str) -> str | None:
    """Return the item type of a Zenodo record, or None if the DOI is not a Zenodo DOI."""
    match = re.fullmatch(r"10\.5281/zenodo\.(\d+)", doi)
    if not match:
        return None
    record = _get_json(ZENODO_URL, f"records/{match.group(1)}", {})
    resource_type = record.get("metadata", {}).get("resource_type") if isinstance(record, dict) else None
    if not isinstance(resource_type, dict) or not isinstance(resource_type.get("type"), str):
        msg = f"Unexpected response from Zenodo record {match.group(1)}"
        raise RetrievalError(msg)
    if resource_type["type"] == "publication":
        return ZENODO_PUBLICATION_ITEM_TYPES.get(resource_type.get("subtype"), "report")
    return ZENODO_ITEM_TYPES.get(resource_type["type"], "report")


def _datacite_item_type(doi: str) -> str | None:
    """Return the item type registered with DataCite, or None if it cannot be mapped."""
    record = _get_json(DATACITE_URL, f"dois/{doi}", {"affiliation": "false"})
    types = record.get("data", {}).get("attributes", {}).get("types") if isinstance(record, dict) else None
    if not isinstance(types, dict):
        return None
    resource_type = str(types.get("resourceType") or "").lower()
    for keyword, item_type in DATACITE_KEYWORD_ITEM_TYPES:
        if keyword in resource_type:
            return item_type
    return DATACITE_GENERAL_ITEM_TYPES.get(str(types.get("resourceTypeGeneral") or "").lower())


def _zenodo_doi_item_type(doi: str) -> str | None:
    """Look up a Zenodo DOI in DataCite, falling back to the slower Zenodo API as a last resort."""
    if not re.fullmatch(r"10\.5281/zenodo\.\d+", doi):
        return None
    try:
        item_type = _datacite_item_type(doi)
    except RetrievalError:
        item_type = None
    return item_type or _zenodo_item_type(doi)


def _openalex_item_type(work: dict[str, Any]) -> str:
    """Infer an RSD-style item type, using the DOI first and the OpenAlex type otherwise."""
    doi = _doi(work.get("doi"))
    if _is_arxiv_doi(doi):
        return "preprint"
    if _is_meeting_abstract_doi(doi):
        return "presentation"
    zenodo_type = _zenodo_doi_item_type(doi) if doi else None
    if zenodo_type:
        return zenodo_type
    item_type = OPENALEX_ITEM_TYPES.get(work.get("type"), "other")
    source = (work.get("primary_location") or {}).get("source") or {}
    if item_type == "journalArticle" and source.get("type") == "conference":
        return "conferencePaper"
    return item_type


def _openalex_works(year: int, api_key: str | None) -> list[dict[str, Any]]:
    """Return all works published in a year with an author affiliated with the organisation."""
    params: dict[str, Any] = {
        "filter": f"authorships.institutions.id:{OPENALEX_INSTITUTION},publication_year:{year}",
        "select": "id,doi,title,publication_year,type,primary_location,authorships,locations",
        "per_page": 100,
        "page": 1,
        "corpus": "all",
    }
    if api_key:
        params["api_key"] = api_key
    works: list[dict[str, Any]] = []
    while True:
        response = _get_json(OPENALEX_URL, "works", params)
        if not isinstance(response, dict) or not isinstance(response.get("results"), list):
            msg = "Unexpected response from OpenAlex works"
            raise RetrievalError(msg)
        for work in response["results"]:
            if not isinstance(work, dict) or not isinstance(work.get("id"), str):
                msg = "Unexpected work in OpenAlex response"
                raise RetrievalError(msg)
            works.append(work)
        if len(response["results"]) < params["per_page"]:
            return works
        if params["page"] == 100:
            msg = "OpenAlex results exceeded the basic paging limit"
            raise RetrievalError(msg)
        params["page"] += 1


def _rsd_outputs(year: int) -> list[dict[str, Any]]:
    """Return RSD outputs of the organisation's projects and software published in a year."""
    organisations = _rsd_rows("organisation", {"slug": f"eq.{ORGANISATION}"})
    if len(organisations) != 1:
        msg = f"Expected one RSD organisation with slug {ORGANISATION}"
        raise RetrievalError(msg)
    org_filter = {"organisation": f"eq.{organisations[0]['id']}", "status": "eq.approved"}
    project_ids = {row["project"] for row in _rsd_rows("project_for_organisation", org_filter)}
    software_ids = {row["software"] for row in _rsd_rows("software_for_organisation", org_filter)}
    software_ids |= {
        row["software"] for row in _related("software_for_project", "project", project_ids, status="eq.approved")
    }

    mention_ids: set[str] = set()
    for endpoint in ("output_for_project", "impact_for_project"):
        mention_ids.update(row["mention"] for row in _related(endpoint, "project", project_ids))
    for endpoint in ("mention_for_software", "reference_paper_for_software"):
        mention_ids.update(row["mention"] for row in _related(endpoint, "software", software_ids))
    mention_ids.update(row["mention_id"] for row in _related("release_version", "release_id", software_ids))
    return _related("mention", "id", mention_ids, publication_year=f"eq.{year}")


def retrieve(year: int, *, openalex_api_key: str | None = None) -> pd.DataFrame:
    """Retrieve the outputs published in a calendar year as a pandas DataFrame.

    Outputs are the RSD mentions of approved organisation projects and software
    (including software linked through projects) with that RSD publication year.
    OpenAlex works published in that year with an author affiliated with the
    organisation are appended if they match no RSD output by OpenAlex ID or DOI.
    The ``source`` column is ``"rsd"`` or ``"openalex"``. RSD rows retain all
    their source fields, except that the RSD ``source`` field is renamed
    ``metadata_source`` and ``mention_type`` is renamed ``item_type``, and
    the RSD image URL and bookkeeping timestamps (``image_url``,
    ``citations_scraped_at``, ``scraped_at``, ``created_at``, ``updated_at``)
    are dropped. The item type of every output with an arXiv DOI is
    ``preprint``. Conference abstracts (OpenAlex type ``conference-abstract`` or a Copernicus Meetings DOI such as
    EGU) become ``presentation``; for RSD outputs only if the RSD type is
    ``other``. For OpenAlex-only works with a Zenodo DOI the type is looked up
    in DataCite, falling back to the Zenodo API, and otherwise derived from the
    OpenAlex work type. Service errors raise RetrievalError rather than
    returning incomplete results.
    """
    if isinstance(year, bool) or not isinstance(year, int) or not 1 <= year <= 9999:
        msg = "year must be an integer between 1 and 9999"
        raise ValueError(msg)

    outputs = _rsd_outputs(year)
    known_ids = {_openalex_short_id(row.get("openalex_id")) for row in outputs}
    known_dois = {_doi(row.get("doi")) for row in outputs}
    # RSD mentions already have a "source" field (the metadata provider).
    renamed = {"source": "metadata_source", "mention_type": "item_type"}
    rows = [
        {**{renamed.get(key, key): value for key, value in row.items() if key not in DROPPED_COLUMNS}, "source": "rsd"}
        for row in outputs
    ]
    for row in rows:
        doi = _doi(row.get("doi"))
        publisher = row.get("publisher")
        if _is_arxiv_doi(doi) or (isinstance(publisher, str) and publisher.casefold() == "openrxiv"):
            row["item_type"] = "preprint"
        elif _is_meeting_abstract_doi(doi) and row.get("item_type") in (None, "other"):
            row["item_type"] = "presentation"
    for work in _openalex_works(year, openalex_api_key):
        if work["id"].rsplit("/", 1)[-1].upper() in known_ids or _work_dois(work) & known_dois:
            continue
        authors = [
            authorship["author"]["display_name"]
            for authorship in work.get("authorships") or []
            if isinstance(authorship.get("author"), dict) and authorship["author"].get("display_name")
        ]
        rows.append(
            {
                "source": "openalex",
                "doi": _doi(work.get("doi")),
                "title": work.get("title"),
                "authors": ", ".join(authors),
                "publication_year": work.get("publication_year"),
                "openalex_id": work["id"].rsplit("/", 1)[-1].upper(),
                "item_type": _openalex_item_type(work),
            },
        )
    frame = pd.DataFrame.from_records(rows)
    for column in OUTPUT_COLUMNS:
        if column not in frame.columns:
            frame[column] = pd.Series(dtype="object")
    return frame
