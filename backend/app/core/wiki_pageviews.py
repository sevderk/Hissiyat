"""Read aggregate article traffic from Wikimedia's official public APIs."""

from datetime import UTC, date, datetime, timedelta
import json
import re
from threading import Lock
from typing import Literal
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.research import NoRedirect, ResearchError

FIRST_DAY = date(2015, 7, 1)
MAX_DAYS = 90
MAX_BODY = 256 * 1024
USER_AGENT = "HissiyatResearch/1.0 (https://github.com/sevderk/Hissiyat; academic research)"
ANALYTICS = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
_active = Lock()


def article_title(value):
    title = re.sub(r" +", " ", unicodedata.normalize("NFC", value).replace("_", " ").strip(" "))
    if (not 1 <= len(title) <= 200 or title in {".", ".."} or "://" in title
            or any(c in "#<>[]{}|" or unicodedata.category(c).startswith("C") for c in title)):
        raise ValueError("invalid_article_title")
    return title


class WikiPageviewScope(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True, frozen=True)

    source: Literal["wiki_pageviews"]
    edition: Literal["en", "tr"]
    title: str
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("title")
    @classmethod
    def validate_title(cls, value):
        return article_title(value)

    @model_validator(mode="after")
    def validate_window(self):
        first, last = date.fromisoformat(self.start), date.fromisoformat(self.end)
        latest = datetime.now(UTC).date() - timedelta(days=2)
        if not FIRST_DAY <= first < last <= latest or (last - first).days >= MAX_DAYS:
            raise ValueError("invalid_pageview_period")
        return self


def read_json(url):
    """No retries, redirects, ambient credentials or upstream error body logging."""
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=12) as response:
            if response.status != 200 or response.headers.get_content_type() != "application/json":
                raise ResearchError("invalid_response", 502)
            raw = response.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                raise ResearchError("invalid_response", 502)
            payload = json.loads(raw)
    except HTTPError as error:
        code = {403: "wiki_access_denied", 404: "wiki_no_data", 429: "rate_limited"}.get(error.code, "provider_unavailable")
        error.close()
        raise ResearchError(code, 502, error.code) from None
    except (URLError, TimeoutError, OSError):
        raise ResearchError("provider_unavailable", 502) from None
    except (ValueError, RecursionError):
        raise ResearchError("invalid_response", 502) from None
    if not isinstance(payload, dict):
        raise ResearchError("invalid_response", 502)
    return payload


def resolve_article(payload, requested_title):
    if "error" in payload:
        error = payload["error"]
        if isinstance(error, dict) and error.get("code") in ("maxlag", "ratelimited"):
            raise ResearchError("rate_limited", 429)
        raise ResearchError("invalid_response", 502)
    query = payload.get("query")
    pages = query.get("pages") if isinstance(query, dict) else None
    if not isinstance(pages, list) or len(pages) != 1 or not isinstance(pages[0], dict):
        raise ResearchError("invalid_response", 502)
    page = pages[0]
    current = requested_title
    for kind in ("normalized", "redirects"):
        mappings = query.get(kind, [])
        if not isinstance(mappings, list) or len(mappings) > 5:
            raise ResearchError("invalid_response", 502)
        for mapping in mappings:
            if (not isinstance(mapping, dict) or mapping.get("from") != current
                    or not isinstance(mapping.get("to"), str) or mapping.get("tofragment")):
                raise ResearchError("invalid_response", 502)
            current = mapping["to"]
    if page.get("title") != current:
        raise ResearchError("invalid_response", 502)
    if page.get("missing") is True or page.get("invalid") is True:
        raise ResearchError("wiki_article_missing", 422)
    props = page.get("pageprops", {})
    if (page.get("ns") != 0 or page.get("contentmodel") != "wikitext" or page.get("redirect")
            or not isinstance(props, dict) or "disambiguation" in props):
        raise ResearchError("wiki_article_unsupported", 422)
    pageid = page.get("pageid")
    if type(pageid) is not int or pageid <= 0 or article_title(current) != current:
        raise ResearchError("invalid_response", 502)
    return current, pageid


def collect_points(payload, scope, slug):
    items = payload.get("items")
    if not isinstance(items, list) or len(items) > MAX_DAYS:
        raise ResearchError("invalid_response", 502)
    if not items:
        raise ResearchError("wiki_no_data", 422)
    first, last = date.fromisoformat(scope.start), date.fromisoformat(scope.end)
    days = [(first + timedelta(days=offset)).isoformat() for offset in range((last - first).days + 1)]
    keys = {day.replace("-", "") + "00": day for day in days}
    values = {}
    expected = {"project": scope.edition + ".wikipedia", "article": slug, "granularity": "daily",
                "access": "all-access", "agent": "user"}
    for item in items:
        if not isinstance(item, dict) or any(item.get(key) != value for key, value in expected.items()):
            raise ResearchError("invalid_response", 502)
        timestamp, views = item.get("timestamp"), item.get("views")
        day = keys.get(timestamp) if isinstance(timestamp, str) else None
        if day is None or day in values or type(views) is not int or not 0 <= views <= (2**53 - 1) // MAX_DAYS:
            raise ResearchError("invalid_response", 502)
        values[day] = views
    peak = max(values.values())
    peak_days = sorted(day for day, views in values.items() if views == peak)
    points = [{"date": day, "value": values.get(day), "status": "observed" if day in values else "missing"} for day in days]
    return points, {"total": sum(values.values()), "observed_days": len(values),
                    "missing_days": len(days) - len(values), "peak_views": peak,
                    "peak_day": peak_days[0], "peak_ties": len(peak_days)}


def run_wiki_pageviews(scope):
    # Keep requests sequential even if a browser cancels while I/O is active.
    if not _active.acquire(blocking=False):
        raise ResearchError("busy", 429)
    try:
        host = f"https://{scope.edition}.wikipedia.org"
        params = urlencode({"action": "query", "format": "json", "formatversion": 2, "prop": "info|pageprops",
                            "ppprop": "disambiguation", "redirects": 1, "titles": scope.title, "maxlag": 5})
        title, pageid = resolve_article(read_json(f"{host}/w/api.php?{params}"), scope.title)
        slug = title.replace(" ", "_")
        encoded = quote(slug, safe="")
        start, end = (value.replace("-", "") + "00" for value in (scope.start, scope.end))
        api_url = f"{ANALYTICS}/{scope.edition}.wikipedia/all-access/user/{encoded}/daily/{start}/{end}"
        points, summary = collect_points(read_json(api_url), scope, slug)
        return {"source": "wikimedia_analytics", "measurement": "article_pageviews", "edition": scope.edition,
                "requested_title": scope.title, "title": title, "page_id": pageid,
                "start": scope.start, "end": scope.end, "access": "all-access", "agent": "user",
                "article_url": f"{host}/wiki/{encoded}", "api_url": api_url, "points": points, "summary": summary}
    finally:
        _active.release()
