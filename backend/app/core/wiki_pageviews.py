"""Read aggregate article traffic from Wikimedia's official public APIs."""

from datetime import UTC, date, datetime, timedelta
import json
import re
from threading import BoundedSemaphore, Lock
import time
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
EDIT_MAX_BODY = 512 * 1024
MAX_EDIT_PAGES = 3
EDIT_CACHE_TTL = 15 * 60
SEARCH_LIMIT = 6
USER_AGENT = "HissiyatResearch/1.0 (https://github.com/sevderk/Hissiyat; academic research)"
ANALYTICS = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
_active = Lock()
_http_semaphore = BoundedSemaphore(2)
_edit_cache_lock = Lock()
_edit_cache: dict[tuple[str, str, str, str], tuple[float, dict]] = {}
_TRANSIENT_HTTP_CODES = frozenset({429, 502, 503, 504})
_RETRY_BACKOFF_SECONDS: tuple[float, ...] = (0.35, 0.85)


def clear_edit_cache() -> None:
    with _edit_cache_lock:
        _edit_cache.clear()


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
    second_title: str | None = None
    question: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("title", "second_title")
    @classmethod
    def validate_title(cls, value):
        return article_title(value) if value is not None else None

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        if value is not None and not value.strip():
            raise ValueError("question_required")
        return value

    @model_validator(mode="after")
    def validate_window(self):
        first, last = date.fromisoformat(self.start), date.fromisoformat(self.end)
        latest = datetime.now(UTC).date() - timedelta(days=2)
        if not FIRST_DAY <= first < last <= latest or (last - first).days >= MAX_DAYS:
            raise ValueError("invalid_pageview_period")
        if self.second_title and self.second_title == self.title:
            raise ValueError("same_wiki_article")
        return self


def read_json(url):
    """Bounded-concurrency Wikimedia JSON reader with brief backoff retry on 429/503 only.

    No redirects, no ambient credentials, no upstream error body logging, and zero retries on 404/403/400.
    """
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    last_error: ResearchError | None = None
    attempts = len(_RETRY_BACKOFF_SECONDS) + 1
    for attempt in range(attempts):
        with _http_semaphore:
            try:
                with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=12) as response:
                    if response.status != 200 or response.headers.get_content_type() != "application/json":
                        raise ResearchError("invalid_response", 502)
                    raw = response.read(MAX_BODY + 1)
                    if len(raw) > MAX_BODY:
                        raise ResearchError("invalid_response", 502)
                    payload = json.loads(raw)
            except HTTPError as error:
                status_code = error.code
                error.close()
                code = {403: "wiki_access_denied", 404: "wiki_no_data", 429: "rate_limited"}.get(status_code, "provider_unavailable")
                last_error = ResearchError(code, 502, status_code)
                if status_code not in _TRANSIENT_HTTP_CODES or attempt + 1 >= attempts:
                    raise last_error from None
            except (URLError, TimeoutError, OSError):
                last_error = ResearchError("provider_unavailable", 502)
                if attempt + 1 >= attempts:
                    raise last_error from None
            except (ValueError, RecursionError):
                raise ResearchError("invalid_response", 502) from None
            else:
                if not isinstance(payload, dict):
                    raise ResearchError("invalid_response", 502)
                return payload
        time.sleep(_RETRY_BACKOFF_SECONDS[attempt])
    raise last_error or ResearchError("provider_unavailable", 502)


def _query_response(payload):
    if "error" in payload:
        error = payload["error"]
        if isinstance(error, dict) and error.get("code") in ("maxlag", "ratelimited"):
            raise ResearchError("rate_limited", 429)
        raise ResearchError("invalid_response", 502)
    return payload.get("query")


