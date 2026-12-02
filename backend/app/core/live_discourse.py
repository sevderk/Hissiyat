"""Live public discourse collector, strict TR/EN language filtering, bilingual Hissiyat NLP, and Gemini brief."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import UTC, datetime
import re
import threading
import time
from typing import Literal
import unicodedata
from urllib.parse import quote
import warnings

from app.core.event_analyst import AnalystError, EventAnalystProvider, sanitize_detail
from app.core.expression_signals import classify_hissiyat_dimensions, hissiyat_profile
from app.core.pii_scrub import redact_author, scrub_pii
from app.core.research import (
    LEMMY_SEARCH_ENDPOINT,
    SEARCH_ENDPOINT as BSKY_PUBLIC_FALLBACK_ENDPOINT,
    ResearchError,
    bluesky_is_restricted,
    fetch_json,
    normalize_lemmy_post,
    normalize_post,
    publication_time,
)
from app.core.topic_model import combined_stop_words, fit_nmf, fit_tfidf
from app.core.wikimedia_discussion import USER_AGENT as WIKI_UA, fetch_article_talk

DISCOURSE_CACHE_TTL = 10 * 60
PUBLIC_DISCOURSE_SOURCES = ("bluesky", "mastodon", "lemmy", "hackernews")
DISCOURSE_SOURCES = (*PUBLIC_DISCOURSE_SOURCES, "wikimedia_talk")
DiscourseSourceName = Literal["bluesky", "mastodon", "lemmy", "hackernews", "wikimedia_talk"]

# Bluesky AppView (`api.bsky.app`) serves unauthenticated searchPosts with HTTP 200,
# whereas `public.api.bsky.app` returns edge HTTP 403 Forbidden for searchPosts.
BSKY_PRIMARY_SEARCH_ENDPOINT = "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts"
MASTODON_INSTANCES = ("https://mastodon.social", "https://mastodon.online")
HN_SEARCH_BY_DATE_ENDPOINT = "https://hn.algolia.com/api/v1/search_by_date"
HN_SEARCH_ENDPOINT = "https://hn.algolia.com/api/v1/search"

DEFAULT_MAX_PER_SOURCE = 40
MAX_EXCERPTS = 25
MAX_EDITORIAL_EXCERPTS = 10
EXCERPT_MAX_CHARS = 280
USER_AGENT = "HissiyatResearch/1.0 (https://github.com/sevderk/Hissiyat; academic research)"

_CACHE_LOCK = threading.Lock()
_DISCOURSE_CACHE: dict[tuple[str, str, tuple[str, ...], str], tuple[float, dict]] = {}

# Exclusive Turkish letters (never appear in English, German, French, or Spanish).
_TR_EXCLUSIVE_CHARS = frozenset("ğĞıİşŞ")
_TR_ALL_DIACRITICS = frozenset("çğışöüÇĞİŞÖÜ")
_GERMAN_CHARS = frozenset("ßäÄ")

_TR_WORDS = frozenset({
    "ve", "bir", "bu", "için", "ile", "ama", "fakat", "ancak", "çok", "daha", "gibi", "olarak",
    "kadar", "değil", "var", "yok", "olan", "oldu", "olur", "olmuş", "olduğu", "nasıl", "neden",
    "niye", "şimdi", "bence", "gerçekten", "arkadaşlar", "türkiye", "istanbul", "ankara", "izmir",
    "evet", "hayır", "artık", "benim", "bizim", "onun", "bunlar", "şöyle", "böyle", "sonra", "önce",
    "üzerine", "göre", "karşı", "çünkü", "zaten", "sadece", "hem", "veya", "yine", "bile", "her",
    "hiç", "tüm", "bütün", "kendi", "arasında", "hakkında", "tarafından", "bugün", "yarın", "dün",
    "güzel", "iyi", "kötü", "büyük", "küçük", "yeni", "eski", "insan", "insanlar", "ülke", "şehir",
})
_TR_SUFFIX_RE = re.compile(
    r"(?:iyor\w*|acak\w*|ecek\w*|dığını|diğini|duğunu|düğünü|ması\b|mesi\b|lardan\b|lerden\b|"
    r"ların\b|lerin\b|daki\b|deki\b|taki\b|teki\b|mıyorum|miyorum|mıyor|miyor)\b"
)

_EN_WORDS = frozenset({
    "the", "and", "that", "this", "with", "from", "have", "has", "had", "they", "their", "there",
    "would", "could", "should", "about", "what", "which", "when", "where", "who", "whom", "whose",
    "been", "were", "was", "are", "is", "isn't", "aren't", "don't", "doesn't", "didn't", "won't",
    "people", "think", "really", "just", "into", "after", "before", "over", "under", "between",
    "because", "through", "during", "without", "within", "against", "while", "still", "never",
    "always", "every", "other", "another", "some", "many", "much", "more", "most", "very", "only",
    "also", "even", "back", "down", "your", "our", "his", "her", "its", "in", "on", "at", "for", "by", "to", "of",
})

_OTHER_EURO_WORDS = frozenset({
    # German
    "der", "die", "das", "und", "nicht", "ist", "mit", "auf", "für", "von", "sich", "auch", "nach",
    "wird", "bei", "gegen", "über", "durch", "oder", "aber", "wie", "wir", "sie", "einer", "einem",
    "polizei", "heute", "wurde", "werden", "sind", "hat", "haben",
    # French
    "les", "des", "est", "dans", "pour", "pas", "que", "sur", "avec", "plus", "mais", "sont", "cette", "aux", "une",
    # Spanish / Portuguese / Italian
    "los", "las", "del", "por", "con", "una", "para", "como", "pero", "más", "esta", "este", "son", "está", "não", "che", "della",
})


def clear_discourse_cache() -> None:
    with _CACHE_LOCK:
        _DISCOURSE_CACHE.clear()


def _tokenize_lower(text: str) -> list[str]:
    lowered = text.replace("İ", "i").replace("I", "ı").lower()
    return re.findall(r"(?u)\b[^\W\d_]{2,}\b", lowered)


def detect_language(text: str) -> Literal["tr", "en", "other", "unknown"]:
    """Strict Turkish vs English vs foreign-language classifier."""
    if not text:
        return "unknown"
    if any(ch in _GERMAN_CHARS for ch in text):
        return "other"

    tr_exclusive = sum(1 for ch in text if ch in _TR_EXCLUSIVE_CHARS)
    tr_diacritics = sum(1 for ch in text if ch in _TR_ALL_DIACRITICS)
    tokens = _tokenize_lower(text)
    token_set = set(tokens)

    tr_word_hits = len(token_set & _TR_WORDS)
    tr_suffix_hits = len(_TR_SUFFIX_RE.findall(text.replace("İ", "i").replace("I", "ı").lower()))
    en_word_hits = len(token_set & _EN_WORDS)
    other_euro_hits = len(token_set & _OTHER_EURO_WORDS)

    tr_score = tr_word_hits * 2 + tr_suffix_hits * 2 + (3 if tr_exclusive >= 1 else 0) + (1 if tr_diacritics >= 2 else 0)
    en_score = en_word_hits * 2
    other_score = other_euro_hits * 2

    if other_score >= 4 and other_score > tr_score and other_score >= en_score:
        return "other"
    if tr_score >= 3 and tr_score > en_score and tr_score >= other_score:
        return "tr"
    if en_score >= 3 and en_score > tr_score and en_score > other_score:
        return "en"
    if other_euro_hits >= 1 and tr_score == 0 and en_word_hits == 0:
        return "other"
    if tr_exclusive >= 1 and en_word_hits == 0 and other_euro_hits == 0:
        return "tr"
    if tr_word_hits >= 1 and en_word_hits == 0 and other_euro_hits == 0:
        return "tr"
    if en_word_hits >= 1 and tr_score == 0 and other_euro_hits == 0:
        return "en"
    return "unknown"


def matches_study_language(
    text: str,
    target_language: Literal["tr", "en"],
    declared_language: str | None = None,
) -> bool:
    """Enforce strict target-language filtering so foreign posts never pollute a TR or EN study."""
    detected = detect_language(text)
    if detected == target_language:
        return True
    if detected in ("other", "tr" if target_language == "en" else "en"):
        return False
    # `detected == "unknown"` (very short snippet with no strong stopwords):
    # For Turkish, require explicit `tr` declaration AND zero foreign/English prepositions; never admit bare ASCII headlines.
    decl = (declared_language or "").lower().split("-")[0]
    if target_language == "tr":
        return decl == "tr" and any(ch in _TR_ALL_DIACRITICS for ch in text)
    # For English, accept explicit `en` declaration when pure Latin without Turkish/German characters.
    return decl == "en" and not any(ch in _TR_EXCLUSIVE_CHARS or ch in _GERMAN_CHARS for ch in text)


def _shorten_excerpt(text: str, limit: int = EXCERPT_MAX_CHARS) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit].rsplit(" ", 1)[0].strip()
    return (cut or cleaned[:limit]).rstrip(".,;:") + "…"


_AD_OR_BOT_RE = re.compile(
    r"(?:"
    # Commercial ads, industrial/product listings, real-estate/classifieds & promo spam
    r"(?:^|\s)#(?:ad|sponsored|reklam|isbirligi|işbirliği|affiliate)\b|"
    r"\b\d+(?:[.,]\d+)?\s*(?:kg/h|kcal|kw\b|kva\b|m2\b|m²|adet\b)|"
    r"\bpaket\s+(?:ünite|unite)\b|\bbuhar\s+kazan\w*|\bstoktan\s+teslim\b|\bücretsiz\s+kargo\b|"
    r"\bsatılık\s+(?:daire|arsa|villa|işyeri|dükkan)\b|\bkiralık\s+(?:daire|ofis|villa)\b|"
    r"\bdetaylı\s+bilgi\s+ve\s+(?:sipariş|fiyat|rezervasyon)\b|\bwhatsapp\s*(?:hattı|sipariş|iletisim|iletişim)\b|"
    r"\b(?:click|tap)\s+(?:below|here|the link)\b|\blink\s+in\s+bio\b|\bdm\s+for\s+(?:price|promo|collab)\b|"
    r"\bdiscount\s+code\b|\bpromo\s+code\b|\bbuy\s+now\b|"
    # Automated trend-scraper / SEO / RSS news-wire bot posts
    r"#trends?\s+today\s+for\b|\btrending\s+now\s+in\b|\btop\s+\d+\s+trends\b|"
    r"\bdetaylar\s+(?:sitede|haberimizde|linkte|biyografide|bio['’]?da)\b|"
    r"\bhaberin\s+devam[ıi]\s*(?:sitede|linkte|için|icin)?\b|\bdevam[ıi]\s+sitede\b|"
    r"(?:^|\s)#(?:t[üu]rk[çc]ehaber|sondakikahaber|haberbot|rssbot|newsbot)\b|"
    r"\bread\s+more\s+at\b|\bfull\s+story\s+(?:here|at)\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)
_FORMATION_RE = re.compile(r"\(\s*[345]-[1-5]-[1-5](?:-[1-3])?\s*\)")
_LINEUP_SLOT_RE = re.compile(r"(?:^|\s)(?:[1-9]|1[01])[-.)]\s*[^\s\d]{2,}")
_INLINE_HASHTAG_RE = re.compile(r"#[\wçğıöşüÇĞİŞÖÜ]+", re.UNICODE)
_URL_FRAGMENT_TOKENS = frozenset({"http", "https", "www", "com", "org", "net", "html", "amp", "utm", "href"})


def _is_lineup_dump(text: str) -> bool:
    """Detect bare tactical football lineup dumps like '(4-2-3-1) 1-Courtois 2-Carvajal ... 10-Arda'."""
    slots = len(_LINEUP_SLOT_RE.findall(text))
    if slots >= 5:
        return True
    if _FORMATION_RE.search(text) and slots >= 3:
        return True
    return False


def is_spam_or_ad_post(raw_text: str, cleaned_text: str) -> bool:
    """Filter out commercial listings, RSS/trend-scraper bots, tactical lineup dumps, and bare hashtag dumps."""
    if not cleaned_text:
        return True
    if _AD_OR_BOT_RE.search(raw_text) or _AD_OR_BOT_RE.search(cleaned_text):
        return True
    if _is_lineup_dump(raw_text) or _is_lineup_dump(cleaned_text):
        return True
    # Reject bare photo/tag dumps where stripping #hashtags leaves fewer than 4 real words.
    without_tags = _INLINE_HASHTAG_RE.sub(" ", cleaned_text)
    real_words = [w for w in re.findall(r"(?u)\b[^\W\d_]{2,}\b", without_tags) if w.lower() not in _URL_FRAGMENT_TOKENS]
    if len(real_words) < 4:
        return True
    return False


def collect_bluesky_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    max_items: int = DEFAULT_MAX_PER_SOURCE,
    fetcher=None,
) -> dict:
    """Collect public uncredentialed Bluesky posts via `api.bsky.app` and scrub PII/handles in memory."""
    limit = max(1, min(60, max_items))
    endpoints = (BSKY_PRIMARY_SEARCH_ENDPOINT,) if fetcher is not None else (
        BSKY_PRIMARY_SEARCH_ENDPOINT,
        BSKY_PUBLIC_FALLBACK_ENDPOINT,
    )

    def _call_endpoint(params: dict) -> list:
        last_err: ResearchError | None = None
        for ep in endpoints:
            try:
                payload = fetcher(ep, params) if fetcher is not None else fetch_json(ep, params, user_agent=USER_AGENT)
                posts = payload.get("posts") if isinstance(payload, dict) else None
                if isinstance(posts, list):
                    return posts
            except ResearchError as err:
                last_err = err
                continue
        if last_err is not None:
            raise last_err
        return []

    try:
        raw_posts = _call_endpoint({"q": query, "lang": language, "sort": "latest", "limit": limit})
    except ResearchError as err:
        if err.code in ("provider_auth_required", "provider_denied"):
            return {"items": [], "status": "auth_required", "count": 0, "error": err.code}
        raise

    # Supplement with unfiltered search when users omit explicit `langs` tags, gated by `matches_study_language`.
    if len(raw_posts) < 12:
        try:
            extra = _call_endpoint({"q": query, "sort": "latest", "limit": limit})
        except ResearchError:
            extra = []
        seen_uris = {p.get("uri") for p in raw_posts if isinstance(p, dict)}
        for post in extra:
            if not isinstance(post, dict) or post.get("uri") in seen_uris:
                continue
            raw_posts.append(post)
            seen_uris.add(post.get("uri"))

    items: list[dict] = []
    seen_fp: set[str] = set()
    for post in raw_posts:
        if len(items) >= limit:
            break
        if bluesky_is_restricted(post):
            continue
        record = normalize_post(post)
        if record is None:
            continue
        author = post.get("author") if isinstance(post, dict) else None
        handle = author.get("handle") if isinstance(author, dict) else None
        display = author.get("displayName") if isinstance(author, dict) else None
        cleaned = redact_author(scrub_pii(record.body), handle, display)
        if len(cleaned) < 15 or is_spam_or_ad_post(record.body, cleaned):
            continue
        decl_lang = record.languages[0] if record.languages else None
        if not matches_study_language(cleaned, language, decl_lang):
            continue
        fp = cleaned.casefold()
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        items.append({
            "source": "bluesky",
            "published_at": record.published_at.isoformat(),
            "language": language,
            "text": cleaned,
        })
    return {"items": items, "status": "ok" if items else "empty", "count": len(items)}


def _hashtag_candidates(query: str) -> list[str]:
    """Derive clean normalized hashtags for Mastodon public tag timelines."""
    cleaned = unicodedata.normalize("NFC", query).strip()
    lower_tr = cleaned.replace("İ", "i").replace("I", "ı").lower()
    ascii_fold = lower_tr.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))

    words_orig = re.findall(r"(?u)[^\W_]+", lower_tr)
    words_ascii = re.findall(r"[a-z0-9]+", ascii_fold)

    tags: list[str] = []
    for candidate in (
        "".join(words_orig),
        "".join(words_ascii),
        words_orig[0] if len(words_orig) == 1 else "",
        words_ascii[0] if len(words_ascii) == 1 else "",
        words_ascii[-1] if len(words_ascii) >= 2 and len(words_ascii[-1]) >= 5 else "",
    ):
        if 2 <= len(candidate) <= 48 and candidate not in tags:
            tags.append(candidate)
    return tags[:3]


def collect_mastodon_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    max_items: int = DEFAULT_MAX_PER_SOURCE,
    fetcher=None,
) -> dict:
    """Collect public zero-auth Mastodon hashtag timeline posts across open instances."""
    limit = max(1, min(50, max_items))
    tags = _hashtag_candidates(query)
    if not tags:
        return {"items": [], "status": "empty", "count": 0}

    raw_statuses: list[dict] = []
    masto_deadline = time.monotonic() + 7.5
    for tag in tags[:2]:
        if time.monotonic() >= masto_deadline:
            break
        encoded_tag = quote(tag, safe="")
        for origin in MASTODON_INSTANCES:
            if time.monotonic() >= masto_deadline:
                break
            endpoint = f"{origin}/api/v1/timelines/tag/{encoded_tag}"
            try:
                payload = (
                    fetcher(endpoint, {"limit": 25})
                    if fetcher is not None
                    else fetch_json(endpoint, {"limit": 25}, user_agent=USER_AGENT, timeout=4.0)
                )
            except ResearchError:
                continue
            if isinstance(payload, list):
                raw_statuses.extend(item for item in payload if isinstance(item, dict))
        if len(raw_statuses) >= limit * 2:
            break

    items: list[dict] = []
    seen_fp: set[str] = set()
    for status in raw_statuses:
        if len(items) >= limit:
            break
        # Exclude boosts/reblogs and sensitive/NSFW content
        if status.get("reblog") is not None or status.get("sensitive") is True:
            continue
        if status.get("visibility") not in (None, "public"):
            continue
        content = status.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        account = status.get("account") if isinstance(status.get("account"), dict) else {}
        acct = account.get("acct")
        username = account.get("username")
        display = account.get("display_name")
        cleaned = redact_author(scrub_pii(content), acct, username, display)
        if len(cleaned) < 18 or is_spam_or_ad_post(content, cleaned):
            continue
        decl_lang = status.get("language") if isinstance(status.get("language"), str) else None
        if not matches_study_language(cleaned, language, decl_lang):
            continue
        fp = cleaned.casefold()
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        pub = publication_time(status.get("created_at")) or datetime.now(UTC)
        items.append({
            "source": "mastodon",
            "published_at": pub.isoformat(),
            "language": language,
            "text": cleaned,
        })
    return {"items": items, "status": "ok" if items else "empty", "count": len(items)}


def collect_lemmy_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    max_items: int = DEFAULT_MAX_PER_SOURCE,
    fetcher=None,
) -> dict:
    """Collect BOTH Lemmy Comments and Posts (federated public visibility + strict TR/EN language gate)."""
    transport = fetcher or (lambda ep, prm: fetch_json(ep, prm, user_agent=USER_AGENT))
    limit = max(1, min(50, max_items))
    per_call = min(25, limit)

    raw_batches: list[tuple[list, bool]] = []
    for search_type, is_comment, sort_mode in (
        ("Comments", True, "New"),
        ("Posts", False, "TopMonth"),
    ):
        try:
            payload = transport(LEMMY_SEARCH_ENDPOINT, {
                "q": query,
                "type_": search_type,
                "listing_type": "All",
                "sort": sort_mode,
                "limit": per_call,
            })
        except ResearchError:
            continue
        key = "comments" if is_comment else "posts"
        views = payload.get(key) if isinstance(payload, dict) else None
        if isinstance(views, list):
            raw_batches.append((views, is_comment))

    items: list[dict] = []
    seen_fp: set[str] = set()
    for views, is_comment in raw_batches:
        for view in views:
            if len(items) >= limit:
                break
            record, restricted = normalize_lemmy_post(view, comment=is_comment, allow_federated=True)
            if restricted or record is None:
                continue
            creator = view.get("creator") if isinstance(view, dict) else None
            creator_name = creator.get("name") if isinstance(creator, dict) else None
            cleaned = redact_author(scrub_pii(record.body), creator_name)
            if len(cleaned) < 15 or is_spam_or_ad_post(record.body, cleaned):
                continue
            if not matches_study_language(cleaned, language):
                continue
            fp = cleaned.casefold()
            if fp in seen_fp:
                continue
            seen_fp.add(fp)
            items.append({
                "source": "lemmy",
                "published_at": record.published_at.isoformat(),
                "language": language,
                "text": cleaned,
            })
    return {"items": items, "status": "ok" if items else "empty", "count": len(items)}


def collect_hackernews_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    max_items: int = DEFAULT_MAX_PER_SOURCE,
    fetcher=None,
) -> dict:
    """Collect zero-auth Hacker News comments and stories via the official Algolia JSON API."""
    transport = fetcher or (lambda ep, prm: fetch_json(ep, prm, user_agent=USER_AGENT))
    limit = max(1, min(50, max_items))
    hits: list[dict] = []

    for endpoint, params in (
        (HN_SEARCH_BY_DATE_ENDPOINT, {"query": query, "tags": "comment", "hitsPerPage": min(30, limit)}),
        (HN_SEARCH_ENDPOINT, {"query": query, "tags": "story", "hitsPerPage": 15}),
    ):
        try:
            payload = transport(endpoint, params)
        except ResearchError:
            continue
        batch = payload.get("hits") if isinstance(payload, dict) else None
        if isinstance(batch, list):
            hits.extend(item for item in batch if isinstance(item, dict))

    query_tokens = [tok for tok in _tokenize_lower(query) if len(tok) >= 3]
    items: list[dict] = []
    seen_fp: set[str] = set()
    for hit in hits:
        if len(items) >= limit:
            break
        raw_text = hit.get("comment_text") or (
            f"{hit.get('title') or ''} {hit.get('story_text') or ''}".strip()
        )
        if not isinstance(raw_text, str) or not raw_text.strip():
            continue
        author = hit.get("author") if isinstance(hit.get("author"), str) else None
        cleaned = redact_author(scrub_pii(raw_text), author)
        if len(cleaned) < 20 or is_spam_or_ad_post(raw_text, cleaned):
            continue
        # Ensure multi-word queries actually match at least one meaningful query token
        lower_clean = cleaned.replace("İ", "i").replace("I", "ı").lower()
        if query_tokens and not any(tok in lower_clean for tok in query_tokens):
            continue
        if not matches_study_language(cleaned, language):
            continue
        fp = cleaned.casefold()
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        pub = publication_time(hit.get("created_at")) or datetime.now(UTC)
        items.append({
            "source": "hackernews",
            "published_at": pub.isoformat(),
            "language": language,
            "text": cleaned,
        })
    return {"items": items, "status": "ok" if items else "empty", "count": len(items)}


def _resolve_wiki_title_for_talk(query: str, edition: Literal["tr", "en"], fetcher=None) -> str:
    """Resolve a free-text topic to the closest Wikipedia article title for its Talk / Tartışma page."""
    endpoint = f"https://{edition}.wikipedia.org/w/api.php"
    transport = fetcher or (lambda ep, prm: fetch_json(ep, prm, user_agent=WIKI_UA))
    try:
        payload = transport(endpoint, {
            "action": "query",
            "format": "json",
            "formatversion": "2",
            "list": "search",
            "srsearch": query,
            "srnamespace": "0",
            "srlimit": "1",
            "maxlag": "5",
        })
        hits = ((payload.get("query") or {}).get("search")) if isinstance(payload, dict) else None
        if isinstance(hits, list) and hits and isinstance(hits[0], dict) and isinstance(hits[0].get("title"), str):
            return hits[0]["title"]
    except (ResearchError, OSError, ValueError, TypeError):
        pass
    return query


def collect_wikimedia_talk_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    wiki_title: str | None = None,
    max_items: int = 25,
    fetcher=None,
) -> dict:
    """Collect recent, non-boilerplate Talk / Tartışma comments for any Wikipedia article in tr or en."""
    target_title = (wiki_title or "").strip() or _resolve_wiki_title_for_talk(query, language, fetcher=fetcher)
    talk = fetch_article_talk(target_title, edition=language, max_items=max_items, fetcher=fetcher)
    raw_items = talk.get("items") or []
    items = [item for item in raw_items if matches_study_language(item.get("text", ""), language, language)]
    status = "ok" if items else (talk.get("status") if talk.get("status") != "ok" else "empty")
    return {
        "items": items,
        "status": status,
        "count": len(items),
        "talk_title": talk.get("talk_title"),
        "page_url": talk.get("page_url"),
    }


def _clean_token(term: str, query_tokens: set[str]) -> bool:
    parts = term.split()
    if any(len(part) < 3 or part.isdigit() or part.lower() in _URL_FRAGMENT_TOKENS for part in parts):
        return False
    if len(parts) == 1 and parts[0] in query_tokens:
        return False
    if len(parts) > 1 and all(part in query_tokens for part in parts):
        return False
    return "@" not in term and "://" not in term and "." not in term


def extract_bilingual_themes(
    texts: list[str],
    language: Literal["tr", "en"],
    *,
    query: str = "",
    max_clusters: int = 4,
) -> dict:
    """Extract bilingual (TR + EN) stopword-filtered themes via TF-IDF + NMF (with small-N fallback)."""
    if not texts:
        return {"method": "empty", "themes": [], "top_keywords": []}

    import numpy as np

    stops = set(combined_stop_words())
    query_tokens = {
        tok for tok in re.findall(r"(?u)\b[^\W\d_]{2,}\b", query.replace("İ", "i").replace("I", "ı").lower())
        if len(tok) >= 3
    }
    normalized_texts = [t.replace("İ", "i").replace("I", "ı").lower() for t in texts]

    doc_freq: Counter[str] = Counter()
    for text in normalized_texts:
        tokens = {
            tok for tok in re.findall(r"(?u)\b[^\W\d_]{3,}\b", text)
            if tok not in stops and tok not in query_tokens and not tok.isdigit()
        }
        doc_freq.update(tokens)

    min_doc_support = 2 if len(texts) >= 4 else 1
    top_keywords = [
        {"term": term, "doc_count": count}
        for term, count in doc_freq.most_common(24)
        if count >= min_doc_support
    ][:12]

    if len(texts) < 2:
        themes = []
        if top_keywords:
            themes.append({
                "id": "theme-1",
                "label": ", ".join(item["term"] for item in top_keywords[:3]),
                "size": len(texts),
                "share_percent": 100.0,
                "keywords": [item["term"] for item in top_keywords[:5]],
            })
        return {"method": "keyword_summary", "themes": themes, "top_keywords": top_keywords}

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            matrix, vocabulary = fit_tfidf(normalized_texts, max_features=2500, ngram_range=(1, 2), bilingual=True)
    except ValueError:
        return {"method": "keyword_summary", "themes": [], "top_keywords": top_keywords}

    vocab_list = [str(term) for term in vocabulary]
    n_docs, n_terms = matrix.shape
    if n_docs >= 6 and n_terms >= 4:
        k = min(max_clusters, max(2, n_docs // 4))
        k = min(k, n_docs - 1, n_terms)
        if k >= 2:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    labels, weights, _ = fit_nmf(matrix, k)
                themes = []
                for cluster_idx in range(k):
                    mask = labels == cluster_idx
                    size = int(mask.sum())
                    if size == 0:
                        continue
                    support = np.asarray((matrix[mask] > 0).sum(axis=0)).ravel()
                    cluster_weights = weights[cluster_idx]
                    min_sup = 2 if size >= 3 else 1
                    chosen: list[str] = []
                    for idx in np.argsort(-cluster_weights, kind="stable"):
                        if cluster_weights[idx] <= 0 or support[idx] < min_sup:
                            continue
                        term = vocab_list[idx]
                        if not _clean_token(term, query_tokens):
                            continue
                        if any(term in existing or existing in term for existing in chosen):
                            continue
                        chosen.append(term)
                        if len(chosen) >= 5:
                            break
                    if not chosen:
                        for idx in np.argsort(-cluster_weights, kind="stable"):
                            if cluster_weights[idx] <= 0:
                                continue
                            term = vocab_list[idx]
                            if _clean_token(term, query_tokens):
                                chosen.append(term)
                                if len(chosen) >= 4:
                                    break
                    label = " · ".join(chosen[:3]) if chosen else (
                        f"Küme {len(themes) + 1}" if language == "tr" else f"Cluster {len(themes) + 1}"
                    )
                    themes.append({
                        "id": f"theme-{len(themes) + 1}",
                        "label": label,
                        "size": size,
                        "share_percent": round(size / n_docs * 100, 1),
                        "keywords": chosen,
                    })
                themes.sort(key=lambda item: item["size"], reverse=True)
                if themes:
                    return {"method": "tfidf_nmf", "themes": themes, "top_keywords": top_keywords}
            except Exception:
                pass

    col_scores = np.asarray(matrix.sum(axis=0)).ravel()
    ranked_terms: list[str] = []
    for idx in np.argsort(-col_scores, kind="stable"):
        if col_scores[idx] <= 0:
            break
        term = vocab_list[idx]
        if _clean_token(term, query_tokens) and not any(term in existing for existing in ranked_terms):
            ranked_terms.append(term)
            if len(ranked_terms) >= 8:
                break
    themes = []
    if ranked_terms:
        themes.append({
            "id": "theme-1",
            "label": " · ".join(ranked_terms[:3]),
            "size": n_docs,
            "share_percent": 100.0,
            "keywords": ranked_terms[:6],
        })
    return {"method": "tfidf_keywords", "themes": themes, "top_keywords": top_keywords}


def _caveat_text(language: Literal["tr", "en"], sample_size: int, active_sources: list[str]) -> str:
    src_label = ", ".join(active_sources) if active_sources else ("kamuya açık kaynaklar" if language == "tr" else "public sources")
    if language == "tr":
        return (
            f"Bu analiz yalnızca kamuya açık {src_label} üzerinden toplanan N={sample_size} anonimleştirilmiş "
            "paylaşıma dayanır; genel nüfusu veya tüm platform kullanıcılarını temsil etmez. "
            "Hissiyat boyutları çok etiketlidir ve tek bir yapay duygu puanına indirgenmez."
        )
    return (
        f"This analysis reflects N={sample_size} anonymized public posts collected from {src_label}; "
        "it is not a representative sample of the general public or any platform as a whole. "
        "Hissiyat dimensions are multi-label counts rather than a single synthetic sentiment score."
    )


def collect_live_discourse(
    query: str,
    language: Literal["tr", "en"],
    sources: list[DiscourseSourceName],
    *,
    wiki_title: str | None = None,
    max_per_source: int = DEFAULT_MAX_PER_SOURCE,
    fetchers: dict | None = None,
    deadline_seconds: float = 14.0,
) -> dict:
    """Collect transient live public discourse across open platforms with separated Wikipedia Editorial Talk."""
    ordered_sources = tuple(src for src in DISCOURSE_SOURCES if src in sources)
    if not ordered_sources:
        ordered_sources = ("bluesky", "mastodon", "lemmy")
    normalized_wiki = (wiki_title or "").strip()
    cache_key = (query.casefold(), language, ordered_sources, normalized_wiki.casefold())

    if fetchers is None:
        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _DISCOURSE_CACHE.get(cache_key)
            if cached is not None and now < cached[0]:
                return {**cached[1], "cached": True}

    custom_fetchers = fetchers or {}

    def _run_source(source_name: str) -> tuple[str, dict]:
        try:
            if source_name == "bluesky":
                return source_name, collect_bluesky_posts(
                    query, language, max_items=max_per_source, fetcher=custom_fetchers.get("bluesky")
                )
            if source_name == "mastodon":
                return source_name, collect_mastodon_posts(
                    query, language, max_items=max_per_source, fetcher=custom_fetchers.get("mastodon")
                )
            if source_name == "lemmy":
                return source_name, collect_lemmy_posts(
                    query, language, max_items=max_per_source, fetcher=custom_fetchers.get("lemmy")
                )
            if source_name == "hackernews":
                return source_name, collect_hackernews_posts(
                    query, language, max_items=max_per_source, fetcher=custom_fetchers.get("hackernews")
                )
            if source_name == "wikimedia_talk":
                return source_name, collect_wikimedia_talk_posts(
                    query, language, wiki_title=normalized_wiki or None,
                    max_items=min(25, max_per_source), fetcher=custom_fetchers.get("wikimedia_talk"),
                )
            return source_name, {"items": [], "status": "error", "count": 0, "error": "unsupported_source"}
        except ResearchError as err:
            status_kind = "auth_required" if err.code in ("provider_auth_required", "provider_denied") else "error"
            return source_name, {"items": [], "status": status_kind, "count": 0, "error": err.code}
        except Exception:
            return source_name, {"items": [], "status": "error", "count": 0, "error": "provider_unavailable"}

    raw_results: dict[str, dict] = {}
    pool = ThreadPoolExecutor(max_workers=len(ordered_sources), thread_name_prefix="discourse")
    try:
        futures = {pool.submit(_run_source, src): src for src in ordered_sources}
        wait_futures(futures.keys(), timeout=max(0.05, float(deadline_seconds)))
        for fut, src in futures.items():
            if not fut.done():
                raw_results[src] = {"items": [], "status": "error", "count": 0, "error": "provider_timeout"}
                continue
            try:
                src_name, payload = fut.result(timeout=0)
                raw_results[src_name] = payload
            except Exception:
                raw_results[src] = {"items": [], "status": "error", "count": 0, "error": "provider_unavailable"}
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    public_items: list[dict] = []
    editorial_items: list[dict] = []
    seen_fp: set[str] = set()
    seen_prefix_fp: set[str] = set()
    source_counts: dict[str, int] = {src: 0 for src in ordered_sources}
    source_status: dict[str, dict] = {}
    talk_metadata: dict | None = None

    for src in ordered_sources:
        res = raw_results.get(src, {"items": [], "status": "error", "count": 0})
        status_entry = {"status": res.get("status", "empty"), "count": 0}
        if res.get("error"):
            status_entry["error"] = res["error"]
        if src == "wikimedia_talk" and res.get("page_url"):
            talk_metadata = {"talk_title": res.get("talk_title"), "page_url": res.get("page_url")}
            status_entry["talk_title"] = res.get("talk_title")
            status_entry["page_url"] = res.get("page_url")
        for item in res.get("items") or []:
            text = scrub_pii(item.get("text", ""))
            if len(text) < 15:
                continue
            fp = text.casefold()
            words = re.findall(r"(?u)\b\w{2,}\b", fp)
            prefix_fp = " ".join(words[:8]) if len(words) >= 6 else ""
            if fp in seen_fp or (prefix_fp and prefix_fp in seen_prefix_fp):
                continue
            seen_fp.add(fp)
            if prefix_fp:
                seen_prefix_fp.add(prefix_fp)
            entry = {
                "source": src,
                "published_at": item.get("published_at") or datetime.now(UTC).isoformat(),
                "language": item.get("language") or language,
                "text": text,
            }
            if src == "wikimedia_talk":
                editorial_items.append(entry)
            else:
                public_items.append(entry)
            source_counts[src] += 1
            status_entry["count"] += 1
        source_status[src] = status_entry

    public_items.sort(key=lambda item: item["published_at"], reverse=True)
    editorial_items.sort(key=lambda item: item["published_at"], reverse=True)

    # Keep Wikipedia editorial chatter separated from general public-opinion themes whenever open social/forum posts exist!
    editorial_separated = bool(public_items and editorial_items)
    analyzed_pool = public_items if public_items else editorial_items

    texts = [item["text"] for item in analyzed_pool]
    profile = hissiyat_profile(texts)
    theme_data = extract_bilingual_themes(texts, language, query=query)

    excerpts = [
        {
            "id": f"P{idx}",
            "source": item["source"],
            "published_at": item["published_at"],
            "dimensions": classify_hissiyat_dimensions(item["text"]),
            "excerpt": _shorten_excerpt(item["text"]),
        }
        for idx, item in enumerate(analyzed_pool[:MAX_EXCERPTS], 1)
    ]

    editorial_excerpts = [
        {
            "id": f"E{idx}",
            "source": "wikimedia_talk",
            "published_at": item["published_at"],
            "dimensions": classify_hissiyat_dimensions(item["text"]),
            "excerpt": _shorten_excerpt(item["text"]),
        }
        for idx, item in enumerate(editorial_items[:MAX_EDITORIAL_EXCERPTS], 1)
    ] if editorial_separated else []

    active_sources = [src for src, cnt in source_counts.items() if cnt > 0]
    analyzed_sources = [src for src in active_sources if (src != "wikimedia_talk" or not public_items)]

    result = {
        "query": query,
        "language": language,
        "sources_requested": list(ordered_sources),
        "sources_active": active_sources,
        "sample_size": len(texts),
        "editorial_count": len(editorial_items),
        "editorial_separated": editorial_separated,
        "source_counts": source_counts,
        "source_status": source_status,
        "talk_page": talk_metadata,
        "hissiyat_profile": profile,
        "theme_method": theme_data["method"],
        "themes": theme_data["themes"],
        "top_keywords": theme_data["top_keywords"],
        "excerpts": excerpts,
        "editorial_excerpts": editorial_excerpts,
        "excerpts_stripped_on_save": False,
        "caveat": _caveat_text(language, len(texts), analyzed_sources),
        "collected_at": datetime.now(UTC).isoformat(),
        "cached": False,
    }

    if fetchers is None and (len(texts) > 0 or len(editorial_items) > 0):
        with _CACHE_LOCK:
            _DISCOURSE_CACHE[cache_key] = (time.monotonic() + DISCOURSE_CACHE_TTL, result)
    return result


_EN_LEAK_LABELS_IN_TR = (
    ("Experience & Observation", "Deneyim ve Gözlem"),
    ("Need & Question", "İhtiyaç ve Soru"),
    ("Concern & Critique", "Endişe ve Eleştiri"),
    ("Positive & Support", "Olumlu ve Destek"),
    ("Neutral / News & Factual Sharing", "Nötr Haber Aktarımı"),
    ("unclassified", "sınıflandırılmamış"),
)


def _sanitize_monolingual_prose(text: str, language: Literal["tr", "en"]) -> str:
    cleaned = text
    if language == "tr":
        for en_label, tr_label in _EN_LEAK_LABELS_IN_TR:
            cleaned = re.sub(r"\(\s*['\"]?" + re.escape(en_label) + r"['\"]?\s*\)", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(re.escape(en_label), tr_label, cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split()).strip()


def _select_diverse_excerpts(excerpts: list[dict], limit: int = 18) -> list[dict]:
    """Select up to `limit` diverse, substantive excerpts across dimensions and sources for Gemini."""
    if not excerpts:
        return []
    expressive = [item for item in excerpts if item.get("dimensions")]
    factual = [item for item in excerpts if not item.get("dimensions")]
    ordered = expressive + factual
    chosen: list[dict] = []
    seen_prefixes: set[str] = set()
    for item in ordered:
        text = scrub_pii(str(item.get("excerpt") or ""))
        if len(text) < 20:
            continue
        prefix = " ".join(text.lower().split()[:5])
        if prefix in seen_prefixes:
            continue
        seen_prefixes.add(prefix)
        chosen.append({
            "source": item.get("source"),
            "excerpt": text[:240],
        })
        if len(chosen) >= limit:
            break
    return chosen


def _discourse_brief_prompt(language: Literal["tr", "en"], sample_size: int) -> str:
    if language == "tr":
        return (
            "Sen Hissiyat'ın Kamuoyu ve Söylem Araştırma Analistisin. TÜM alanları %100 doğal, akıcı ve "
            "gazetecilik/araştırma kalitesinde Türkçe yaz.\n"
            "KESİN YAZIM VE KALİTE KURALLARI:\n"
            "1. İSTATİSTİK PAPAĞANLIĞI YASAK: Üstteki grafiklerde zaten gösterilen yüzdeleri, kategori sayılarını veya "
            "platform adetlerini ASLA cümle içinde tekrarlama (örneğin ASLA '%51 nötr', '26 paylaşım', '12 gönderi', "
            "'Bluesky'da 37 paylaşım' gibi robotik veri dökümü yazma). Genel havayı en fazla yarım cümlede nitel olarak belirt.\n"
            "2. İNGİLİZCE ETİKET SIZINTISI YASAK: Türkçe metnin içine ASLA 'Need & Question', 'Positive & Support', "
            "'Concern & Critique', 'Experience', 'unclassified' gibi İngilizce terimler veya parantez içi çeviriler karıştırma.\n"
            "3. SOMUT İÇERİK SENTEZİ: Sana verilen anonim paylaşım örneklerini ve tema kümelerini dikkatle oku; insanların "
            "gerçekte HANGİ somut olayları, gündem maddelerini, tartışmaları, eleştirileri, beklentileri veya deneyimleri "
            "konuştuğunu 3–4 keskin, akıcı ve anlamlı cümlede sentezle. `dominant_themes` alanında 3–4 net konu başlığı ver.\n"
            "4. UYDURMA YASAK: Girdide yer almayan hiçbir olayı, kişiyi, tarihi, bağlantıyı (URL) veya iddiayı uydurma.\n"
            f"5. ÖRNEKLEM NOTU: Örneklem büyüklüğünü (N={sample_size} paylaşım) ve genel nüfusu temsil etmediği uyarısını "
            "YALNIZCA `caveat` alanına tek bir sade cümle olarak yaz; `summary` paragrafını bununla boğma.\n"
            "YALNIZCA bu şemaya uygun geçerli JSON döndür:\n"
            "{\n"
            '  "headline": "Söylemin ana eksenini özetleyen çarpıcı, doğal 1 cümlelik başlık",\n'
            '  "summary": "İnsanların gerçekte hangi somut konuları, tartışmaları ve tepkileri konuştuğunu anlatan 3-4 cümlelik nitel sentez (sayı/yüzde dökümü olmadan)",\n'
            '  "dominant_themes": ["Somut gündem/tartışma başlığı 1", "Somut gündem/tartışma başlığı 2", "Somut gündem/tartışma başlığı 3"],\n'
            '  "caveat": "1 cümlelik örneklem büyüklüğü (N) ve temsil edicilik sınırı notu"\n'
            "}"
        )
    return (
        "You are Hissiyat's Public Discourse Research Analyst. Write ALL fields strictly in natural, fluent, "
        "journalistic English.\n"
        "STRICT WRITING & QUALITY RULES:\n"
        "1. NO METRIC RECITATION: NEVER recite percentages, category post counts, or per-platform counts that are "
        "already displayed in the UI bars above (e.g., NEVER write '51% neutral', '12 posts in Need & Question', "
        "or '37 Bluesky posts'). At most characterize the overall mood qualitatively in half a clause.\n"
        "2. NO FOREIGN UI LABELS: Write 100% clean English without raw internal field names or Turkish labels.\n"
        "3. CONCRETE CONTENT SYNTHESIS: Read the supplied anonymized post excerpts and theme clusters closely, and "
        "synthesize WHAT concrete events, debates, everyday reactions, criticisms, or expectations people are actually "
        "discussing in 3–4 sharp, human-readable sentences, plus 3–4 crisp topic takeaways in `dominant_themes`.\n"
        "4. ZERO HALLUCINATION: Never invent events, people, dates, URLs, or claims absent from the supplied posts.\n"
        f"5. SAMPLE CAVEAT PLACEMENT: Keep the 1-sentence sample-size (N={sample_size} posts) and non-representativeness "
        "note strictly inside `caveat`, never cluttering `summary`.\n"
        "Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "headline": "Crisp 1-sentence editorial takeaway capturing what the discourse centers on",\n'
        '  "summary": "3-4 concrete, journalistic sentences explaining the real topics, debates, and reactions in the posts (without reciting bar-chart percentages)",\n'
        '  "dominant_themes": ["Concrete topic/debate takeaway 1", "Concrete topic/debate takeaway 2", "Concrete topic/debate takeaway 3"],\n'
        '  "caveat": "1-sentence sample size (N) and non-representativeness caveat"\n'
        "}"
    )


def generate_discourse_brief(
    run: dict,
    language: Literal["tr", "en"],
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
) -> dict:
    """Optional Gemini synthesis over anonymized live-discourse aggregates (reuses hardened Gemini cascade)."""
    started = time.perf_counter()
    lang: Literal["tr", "en"] = "tr" if language == "tr" else "en"
    raw_result = run.get("result") or {}
    raw_data = raw_result.get("data") or {}
    data = (raw_data.get("discourse") or {}) if raw_result.get("kind") == "unified_360" else raw_data
    sample_size = int(data.get("sample_size") or 0)
    base = {
        "mode": "discourse_brief",
        "language": lang,
        "sample_size": sample_size,
        "sources_active": data.get("sources_active") or [],
    }

    def _timing(llm_ms: int = 0) -> dict:
        return {"llm_ms": llm_ms, "total_ms": max(0, int(round((time.perf_counter() - started) * 1000)))}

    if provider_error is not None:
        model_name = getattr(provider, "model", None)
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": model_name,
            "ai_error": provider_error.public(model=model_name),
            "brief": None,
            "timing_ms": _timing(),
        }

    if provider is None:
        return {
            **base,
            "ai_status": "key_missing",
            "model_used": None,
            "ai_error": None,
            "brief": None,
            "timing_ms": _timing(),
        }

    if sample_size < 2:
        return {
            **base,
            "ai_status": "insufficient_sample",
            "model_used": provider.model,
            "ai_error": None,
            "brief": None,
            "timing_ms": _timing(),
        }

    llm_input = {
        "topic": str(data.get("query") or "")[:120],
        "study_language": data.get("language") or lang,
        "sample_size": sample_size,
        "theme_clusters": [
            {
                "label": str(t.get("label") or "")[:80],
                "keywords": (t.get("keywords") or [])[:5],
            }
            for t in (data.get("themes") or [])[:4]
        ],
        "top_keywords": [item.get("term") for item in (data.get("top_keywords") or [])[:12] if item.get("term")],
        "representative_posts": _select_diverse_excerpts(data.get("excerpts") or [], limit=18),
    }

    llm_start = time.perf_counter()
    try:
        raw = provider.analyze(_discourse_brief_prompt(lang, sample_size), llm_input)
        llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
    except AnalystError as error:
        llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": provider.model,
            "ai_error": error.public(model=provider.model),
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }
    except Exception as error:
        llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
        secret = provider._secret() if hasattr(provider, "_secret") else None
        fallback = AnalystError("gemini_unavailable", 502, detail=sanitize_detail(f"{type(error).__name__}: {error}", secret))
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": provider.model,
            "ai_error": fallback.public(model=provider.model),
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }

    headline = _sanitize_monolingual_prose(scrub_pii(str(raw.get("headline") or "")), lang)[:240]
    summary = _sanitize_monolingual_prose(scrub_pii(str(raw.get("summary") or "")), lang)[:1200]
    dominant = [
        _sanitize_monolingual_prose(scrub_pii(str(item)), lang)[:160]
        for item in (raw.get("dominant_themes") or [])
        if isinstance(item, str) and item.strip()
    ][:5]
    caveat = _sanitize_monolingual_prose(scrub_pii(str(raw.get("caveat") or "")), lang)[:400] or data.get("caveat", "")

    if not summary:
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": provider.model,
            "ai_error": {"code": "gemini_invalid_output", "http_status": 200, "detail": "Empty discourse summary.", "model": provider.model},
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }

    return {
        **base,
        "ai_status": "verified",
        "model_used": provider.model,
        "ai_error": None,
        "brief": {
            "headline": headline or (f"{data.get('query', '')} — Söylem Özeti" if lang == "tr" else f"{data.get('query', '')} — Discourse Brief"),
            "summary": summary,
            "dominant_themes": dominant,
            "caveat": caveat,
        },
        "timing_ms": _timing(llm_ms),
    }
