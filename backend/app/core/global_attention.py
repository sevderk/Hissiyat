"""2-Layer Global Attention Map Engine ("Küresel İlgi Haritası").

Layer A — Multilingual Wikipedia Edition Spread (Always Available, Zero Keys):
  Uses MediaWiki `action=query&prop=langlinks` to discover corresponding articles
  across up to 16 major Wikipedia language editions, fetches their daily user
  pageviews in parallel over [start, end], and reports honest edition-level
  totals, peak days, shares, and primary-region mappings.

Layer B — Live Google Trends API Country Comparison (Consistently Scaled):
  When HISSIYAT_GOOGLE_TRENDS_API_KEY is configured, queries v1beta `getGraph`
  (consistently scaled across requests) across a curated 14-country benchmark
  panel in parallel with bounded concurrency, 15-minute TTL caching, and
  graceful partial degradation.
"""

from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import UTC, date, datetime, timedelta
import json
import math
import threading
import time
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import SecretStr

from app.core.research import NoRedirect, ResearchError
from app.trends_preview import run_live_trends_graph

USER_AGENT = "HissiyatResearch/1.0 (https://github.com/sevderk/Hissiyat; academic research)"
WIKI_ANALYTICS = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
HTTP_TIMEOUT_SECONDS = 5.0
MAX_RESPONSE_BYTES = 512 * 1024
GEO_CACHE_TTL_SECONDS = 15 * 60
GEO_CACHE_MAX_ENTRIES = 128
DEFAULT_GEO_DEADLINE_SECONDS = 18.0

# 16 major Wikipedia editions with explicit honest primary-region mapping & multicountry notes.
WIKI_EDITIONS: dict[str, dict] = {
    "tr": {"primary_country": "TR", "label_tr": "Türkçe (tr.wiki)", "label_en": "Turkish (tr.wiki)", "multicountry": False},
    "en": {"primary_country": "US", "label_tr": "İngilizce (en.wiki · Küresel)", "label_en": "English (en.wiki · Global)", "multicountry": True},
    "de": {"primary_country": "DE", "label_tr": "Almanca (de.wiki)", "label_en": "German (de.wiki)", "multicountry": True},
    "fr": {"primary_country": "FR", "label_tr": "Fransızca (fr.wiki)", "label_en": "French (fr.wiki)", "multicountry": True},
    "es": {"primary_country": "ES", "label_tr": "İspanyolca (es.wiki · Küresel)", "label_en": "Spanish (es.wiki · Global)", "multicountry": True},
    "it": {"primary_country": "IT", "label_tr": "İtalyanca (it.wiki)", "label_en": "Italian (it.wiki)", "multicountry": False},
    "pt": {"primary_country": "BR", "label_tr": "Portekizce (pt.wiki · BR/PT)", "label_en": "Portuguese (pt.wiki · BR/PT)", "multicountry": True},
    "ru": {"primary_country": "RU", "label_tr": "Rusça (ru.wiki)", "label_en": "Russian (ru.wiki)", "multicountry": True},
    "ja": {"primary_country": "JP", "label_tr": "Japonca (ja.wiki)", "label_en": "Japanese (ja.wiki)", "multicountry": False},
    "ko": {"primary_country": "KR", "label_tr": "Korece (ko.wiki)", "label_en": "Korean (ko.wiki)", "multicountry": False},
    "ar": {"primary_country": "SA", "label_tr": "Arapça (ar.wiki · MENA)", "label_en": "Arabic (ar.wiki · MENA)", "multicountry": True},
    "pl": {"primary_country": "PL", "label_tr": "Lehçe (pl.wiki)", "label_en": "Polish (pl.wiki)", "multicountry": False},
    "nl": {"primary_country": "NL", "label_tr": "Felemenkçe (nl.wiki)", "label_en": "Dutch (nl.wiki)", "multicountry": True},
    "id": {"primary_country": "ID", "label_tr": "Endonezce (id.wiki)", "label_en": "Indonesian (id.wiki)", "multicountry": False},
    "sv": {"primary_country": "SE", "label_tr": "İsveççe (sv.wiki)", "label_en": "Swedish (sv.wiki)", "multicountry": False},
    "uk": {"primary_country": "UA", "label_tr": "Ukraynaca (uk.wiki)", "label_en": "Ukrainian (uk.wiki)", "multicountry": False},
}

