"""Documented v1beta requests and live local capability descriptors."""

from dataclasses import dataclass
from datetime import date
import re
from types import MappingProxyType
from typing import Literal
from unicodedata import category, normalize as unicode_normalize

from pydantic import BaseModel, ConfigDict, Field

Mode = Literal["series", "comparison", "geography", "top_queries", "rising_queries", "top_topics",
               "rising_topics", "historical_daily_interest", "historical_trending_searches"]
PROPERTY = Literal["images", "news", "froogle", "youtube", "web"]
RESTRICTIONS = ("restrictions_startDate", "restrictions_endDate", "restrictions_geo",
                "restrictions_category", "restrictions_property")
MAX_MONTH_SPAN = 60


@dataclass(frozen=True)
class Capability:
    method: str | None
    source: str | None
    state: Literal["live", "pending", "unavailable"]
    account_evidence: Literal["live_enabled", "structure_only", "unverified", "no_source"]
    filters: tuple[str, ...]
    term_count: tuple[int, int]
    measurement_required: str
    response_schema_verified: bool = True
    display_verified: bool = True
    allow_live: bool = True
    authorization: str = "local_api_key"
    allowed_output: str = "local_series_and_summary"
    retention: str = "normalized_local_history_only"


def live_capability(method, filters, terms, requirement):
    return Capability(method, "google_trends_research_v1beta", "live", "live_enabled", filters, terms, requirement)


CAPABILITIES = MappingProxyType({
    "series": live_capability("getGraph", ("terms", *RESTRICTIONS), (1, 5), "consistently_scaled_search_interest"),
    "comparison": live_capability("getGraph", ("terms", *RESTRICTIONS), (2, 5), "consistently_scaled_search_interest"),
    "geography": live_capability("regions().list", ("term",), (1, 1), "region_interest_distribution"),
    "top_queries": live_capability("getTopQueries", ("term",), (1, 1), "related_query_ranking"),
    "rising_queries": live_capability("getRisingQueries", ("term",), (1, 1), "rising_query_ranking"),
    "top_topics": live_capability("getTopTopics", ("term",), (1, 1), "related_topic_ranking"),
    "rising_topics": live_capability("getRisingTopics", ("term",), (1, 1), "rising_topic_ranking"),
    "historical_daily_interest": live_capability("getGraph", ("terms", *RESTRICTIONS), (1, 5),
                                                 "consistently_scaled_search_interest"),
    "historical_trending_searches": Capability(None, None, "unavailable", "no_source", (), (0, 0),
                                               "dated_countrywide_archive_and_ranking_contract",
                                               response_schema_verified=False, display_verified=False,
                                               allow_live=False, authorization="unavailable",
                                               allowed_output="simulation_only"),
})


class PlannedScope(BaseModel):
    """Local request validation for Google Trends Research API v1beta."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True, frozen=True)
    mode: Mode
    terms: list[str] = Field(default_factory=list, max_length=5)
    start_month: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}$")
    end_month: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}$")
    geography: str | None = Field(default=None, pattern=r"^(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)$")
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
            if not date(2000, 1, 1) <= start <= end <= today.replace(day=1) or length >= MAX_MONTH_SPAN:
                raise ValueError("invalid_month_range")
        return contract

    def sdk_request(self, today: date):
        method = self.review(today).method
        if method == "getGraph":
            geo = None if self.geography in (None, "worldwide") else self.geography
            prop = None if self.property in (None, "web") else self.property
            optional = zip(RESTRICTIONS, (self.start_month, self.end_month, geo, self.category, prop))
            terms_arg: str | list[str] = self.terms[0] if len(self.terms) == 1 else list(self.terms)
            return method, {"terms": terms_arg, **{key: value for key, value in optional if value is not None}}
        if method == "getGraphAverages":
            return method, {"terms": list(self.terms)}
        return method, {"term": self.terms[0]}


_ENTITY_ID_RE = re.compile(r"^/(?:m|g)/[a-z0-9_]{1,40}$")
_WIKI_PAREN_DISAMBIG_RE = re.compile(r"\s*\([^()]{1,64}\)\s*$")
_TRENDS_PUNCT_RE = re.compile(r"[:;/|—–,!?\"“”•·()]+")


def normalize_trends_term(term: str) -> str:
    """Normalize display topics/Wikipedia titles for Google Trends API queries.

    - Preserves Knowledge Graph / Freebase IDs (e.g. /m/02mjmr).
    - Strips trailing Wikipedia parenthetical disambiguators (e.g. 'The Odyssey (2026 film)' -> 'The Odyssey').
    - Replaces colons and problematic punctuation (:, ;, /, |, —, –) with spaces and collapses whitespace.
    """
    if not isinstance(term, str):
        return ""
    cleaned = " ".join(unicode_normalize("NFC", term).split()).strip()
    if not cleaned:
        return ""
    if _ENTITY_ID_RE.fullmatch(cleaned):
        return cleaned
    stripped_paren = _WIKI_PAREN_DISAMBIG_RE.sub("", cleaned).strip()
    if len(stripped_paren) >= 2:
        cleaned = stripped_paren
    cleaned = _TRENDS_PUNCT_RE.sub(" ", cleaned)
    cleaned = " ".join(cleaned.split()).strip()
    if len(cleaned) > 120:
        cut = cleaned[:120].rsplit(" ", 1)[0].strip()
        cleaned = cut if len(cut) >= 2 else cleaned[:120].strip()
    return cleaned


def valid_term(term):
    if _ENTITY_ID_RE.fullmatch(term):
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
