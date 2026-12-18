"""Bounded, process-local research drafts and results."""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from hmac import compare_digest
import json
import re
import threading
from time import time
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.imported_evidence import CsvReferenceKind, CsvSummary, csv_evidence, csv_period, explore_term, polis_case_evidence
from app.core.research import ResearchRequest
from app.core.text_study import MAX_BASE64, TextScope
from app.core.trends_capabilities import MAX_MONTH_SPAN, PROPERTY, normalize_trends_term, valid_term
from app.core.trends_research import SummaryContract
from app.core.trends_related import RelatedScope
from app.core.trends_study import TrendsSimulationScope
from app.core.live_compare import LiveCompareScope
from app.core.unified_study import Unified360Scope
from app.core.wiki_pageviews import WikiPageviewScope

TTL = 24 * 60 * 60
MAX_SESSIONS = 8
MAX_DRAFTS = 24
MAX_RUNS = 20
MAX_RESULT_BYTES = 8 * 1024 * 1024
MAX_REQUEST_BYTES = 512 * 1024
WORKSPACE_PROTOCOL = "research-workspace-v17"


def valid_question(value):
    if value is not None and not value.strip():
        raise ValueError("question_required")
    return value


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class StartDraft(Input):
    source: Literal[
        "explore", "trends", "simulation", "text", "trends_simulation",
        "trends_related", "wiki_pageviews", "wiki_explore", "wiki_trends", "discourse", "unified_360",
    ]


class ExploreScope(Input):
    source: Literal["explore"]
    url: str | None = Field(default=None, min_length=1, max_length=2048)
    term: str = Field(min_length=2, max_length=120)
    start: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    end: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    regions: list[str] = Field(min_length=1, max_length=2)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    question: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")
    geography_source: Literal["file", "owner_confirmed"] = "file"
    reference_kind: CsvReferenceKind = "original"
    _validate_question = field_validator("question")(valid_question)

    @model_validator(mode="after")
    def verify_link(self):
        if (len(set(self.regions)) != len(self.regions) or any(not re.fullmatch(r"[A-Z]{2}|worldwide", value) for value in self.regions)
                or not date(2004, 1, 1) <= date.fromisoformat(self.start) <= date.fromisoformat(self.end) <= datetime.now(UTC).date()
                or explore_term(self.term) != self.term):
            raise ValueError("invalid_scope")
        if self.geography_source == "owner_confirmed" and len(self.regions) != 1:
            raise ValueError("invalid_scope")
        if self.reference_kind == "csv_only":
            if self.url is not None:
                raise ValueError("invalid_scope")
            return self
        _, _, regions = CsvSummary.link_fields(self.url, self.regions[0])
        if self.regions != regions:
            raise ValueError("invalid_scope")
        if self.reference_kind == "relative":
            CsvSummary.rolling_days(self.url, self.regions[0], self.term)
        elif tuple(map(str, CsvSummary.scope_from_url(self.url, self.regions[0]))) != (self.term, self.start, self.end):
            raise ValueError("invalid_scope")
        return self


def _normalize_trends_term(value: str) -> str:
    import unicodedata

    display = " ".join(unicodedata.normalize("NFC", value).split())
    if not valid_term(normalize_trends_term(display)):
        raise ValueError("invalid_terms")
    return display


class OfficialScope(Input):
    source: Literal["trends"]
    term: str = Field(min_length=2, max_length=120)
    second_term: str | None = Field(default=None, min_length=2, max_length=120)
    start: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}$")
    end: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}$")
    geography: str = Field(default="TR", pattern=r"^(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)$")
    property: PROPERTY | None = None
    category: str | None = Field(default=None, max_length=30, pattern=r"^0(?:-[0-9]+)*$")
    question: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")
    _validate_question = field_validator("question")(valid_question)

    @field_validator("term", "second_term")
    @classmethod
    def check_term(cls, value: str | None) -> str | None:
        return _normalize_trends_term(value) if value is not None else None

    @model_validator(mode="after")
    def validate_trends_scope(self):
        start_d = date.fromisoformat(self.start + "-01")
        end_d = date.fromisoformat(self.end + "-01")
        today_month = datetime.now(UTC).date().replace(day=1)
        length = (end_d.year - start_d.year) * 12 + end_d.month - start_d.month
        if not date(2000, 1, 1) <= start_d <= end_d <= today_month or length >= MAX_MONTH_SPAN:
            raise ValueError("invalid_month_range")
        if self.second_term is not None and self.second_term.casefold() == self.term.casefold():
            raise ValueError("distinct_terms_required")
        return self

    def terms_list(self) -> list[str]:
        return [self.term, self.second_term] if self.second_term else [self.term]

    def provider_scope(self):
        return ResearchRequest.model_validate({
            "source": "google_trends", "mode": "topic", "query": normalize_trends_term(self.term),
            "start_date": self.start + "-01", "end_date": self.end + "-01",
            "geography": self.geography if self.geography in ("TR", "US", "GB") else "TR",
        })


