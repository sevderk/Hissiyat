"""Zero-bureaucracy dated open-source evidence retrieval around spike dates.

Retrieves structured, timestamped candidate evidence items (E1..En) strictly scoped
to [target_date - window_days, target_date + window_days] from:
  1. MediaWiki Action API (Wikipedia spike-window revisions, edit summaries, and newly added reference URLs)
  2. Google News RSS (standard HTTPS XML search scoped with after:/before: date bounds)

All network calls use strict HTTPS host allowlists, bounded timeouts, bounded response
sizes, and graceful degradation so partial or rate-limited responses never block UX.
"""

from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
import html
import json
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener
import xml.etree.ElementTree as ET

from app.core.research import NoRedirect

USER_AGENT = "HissiyatResearch/1.0 (https://github.com/sevderk/Hissiyat; academic capstone)"
ALLOWED_HOSTS = frozenset({"en.wikipedia.org", "tr.wikipedia.org", "news.google.com"})
MAX_RESPONSE_BYTES = 768 * 1024
HTTP_TIMEOUT_SECONDS = 4.5
MAX_EVIDENCE_ITEMS = 10
EVIDENCE_CACHE_TTL_SECONDS = 15 * 60
EVIDENCE_CACHE_MAX_ENTRIES = 256

_EVIDENCE_CACHE_LOCK = threading.Lock()
_EVIDENCE_CACHE: dict[tuple[str, str, str, str], tuple[float, list[dict]]] = {}


def clear_evidence_cache() -> None:
    with _EVIDENCE_CACHE_LOCK:
        _EVIDENCE_CACHE.clear()


def _cache_get(key: tuple[str, str, str, str]) -> list[dict] | None:
    now = time.monotonic()
    with _EVIDENCE_CACHE_LOCK:
        entry = _EVIDENCE_CACHE.get(key)
        if entry is None:
            return None
        expires_at, items = entry
        if now >= expires_at:
            _EVIDENCE_CACHE.pop(key, None)
            return None
        return [dict(item) for item in items]


def _cache_put(key: tuple[str, str, str, str], items: list[dict]) -> None:
    now = time.monotonic()
    with _EVIDENCE_CACHE_LOCK:
        if len(_EVIDENCE_CACHE) >= EVIDENCE_CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in _EVIDENCE_CACHE.items() if now >= exp]
            for k in expired:
                _EVIDENCE_CACHE.pop(k, None)
            if len(_EVIDENCE_CACHE) >= EVIDENCE_CACHE_MAX_ENTRIES:
                oldest = min(_EVIDENCE_CACHE.items(), key=lambda pair: pair[1][0])[0]
                _EVIDENCE_CACHE.pop(oldest, None)
        _EVIDENCE_CACHE[key] = (now + EVIDENCE_CACHE_TTL_SECONDS, [dict(item) for item in items])

_URL_RE = re.compile(r"https://[^\s<>\"'\]\[|{}()]+", re.IGNORECASE)
_TRIVIAL_COMMENT_RE = re.compile(
    r"^(?:rv|revert|reverted|undid|typo|copyedit|ce|sp|grammar|wikify|clean\s*up|formatting|link|links|cat|category|stub|bot|vandalism)\b",
    re.IGNORECASE,
)
_REF_TITLE_RE = re.compile(r"\|\s*title\s*=\s*([^|\n}]+)", re.IGNORECASE)
_SKIP_REF_HOSTS = frozenset({
    "web.archive.org", "archive.today", "archive.ph", "archive.is",
    "upload.wikimedia.org", "commons.wikimedia.org", "en.wikipedia.org", "tr.wikipedia.org",
})


def _fetch_bytes(url: str, *, accept: str = "application/json") -> bytes:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("host_not_allowed")
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=HTTP_TIMEOUT_SECONDS) as response:
        if response.status != 200:
            raise ValueError(f"http_{response.status}")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raw = raw[:MAX_RESPONSE_BYTES]
        return raw