TRENDS_COUNTRY_PANEL: tuple[str, ...] = (
    "TR", "US", "GB", "DE", "FR", "IT", "ES", "NL", "BR", "CA", "AU", "JP", "KR", "IN",
)

_GEO_CACHE_LOCK = threading.Lock()
_GEO_CACHE: dict[tuple, tuple[float, dict]] = {}


def clear_geo_map_cache() -> None:
    with _GEO_CACHE_LOCK:
        _GEO_CACHE.clear()


def _cache_get(key: tuple) -> dict | None:
    now = time.monotonic()
    with _GEO_CACHE_LOCK:
        entry = _GEO_CACHE.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if now >= expires_at:
            _GEO_CACHE.pop(key, None)
            return None
        return {**payload, "cached": True}


def _cache_put(key: tuple, payload: dict) -> None:
    now = time.monotonic()
    with _GEO_CACHE_LOCK:
        if len(_GEO_CACHE) >= GEO_CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in _GEO_CACHE.items() if now >= exp]
            for k in expired:
                _GEO_CACHE.pop(k, None)
            if len(_GEO_CACHE) >= GEO_CACHE_MAX_ENTRIES:
                oldest = min(_GEO_CACHE.items(), key=lambda pair: pair[1][0])[0]
                _GEO_CACHE.pop(oldest, None)
        _GEO_CACHE[key] = (now + GEO_CACHE_TTL_SECONDS, payload)


def _fetch_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=HTTP_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise ResearchError("provider_unavailable", 502, response.status)
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ResearchError("invalid_response", 502)
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ResearchError("invalid_response", 502)
            return data
    except HTTPError as err:
        code = "wiki_no_data" if err.code == 404 else ("rate_limited" if err.code == 429 else "provider_unavailable")
        err.close()
        raise ResearchError(code, 502, err.code) from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise ResearchError("provider_unavailable", 502) from None


def _resolve_base_title(base_edition: str, query: str, fetcher=_fetch_json) -> str | None:
    params = urlencode({
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "list": "search",
        "srsearch": query,
        "srnamespace": "0",
        "srlimit": "3",
        "maxlag": "5",
    })
    try:
        payload = fetcher(f"https://{base_edition}.wikipedia.org/w/api.php?{params}")
    except ResearchError:
        return None
    hits = ((payload.get("query") or {}).get("search")) if isinstance(payload, dict) else None
    if not isinstance(hits, list) or not hits:
        return None
    q_fold = query.casefold().strip()
    exact = next((h["title"] for h in hits if isinstance(h, dict) and str(h.get("title", "")).casefold() == q_fold), None)
    if exact:
        return exact
    for h in hits:
        if isinstance(h, dict) and isinstance(h.get("title"), str):
            title = h["title"]
            if not any(tag in title.casefold() for tag in ("(disambiguation)", "(anlam ayrımı)", "(surname)", "(soyadı)")):
                return title
    first = hits[0].get("title") if isinstance(hits[0], dict) else None
    return first if isinstance(first, str) else None


def discover_multilingual_editions(
    base_edition: str,
    title: str,
    *,
    fetcher=_fetch_json,
) -> dict[str, str]:
    """Return mapping of edition_code -> localized article title across up to 16 editions."""
    ed = base_edition if base_edition in WIKI_EDITIONS else "en"
    params = urlencode({
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "prop": "langlinks",
        "titles": title,
        "lllimit": "500",
        "redirects": "1",
        "maxlag": "5",
    })
    payload = fetcher(f"https://{ed}.wikipedia.org/w/api.php?{params}")
    pages = (payload.get("query") or {}).get("pages")
    if not isinstance(pages, list) or not pages or not isinstance(pages[0], dict):
        return {}
    page = pages[0]
    if page.get("missing") is True or page.get("invalid") is True:
        return {}
    canonical = page.get("title")
    if not isinstance(canonical, str) or not canonical:
        return {}
    found: dict[str, str] = {ed: canonical}
    for link in page.get("langlinks") or []:
        if not isinstance(link, dict):
            continue
        lang = link.get("lang")
        target = link.get("title")
        if isinstance(lang, str) and lang in WIKI_EDITIONS and isinstance(target, str) and target:
            found[lang] = target
    return found


