"""Contract-gated top-query summaries. Raw related query strings stay server-side."""

from dataclasses import dataclass
import re
from typing import Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.trends_capabilities import valid_term

TOP_QUERY_LIMIT = 100
# Report a bounded match against Hissiyat's known vocabulary. Never echo
# an unreviewed string from Google's payload.
CONCEPTS = {"career_planning": "career planning", "job_search": "job search", "career_training": "career training"}
CONCEPT_IDS = {label: code for code, label in CONCEPTS.items()}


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
    """Field bindings must come from the reviewed account specification."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    term_field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    rows_field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    query_field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    ordering: Literal["provider_ranked"]
    display: Literal["local_catalog_matches"]

    @model_validator(mode="after")
    def distinct_root_fields(self):
        if self.term_field == self.rows_field:
            raise ValueError("overlapping_field_mapping")
        return self


@dataclass(frozen=True)
class RelatedApproval:
    scope: RelatedScope
    contract: TopQueriesContract
    reference: str
    summary_ttl_seconds: int
    live_reviewed: bool = False
    fixture_transport: Callable | None = None

    def permits_summary(self):
        return (0 < self.summary_ttl_seconds <= 86400
                and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", self.reference) is not None
                and (self.live_reviewed or self.fixture_transport is not None))


def project_top_queries(payload, term, contract):
    """Project only curated matches under documented provider ordering."""
    if not isinstance(payload, dict) or payload.get(contract.term_field) != term:
        raise ValueError("unexpected_related_scope")
    rows = payload.get(contract.rows_field)
    if not isinstance(rows, list) or len(rows) > TOP_QUERY_LIMIT:
        raise ValueError("unexpected_related_rows")
    seen = set()
    matches = []
    for position, row in enumerate(rows, 1):
        label = row.get(contract.query_field) if isinstance(row, dict) else None
        if not isinstance(label, str) or not 1 <= len(label) <= 240 or not label.strip() or not label.isprintable():
            raise ValueError("invalid_related_row")
        canonical = " ".join(label.casefold().split())
        if canonical in seen:
            raise ValueError("duplicate_related_query")
        seen.add(canonical)
        code = CONCEPT_IDS.get(canonical)
        if code:
            matches.append({"concept": code, "rank": position})
    return {"term": term, "reviewed_rows": len(rows), "matches": matches}