class SimulationScope(Input):
    source: Literal["simulation"]
    term: str = Field(min_length=2, max_length=120)
    content: Literal["posts", "comments", "mixed"]
    mode: Literal["topic", "event"] = "topic"

    def provider_scope(self):
        return ResearchRequest.model_validate({
            "source": "lemmy_fixture", "mode": self.mode, "query": self.term,
            "start_date": "2026-11-05", "end_date": "2026-11-16",
            "content": self.content, "analyze_discussion": True,
        })


class CrossScope(Input):
    source: Literal["wiki_explore"]
    question: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")
    wiki: WikiPageviewScope
    explore: ExploreScope
    _validate_question = field_validator("question")(valid_question)

    def compatible(self):
        return (self.wiki.second_title is None and len(self.explore.regions) == 1
                and self.explore.start <= self.wiki.start < self.wiki.end <= self.explore.end)


class WikiTrendsScope(Input):
    source: Literal["wiki_trends"]
    question: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")
    wiki: WikiPageviewScope
    term: str = Field(min_length=2, max_length=120)
    geography: str = Field(default="TR", pattern=r"^(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)$")
    _validate_question = field_validator("question")(valid_question)

    @field_validator("term")
    @classmethod
    def check_term(cls, value: str) -> str:
        return _normalize_trends_term(value)

    def compatible(self):
        return self.wiki.second_title is None


DiscourseSourceLiteral = Literal["bluesky", "mastodon", "lemmy", "hackernews", "wikimedia_talk"]


class DiscourseScope(Input):
    source: Literal["discourse"]
    query: str = Field(min_length=2, max_length=120)
    language: Literal["tr", "en"] = "tr"
    ui_locale: Literal["tr", "en"] | None = None
    sources: list[DiscourseSourceLiteral] = Field(min_length=1, max_length=5)
    wiki_title: str | None = Field(default=None, min_length=1, max_length=200)
    nlp_engine: Literal["auto", "hybrid_gpu", "lexical"] = "auto"
    question: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")
    _validate_question = field_validator("question")(valid_question)

    @field_validator("query")
    @classmethod
    def check_query(cls, value: str) -> str:
        import unicodedata

        cleaned = " ".join(unicodedata.normalize("NFC", value).split())
        if (not 2 <= len(cleaned) <= 120 or not any(ch.isalnum() for ch in cleaned)
                or any(unicodedata.category(ch).startswith("C") for ch in cleaned)):
            raise ValueError("invalid_discourse_query")
        return cleaned

    @field_validator("wiki_title")
    @classmethod
    def check_wiki_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        import unicodedata

        cleaned = " ".join(unicodedata.normalize("NFC", value).replace("_", " ").split())
        if not cleaned:
            return None
        if (len(cleaned) > 200 or "://" in cleaned
                or any(ch in "#<>[]{}|" or unicodedata.category(ch).startswith("C") for ch in cleaned)):
            raise ValueError("invalid_article_title")
        return cleaned

    @field_validator("sources")
    @classmethod
    def unique_sources(cls, value: list[DiscourseSourceLiteral]):
        deduped = list(dict.fromkeys(value))
        if not deduped:
            raise ValueError("discourse_source_required")
        return deduped


class UpdateDraft(Input):
    version: int = Field(ge=1)
    scope: (
        ExploreScope | OfficialScope | SimulationScope | TextScope | TrendsSimulationScope
        | RelatedScope | WikiPageviewScope | CrossScope | WikiTrendsScope | DiscourseScope
        | Unified360Scope
    ) = Field(discriminator="source")


class HistoryMetaPatch(Input):
    custom_title: str | None = Field(default=None, max_length=160)
    note: str | None = Field(default=None, max_length=1000)
    tags: list[str] | None = Field(default=None, max_length=10)
    pinned: bool | None = None