def _fetch_edition_pageviews(
    edition: str,
    title: str,
    start: str,
    end: str,
    *,
    fetcher=_fetch_json,
) -> dict | None:
    slug = title.replace(" ", "_")
    encoded = quote(slug, safe="")
    s_ts = start.replace("-", "") + "00"
    e_ts = end.replace("-", "") + "00"
    url = f"{WIKI_ANALYTICS}/{edition}.wikipedia/all-access/user/{encoded}/daily/{s_ts}/{e_ts}"
    try:
        payload = fetcher(url)
    except ResearchError:
        return None
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        return None
    total = 0
    peak_views = -1
    peak_day: str | None = None
    observed_days = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        views = item.get("views")
        ts = item.get("timestamp")
        if type(views) is not int or views < 0 or not isinstance(ts, str) or len(ts) < 8:
            continue
        day = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        total += views
        observed_days += 1
        if views > peak_views:
            peak_views = views
            peak_day = day
    if observed_days == 0 or total <= 0:
        return None
    meta = WIKI_EDITIONS[edition]
    return {
        "edition": edition,
        "title": title,
        "country": meta["primary_country"],
        "label_tr": meta["label_tr"],
        "label_en": meta["label_en"],
        "multicountry": meta["multicountry"],
        "total_views": total,
        "mean_daily_views": round(total / observed_days, 1),
        "peak_views": peak_views,
        "peak_day": peak_day,
        "observed_days": observed_days,
        "article_url": f"https://{edition}.wikipedia.org/wiki/{encoded}",
    }


def _collect_wiki_layer(
    topic: str,
    wiki_article: str | None,
    base_edition: str,
    start: str,
    end: str,
    *,
    fetcher=_fetch_json,
    deadline_seconds: float = 16.0,
) -> dict:
    started = time.monotonic()
    ed = base_edition if base_edition in WIKI_EDITIONS else "en"
    target_title = (wiki_article or "").strip()
    editions_map: dict[str, str] = {}

    if target_title:
        try:
            editions_map = discover_multilingual_editions(ed, target_title, fetcher=fetcher)
        except ResearchError:
            editions_map = {}

    if not editions_map and (time.monotonic() - started) < deadline_seconds:
        resolved = _resolve_base_title(ed, target_title or topic, fetcher=fetcher)
        if resolved:
            try:
                editions_map = discover_multilingual_editions(ed, resolved, fetcher=fetcher)
            except ResearchError:
                editions_map = {}

    # Fallback to English search if Turkish search didn't find a page
    if not editions_map and ed != "en" and (time.monotonic() - started) < deadline_seconds:
        resolved_en = _resolve_base_title("en", target_title or topic, fetcher=fetcher)
        if resolved_en:
            try:
                editions_map = discover_multilingual_editions("en", resolved_en, fetcher=fetcher)
            except ResearchError:
                editions_map = {}

    if not editions_map:
        return {
            "status": "not_found",
            "editions_discovered": 0,
            "editions_active": 0,
            "total_views": 0,
            "items": [],
            "country_map": {},
            "note_tr": "Bu konu için eşleşen çok dilli Wikipedia makalesi bulunamadı.",
            "note_en": "No matching multilingual Wikipedia article was found for this topic.",
        }

    rows: list[dict] = []
    remaining = max(0.05, deadline_seconds - (time.monotonic() - started))
    pool = ThreadPoolExecutor(max_workers=min(8, len(editions_map)), thread_name_prefix="geo-wiki")
    try:
        futures = {
            pool.submit(_fetch_edition_pageviews, code, art_title, start, end, fetcher=fetcher): code
            for code, art_title in editions_map.items()
        }
        wait_futures(futures.keys(), timeout=remaining)
        for fut in futures:
            if not fut.done():
                continue
            try:
                row = fut.result(timeout=0)
                if row is not None:
                    rows.append(row)
            except Exception:
                continue
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    rows.sort(key=lambda r: r["total_views"], reverse=True)
    grand_total = sum(r["total_views"] for r in rows)
    max_views = rows[0]["total_views"] if rows else 0

    country_map: dict[str, dict] = {}
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
        row["share_percent"] = round(row["total_views"] / grand_total * 100, 1) if grand_total > 0 else 0.0
        row["intensity"] = round(row["total_views"] / max_views * 100, 1) if max_views > 0 else 0.0
        cc = row["country"]
        # Keep the highest-volume edition per primary country code
        if cc not in country_map or row["total_views"] > country_map[cc]["value"]:
            country_map[cc] = {
                "country": cc,
                "edition": row["edition"],
                "title": row["title"],
                "label_tr": row["label_tr"],
                "label_en": row["label_en"],
                "multicountry": row["multicountry"],
                "value": row["total_views"],
                "peak_value": row["peak_views"],
                "peak_day": row["peak_day"],
                "share_percent": row["share_percent"],
                "intensity": row["intensity"],
                "rank": rank,
            }

    return {
        "status": "ok" if rows else "empty",
        "editions_discovered": len(editions_map),
        "editions_active": len(rows),
        "total_views": grand_total,
        "items": rows,
        "country_map": country_map,
        "note_tr": "Dil sürümleri birincil bölgeye eşlenmiştir (ör. en.wikipedia küresel İngilizce okurları, es.wikipedia küresel İspanyolca okurları temsil eder; yalnızca tek bir ülkeyi değil).",
        "note_en": "Language editions are mapped to a primary region for display (e.g. en.wikipedia reflects global English readership, not solely the US).",
    }