def _extract_urls(wikitext: str) -> dict[str, str]:
    """Return mapping of normalized external https URL -> optional nearby citation title."""
    found: dict[str, str] = {}
    if not wikitext:
        return found
    for match in _URL_RE.finditer(wikitext):
        url = match.group(0).rstrip(".,;:")
        host = (urlsplit(url).hostname or "").lower()
        if not host or host in _SKIP_REF_HOSTS or len(url) > 350:
            continue
        if url in found:
            continue
        # Peek at nearby cite template for a human-readable title
        window = wikitext[match.start():min(len(wikitext), match.end() + 260)]
        title_match = _REF_TITLE_RE.search(window)
        title = " ".join(title_match.group(1).strip(" '\"[]").split()) if title_match else ""
        found[url] = title[:160]
    return found


def _clean_comment(raw: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", raw or "")
    text = re.sub(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]", r"\1", text)
    return " ".join(text.split()).strip(" :-–—")


def _parse_wiki_revisions(
    edition: str,
    title: str,
    spike_payload: dict,
    baseline_payload: dict | None,
    start: date,
    end: date,
) -> list[dict]:
    pages = (spike_payload.get("query") or {}).get("pages")
    if not isinstance(pages, list) or not pages:
        return []
    revisions = pages[0].get("revisions") if isinstance(pages[0], dict) else None
    if not isinstance(revisions, list) or not revisions:
        return []

    baseline_urls: set[str] = set()
    if isinstance(baseline_payload, dict):
        b_pages = (baseline_payload.get("query") or {}).get("pages")
        if isinstance(b_pages, list) and b_pages and isinstance(b_pages[0], dict):
            b_revs = b_pages[0].get("revisions") or []
            if b_revs and isinstance(b_revs[0], dict):
                b_content = ((b_revs[0].get("slots") or {}).get("main") or {}).get("content", "")
                baseline_urls = set(_extract_urls(b_content))

    slug = quote(title.replace(" ", "_"), safe="")
    publisher = f"Wikipedia ({edition.upper()}) Revisions"
    items: list[dict] = []
    added_refs: dict[str, tuple[str, str, int]] = {}
    seen_comments: set[str] = set()

    for rev in revisions:
        if not isinstance(rev, dict):
            continue
        ts = rev.get("timestamp", "")
        revid = rev.get("revid")
        if not isinstance(ts, str) or len(ts) < 10 or not isinstance(revid, int):
            continue
        try:
            rev_day = date.fromisoformat(ts[:10])
        except ValueError:
            continue
        if not start <= rev_day <= end:
            continue
        comment = _clean_comment(rev.get("comment") or "")
        if len(comment) >= 12 and not _TRIVIAL_COMMENT_RE.match(comment):
            key = comment.casefold()
            if key not in seen_comments and len(items) < 4:
                seen_comments.add(key)
                items.append({
                    "source_type": "wikipedia_revision",
                    "title": f"{title}: {comment[:140]}",
                    "publisher": publisher,
                    "published_date": rev_day.isoformat(),
                    "url": f"https://{edition}.wikipedia.org/w/index.php?title={slug}&oldid={revid}",
                    "snippet": f"Wikipedia ({edition.upper()}) edit summary on {rev_day.isoformat()} for “{title}”: {comment[:240]}",
                    "relevance_note": f"Revision #{revid} during spike window",
                })
        content = ((rev.get("slots") or {}).get("main") or {}).get("content", "")
        if content:
            for url, ref_title in _extract_urls(content).items():
                if url not in baseline_urls and url not in added_refs:
                    added_refs[url] = (ref_title, rev_day.isoformat(), revid)

    for url, (ref_title, rev_day_iso, revid) in list(added_refs.items())[:3]:
        host = (urlsplit(url).hostname or "External reference").removeprefix("www.")
        display_title = ref_title or f"New citation added to {title} ({host})"
        items.append({
            "source_type": "wikipedia_reference",
            "title": display_title[:160],
            "publisher": host,
            "published_date": rev_day_iso,
            "url": url,
            "snippet": f"External reference newly cited in Wikipedia ({edition.upper()}) article “{title}” on {rev_day_iso} (rev #{revid}): {display_title[:200]}",
            "relevance_note": f"Newly added Wikipedia citation on {rev_day_iso}",
        })
    return items


def fetch_wikipedia_spike_revisions(
    edition: str,
    title: str,
    target_date: str,
    *,
    window_days: int = 2,
    fetcher=_fetch_bytes,
    use_cache: bool = True,
) -> list[dict]:
    """Fetch dated edit summaries & newly added external citations from MediaWiki API."""
    if edition not in ("en", "tr") or not title.strip():
        return []
    center = date.fromisoformat(target_date[:10])
    start = center - timedelta(days=window_days)
    end = center + timedelta(days=window_days)
    cache_key = ("wikipedia", f"{edition}:{title.strip().casefold()}", f"{start.isoformat()}:{end.isoformat()}", edition)
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
    endpoint = f"https://{edition}.wikipedia.org/w/api.php"
    spike_params = urlencode({
        "action": "query", "format": "json", "formatversion": "2",
        "prop": "revisions", "titles": title,
        "rvprop": "ids|timestamp|comment|size|content",
        "rvslots": "main",
        "rvstart": f"{end.isoformat()}T23:59:59Z",
        "rvend": f"{start.isoformat()}T00:00:00Z",
        "rvlimit": "15",
        "maxlag": "5",
    })
    spike_payload = json.loads(fetcher(f"{endpoint}?{spike_params}", accept="application/json"))
    baseline_payload = None
    try:
        before_start = f"{(start - timedelta(days=1)).isoformat()}T23:59:59Z"
        base_params = urlencode({
            "action": "query", "format": "json", "formatversion": "2",
            "prop": "revisions", "titles": title,
            "rvprop": "ids|timestamp|content",
            "rvslots": "main",
            "rvstart": before_start,
            "rvlimit": "1",
            "maxlag": "5",
        })
        baseline_payload = json.loads(fetcher(f"{endpoint}?{base_params}", accept="application/json"))
    except Exception:
        baseline_payload = None
    items = _parse_wiki_revisions(edition, title, spike_payload, baseline_payload, start, end)
    if use_cache:
        _cache_put(cache_key, items)
    return items


def parse_google_news_rss(xml_bytes: bytes, *, start: date, end: date, max_items: int = 8) -> list[dict]:
    """Parse Google News RSS XML strictly within [start, end] with real publishers & URLs."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    items: list[dict] = []
    seen_titles: set[str] = set()
    for node in root.findall("./channel/item"):
        raw_title = html.unescape((node.findtext("title") or "").strip())
        link = (node.findtext("link") or "").strip()
        pub_raw = (node.findtext("pubDate") or "").strip()
        source_node = node.find("source")
        publisher = html.unescape((source_node.text or "").strip()) if source_node is not None and source_node.text else ""
        if not raw_title or not link.startswith("https://") or not pub_raw:
            continue
        try:
            pub_dt = parsedate_to_datetime(pub_raw)
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=UTC)
            pub_day = pub_dt.astimezone(UTC).date()
        except (TypeError, ValueError, OverflowError):
            continue
        if not start <= pub_day <= end:
            continue
        # Strip trailing " - Publisher" suffix that Google News appends to RSS titles
        title = raw_title
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -(len(publisher) + 3)].strip()
        elif " - " in title and not publisher:
            head, tail = title.rsplit(" - ", 1)
            if 2 <= len(tail) <= 60:
                title, publisher = head.strip(), tail.strip()
        publisher = publisher or "Google News"
        norm_key = re.sub(r"\W+", " ", title.casefold()).strip()
        if not norm_key or norm_key in seen_titles:
            continue
        seen_titles.add(norm_key)
        items.append({
            "source_type": "google_news",
            "title": title[:180],
            "publisher": publisher[:80],
            "published_date": pub_day.isoformat(),
            "url": link,
            "snippet": f"{publisher} ({pub_day.isoformat()}): {title[:220]}",
            "relevance_note": f"Published {pub_day.isoformat()} in spike window",
        })
        if len(items) >= max_items:
            break
    return items


def fetch_google_news_rss(
    query: str,
    target_date: str,
    *,
    language: str = "en",
    geography: str | None = None,
    window_days: int = 2,
    fetcher=_fetch_bytes,
    use_cache: bool = True,
) -> list[dict]:
    """Fetch dated news headlines from Google News RSS strictly for [date - 2d, date + 2d]."""
    cleaned = " ".join(query.strip().split())
    if len(cleaned) < 2:
        return []
    center = date.fromisoformat(target_date[:10])
    start = center - timedelta(days=window_days)
    end = center + timedelta(days=window_days)
    use_tr = language == "tr" or (geography == "TR" and language != "en")
    hl, gl, ceid = ("tr", "TR", "TR:tr") if use_tr else ("en-US", "US", "US:en")
    cache_key = ("google_news", cleaned.casefold(), f"{start.isoformat()}:{end.isoformat()}", f"{hl}:{gl}")
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
    # Google News `before:` is exclusive, so use end + 1 day.
    before_str = (end + timedelta(days=1)).isoformat()
    search_expr = f'"{cleaned}" after:{start.isoformat()} before:{before_str}' if " " in cleaned else f"{cleaned} after:{start.isoformat()} before:{before_str}"
    params = urlencode({"q": search_expr, "hl": hl, "gl": gl, "ceid": ceid})
    xml_bytes = fetcher(f"https://news.google.com/rss/search?{params}", accept="application/rss+xml, application/xml, text/xml")
    items = parse_google_news_rss(xml_bytes, start=start, end=end)
    if use_cache:
        _cache_put(cache_key, items)
    return items


def extract_run_targets(run: dict) -> dict:
    """Extract canonical Wikipedia article targets, search terms, and geography from any run."""
    scope = run.get("scope") or {}
    result_data = (run.get("result") or {}).get("data") or {}
    source = run.get("source")
    wiki_articles: list[tuple[str, str]] = []
    search_terms: list[str] = []
    geography: str | None = None

    if source == "wiki_pageviews":
        edition = scope.get("edition", "en")
        if "articles" in result_data and isinstance(result_data["articles"], list):
            for article in result_data["articles"]:
                title = article.get("title")
                if isinstance(title, str) and title:
                    wiki_articles.append((edition, title))
                    search_terms.append(title)
        else:
            title = result_data.get("title") or scope.get("title")
            if isinstance(title, str) and title:
                wiki_articles.append((edition, title))
                search_terms.append(title)
    elif source == "trends":
        geography = result_data.get("requested_geography") or scope.get("geography")
        for term in (scope.get("term"), scope.get("second_term")):
            if isinstance(term, str) and term.strip():
                search_terms.append(term.strip())
    elif source == "explore":
        regions = scope.get("regions") or []
        geography = regions[0] if regions else None
        term = scope.get("term")
        if isinstance(term, str) and term.strip():
            search_terms.append(term.strip())
    elif source in ("wiki_explore", "wiki_trends"):
        wiki_scope = scope.get("wiki") or {}
        edition = wiki_scope.get("edition", "en")
        wiki_title = (result_data.get("wiki") or {}).get("title") or wiki_scope.get("title")
        if isinstance(wiki_title, str) and wiki_title:
            wiki_articles.append((edition, wiki_title))
            search_terms.append(wiki_title)
        if source == "wiki_trends":
            geography = scope.get("geography")
            term = scope.get("term")
        else:
            regions = (scope.get("explore") or {}).get("regions") or []
            geography = regions[0] if regions else None
            term = (scope.get("explore") or {}).get("term")
        if isinstance(term, str) and term.strip() and term.casefold() not in {t.casefold() for t in search_terms}:
            search_terms.append(term.strip())
    elif source == "unified_360":
        language = scope.get("language") or result_data.get("language") or "tr"
        geography = scope.get("geo") or result_data.get("geo")
        wiki_data = result_data.get("wiki")
        if isinstance(wiki_data, dict) and isinstance(wiki_data.get("title"), str) and wiki_data["title"]:
            wiki_edition = wiki_data.get("edition") or language
            wiki_articles.append((wiki_edition, wiki_data["title"]))
            search_terms.append(wiki_data["title"])
        topic = scope.get("topic") or result_data.get("topic")
        if isinstance(topic, str) and topic.strip() and topic.casefold() not in {t.casefold() for t in search_terms}:
            search_terms.append(topic.strip())

    return {
        "wiki_articles": wiki_articles,
        "search_terms": search_terms,
        "geography": geography,
    }


def _dedupe_and_rank(items: list[dict], target_date: str, limit: int = MAX_EVIDENCE_ITEMS) -> list[dict]:
    center = date.fromisoformat(target_date[:10])
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    unique: list[dict] = []
    for item in items:
        url = item.get("url", "")
        norm_title = re.sub(r"\W+", " ", (item.get("title") or "").casefold()).strip()
        if not url or url in seen_urls or (norm_title and norm_title in seen_titles):
            continue
        seen_urls.add(url)
        if norm_title:
            seen_titles.add(norm_title)
        unique.append(item)

    type_priority = {"wikipedia_revision": 0, "wikipedia_reference": 1, "google_news": 2}

    def sort_key(entry: dict):
        try:
            delta = abs((date.fromisoformat(entry["published_date"]) - center).days)
        except (KeyError, ValueError):
            delta = 99
        return (delta, type_priority.get(entry.get("source_type", ""), 5), entry.get("title", ""))

    unique.sort(key=sort_key)
    ranked = []
    for idx, entry in enumerate(unique[:limit], 1):
        ranked.append({"id": f"E{idx}", **entry})
    return ranked


def collect_dated_evidence(
    run: dict,
    target_date: str,
    language: str = "en",
    *,
    window_days: int = 2,
    series_label: str | None = None,
    wiki_fetcher=fetch_wikipedia_spike_revisions,
    news_fetcher=fetch_google_news_rss,
) -> dict:
    """Gather deduplicated, dated evidence cards E1..En around target_date with graceful degradation."""
    targets = extract_run_targets(run)
    wiki_articles = targets["wiki_articles"]
    search_terms = targets["search_terms"]
    geography = targets["geography"]

    # If user clicked a specific series in a 2-series chart, prioritize that series first.
    if series_label:
        label_lower = series_label.casefold()
        prioritized_terms = [t for t in search_terms if t.casefold() in label_lower or label_lower in t.casefold()]
        if prioritized_terms:
            search_terms = prioritized_terms + [t for t in search_terms if t not in prioritized_terms]
        prioritized_wiki = [pair for pair in wiki_articles if pair[1].casefold() in label_lower or label_lower in pair[1].casefold()]
        if prioritized_wiki:
            wiki_articles = prioritized_wiki + [pair for pair in wiki_articles if pair not in prioritized_wiki]

    tasks: list[tuple[str, callable]] = []
    for edition, title in wiki_articles[:2]:
        tasks.append((
            f"wikipedia:{edition}:{title}",
            lambda ed=edition, ti=title: wiki_fetcher(ed, ti, target_date, window_days=window_days),
        ))
    for term in search_terms[:2]:
        tasks.append((
            f"google_news:{term}",
            lambda q=term: news_fetcher(q, target_date, language=language, geography=geography, window_days=window_days),
        ))

    collected: list[dict] = []
    warnings: list[str] = []
    sources_attempted = [name for name, _ in tasks]

    if tasks:
        pool = ThreadPoolExecutor(max_workers=min(4, len(tasks)), thread_name_prefix="evidence")
        try:
            futures = {pool.submit(fn): name for name, fn in tasks}
            wait_futures(futures.keys(), timeout=8.0)
            for future, source_name in futures.items():
                if not future.done():
                    warnings.append(source_name)
                    continue
                try:
                    collected.extend(future.result(timeout=0) or [])
                except (HTTPError, URLError, TimeoutError, ValueError, OSError, Exception):
                    warnings.append(source_name)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    evidence = _dedupe_and_rank(collected, target_date, limit=MAX_EVIDENCE_ITEMS)
    center = date.fromisoformat(target_date[:10])
    return {
        "target_date": center.isoformat(),
        "window_start": (center - timedelta(days=window_days)).isoformat(),
        "window_end": (center + timedelta(days=window_days)).isoformat(),
        "sources_attempted": sources_attempted,
        "source_warnings": warnings,
        "evidence": evidence,
    }