def _article_identity(page):
    if page.get("missing") is True or page.get("invalid") is True:
        raise ResearchError("wiki_article_missing", 422)
    props = page.get("pageprops", {})
    if not isinstance(props, dict) or type(page.get("ns")) is not int:
        raise ResearchError("invalid_response", 502)
    if page["ns"] != 0 or page.get("contentmodel") != "wikitext" or page.get("redirect"):
        raise ResearchError("wiki_article_unsupported", 422)
    if "disambiguation" in props:
        raise ResearchError("wiki_disambiguation", 422)
    title, pageid = page.get("title"), page.get("pageid")
    if not isinstance(title, str) or type(pageid) is not int or not 0 < pageid < 2**53:
        raise ResearchError("invalid_response", 502)
    try:
        if article_title(title) == title:
            return title, pageid
    except ValueError:
        pass
    raise ResearchError("invalid_response", 502)


def resolve_article(payload, requested_title):
    query = _query_response(payload)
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
    return _article_identity(page)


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


def _article_record(edition, requested_title, title, pageid):
    encoded = quote(title.replace(" ", "_"), safe="")
    return {"title": title, "requested_title": requested_title, "page_id": pageid,
            "article_url": f"https://{edition}.wikipedia.org/wiki/{encoded}"}


def resolve_scope_article(scope, title):
    params = urlencode({"action": "query", "format": "json", "formatversion": 2, "prop": "info|pageprops",
                        "ppprop": "disambiguation", "redirects": 1, "titles": title, "maxlag": 5})
    resolved, pageid = resolve_article(read_json(f"https://{scope.edition}.wikipedia.org/w/api.php?{params}"), title)
    return _article_record(scope.edition, title, resolved, pageid)


def _page_description(page):
    terms = page.get("terms")
    if not isinstance(terms, dict):
        return None
    descriptions = terms.get("description")
    if not isinstance(descriptions, list) or len(descriptions) != 1 or not isinstance(descriptions[0], str):
        return None
    description = " ".join(descriptions[0].split())
    if (0 < len(description) <= 180 and not any(c in "<>" or unicodedata.category(c).startswith("C")
                                                for c in description)):
        return description
    return None


def _search_candidates(scope, title):
    params = urlencode({"action": "query", "format": "json", "formatversion": 2, "generator": "search",
                        "gsrsearch": title, "gsrnamespace": 0, "gsrlimit": SEARCH_LIMIT,
                        "prop": "info|pageprops|pageterms", "ppprop": "disambiguation", "wbptterms": "description",
                        "maxlag": 5})
    payload = read_json(f"https://{scope.edition}.wikipedia.org/w/api.php?{params}")
    query = _query_response(payload)
    if query in (None, {}) and payload.get("batchcomplete") is True:
        return []
    pages = query.get("pages") if isinstance(query, dict) else None
    if not isinstance(pages, list) or len(pages) > SEARCH_LIMIT or any(not isinstance(page, dict) for page in pages):
        raise ResearchError("invalid_response", 502)
    # A search generator may return page properties in target order and reports
    # its own ranking through the optional index. Follow only the first batch.
    pages = sorted(pages, key=lambda page: page["index"]
                   if type(page.get("index")) is int and page["index"] > 0 else SEARCH_LIMIT + 1)
    articles, seen_ids, seen_titles = [], set(), set()
    for page in pages:
        try:
            resolved, pageid = _article_identity(page)
        except ResearchError:
            continue
        if pageid in seen_ids or resolved in seen_titles:
            continue
        seen_ids.add(pageid)
        seen_titles.add(resolved)
        article = _article_record(scope.edition, title, resolved, pageid)
        description = _page_description(page)
        if description:
            article["description"] = description
        articles.append(article)
    return articles


def _choice_preview(slots, resolved_at):
    articles = [slot["article"] for slot in slots if slot["status"] == "resolved"]
    if len({article["page_id"] for article in articles}) != len(articles):
        raise ResearchError("same_wiki_article", 422)
    return {"slots": slots, "articles": articles if len(articles) == len(slots) else [], "resolved_at": resolved_at}