def _collect_trends_layer(
    topic: str,
    start: str,
    end: str,
    *,
    trends_key: SecretStr | None = None,
    fixture_transport=None,
    trends_fetcher=None,
    deadline_seconds: float = 18.0,
) -> dict:
    if trends_key is None and fixture_transport is None and trends_fetcher is None:
        return {
            "status": "not_configured",
            "countries_queried": 0,
            "countries_active": 0,
            "items": [],
            "country_map": {},
            "note_tr": "Google Trends API anahtarı yapılandırılmadığı için ülke bazlı arama katmanı atlandı; Çok Dilli Wikipedia haritası eksiksiz çalışıyor.",
            "note_en": "Google Trends API key is not configured, so the country search layer was skipped while Multilingual Wikipedia remains active.",
        }

    effective_key = trends_key if trends_key is not None else SecretStr("fixture-key")
    start_month, end_month = start[:7], end[:7]

    def _query_one(cc: str) -> dict | None:
        try:
            if trends_fetcher is not None:
                data = trends_fetcher(topic, cc, start_month, end_month)
            else:
                data = run_live_trends_graph(
                    [topic],
                    cc,
                    start_month,
                    end_month,
                    effective_key,
                    graph=fixture_transport,
                    use_cache=True,
                    fictional=fixture_transport is not None,
                )
        except Exception:
            return None
        if not isinstance(data, dict) or not data.get("series"):
            return None
        series = data["series"][0]
        raw_points = series.get("points") or []
        bounded = [p for p in raw_points if isinstance(p.get("date"), str) and start <= p["date"][:10] <= end]
        points = bounded if bounded else raw_points
        observed = [
            p for p in points
            if p.get("status") == "observed" and isinstance(p.get("value"), (int, float))
        ]
        if not observed:
            return None
        mean_val = sum(float(p["value"]) for p in observed) / len(observed)
        best = max(observed, key=lambda p: float(p["value"]))
        peak_val = float(best["value"])
        if mean_val <= 0 and peak_val <= 0:
            return None
        return {
            "country": cc,
            "mean_score": round(mean_val, 2),
            "peak_score": round(peak_val, 2),
            "peak_day": str(best["date"])[:10],
            "observed_periods": len(observed),
            "cadence": data.get("cadence") or "daily",
        }

    rows: list[dict] = []
    pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="geo-trends")
    try:
        futures = {pool.submit(_query_one, cc): cc for cc in TRENDS_COUNTRY_PANEL}
        wait_futures(futures.keys(), timeout=max(0.05, deadline_seconds))
        for fut in futures:
            if not fut.done():
                continue
            try:
                item = fut.result(timeout=0)
                if item is not None:
                    rows.append(item)
            except Exception:
                continue
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    rows.sort(key=lambda r: (r["mean_score"], r["peak_score"]), reverse=True)
    sum_scores = sum(r["mean_score"] for r in rows)
    max_score = rows[0]["mean_score"] if rows else 0.0

    country_map: dict[str, dict] = {}
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
        row["share_percent"] = round(row["mean_score"] / sum_scores * 100, 1) if sum_scores > 0 else 0.0
        row["intensity"] = round(row["mean_score"] / max_score * 100, 1) if max_score > 0 else 0.0
        country_map[row["country"]] = {
            "country": row["country"],
            "value": row["mean_score"],
            "peak_value": row["peak_score"],
            "peak_day": row["peak_day"],
            "share_percent": row["share_percent"],
            "intensity": row["intensity"],
            "rank": rank,
        }

    return {
        "status": "ok" if rows else "unavailable",
        "countries_queried": len(TRENDS_COUNTRY_PANEL),
        "countries_active": len(rows),
        "items": rows,
        "country_map": country_map,
        "note_tr": "Google Trends Research API v1beta tutarlı ölçekleme (consistently scaled) kullanılarak 14 benchmark ülkede karşılaştırılmıştır.",
        "note_en": "Compared across a 14-country benchmark panel using Google Trends Research API v1beta consistent cross-request scaling.",
    }