class Point(Input):
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2}:00Z)?$")
    value: float | None = Field(ge=0, le=100, allow_inf_nan=False)
    status: Literal["observed", "missing", "suppressed"]

    @model_validator(mode="after")
    def coherent_value(self):
        if (self.status == "observed") != (self.value is not None):
            raise ValueError("invalid_value")
        return self


class CsvSeries(Input):
    region: str
    points: list[Point] = Field(min_length=1, max_length=2000)


class ParsedCsv(Input):
    series: list[CsvSeries] = Field(min_length=1, max_length=2)
    summaries: list[CsvSummary] = Field(min_length=1, max_length=2)

    def result_for(self, scope):
        if [line.region for line in self.series] != scope.regions or len(self.series) != len(self.summaries):
            raise ValueError("csv_scope_mismatch")
        interval = self.summaries[0].interval
        days = [point.date for point in self.series[0].points]
        if days != sorted(set(days)):
            raise ValueError("csv_scope_mismatch")
        periods = [csv_period(day, interval) for day in days]
        steps = [right - left for left, right in zip(periods, periods[1:])]
        if interval == "daily" and any(step.days != 1 for step in steps):
            raise ValueError("csv_scope_mismatch")
        if interval == "subdaily" and (not steps or not 60 <= steps[0].total_seconds() < 86400
                                       or any(step != steps[0] for step in steps)):
            raise ValueError("csv_scope_mismatch")
        for line, summary in zip(self.series, self.summaries, strict=True):
            if (summary.region != line.region or summary.url != scope.url or summary.sha256 != scope.sha256
                    or summary.geography_source != scope.geography_source or summary.reference_kind != scope.reference_kind
                    or summary.interval != interval or summary.mode != "topic"
                    or tuple(map(str, summary.scope())) != (scope.term, scope.start, scope.end)
                    or [point.date for point in line.points] != days
                    or summary.observations != len(days) or summary.first_period != days[0] or summary.last_period != days[-1]
                    or summary.missing != sum(point.status == "missing" for point in line.points)
                    or summary.suppressed != sum(point.status == "suppressed" for point in line.points)
                    or summary.ambiguous_zero != sum(point.value == 0 for point in line.points)):
                raise ValueError("csv_scope_mismatch")
            numeric = [point for point in line.points if point.status == "observed"]
            if numeric:
                extremes = (max(point.value for point in numeric), min(point.value for point in numeric))
                for claim, value in zip((summary.peak, summary.trough), extremes, strict=True):
                    matches = [point for point in numeric if point.value == value]
                    if claim is None or (claim.value, claim.date, claim.periods) != (value, matches[0].date, len(matches)):
                        raise ValueError("csv_scope_mismatch")
                for claim, point in ((summary.first, numeric[0]), (summary.last, numeric[-1])):
                    if claim is None or (claim.value, claim.date) != (point.value, point.date):
                        raise ValueError("csv_scope_mismatch")
        return ({"kind": "explore", "data": {**scope.model_dump(exclude={"source", "sha256"}), "interval": interval,
                                            "series": [line.model_dump() for line in self.series]}},
                [csv_evidence(summary).model_dump() for summary in self.summaries
                 if summary.geography_source == "file" and summary.reference_kind == "original"])


class StartRun(Input):
    draft_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    version: int = Field(ge=1)
    permission: Literal[True]
    csv: ParsedCsv | None = None
    text_base64: str | None = Field(default=None, max_length=MAX_BASE64)
    mapping_confirmed: Literal[True] | None = None


class PreviewText(Input):
    version: int = Field(ge=1)
    text_base64: str | None = Field(default=None, max_length=MAX_BASE64)


class WikiPreview(Input):
    version: int = Field(ge=1)
    selection: dict[Literal["title", "second_title"], Annotated[int, Field(gt=0, le=2**53 - 1)]] | None = Field(
        default=None, min_length=1, max_length=2,
    )


class CivilPilotClaim(Input):
    code: str = Field(pattern=r"^[a-f0-9]{48}$")


class ExplainDateInput(Input):
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    language: Literal["tr", "en"] = "tr"
    series_label: str | None = Field(default=None, max_length=200)


class AiBriefInput(Input):
    language: Literal["tr", "en"] = "tr"


class DiscourseBriefInput(Input):
    language: Literal["tr", "en"] = "tr"


class TextBriefInput(Input):
    language: Literal["tr", "en"] = "tr"


class CompareBriefInput(Input):
    language: Literal["tr", "en"] = "tr"