def resolve_wiki_choices(scope, *, search_missing=True, allow_concurrent: bool = True):
    """Return exact articles or a bounded list of candidates per title field."""
    acquired = False
    if not allow_concurrent:
        if not _active.acquire(blocking=False):
            raise ResearchError("busy", 429)
        acquired = True
    try:
        slots = []
        for field, title in (("title", scope.title), ("second_title", scope.second_title)):
            if title is None:
                continue
            slot = {"field": field, "requested_title": title}
            try:
                article = resolve_scope_article(scope, title)
            except ResearchError as error:
                if error.code not in {"wiki_disambiguation", "wiki_article_missing", "wiki_article_unsupported"}:
                    raise
                candidates = _search_candidates(scope, title) if search_missing else []
                slot.update(status="choice_required" if candidates else "not_found",
                            candidates=candidates, reason=error.code)
            else:
                slot.update(status="resolved", article=article)
            slots.append(slot)
        return _choice_preview(slots, datetime.now(UTC).isoformat())
    finally:
        if acquired:
            _active.release()


def select_wiki_choices(choices, selection):
    """Bind candidate IDs to their original provider-verified field and preview."""
    fields = {slot["field"] for slot in choices["slots"]}
    if set(selection) - fields:
        raise ResearchError("wiki_candidate_invalid", 422)
    slots = []
    for slot in choices["slots"]:
        field = slot["field"]
        if field in selection:
            pageid = selection[field]
            selected = next((article for article in slot.get("candidates", ())
                             if type(pageid) is int and article["page_id"] == pageid), None)
            if selected is None:
                raise ResearchError("wiki_candidate_invalid", 422)
            slot = {**slot, "status": "resolved", "article": selected}
        slots.append(slot)
    return _choice_preview(slots, choices["resolved_at"])


def confirm_wiki_articles(scope):
    if not _active.acquire(blocking=False):
        raise ResearchError("busy", 429)
    try:
        first = resolve_scope_article(scope, scope.title)
        articles = [first]
        if scope.second_title:
            second = resolve_scope_article(scope, scope.second_title)
            if first["page_id"] == second["page_id"]:
                raise ResearchError("same_wiki_article", 422)
            articles.append(second)
        return {"articles": articles, "resolved_at": datetime.now(UTC).isoformat()}
    finally:
        _active.release()


def _read_revisions_json(url: str) -> dict:
    """Dedicated bounded transport for revision-count lookups (isolated from pageview read_json)."""
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with _http_semaphore:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=6) as response:
            if response.status != 200 or response.headers.get_content_type() != "application/json":
                raise ResearchError("invalid_response", 502)
            raw = response.read(EDIT_MAX_BODY + 1)
            if len(raw) > EDIT_MAX_BODY:
                raise ResearchError("invalid_response", 502)
            payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ResearchError("invalid_response", 502)
    return payload