def compute_spread_index(shares_percent: list[float]) -> dict:
    """Compute normalized Shannon entropy (0 = single-country concentration, 100 = even global spread)."""
    positive = [s / 100.0 for s in shares_percent if s > 0]
    if not positive:
        return {"index": 0.0, "label": "unavailable", "top3_share_percent": 0.0}
    sorted_shares = sorted((s for s in shares_percent if s > 0), reverse=True)
    top3 = round(min(100.0, sum(sorted_shares[:3])), 1)
    if len(positive) == 1:
        return {"index": 0.0, "label": "hyper_local", "top3_share_percent": top3}
    entropy = -sum(p * math.log(p) for p in positive)
    max_entropy = math.log(len(positive))
    index = round((entropy / max_entropy) * 100.0, 1) if max_entropy > 0 else 0.0
    label = "global" if index >= 65.0 else ("regional" if index >= 35.0 else "hyper_local")
    return {"index": index, "label": label, "top3_share_percent": top3}


def _compute_cross_layer_contrast(wiki_layer: dict, trends_layer: dict) -> dict | None:
    w_map = wiki_layer.get("country_map") or {}
    t_map = trends_layer.get("country_map") or {}
    overlap = sorted(set(w_map) & set(t_map))
    if len(overlap) < 2:
        return None
    diffs = []
    for cc in overlap:
        t_share = float(t_map[cc]["share_percent"])
        w_share = float(w_map[cc]["share_percent"])
        diffs.append({
            "country": cc,
            "trends_share": t_share,
            "wiki_share": w_share,
            "gap": round(t_share - w_share, 1),
        })
    search_led = max(diffs, key=lambda d: d["gap"])
    wiki_led = min(diffs, key=lambda d: d["gap"])
    return {
        "overlap_countries": len(overlap),
        "search_led": search_led if search_led["gap"] > 0 else None,
        "wiki_led": wiki_led if wiki_led["gap"] < 0 else None,
    }


def resolve_default_window(window: str = "30d", start: str | None = None, end: str | None = None) -> tuple[str, str]:
    if start and end:
        return start[:10], end[:10]
    days = {"30d": 30, "60d": 60, "90d": 90}.get(window, 30)
    latest = datetime.now(UTC).date() - timedelta(days=2)
    first = latest - timedelta(days=days - 1)
    return first.isoformat(), latest.isoformat()


