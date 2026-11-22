"""Top-query parsing for Google Trends Research API v1beta."""

from dataclasses import dataclass
import math
import re
from typing import Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.trends_capabilities import valid_term

TOP_QUERY_LIMIT = 100
_ROWS_KEYS = ("item", "items", "queries", "topQueries", "rows")
_QUERY_KEYS = ("title", "query", "term", "text")
_VALUE_KEYS = ("value", "score")


class RelatedScope(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True, frozen=True)
    source: Literal["trends_related"]
    term: str = Field(min_length=2, max_length=120)

    @model_validator(mode="after")
    def check_term(self):
        if not valid_term(self.term) or self.term.startswith("/"):
            raise ValueError("invalid_terms")
        return self


class TopQueriesContract(BaseModel):
    """Optional explicit field mapping for custom or fixture responses."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    term_field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    rows_field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    query_field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    ordering: Literal["provider_ranked"]
    display: Literal["local_catalog_matches", "ranked_queries"] = "ranked_queries"

    @model_validator(mode="after")
    def distinct_root_fields(self):
        if self.term_field == self.rows_field:
            raise ValueError("overlapping_field_mapping")
        return self


@dataclass(frozen=True)
class RelatedApproval:
    scope: RelatedScope
    contract: TopQueriesContract | None = None
    reference: str = "live-v1beta-top-queries"
    summary_ttl_seconds: int = 86400
    live_reviewed: bool = True
    fixture_transport: Callable | None = None

    def permits_summary(self):
        return (0 < self.summary_ttl_seconds <= 86400
                and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", self.reference) is not None
                and (self.live_reviewed or self.fixture_transport is not None))


def _extract_rows(payload: dict, term: str, contract: TopQueriesContract | None):
    if contract is not None:
        if payload.get(contract.term_field) != term:
            raise ValueError("unexpected_related_scope")
        rows = payload.get(contract.rows_field)
        return rows, contract.query_field
    seed = payload.get("term") or payload.get("seedTerm")
    if isinstance(seed, str) and seed.casefold() != term.casefold():
        raise ValueError("unexpected_related_scope")
    for key in _ROWS_KEYS:
        if isinstance(payload.get(key), list):
            return payload[key], None
    raise ValueError("unexpected_related_rows")


def project_top_queries(payload, term, contract: TopQueriesContract | None = None):
    """Normalize provider-ranked top related queries without toy vocabulary filtering."""
    if not isinstance(payload, dict):
        raise ValueError("unexpected_related_scope")
    rows, query_field = _extract_rows(payload, term, contract)
    if not isinstance(rows, list) or len(rows) > TOP_QUERY_LIMIT:
        raise ValueError("unexpected_related_rows")
    seen = set()
    matches = []
    for position, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError("invalid_related_row")
        if query_field is not None:
            label = row.get(query_field)
        else:
            label = next((row.get(k) for k in _QUERY_KEYS if isinstance(row.get(k), str)), None)
        if not isinstance(label, str) or not 1 <= len(label) <= 240 or not label.strip() or not label.isprintable():
            raise ValueError("invalid_related_row")
        cleaned = " ".join(label.split())
        canonical = cleaned.casefold()
        if canonical in seen:
            raise ValueError("duplicate_related_query")
        seen.add(canonical)
        score = next((row.get(k) for k in _VALUE_KEYS if type(row.get(k)) in (int, float) and math.isfinite(row.get(k))), None)
        entry = {"query": cleaned, "rank": position}
        if score is not None:
            entry["value"] = score
        matches.append(entry)
    return {"term": term, "reviewed_rows": len(rows), "matches": matches}