def fetch_wiki_edit_activity(
    edition: str,
    title: str,
    start: str,
    end: str,
    *,
    fetcher=None,
) -> dict | None:
    """Fetch bounded daily UTC Wikipedia revision counts over [start, end] (max 3 pages, 15-min cache)."""
    if edition not in ("en", "tr") or not isinstance(title, str) or not title.strip():
        return None
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        return None
    if first > last or (last - first).days >= MAX_DAYS:
        return None

    cache_key = (edition, title, start, end)
    if fetcher is None:
        now = time.monotonic()
        with _edit_cache_lock:
            cached = _edit_cache.get(cache_key)
            if cached is not None and now < cached[0]:
                return cached[1]

    days = [(first + timedelta(days=offset)).isoformat() for offset in range((last - first).days + 1)]
    counts = dict.fromkeys(days, 0)
    transport = fetcher or _read_revisions_json
    rvcontinue: str | None = None
    truncated = False

    try:
        for page_index in range(MAX_EDIT_PAGES):
            params: dict[str, str | int] = {
                "action": "query",
                "format": "json",
                "formatversion": 2,
                "prop": "revisions",
                "titles": title,
                "rvprop": "timestamp|size",
                "rvlimit": 500,
                "rvstart": f"{end}T23:59:59Z",
                "rvend": f"{start}T00:00:00Z",
                "maxlag": 5,
            }
            if rvcontinue:
                params["rvcontinue"] = rvcontinue
            url = f"https://{edition}.wikipedia.org/w/api.php?{urlencode(params)}"
            payload = transport(url)
            if not isinstance(payload, dict) or "error" in payload:
                return None
            pages = (payload.get("query") or {}).get("pages")
            if not isinstance(pages, list) or not pages or not isinstance(pages[0], dict):
                break
            revisions = pages[0].get("revisions") or []
            if isinstance(revisions, list):
                for rev in revisions:
                    if not isinstance(rev, dict):
                        continue
                    ts = rev.get("timestamp")
                    if isinstance(ts, str) and len(ts) >= 10:
                        day = ts[:10]
                        if day in counts:
                            counts[day] += 1
            cont = payload.get("continue")
            next_token = cont.get("rvcontinue") if isinstance(cont, dict) else None
            if isinstance(next_token, str) and next_token:
                if page_index + 1 >= MAX_EDIT_PAGES:
                    truncated = True
                    break
                rvcontinue = next_token
            else:
                break
    except (ResearchError, HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError, KeyError):
        return None

    total_edits = sum(counts.values())
    active_days = sum(1 for v in counts.values() if v > 0)
    peak_edits = max(counts.values()) if counts else 0
    peak_day = next((day for day in days if counts[day] == peak_edits), None) if peak_edits > 0 else None
    mean_daily = round(total_edits / len(days), 2) if days else 0.0
    peak_ratio = round(peak_edits / mean_daily, 2) if mean_daily > 0 else 0.0
    result = {
        "total_edits": total_edits,
        "active_days": active_days,
        "peak_day": peak_day,
        "peak_edits": peak_edits,
        "mean_daily_edits": mean_daily,
        "peak_ratio": peak_ratio,
        "truncated": truncated,
        "daily": [{"date": day, "edits": counts[day]} for day in days],
    }
    if fetcher is None:
        with _edit_cache_lock:
            _edit_cache[cache_key] = (time.monotonic() + EDIT_CACHE_TTL, result)
    return result


def fetch_wiki_series(scope, article, *, include_edits: bool = False):
    slug = article["title"].replace(" ", "_")
    encoded = quote(slug, safe="")
    start, end = (value.replace("-", "") + "00" for value in (scope.start, scope.end))
    api_url = f"{ANALYTICS}/{scope.edition}.wikipedia/all-access/user/{encoded}/daily/{start}/{end}"
    points, summary = collect_points(read_json(api_url), scope, slug)
    record = {"source": "wikimedia_analytics", "measurement": "article_pageviews", "edition": scope.edition,
              "start": scope.start, "end": scope.end, "access": "all-access", "agent": "user",
              "api_url": api_url, "points": points, "summary": summary,
              **{key: article[key] for key in ("title", "requested_title", "page_id", "article_url")}}
    if include_edits:
        edit_activity = fetch_wiki_edit_activity(scope.edition, article["title"], scope.start, scope.end)
        if edit_activity is not None:
            record["edit_activity"] = edit_activity
    return record


def run_wiki_pageviews(scope, confirmed=None, *, include_edits: bool = False, allow_concurrent: bool = True):
    # Keep single-draft requests sequential while allowing parallel multi-topic studies via _http_semaphore.
    acquired = False
    if not allow_concurrent:
        if not _active.acquire(blocking=False):
            raise ResearchError("busy", 429)
        acquired = True
    try:
        if scope.second_title:
            if not confirmed:
                raise ResearchError("wiki_preview_required", 409)
            return {"articles": [fetch_wiki_series(scope, article, include_edits=include_edits) for article in confirmed["articles"]],
                    "resolved_at": confirmed["resolved_at"], "collected_at": datetime.now(UTC).isoformat()}
        article = confirmed["articles"][0] if confirmed else resolve_scope_article(scope, scope.title)
        return fetch_wiki_series(scope, article, include_edits=include_edits)
    finally:
        if acquired:
            _active.release()