def build_global_attention_map(
    topic: str,
    *,
    wiki_article: str | None = None,
    base_edition: Literal["tr", "en"] = "tr",
    start: str | None = None,
    end: str | None = None,
    window: str = "30d",
    trends_key: SecretStr | None = None,
    fixture_transport=None,
    wiki_fetcher=None,
    trends_fetcher=None,
    use_cache: bool = True,
    deadline_seconds: float = DEFAULT_GEO_DEADLINE_SECONDS,
) -> dict:
    """Build 2-layer Global Attention Map with strict wall-clock deadline, 15-min TTL cache, and graceful degradation."""
    budget = max(0.05, float(deadline_seconds))
    s_iso, e_iso = resolve_default_window(window, start, end)
    has_trends = bool(trends_key is not None or fixture_transport is not None or trends_fetcher is not None)
    topic_norm = topic.strip().casefold()
    wiki_norm = (wiki_article or "").strip().casefold()
    cache_key = (topic_norm, wiki_norm, base_edition, s_iso, e_iso, has_trends)
    topic_only_key = (topic_norm, "", base_edition, s_iso, e_iso, has_trends)
    if use_cache and wiki_fetcher is None and trends_fetcher is None and fixture_transport is None:
        cached = _cache_get(cache_key) or (None if wiki_norm == "" else _cache_get(topic_only_key))
        if cached is not None:
            return cached

    w_transport = wiki_fetcher or _fetch_json
    sub_budget = max(0.05, budget * 0.9)

    pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="geo-map")
    try:
        wiki_fut = pool.submit(
            _collect_wiki_layer,
            topic,
            wiki_article,
            base_edition,
            s_iso,
            e_iso,
            fetcher=w_transport,
            deadline_seconds=sub_budget,
        )
        trends_fut = pool.submit(
            _collect_trends_layer,
            topic,
            s_iso,
            e_iso,
            trends_key=trends_key,
            fixture_transport=fixture_transport,
            trends_fetcher=trends_fetcher,
            deadline_seconds=sub_budget,
        )
        wait_futures((wiki_fut, trends_fut), timeout=budget)
        if wiki_fut.done():
            try:
                wiki_layer = wiki_fut.result(timeout=0)
            except Exception:
                wiki_layer = {
                    "status": "unavailable",
                    "editions_discovered": 0,
                    "editions_active": 0,
                    "total_views": 0,
                    "items": [],
                    "country_map": {},
                    "note_tr": "Çok dilli Wikipedia katmanı şu anda tamamlanamadı.",
                    "note_en": "Multilingual Wikipedia layer could not complete.",
                }
        else:
            wiki_layer = {
                "status": "timeout",
                "editions_discovered": 0,
                "editions_active": 0,
                "total_views": 0,
                "items": [],
                "country_map": {},
                "note_tr": "Çok dilli Wikipedia katmanı zaman sınırını aştığı için kısmi olarak atlandı.",
                "note_en": "Multilingual Wikipedia layer exceeded the wall-clock deadline and was skipped.",
            }
        if trends_fut.done():
            try:
                trends_layer = trends_fut.result(timeout=0)
            except Exception:
                trends_layer = {
                    "status": "unavailable",
                    "countries_queried": len(TRENDS_COUNTRY_PANEL),
                    "countries_active": 0,
                    "items": [],
                    "country_map": {},
                    "note_tr": "Google Trends ülke karşılaştırması şu anda tamamlanamadı.",
                    "note_en": "Google Trends country comparison could not complete.",
                }
        else:
            trends_layer = {
                "status": "timeout",
                "countries_queried": len(TRENDS_COUNTRY_PANEL),
                "countries_active": 0,
                "items": [],
                "country_map": {},
                "note_tr": "Google Trends ülke karşılaştırması zaman sınırını aştığı için atlandı.",
                "note_en": "Google Trends country comparison exceeded the wall-clock deadline and was skipped.",
            }
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    default_layer = "trends" if trends_layer["status"] == "ok" and trends_layer["countries_active"] >= 3 else "wikipedia"
    primary_items = trends_layer["items"] if default_layer == "trends" else wiki_layer["items"]
    spread = compute_spread_index([item["share_percent"] for item in primary_items])
    wiki_spread = compute_spread_index([item["share_percent"] for item in wiki_layer["items"]])
    trends_spread = compute_spread_index([item["share_percent"] for item in trends_layer["items"]])

    top_region = None
    if default_layer == "trends" and trends_layer["items"]:
        top = trends_layer["items"][0]
        top_region = {
            "layer": "trends",
            "country": top["country"],
            "value": top["mean_score"],
            "share_percent": top["share_percent"],
            "peak_day": top["peak_day"],
        }
    elif wiki_layer["items"]:
        top = wiki_layer["items"][0]
        top_region = {
            "layer": "wikipedia",
            "country": top["country"],
            "edition": top["edition"],
            "label_tr": top["label_tr"],
            "label_en": top["label_en"],
            "value": top["total_views"],
            "share_percent": top["share_percent"],
            "peak_day": top["peak_day"],
        }

    payload = {
        "topic": topic,
        "base_edition": base_edition,
        "start": s_iso,
        "end": e_iso,
        "default_layer": default_layer,
        "wikipedia": {**wiki_layer, "spread": wiki_spread},
        "trends": {**trends_layer, "spread": trends_spread},
        "insights": {
            "spread": spread,
            "top_region": top_region,
            "cross_layer_contrast": _compute_cross_layer_contrast(wiki_layer, trends_layer),
        },
        "collected_at": datetime.now(UTC).isoformat(),
        "cached": False,
    }

    # Forbid negative caching: never cache a Global Map snapshot when configured Trends layer transiently failed.
    trends_failed_transiently = has_trends and trends_layer["status"] in ("unavailable", "timeout")
    if use_cache and wiki_fetcher is None and trends_fetcher is None and fixture_transport is None:
        if not trends_failed_transiently and (wiki_layer["status"] == "ok" or trends_layer["status"] == "ok"):
            _cache_put(cache_key, payload)
            if topic_only_key != cache_key:
                _cache_put(topic_only_key, payload)
            base_wiki_item = next((it for it in wiki_layer.get("items", ()) if it.get("edition") == base_edition), None)
            if base_wiki_item and isinstance(base_wiki_item.get("title"), str):
                resolved_key = (topic_norm, base_wiki_item["title"].strip().casefold(), base_edition, s_iso, e_iso, has_trends)
                if resolved_key not in (cache_key, topic_only_key):
                    _cache_put(resolved_key, payload)

    return payload


