"""Documented v1beta requests and capability gates. This module has no transport."""

from dataclasses import dataclass
from datetime import date
import re
from types import MappingProxyType
from typing import Literal
from unicodedata import category

from pydantic import BaseModel, ConfigDict, Field

Mode = Literal["series", "comparison", "geography", "top_queries", "rising_queries", "top_topics",
               "rising_topics", "historical_daily_interest", "historical_trending_searches"]
PROPERTY = Literal["images", "news", "froogle", "youtube", "web"]
RESTRICTIONS = ("restrictions_startDate", "restrictions_endDate", "restrictions_geo",
                "restrictions_category", "restrictions_property")


@dataclass(frozen=True)
class Capability:
    method: str | None
    source: str | None
    state: Literal["pending", "unavailable"]
    account_evidence: Literal["structure_only", "unverified", "no_source"]
    filters: tuple[str, ...]
    term_count: tuple[int, int]
    measurement_required: str
    response_schema_verified: bool = False
    display_verified: bool = False
    allow_live: bool = False
    authorization: str = "exact_scope_single_use_after_review"
    allowed_output: str = "planning_metadata_only"
    retention: str = "no_provider_payload_retention"


def planned(method, filters, terms, requirement, account="unverified"):
    return Capability(method, "google_trends_research_v1beta", "pending", account, filters, terms, requirement)


CAPABILITIES = MappingProxyType({
    "series": planned("getGraph", ("terms", *RESTRICTIONS), (1, 1), "period_scope_unit_zero_missing", "structure_only"),
    "comparison": planned("getGraphAverages", ("terms",), (2, 2), "common_scope_scale_and_aggregation"),
    "geography": planned("regions().list", ("term",), (1, 1), "region_denominator_and_cross_region_comparability"),
    "top_queries": planned("getTopQueries", ("term",), (1, 1), "related_query_rank_scope_and_unit"),
    "rising_queries": planned("getRisingQueries", ("term",), (1, 1), "prior_period_percent_and_breakout"),
    "top_topics": planned("getTopTopics", ("term",), (1, 1), "attributable_entity_id_and_rank_unit"),
    "rising_topics": planned("getRisingTopics", ("term",), (1, 1), "attributable_entity_id_prior_period_percent_and_breakout"),
    "historical_daily_interest": planned("getGraph", ("terms", *RESTRICTIONS), (1, 1),
                                        "verified_daily_cadence_for_known_term", "structure_only"),
    "historical_trending_searches": Capability(None, None, "unavailable", "no_source", (), (0, 0),
                                               "dated_countrywide_archive_and_ranking_contract",
                                               authorization="unavailable"),
})


class PlannedScope(BaseModel):
    """Local request limits. A validated intent cannot authorize I/O."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True, frozen=True)
    mode: Mode
    terms: list[str] = Field(default_factory=list, max_length=2)
    start_month: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}$")
    end_month: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}$")
    geography: Literal["TR", "US", "GB"] | None = None
    category: str | None = Field(default=None, max_length=30, pattern=r"^0(?:-[0-9]+)*$")
    property: PROPERTY | None = None

    def review(self, today: date):
        contract = CAPABILITIES[self.mode]
        if contract.state == "unavailable":
            raise ValueError("trends_mode_unavailable")
        if not contract.term_count[0] <= len(self.terms) <= contract.term_count[1]:
            raise ValueError("invalid_terms")
        if (any(not valid_term(term) for term in self.terms)
                or len({term.casefold() for term in self.terms}) != len(self.terms)):
            raise ValueError("invalid_terms")
        scoped = any(value is not None for value in (self.start_month, self.end_month, self.geography, self.category, self.property))
        if scoped and "restrictions_geo" not in contract.filters:
            raise ValueError("filters_unverified_for_method")
        if self.mode == "historical_daily_interest" and not self.start_month:
            raise ValueError("month_pair_required")
        if self.start_month or self.end_month:
            if not self.start_month or not self.end_month:
                raise ValueError("month_pair_required")
            start, end = (date.fromisoformat(month + "-01") for month in (self.start_month, self.end_month))
            length = (end.year - start.year) * 12 + end.month - start.month
            if not date(2000, 1, 1) <= start <= end < today.replace(day=1) or length >= 12:
                raise ValueError("invalid_month_range")
        return contract

    def sdk_request(self, today: date):
        method = self.review(today).method
        if method == "getGraph":
            optional = zip(RESTRICTIONS, (self.start_month, self.end_month, self.geography, self.category, self.property))
            return method, {"terms": self.terms[0], **{key: value for key, value in optional if value is not None}}
        if method == "getGraphAverages":
            return method, {"terms": list(self.terms)}
        return method, {"term": self.terms[0]}


def valid_term(term):
    if re.fullmatch(r"/(?:m|g)/[a-z0-9_]{1,40}", term):
        return True
    return (2 <= len(term) <= 120 and term.strip() == term
            and all(char.isalnum() or category(char).startswith("M") or char in " _-'’" for char in term))


def build_operation(service, method, parameters):
    """Dispatch only the approved SDK surface. Discovery still checks argument names."""
    if method == "regions().list":
        return service.regions().list(**parameters)
    if method in {record.method for record in CAPABILITIES.values() if record.method is not None}:
        return getattr(service, method)(**parameters)
    raise ValueError("unsupported_trends_method")