class GeoMapInput(Input):
    topic: str = Field(min_length=2, max_length=120)
    wiki_article: str | None = Field(default=None, max_length=200)
    language: Literal["tr", "en"] = "tr"
    window: Literal["30d", "60d", "90d", "custom"] = "30d"
    start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("topic")
    @classmethod
    def check_topic(cls, value: str) -> str:
        import unicodedata

        cleaned = " ".join(unicodedata.normalize("NFC", value).split())
        if (not 2 <= len(cleaned) <= 120 or not any(ch.isalnum() for ch in cleaned)
                or any(unicodedata.category(ch).startswith("C") for ch in cleaned)):
            raise ValueError("invalid_topic")
        return cleaned

    @field_validator("wiki_article")
    @classmethod
    def check_wiki_article(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        from app.core.wiki_pageviews import article_title

        return article_title(value)


@dataclass(frozen=True)
class TrendsProfile:
    """Optional custom summary contract used only by legacy fixture tests."""

    contract: SummaryContract
    reference: str
    live_accepted: bool = True
    summary_ttl_seconds: int | None = TTL

    def permits_live_summary(self):
        return (self.live_accepted and self.summary_ttl_seconds is not None
                and 0 < self.summary_ttl_seconds <= TTL)


LIVE_TRENDS_PROFILE: TrendsProfile | None = None


@dataclass
class Session:
    expires_at: float
    drafts: dict = field(default_factory=dict)
    runs: dict = field(default_factory=dict)
    insight_priorities: dict = field(default_factory=dict)
    robustness_plans: dict = field(default_factory=dict)
    event_analyses: dict = field(default_factory=dict)
    tasks: set = field(default_factory=set)

    def completed_bytes(self):
        return (sum(len(json.dumps(item, ensure_ascii=False).encode()) for item in self.runs.values())
                + (len(json.dumps(self.insight_priorities).encode()) if self.insight_priorities else 0)
                + (len(json.dumps(self.robustness_plans).encode()) if self.robustness_plans else 0))


class Workspace:
    def __init__(self, profile=None, fixture_transport=None, civil_pilot=None, related_approval=None):
        self.sessions = {}
        self.profile = profile
        self.fixture_transport = fixture_transport
        self.related_approval = related_approval
        self.related_spent = False
        self._polis_case = None
        self._polis_lock = threading.Lock()
        self._civil_pilot, self._civil_code = civil_pilot or (None, None)
        self._civil_session = None

    def claim_civil(self, token, code):
        if self._civil_code is None or not compare_digest(code, self._civil_code):
            return None
        self._civil_code = None
        self._civil_session = token
        return self._civil_pilot

    def civil_for(self, token):
        return self._civil_pilot if self._civil_session is not None and token == self._civil_session else None

    def polis_case(self):
        with self._polis_lock:
            if self._polis_case is None:
                self._polis_case = polis_case_evidence()
            return self._polis_case

    def lookup(self, token):
        now = time()
        for key, session in list(self.sessions.items()):
            if session.expires_at <= now:
                self.expire_session(key)
            else:
                for run_id, run in list(session.runs.items()):
                    if datetime.fromisoformat(run["expires_at"]).timestamp() <= now:
                        retire_run(session, run_id)
        return self.sessions.get(token)

    def expire_session(self, token):
        session = self.sessions.pop(token, None)
        if session:
            for task in session.tasks:
                task.cancel()
        if token == self._civil_session:
            self._civil_session = None
            self._civil_pilot = None

    def expire_run(self, token, run_id):
        session = self.sessions.get(token)
        if session and run_id in session.runs:
            retire_run(session, run_id)

    def create(self):
        if len(self.sessions) >= MAX_SESSIONS:
            return None, None
        token = uuid4().hex
        session = Session(expires_at=time() + TTL)
        self.sessions[token] = session
        asyncio.get_running_loop().call_later(TTL, self.expire_session, token)
        return token, session

    def launch(self, session, job):
        task = asyncio.create_task(job)
        session.tasks.add(task)
        task.add_done_callback(session.tasks.discard)


def timestamp(value):
    return datetime.fromtimestamp(value, UTC).isoformat()


def retire_run(session, run_id):
    run = session.runs.pop(run_id)
    session.insight_priorities.pop(run_id, None)
    session.robustness_plans.pop(run_id, None)
    session.event_analyses.pop(run_id, None)
    draft = session.drafts.get(run["draft_id"])
    if draft and draft["version"] == run["version"]:
        session.drafts.pop(run["draft_id"])