def extract_geo_map_params_from_run(run: dict) -> dict:
    """Extract (topic, wiki_article, base_edition, start, end) from any completed workspace run."""
    scope = run.get("scope") or {}
    data = (run.get("result") or {}).get("data") or {}
    source = run.get("source")

    topic = ""
    wiki_article: str | None = None
    base_edition: Literal["tr", "en"] = "tr"
    start: str | None = None
    end: str | None = None

    if source == "unified_360":
        topic = str(scope.get("topic") or data.get("topic") or "")
        wiki = data.get("wiki") if isinstance(data.get("wiki"), dict) else None
        wiki_article = wiki.get("title") if wiki else scope.get("wiki_article")
        base_edition = "en" if (scope.get("language") == "en") else "tr"
        start = data.get("start") or scope.get("start")
        end = data.get("end") or scope.get("end")
    elif source == "wiki_trends":
        wiki = data.get("wiki") or {}
        wiki_scope = scope.get("wiki") or {}
        topic = str(scope.get("term") or (data.get("trends") or {}).get("term") or wiki.get("title") or "")
        wiki_article = wiki.get("title") or wiki_scope.get("title")
        base_edition = "en" if wiki_scope.get("edition") == "en" else "tr"
        start = wiki.get("start") or wiki_scope.get("start")
        end = wiki.get("end") or wiki_scope.get("end")
    elif source == "wiki_pageviews":
        base_edition = "en" if scope.get("edition") == "en" else "tr"
        if isinstance(data.get("articles"), list) and data["articles"]:
            wiki_article = data["articles"][0].get("title")
        else:
            wiki_article = data.get("title") or scope.get("title")
        topic = str(wiki_article or scope.get("title") or "")
        start = data.get("start") or scope.get("start")
        end = data.get("end") or scope.get("end")
    elif source == "trends":
        topic = str(scope.get("term") or "")
        base_edition = "tr" if scope.get("geography") == "TR" else "en"
        series = data.get("series") or []
        if series and isinstance(series[0].get("points"), list) and series[0]["points"]:
            pts = series[0]["points"]
            start = str(pts[0]["date"])[:10]
            end = str(pts[-1]["date"])[:10]
    elif source == "discourse":
        topic = str(scope.get("query") or data.get("query") or "")
        wiki_article = scope.get("wiki_title")
        base_edition = "en" if scope.get("language") == "en" else "tr"
    elif source in ("wiki_explore", "explore"):
        if source == "wiki_explore":
            wiki = data.get("wiki") or {}
            wiki_scope = scope.get("wiki") or {}
            wiki_article = wiki.get("title") or wiki_scope.get("title")
            topic = str((scope.get("explore") or {}).get("term") or wiki_article or "")
            base_edition = "en" if wiki_scope.get("edition") == "en" else "tr"
            start = wiki.get("start") or wiki_scope.get("start")
            end = wiki.get("end") or wiki_scope.get("end")
        else:
            topic = str(scope.get("term") or "")
            regions = scope.get("regions") or []
            base_edition = "tr" if "TR" in regions else "en"
            start = scope.get("start")
            end = scope.get("end")

    s_iso, e_iso = resolve_default_window("30d", start, end)
    # Clamp end <= today - 2d for Wikimedia REST pageviews compatibility
    latest = (datetime.now(UTC).date() - timedelta(days=2)).isoformat()
    if e_iso > latest:
        e_iso = latest
    if s_iso >= e_iso:
        s_iso = (date.fromisoformat(e_iso) - timedelta(days=29)).isoformat()
    return {
        "topic": topic.strip(),
        "wiki_article": wiki_article,
        "base_edition": base_edition,
        "start": s_iso,
        "end": e_iso,
    }
