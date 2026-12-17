"""Monthly Pulse & Rewind Studio Engine (Gündem Nabzı — Milestone 10).

Powers:
  - GET  /api/v1/local/workspace/pulse         (fast, zero-GPU top-read topics + sparklines + Wrapped stats)
  - POST /api/v1/local/workspace/pulse/explain (on-demand evidence-gated "Why did interest spike?" + verified Ripple concepts)
  - POST /api/v1/local/workspace/pulse/stream  (on-demand RAM-only Human-Only Discourse stream, <= 16 GPU segments)

Strict invariants:
  - Raw social posts stay strictly in RAM (15-min TTL cache, NEVER persisted to PostgreSQL or exports).
  - All "Why did interest spike?" and "Ripple / connected concepts" claims are grounded in dated
    open-source evidence [E1..En] and real measured Wikimedia Pageviews curves with honest non-causation caveats.
  - Zero runtime locale/ICU drift: deterministic TR/EN labels for all regions, periods, and categories.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
import math
import re
from statistics import median
import threading
import time
from typing import Literal
import unicodedata
from urllib.parse import quote, urlencode

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.core.event_analyst import AnalystError, EventAnalystProvider, sanitize_detail
from app.core.event_context import fetch_google_news_rss
from app.core.expression_signals import is_pure_emotional_indecision
from app.core.hybrid_nlp import NlpEngineRequest, release_cuda_cache
from app.core.live_discourse import (
    _sanitize_monolingual_prose,
    collect_live_discourse,
    contains_profanity_or_vulgarity,
    score_excerpt_quality,
)
from app.core.pii_scrub import scrub_pii
from app.core.topic_model import combined_stop_words
from app.core.wiki_pageviews import ANALYTICS, read_json
from app.trends_preview import run_live_trends_graph

PulseRegion = Literal["global", "TR", "US", "GB", "DE", "FR"]
PulseCategoryId = Literal[
    "tech_ai",
    "culture_media",
    "world_news",
    "sports",
    "economy_science",
    "people_society",
]

PULSE_CACHE_TTL_SECONDS = 15 * 60
ANNUAL_BRIEF_CACHE_TTL_SECONDS = 30 * 60
COMPLETED_MONTH_CACHE_TTL_SECONDS = 24 * 60 * 60
CURRENT_MONTH_CACHE_TTL_SECONDS = 30 * 60
ANNUAL_TRENDS_CACHE_TTL_SECONDS = 60 * 60
PULSE_CACHE_MAX_ENTRIES = 128
PULSE_TOP_LIMIT = 10
PULSE_STREAM_NEURAL_CAP = 12
PULSE_STREAM_BATCH_SIZE = 8
PULSE_STREAM_EXCERPT_LIMIT = 5

REGION_CONFIG: dict[PulseRegion, dict[str, str]] = {
    "global": {
        "edition": "en",
        "geo": "worldwide",
        "news_lang": "en",
        "label_tr": "Dünya Geneli",
        "label_en": "Worldwide",
        "wiki_label_tr": "İngilizce Vikipedi (Küresel)",
        "wiki_label_en": "English Wikipedia (Global)",
    },
    "TR": {
        "edition": "tr",
        "geo": "TR",
        "news_lang": "tr",
        "label_tr": "Türkiye",
        "label_en": "Turkey",
        "wiki_label_tr": "Türkçe Vikipedi",
        "wiki_label_en": "Turkish Wikipedia",
    },
    "US": {
        "edition": "en",
        "geo": "US",
        "news_lang": "en",
        "label_tr": "ABD",
        "label_en": "United States",
        "wiki_label_tr": "İngilizce Vikipedi · ABD Odağı",
        "wiki_label_en": "English Wikipedia · US Scope",
    },
    "GB": {
        "edition": "en",
        "geo": "GB",
        "news_lang": "en",
        "label_tr": "Birleşik Krallık",
        "label_en": "United Kingdom",
        "wiki_label_tr": "İngilizce Vikipedi · BK Odağı",
        "wiki_label_en": "English Wikipedia · UK Scope",
    },
    "DE": {
        "edition": "de",
        "geo": "DE",
        "news_lang": "en",
        "label_tr": "Almanya",
        "label_en": "Germany",
        "wiki_label_tr": "Almanca Vikipedi",
        "wiki_label_en": "German Wikipedia",
    },
    "FR": {
        "edition": "fr",
        "geo": "FR",
        "news_lang": "en",
        "label_tr": "Fransa",
        "label_en": "France",
        "wiki_label_tr": "Fransızca Vikipedi",
        "wiki_label_en": "French Wikipedia",
    },
}

CATEGORY_META: dict[PulseCategoryId, dict[str, str]] = {
    "tech_ai": {"label_tr": "Teknoloji & AI", "label_en": "Tech & AI", "color": "#6366F1"},
    "culture_media": {"label_tr": "Kültür & Medya", "label_en": "Culture & Media", "color": "#EC4899"},
    "world_news": {"label_tr": "Dünya & Gündem", "label_en": "World & News", "color": "#10B981"},
    "sports": {"label_tr": "Spor", "label_en": "Sports", "color": "#FB7185"},
    "economy_science": {"label_tr": "Ekonomi & Bilim", "label_en": "Economy & Science", "color": "#F59E0B"},
    "people_society": {"label_tr": "İnsan & Toplum", "label_en": "People & Society", "color": "#38BDF8"},
}

MONTH_NAMES_TR: tuple[str, ...] = (
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)
MONTH_NAMES_EN: tuple[str, ...] = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
SHORT_MONTH_NAMES_TR: tuple[str, ...] = (
    "", "Oca", "Şub", "Mar", "Nis", "May", "Haz",
    "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara",
)
SHORT_MONTH_NAMES_EN: tuple[str, ...] = (
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

_NOISE_NAMESPACE_PREFIXES: tuple[str, ...] = (
    "special:", "özel:", "spezial:", "spécial:",
    "portal:", "portail:", "wikipedia:", "vikipedi:", "wikipédia:",
    "file:", "dosya:", "datei:", "fichier:", "image:",
    "category:", "kategori:", "kategorie:", "catégorie:",
    "help:", "yardım:", "hilfe:", "aide:",
    "template:", "şablon:", "vorlage:", "modèle:",
    "talk:", "tartışma:", "diskussion:", "discussion:",
    "user:", "kullanıcı:", "benutzer:", "utilisateur:",
    "module:", "modül:", "mediawiki:", "draft:", "timedtext:",
)

_NOISE_EXACT_TITLES: frozenset[str] = frozenset({
    "-", "main_page", "main page", "ana_sayfa", "ana sayfa", "anasayfa",
    "hauptseite", "accueil", "accueil_principal", "accueil principal",
    "wikipédia:accueil_principal", "wikipédia", "wikipedie",
    "search", "ara", "suche", "recherche", "index", "cookie", "undefined", "null", "404", "http",
    "youtube", "google", "facebook", "instagram", "twitter", "x", "tiktok", "whatsapp", "reddit",
    "wikipedia", "vikipedi", "wikimedia", "amazon", "netflix", "spotify", "yahoo", "bing", "gmail",
    "pornhub", "xvideos", "xnxx", "xxx", "xhamster", "redtube", "youporn", "chaturbate", "spankbang",
    "eporner", "stripchat", "sex", "porno", "pornography", "onlyfans", "brazzers",
    # Top-level Wikipedia portal / encyclopedia root concepts prone to automated crawler spikes
    "bilim", "sanat", "teknoloji", "coğrafya", "tarih", "felsefe", "toplum", "edebiyat", "müzik",
    "spor", "din", "siyaset", "ekonomi", "matematik", "fizik", "kimya", "biyoloji",
    "science", "art", "technology", "geography", "history", "philosophy", "society", "literature",
    "music", "sport", "sports", "religion", "politics", "economy", "mathematics", "physics",
    "chemistry", "biology",
    # Evergreen countries & capitals
    "united_states", "united states", "türkiye", "turkey", "istanbul", "ıstanbul", "i̇stanbul", "ankara", "izmir", "ızmir",
    "germany", "deutschland", "france", "united_kingdom", "united kingdom", "london", "paris", "berlin",
    "world_war_ii", "world_war_i", "ii._dünya_savaşı", "i._dünya_savaşı", "bible", "quran",
    "cleopatra", "jesus", "muhammad", "albert_einstein", "mustafa_kemal_atatürk",
    "list_of_highest-grossing_films", "list_of_most-viewed_youtube_videos",
    "list_of_countries_by_population", "periodic_table", "alphabet",
    # Known Wikimedia pageview bot/server artifacts
    "wiki.phtml", "index.php", "neatsville,_kentucky", "neatsville, kentucky",
})

_NOISE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?:deaths_in_|list_of_.*deaths|\d{4}_ölümleri|nekrolog_\d{4}|décès_en_)", re.IGNORECASE),
    re.compile(r"^(?:january|february|march|april|may|june|july|august|september|october|november|december)_\d{1,2}$", re.IGNORECASE),
    re.compile(r"^\d{1,2}_(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık|januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)$", re.IGNORECASE),
    re.compile(r"^\d{4}$"),
    re.compile(r"\b(?:porn|pornhub|xvideos|xnxx|xxx|xhamster|redtube|youporn|chaturbate|spankbang|hentai|brazzers|onlyfans|sex_position)\b", re.IGNORECASE),
    re.compile(r"^(?:list_of_|liste_der_|liste_de_|türkiye'deki_|türkiye_iller)", re.IGNORECASE),
    re.compile(r"(?:_listesi|_ölümleri)$", re.IGNORECASE),
    re.compile(r"\.(?:phtml|php|html|htm|aspx|jsp|cgi|js|css|ico|xml|json|txt)$", re.IGNORECASE),
)

_NSFW_ADULT_RE = re.compile(
    r"(?:^|[^a-zçğıöşü0-9])(?:"
    r"porno\w*|pornograf\w*|porn\w*|erotik\w*|erotic\w*|"
    r"seks(?:\s+film\w*)?|sex\s+(?:film|tape|video|industry|worker)\w*|"
    r"cinsel\s+ili[şs]ki\w*|cinsel\s+tatmin\w*|sans[üu]rs[üu]z\s+cinsel\w*|"
    r"fuhu[şs]\w*|prostitut\w*|escort\w*|onlyfans\w*|hentai\w*|nsfw|"
    r"mast[üu]rbasyon\w*|masturbat\w*|playboy|fetish\w*|bdsm|xxx|"
    r"adult\s+(?:film|video|movie|entertainment)\w*|strip\s+club\w*|nudity|nude|"
    r"xhamster\w*|redtube\w*|youporn\w*|chaturbate\w*|spankbang\w*|xvideos\w*|xnxx\w*|brazzers\w*"
    r")(?=$|[^a-zçğıöşü0-9])",
    re.IGNORECASE | re.UNICODE,
)

_CATEGORY_KEYWORDS: tuple[tuple[PulseCategoryId, tuple[str, ...]], ...] = (
    ("tech_ai", (
        "artificial intelligence", "chatbot", "language model", "software", "operating system",
        "video game", "console", "nvidia", "openai", "anthropic", "deepmind", "apple", "microsoft",
        "smartphone", "robot", "yapay zekâ", "yapay zeka", "yazılım", "teknoloji", "oyun", "bilgisayar",
        "künstliche intelligenz", "intelligence artificielle", "llm", "coding", "app", "gpu", "semiconductor",
    )),
    ("sports", (
        "football", "soccer", "basketball", "tennis", "formula one", "formula 1", "grand prix",
        "olympic", "championship", "league", "athlete", "cricketer", "boxer", "wrestler", "racing driver",
        "futbol", "futbolcu", "basketbol", "voleybol", "tenis", "şampiyona", "lig", "süper lig", "milli takım",
        "galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor", "fußball", "sportler", "joueur", "match",
    )),
    ("world_news", (
        "president", "prime minister", "politician", "senator", "governor", "mayor", "election",
        "parliament", "government", "minister", "war", "conflict", "treaty", "summit", "united nations",
        "earthquake", "hurricane", "storm", "geopolitics", "diplomat",
        "siyasetçi", "milletvekili", "belediye", "cumhurbaşkanı", "başbakan", "bakan", "bakanı",
        "tbmm", "seçim", "seçimleri", "hükümet", "savaş", "zirve", "deprem", "afet", "g20",
        "politiker", "homme politique", "président", "gouvernement", "cop31",
    )),
    ("culture_media", (
        "film", "movie", "television", "series", "season", "actor", "actress", "singer", "musician",
        "album", "song", "band", "rapper", "director", "anime", "manga", "novel", "book", "awards",
        "part 1", "part 2", "part one", "part two", "epic", "trilogy", "sequel", "box office",
        "ramayana", "bollywood", "hollywood", "animated", "soundtrack", "comedy", "drama", "thriller",
        "documentary", "cinema", "sitcom", "oscars", "grammy", "emmy",
        "dizi", "sinema", "oyuncu", "şarkıcı", "müzisyen", "albüm", "sanatçı", "yönetmen", "roman",
        "schauspieler", "sänger", "acteur", "chanteur", "streaming", "netflix", "hbo", "disney", "marvel",
    )),
    ("economy_science", (
        "cryptocurrency", "bitcoin", "bank", "inflation", "economy", "stock", "market", "company",
        "billionaire", "space", "nasa", "planet", "asteroid", "physics", "biology", "medicine", "vaccine",
        "ekonomi", "enflasyon", "borsa", "banka", "kripto", "bilim", "uzay", "tıp", "hastalık", "fizik",
        "wirtschaft", "wissenschaft", "économie", "science", "gold", "altın", "climate", "iklim",
    )),
)

_CACHE_LOCK = threading.Lock()
_PULSE_BOARD_CACHE: dict[tuple[str, str, str], tuple[float, dict]] = {}
_PULSE_EXPLAIN_CACHE: dict[tuple[str, str, str, str, str], tuple[float, dict]] = {}
_PULSE_STREAM_CACHE: dict[tuple[str, str, str, str], tuple[float, dict]] = {}
_TRANSLATE_EXCERPT_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
_MONTHLY_TOP_RAW_CACHE: dict[tuple[str, str], tuple[float, list[tuple[str, int]]]] = {}
_ANNUAL_TRENDS_CACHE: dict[tuple[str, str, tuple[str, ...]], tuple[float, dict]] = {}
_PULSE_ANNUAL_BRIEF_CACHE: dict[tuple[str, str, str], tuple[float, dict]] = {}

# Generic biography professions, major countries/capitals, and meta pages excluded from Ripple concepts
# so "Zincirleme İlgi" highlights meaningful event/domain concepts instead of "Avukat" or "Ankara".
_GENERIC_RIPPLE_ENTITIES: frozenset[str] = frozenset({
    # Turkish professions & generic roles
    "avukat", "siyasetçi", "politikacı", "oyuncu", "şarkıcı", "müzisyen", "futbolcu", "yazar",
    "gazeteci", "yönetmen", "senarist", "yapımcı", "iş insanı", "akademisyen", "doktor", "mühendis",
    "hukukçu", "milletvekili", "bakan", "başbakan", "cumhurbaşkanı", "sanatçı", "sporcu", "teknik direktör",
    # English professions & generic roles
    "lawyer", "attorney", "politician", "actor", "actress", "singer", "musician", "footballer",
    "soccer player", "writer", "author", "journalist", "director", "producer", "businessman",
    "entrepreneur", "celebrity", "artist", "athlete", "judge", "senator", "minister", "president",
    "prime minister", "member of parliament", "screenwriter", "comedian", "model",
    # Generic countries, capitals, mega-cities & continents
    "türkiye", "turkey", "ankara", "istanbul", "izmir", "bursa", "adana", "konya",
    "united states", "united states of america", "usa", "united kingdom", "uk", "britain", "england",
    "london", "new york", "new york city", "los angeles", "chicago", "washington", "washington, d.c.",
    "california", "texas", "paris", "berlin", "germany", "france", "italy", "spain", "russia", "china",
    "india", "japan", "canada", "australia", "brazil", "europe", "asia", "africa", "north america",
    "south america", "middle east", "world", "earth",
    # Generic languages & encyclopedia meta terms
    "türkçe", "ingilizce", "almanca", "fransızca", "arapça", "ispanyolca",
    "turkish language", "english language", "german language", "french language",
    "turkish people", "american people", "british people", "biography", "history", "wikipedia", "vikipedi",
})

_PERIOD_RE = re.compile(r"^(?:last30|20\d{2}-(?:0[1-9]|1[0-2])|year-20\d{2})$")
_ANNUAL_PERIOD_RE = re.compile(r"^year-(20\d{2})$")
_ENTITY_PHRASE_RE = re.compile(
    r"\b([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ0-9&'-]{1,28}(?:\s+[A-ZÇĞİÖŞÜ0-9][a-zçğıöşüA-ZÇĞİÖŞÜ0-9&'-]{1,28}){0,2})\b"
)
_CITE_RE = re.compile(r"\[E(\d+)\]")


def clear_pulse_caches() -> None:
    with _CACHE_LOCK:
        _PULSE_BOARD_CACHE.clear()
        _PULSE_EXPLAIN_CACHE.clear()
        _PULSE_STREAM_CACHE.clear()
        _TRANSLATE_EXCERPT_CACHE.clear()
        _MONTHLY_TOP_RAW_CACHE.clear()
        _ANNUAL_TRENDS_CACHE.clear()
        _PULSE_ANNUAL_BRIEF_CACHE.clear()


def _ttl_put_custom(cache: dict, key: tuple, payload, ttl_seconds: int) -> None:
    now = time.monotonic()
    with _CACHE_LOCK:
        if len(cache) >= PULSE_CACHE_MAX_ENTRIES * 2:
            expired = [k for k, (exp, _) in cache.items() if now >= exp]
            for k in expired:
                cache.pop(k, None)
            if len(cache) >= PULSE_CACHE_MAX_ENTRIES * 2:
                oldest = min(cache.items(), key=lambda pair: pair[1][0])[0]
                cache.pop(oldest, None)
        cache[key] = (now + ttl_seconds, payload)


def _ttl_get(cache: dict, key: tuple) -> dict | None:
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = cache.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if now >= expires_at:
            cache.pop(key, None)
            return None
        return payload


def _ttl_put(cache: dict, key: tuple, payload: dict) -> None:
    now = time.monotonic()
    with _CACHE_LOCK:
        if len(cache) >= PULSE_CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in cache.items() if now >= exp]
            for k in expired:
                cache.pop(k, None)
            if len(cache) >= PULSE_CACHE_MAX_ENTRIES:
                oldest = min(cache.items(), key=lambda pair: pair[1][0])[0]
                cache.pop(oldest, None)
        cache[key] = (now + PULSE_CACHE_TTL_SECONDS, payload)


def _norm_key(text: str) -> str:
    return " ".join(
        unicodedata.normalize("NFC", text).replace("_", " ").replace("İ", "i").replace("I", "ı").lower().split()
    )


_ABBREV_END_RE = re.compile(r"(?:\b(?:d|jr|sr|dr|st|mr|mrs|ms|prof|vs|vb|ö|m\.ö|m\.s)\.|,\s*jr\.)$", re.IGNORECASE)


def _trim_clean(text: str, max_chars: int = 220) -> str:
    """Trim text cleanly at a sentence or word boundary — NEVER cuts mid-word or at abbreviations like (d. / Jr."""
    cleaned = " ".join(str(text or "").split()).strip()
    if not cleaned:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned
    window = cleaned[:max_chars]
    min_sentence_pos = int(max_chars * 0.45)
    best_end = -1
    for punct in (". ", "! ", "? "):
        search_to = len(window)
        while search_to > min_sentence_pos:
            pos = window.rfind(punct, 0, search_to)
            if pos < min_sentence_pos:
                break
            candidate = window[: pos + 1].strip()
            if not _ABBREV_END_RE.search(candidate):
                if pos + 1 > best_end:
                    best_end = pos + 1
                break
            search_to = pos
    if best_end > 0:
        return window[:best_end].strip()
    if window[-1] in ".!?" and not _ABBREV_END_RE.search(window):
        return window.strip()
    word_cut = window.rsplit(" ", 1)[0].strip()
    if not word_cut:
        word_cut = window
    return word_cut.rstrip(" ,;:-–—(") + "…"


def _normalize_punctuation(text: str) -> str:
    """Clean accidental double punctuation (e.g. ',,', '..' when not ellipsis, stray spaces before commas)."""
    cleaned = " ".join(str(text or "").split()).strip()
    if not cleaned:
        return ""
    cleaned = re.sub(r",{2,}", ",", cleaned)
    cleaned = re.sub(r";{2,}", ";", cleaned)
    cleaned = re.sub(r"(?<!\.)\.\.(?!\.)", ".", cleaned)
    cleaned = re.sub(r"\s+([,.;!?])", r"\1", cleaned)
    cleaned = re.sub(r"([,;:])\s*[.,;]+", r"\1", cleaned)
    return cleaned.strip()


def is_nsfw_or_adult_article(title: str, description: str = "") -> bool:
    """Unconditional multilingual (TR/EN/DE/FR) NSFW & adult-content shield for titles and extracts."""
    combined = f"{title or ''} {description or ''}".replace("_", " ")
    if not combined.strip():
        return False
    norm = unicodedata.normalize("NFC", combined).replace("İ", "i").replace("I", "ı").lower()
    norm_en = unicodedata.normalize("NFC", combined).lower()
    return bool(_NSFW_ADULT_RE.search(norm) or _NSFW_ADULT_RE.search(norm_en))


def is_noise_wiki_article(raw_title: str) -> bool:
    """Return True if a Wikimedia Top article is boilerplate, namespace, calendar date, adult, or bot noise."""
    if not isinstance(raw_title, str):
        return True
    cleaned = unicodedata.normalize("NFC", raw_title).strip()
    if not cleaned or len(cleaned) < 2 or len(cleaned) > 140:
        return True
    if is_nsfw_or_adult_article(cleaned):
        return True
    lower_under = cleaned.replace(" ", "_").replace("İ", "i").replace("I", "ı").lower()
    lower_under_en = cleaned.replace(" ", "_").lower()
    lower_space = " ".join(lower_under.replace("_", " ").split())
    lower_space_en = " ".join(lower_under_en.replace("_", " ").split())
    if any(lower_under.startswith(prefix) or lower_under_en.startswith(prefix) for prefix in _NOISE_NAMESPACE_PREFIXES):
        return True
    if (
        lower_under in _NOISE_EXACT_TITLES
        or lower_under_en in _NOISE_EXACT_TITLES
        or lower_space in _NOISE_EXACT_TITLES
        or lower_space_en in _NOISE_EXACT_TITLES
    ):
        return True
    for pat in _NOISE_PATTERNS:
        if pat.search(lower_under):
            return True
    return False


def classify_pulse_category(title: str, extract: str = "", description: str = "") -> PulseCategoryId:
    hay = _norm_key(f"{title} {description} {extract}")
    for cat_id, keywords in _CATEGORY_KEYWORDS:
        for kw in keywords:
            if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", hay):
                return cat_id
    return "people_society"


def available_pulse_periods(today: date | None = None) -> list[dict]:
    """Return rolling last30 + last 3 completed months + current/previous annual Year in Review options."""
    ref = today or (datetime.now(UTC).date() - timedelta(days=2))
    periods: list[dict] = [
        {"id": "last30", "granularity": "monthly", "label_tr": "Son 30 Gün", "label_en": "Last 30 Days"},
    ]
    year, month = ref.year, ref.month
    for _ in range(3):
        month -= 1
        if month == 0:
            month = 12
            year -= 1
        pid = f"{year:04d}-{month:02d}"
        periods.append({
            "id": pid,
            "granularity": "monthly",
            "label_tr": f"{MONTH_NAMES_TR[month]} {year}",
            "label_en": f"{MONTH_NAMES_EN[month]} {year}",
        })
    periods.append({
        "id": f"year-{ref.year}",
        "granularity": "yearly",
        "label_tr": f"{ref.year} Yıllık Özet",
        "label_en": f"Year {ref.year}",
    })
    periods.append({
        "id": f"year-{ref.year - 1}",
        "granularity": "yearly",
        "label_tr": f"{ref.year - 1} Yılı",
        "label_en": f"Year {ref.year - 1}",
    })
    return periods


def resolve_period_bounds(period: str, today: date | None = None) -> tuple[str, str, str, str]:
    """Return (start_iso, end_iso, label_tr, label_en) for 'last30', 'YYYY-MM', or 'year-YYYY'."""
    if not _PERIOD_RE.fullmatch(period):
        raise ValueError("invalid_period")
    latest = today or (datetime.now(UTC).date() - timedelta(days=2))
    if period == "last30":
        start_d = latest - timedelta(days=29)
        return start_d.isoformat(), latest.isoformat(), "Son 30 Gün", "Last 30 Days"
    annual_match = _ANNUAL_PERIOD_RE.fullmatch(period)
    if annual_match:
        year = int(annual_match.group(1))
        if year < 2024 or year > latest.year:
            raise ValueError("invalid_period")
        start_d = date(year, 1, 1)
        end_d = min(latest, date(year, 12, 31))
        label_tr = f"{year} Yıllık Özet" if year == latest.year else f"{year} Yılı"
        label_en = f"Year {year}"
        return start_d.isoformat(), end_d.isoformat(), label_tr, label_en
    year = int(period[:4])
    month = int(period[5:7])
    start_d = date(year, month, 1)
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    end_d = min(latest, next_month - timedelta(days=1))
    if end_d < start_d:
        raise ValueError("invalid_period")
    return (
        start_d.isoformat(),
        end_d.isoformat(),
        f"{MONTH_NAMES_TR[month]} {year}",
        f"{MONTH_NAMES_EN[month]} {year}",
    )


def _downsample_sparkline(values: list[int | float], target_len: int = 14) -> list[int]:
    if not values:
        return []
    if len(values) <= target_len:
        return [int(round(v)) for v in values]
    out: list[int] = []
    step = (len(values) - 1) / (target_len - 1)
    for i in range(target_len):
        idx = int(round(i * step))
        out.append(int(round(values[min(idx, len(values) - 1)])))
    return out


def _fetch_month_top_articles(
    edition: str,
    year: int,
    month: int,
    latest_date: date,
    *,
    json_reader=None,
) -> list[tuple[str, int]]:
    """Fetch and cache top filtered Wikimedia articles for one calendar month (up to 150 items).

    - Completed past months use `/all-days` and are cached in RAM for 24 hours.
    - The current in-progress month samples up to 3 completed days scaled to month-to-date and
      is cached in RAM for 30 minutes (since `/all-days` returns 404 before a month finishes).
    """
    reader = json_reader or read_json
    month_key = f"{year:04d}-{month:02d}"
    cache_key = (edition, month_key)
    cached = _ttl_get(_MONTHLY_TOP_RAW_CACHE, cache_key)
    if cached is not None:
        return list(cached)

    base = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{edition}.wikipedia/all-access"
    is_current_month = (year, month) >= (latest_date.year, latest_date.month)

    def _pull(url: str) -> list[dict]:
        try:
            payload = reader(url)
            items = payload.get("items") if isinstance(payload, dict) else None
            if isinstance(items, list) and items and isinstance(items[0], dict):
                articles = items[0].get("articles")
                if isinstance(articles, list):
                    return articles
        except Exception:
            pass
        return []

    totals: dict[str, float] = {}
    if not is_current_month:
        articles = _pull(f"{base}/{year:04d}/{month:02d}/all-days")
        for entry in articles:
            if not isinstance(entry, dict):
                continue
            raw_art = entry.get("article")
            views = entry.get("views")
            if not isinstance(raw_art, str) or not isinstance(views, int) or views <= 0:
                continue
            if is_noise_wiki_article(raw_art):
                continue
            display = unicodedata.normalize("NFC", raw_art.replace("_", " ")).strip()
            totals[display] = totals.get(display, 0.0) + float(views)
        ttl_seconds = COMPLETED_MONTH_CACHE_TTL_SECONDS
    else:
        last_day = max(1, latest_date.day)
        sample_days = sorted({1, max(1, last_day // 2), last_day})
        urls = [f"{base}/{year:04d}/{month:02d}/{d:02d}" for d in sample_days]
        if len(urls) == 1:
            batches = [_pull(urls[0])]
        else:
            pool = ThreadPoolExecutor(max_workers=min(3, len(urls)), thread_name_prefix="pulse-cur-mo")
            try:
                futs = [pool.submit(_pull, u) for u in urls]
                wait_futures(futs, timeout=7.0)
                batches = [f.result(timeout=0) if f.done() else [] for f in futs]
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
        good_batches = [b for b in batches if b]
        scale = last_day / max(1, len(good_batches))
        for articles in good_batches:
            for entry in articles:
                if not isinstance(entry, dict):
                    continue
                raw_art = entry.get("article")
                views = entry.get("views")
                if not isinstance(raw_art, str) or not isinstance(views, int) or views <= 0:
                    continue
                if is_noise_wiki_article(raw_art):
                    continue
                display = unicodedata.normalize("NFC", raw_art.replace("_", " ")).strip()
                totals[display] = totals.get(display, 0.0) + float(views) * scale
        ttl_seconds = CURRENT_MONTH_CACHE_TTL_SECONDS

    ranked = sorted(((t, int(round(v))) for t, v in totals.items() if v > 0), key=lambda pair: pair[1], reverse=True)[:150]
    if ranked:
        _ttl_put_custom(_MONTHLY_TOP_RAW_CACHE, cache_key, ranked, ttl_seconds)
    return ranked


def _fetch_top_articles_raw(
    edition: str,
    period: str,
    start_iso: str,
    end_iso: str,
    *,
    json_reader=read_json,
    latest_date: date | None = None,
) -> list[tuple[str, int]]:
    """Fetch top-read Wikimedia articles and return filtered [(title_with_spaces, raw_views), ...]."""
    if period != "last30" and not period.startswith("year-"):
        year_i, month_i = int(period[:4]), int(period[5:7])
        ref_latest = latest_date or date.fromisoformat(end_iso)
        month_ranked = _fetch_month_top_articles(edition, year_i, month_i, ref_latest, json_reader=json_reader)
        return month_ranked[: PULSE_TOP_LIMIT + 14]

    totals: dict[str, int] = {}
    base = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{edition}.wikipedia/all-access"

    # Sample 5 evenly spaced days within [start_iso, end_iso] for a fast rolling 30-day board.
    start_d = date.fromisoformat(start_iso)
    end_d = date.fromisoformat(end_iso)
    span = max(1, (end_d - start_d).days)
    offsets = sorted({0, span // 4, span // 2, (3 * span) // 4, span})
    urls = [
        f"{base}/{(start_d + timedelta(days=off)).year:04d}/{(start_d + timedelta(days=off)).month:02d}/{(start_d + timedelta(days=off)).day:02d}"
        for off in offsets
    ]

    def _pull(url: str) -> list[dict]:
        try:
            payload = json_reader(url)
            items = payload.get("items") if isinstance(payload, dict) else None
            if isinstance(items, list) and items and isinstance(items[0], dict):
                articles = items[0].get("articles")
                if isinstance(articles, list):
                    return articles
        except Exception:
            pass
        return []

    if len(urls) == 1:
        batches = [_pull(urls[0])]
    else:
        pool = ThreadPoolExecutor(max_workers=min(3, len(urls)), thread_name_prefix="pulse-top")
        try:
            futs = [pool.submit(_pull, u) for u in urls]
            wait_futures(futs, timeout=7.5)
            batches = [f.result(timeout=0) if f.done() else [] for f in futs]
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    for articles in batches:
        for entry in articles:
            if not isinstance(entry, dict):
                continue
            raw_art = entry.get("article")
            views = entry.get("views")
            if not isinstance(raw_art, str) or not isinstance(views, int) or views <= 0:
                continue
            if is_noise_wiki_article(raw_art):
                continue
            display = unicodedata.normalize("NFC", raw_art.replace("_", " ")).strip()
            totals[display] = totals.get(display, 0) + views

    ranked = sorted(totals.items(), key=lambda pair: pair[1], reverse=True)
    return ranked[: PULSE_TOP_LIMIT + 14]


def _fetch_batch_extracts(
    edition: str,
    titles: list[str],
    *,
    json_reader=None,
) -> dict[str, dict[str, str]]:
    """Fetch intro extracts + Wikidata descriptions in MediaWiki chunks of <= 18 titles."""
    reader = json_reader or read_json
    unique_titles = list(dict.fromkeys(t for t in titles if isinstance(t, str) and t.strip()))
    if not unique_titles:
        return {}
    out: dict[str, dict[str, str]] = {}
    for offset in range(0, len(unique_titles), 18):
        chunk = unique_titles[offset : offset + 18]
        params = urlencode({
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "prop": "extracts|pageterms|pageprops",
            "exintro": 1,
            "exsentences": 2,
            "explaintext": 1,
            "exlimit": len(chunk),
            "wbptterms": "description",
            "ppprop": "disambiguation",
            "redirects": 1,
            "titles": "|".join(chunk),
        })
        url = f"https://{edition}.wikipedia.org/w/api.php?{params}"
        try:
            payload = reader(url)
        except Exception:
            continue
        query = payload.get("query") if isinstance(payload, dict) else None
        pages = query.get("pages") if isinstance(query, dict) else None
        if not isinstance(pages, list):
            continue
        alias_to_canon: dict[str, str] = {}
        for bucket in ("normalized", "redirects"):
            for item in (query.get(bucket) or []):
                if isinstance(item, dict) and isinstance(item.get("from"), str) and isinstance(item.get("to"), str):
                    alias_to_canon[_norm_key(item["from"])] = _norm_key(item["to"])
        for page in pages:
            if not isinstance(page, dict) or page.get("missing"):
                continue
            title = str(page.get("title") or "").strip()
            if not title:
                continue
            is_disambig = "disambiguation" in (page.get("pageprops") or {})
            extract = _trim_clean(str(page.get("extract") or ""), 220)
            terms = page.get("terms") if isinstance(page.get("terms"), dict) else {}
            descs = terms.get("description") if isinstance(terms.get("description"), list) else []
            desc = _trim_clean(str(descs[0]), 140) if descs else ""
            meta = {
                "title": title,
                "extract": extract,
                "description": desc,
                "disambiguation": "1" if is_disambig else "",
            }
            out[_norm_key(title)] = meta
        for alias, canon in alias_to_canon.items():
            if canon in out and alias not in out:
                out[alias] = out[canon]
    return out


def _fetch_langlink_map(
    source_edition: str,
    target_lang: Literal["tr", "en"],
    titles: list[str],
    *,
    json_reader=read_json,
) -> dict[str, str]:
    """Map normalized source-edition titles to target-language Wikipedia titles via 1 MediaWiki langlinks call."""
    if not titles or source_edition == target_lang:
        return {}
    params = urlencode({
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "prop": "langlinks",
        "lllang": target_lang,
        "lllimit": 500,
        "redirects": 1,
        "titles": "|".join(titles),
    })
    url = f"https://{source_edition}.wikipedia.org/w/api.php?{params}"
    try:
        payload = json_reader(url)
    except Exception:
        return {}
    query = payload.get("query") if isinstance(payload, dict) else None
    if not isinstance(query, dict):
        return {}

    # Preserve redirect/normalization aliases so callers can look up by original title key reliably.
    alias_to_canonical: dict[str, str] = {}
    for bucket in ("normalized", "redirects"):
        for item in query.get(bucket) or []:
            if isinstance(item, dict) and isinstance(item.get("from"), str) and isinstance(item.get("to"), str):
                alias_to_canonical[_norm_key(item["from"])] = _norm_key(item["to"])

    canonical_to_target: dict[str, str] = {}
    for page in query.get("pages") or []:
        if not isinstance(page, dict) or page.get("missing"):
            continue
        src_title = str(page.get("title") or "").strip()
        lls = page.get("langlinks")
        if not src_title or not isinstance(lls, list) or not lls:
            continue
        target_title = str((lls[0] or {}).get("title") or "").strip() if isinstance(lls[0], dict) else ""
        if target_title:
            canonical_to_target[_norm_key(src_title)] = target_title

    out: dict[str, str] = dict(canonical_to_target)
    for alias, canon in alias_to_canonical.items():
        if canon in canonical_to_target:
            out[alias] = canonical_to_target[canon]
    return out


def _translate_summaries_batch(
    pending: dict[str, str],
    target_lang: Literal["tr", "en"],
    provider: EventAnalystProvider | None,
) -> dict[str, str]:
    """Translate remaining short foreign-language 1-sentence descriptions in ONE single Gemini JSON call."""
    if not pending or provider is None:
        return {}
    lang_name = "Turkish (Türkçe)" if target_lang == "tr" else "English"
    prompt = (
        f"Translate each short Wikipedia topic description into clear, natural, 1-sentence {lang_name}. "
        "Keep proper nouns accurate, keep each translation concise (<= 190 characters), and end with a full stop. "
        'Return ONLY strict JSON matching: {"translations": {"<exact_key>": "<translated sentence>"}}.'
    )
    try:
        raw = provider.analyze(prompt, {"items": pending})
    except Exception:
        return {}
    raw_map = raw.get("translations") if isinstance(raw, dict) else None
    if not isinstance(raw_map, dict):
        return {}
    out: dict[str, str] = {}
    for key, val in raw_map.items():
        if isinstance(key, str) and isinstance(val, str) and val.strip():
            cleaned = _trim_clean(_sanitize_monolingual_prose(scrub_pii(val), target_lang), 220)
            if cleaned:
                out[_norm_key(key)] = cleaned
    return out


def _fetch_article_curve(
    edition: str,
    title: str,
    start_iso: str,
    end_iso: str,
    *,
    json_reader=read_json,
) -> dict | None:
    """Fetch daily Wikimedia pageviews for one article over [start_iso, end_iso] and compute surge metrics."""
    slug = title.replace(" ", "_")
    encoded = quote(slug, safe="")
    start_ts = start_iso.replace("-", "") + "00"
    end_ts = end_iso.replace("-", "") + "00"
    url = f"{ANALYTICS}/{edition}.wikipedia/all-access/user/{encoded}/daily/{start_ts}/{end_ts}"
    try:
        payload = json_reader(url)
    except Exception:
        return None
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not items:
        return None
    daily: list[tuple[str, int]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        ts = str(item.get("timestamp") or "")
        views = item.get("views")
        if len(ts) >= 8 and isinstance(views, int) and views >= 0:
            day_iso = f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}"
            daily.append((day_iso, views))
    if not daily:
        return None
    daily.sort(key=lambda pair: pair[0])
    vals = [v for _, v in daily]
    total = sum(vals)
    peak_day, peak_views = max(daily, key=lambda pair: pair[1])
    med = float(median(vals)) if vals else 0.0
    baseline = med if med >= 10 else max(1.0, sum(vals) / max(1, len(vals)))
    surge_ratio = round(peak_views / baseline, 2)

    # Compute window lift (second half avg vs first half avg, capped gracefully)
    mid = max(1, len(vals) // 2)
    first_avg = sum(vals[:mid]) / max(1, len(vals[:mid]))
    second_avg = sum(vals[mid:]) / max(1, len(vals[mid:]))
    if first_avg >= 10:
        lift_pct = round(((second_avg - first_avg) / first_avg) * 100.0, 1)
    else:
        lift_pct = round((surge_ratio - 1.0) * 100.0, 1)
    lift_pct = max(-99.0, min(999.0, lift_pct))

    return {
        "views_total": total,
        "peak_date": peak_day,
        "peak_views": peak_views,
        "surge_ratio": surge_ratio,
        "lift_pct": lift_pct,
        "sparkline": _downsample_sparkline(vals, 14),
        "observed_days": len(vals),
    }


def _fetch_trends_signals(
    topics: list[str],
    geo: str,
    start_iso: str,
    end_iso: str,
    trends_key: SecretStr | None,
    *,
    trends_runner=run_live_trends_graph,
) -> dict[str, dict]:
    """Fetch rate-safe batched Google Trends daily series for up to 10 topics (2 batches of 5)."""
    if trends_key is None or not topics:
        return {}
    valid_topics = [t for t in topics[:PULSE_TOP_LIMIT] if 2 <= len(t) <= 80]
    if not valid_topics:
        return {}

    batches = [valid_topics[i : i + 5] for i in range(0, len(valid_topics), 5)]

    def _run_batch(terms: list[str]) -> list[dict]:
        try:
            res = trends_runner(terms, geo, start_iso[:7], end_iso[:7], trends_key)
            series = res.get("series") if isinstance(res, dict) else None
            return list(series) if isinstance(series, list) else []
        except Exception:
            return []

    all_series: list[dict] = []
    if len(batches) == 1:
        all_series = _run_batch(batches[0])
    else:
        pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pulse-trends")
        try:
            futs = [pool.submit(_run_batch, b) for b in batches]
            wait_futures(futs, timeout=7.5)
            for fut in futs:
                if fut.done():
                    try:
                        all_series.extend(fut.result(timeout=0) or [])
                    except Exception:
                        pass
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    signals: dict[str, dict] = {}
    for series in all_series:
        if not isinstance(series, dict):
            continue
        term = str(series.get("term") or "").strip()
        if not term:
            continue
        pts = [
            float(p["value"])
            for p in (series.get("points") or [])
            if isinstance(p, dict) and p.get("status") == "observed" and isinstance(p.get("value"), (int, float))
        ]
        if len(pts) < 3:
            continue
        peak_val = round(max(pts), 1)
        avg_val = round(sum(pts) / len(pts), 1)
        if peak_val <= 0:
            continue
        head_slice = pts[: max(2, len(pts) // 3)]
        head = sum(head_slice) / max(1, len(head_slice))
        tail = max(pts[-max(3, len(pts) // 2) :])
        delta_pct: float | None = None
        if head >= 1.0:
            delta_pct = round(max(-99.0, min(999.0, ((tail - head) / head) * 100.0)), 1)
        elif tail >= 1.0:
            delta_pct = 100.0
        signals[_norm_key(term)] = {
            "trends_peak": peak_val,
            "trends_avg": avg_val,
            "trends_delta_pct": delta_pct,
            "trends_sparkline": _downsample_sparkline(pts, 14),
        }
    return signals


def _fetch_annual_trends_signals(
    topics: list[str],
    geo: str,
    period: str,
    start_iso: str,
    end_iso: str,
    trends_key: SecretStr | None,
    *,
    trends_runner=run_live_trends_graph,
    target_points: int = 12,
) -> dict[str, dict]:
    """Fetch 60-minute RAM-cached yearly Google Trends signals for up to 10 annual topics."""
    if trends_key is None or not topics:
        return {}
    valid_topics = [t for t in topics[:PULSE_TOP_LIMIT] if 2 <= len(t) <= 80]
    if not valid_topics:
        return {}
    cache_key = (geo, period, tuple(_norm_key(t) for t in valid_topics))
    cached = _ttl_get(_ANNUAL_TRENDS_CACHE, cache_key)
    if cached is not None:
        return dict(cached)

    signals = _fetch_trends_signals(
        valid_topics,
        geo,
        start_iso,
        end_iso,
        trends_key,
        trends_runner=trends_runner,
    )
    if target_points and target_points > 0:
        for sig in signals.values():
            pts = sig.get("trends_sparkline")
            if isinstance(pts, list) and pts:
                sig["trends_sparkline"] = _downsample_sparkline(pts, target_points)
    if signals:
        _ttl_put_custom(_ANNUAL_TRENDS_CACHE, cache_key, signals, ANNUAL_TRENDS_CACHE_TTL_SECONDS)
    return signals


def _persistence_meta(months_active: int) -> tuple[Literal["sustained", "multi_month", "single_peak"], str, str]:
    if months_active >= 5:
        return "sustained", "Kalıcı Gündem", "Sustained Topic"
    if months_active >= 2:
        return "multi_month", "Dönemsel Dalga", "Multi-Month Wave"
    return "single_peak", "Tek Ay Zirvesi", "Single-Month Peak"


def _build_annual_pulse(
    *,
    region: PulseRegion,
    period: str,
    year: int,
    lang: Literal["tr", "en"],
    start_iso: str,
    end_iso: str,
    period_tr: str,
    period_en: str,
    latest: date,
    trends_key: SecretStr | None,
    provider: EventAnalystProvider | None,
    json_reader=None,
    trends_runner=run_live_trends_graph,
    today: date | None = None,
) -> dict:
    """Aggregate a full Year in Review board (12-month timeline + Top 10 Annual Topics, zero GPU)."""
    reader = json_reader or read_json
    cfg = REGION_CONFIG[region]
    edition = cfg["edition"]
    geo = cfg["geo"]

    max_month = min(12, latest.month) if year == latest.year else 12
    months = list(range(1, max_month + 1))

    # 1. Fetch each month's filtered top list concurrently (24h RAM cache for completed months, 30m for current).
    month_lists: dict[int, list[tuple[str, int]]] = {}
    pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="pulse-year-mo")
    try:
        futs = {
            pool.submit(_fetch_month_top_articles, edition, year, m, latest, json_reader=reader): m
            for m in months
        }
        wait_futures(futs.keys(), timeout=20.0)
        for fut, m in futs.items():
            if fut.done():
                try:
                    month_lists[m] = list(fut.result(timeout=0) or [])
                except Exception:
                    month_lists[m] = []
            else:
                month_lists[m] = []
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    # 2. Aggregate monthly views across all covered months.
    topic_month_views: dict[str, dict[int, int]] = {}
    topic_best_display: dict[str, tuple[str, int]] = {}
    for m in months:
        for title, views in month_lists.get(m, []):
            nk = _norm_key(title)
            if not nk:
                continue
            by_m = topic_month_views.setdefault(nk, {})
            by_m[m] = by_m.get(m, 0) + views
            prev = topic_best_display.get(nk)
            if prev is None or views > prev[1]:
                topic_best_display[nk] = (title, views)

    ranked_annual_keys = sorted(
        topic_month_views.keys(),
        key=lambda nk: (sum(topic_month_views[nk].values()), len(topic_month_views[nk])),
        reverse=True,
    )
    annual_candidate_keys = ranked_annual_keys[: PULSE_TOP_LIMIT + 10]
    annual_candidate_titles = [topic_best_display[nk][0] for nk in annual_candidate_keys]

    # Gather top 4 monthly candidates per month so #1 monthly champions are also NSFW/disambiguation verified.
    timeline_probe_titles: list[str] = []
    for m in months:
        for title, _ in month_lists.get(m, [])[:4]:
            timeline_probe_titles.append(title)

    extracts = _fetch_batch_extracts(
        edition,
        list(dict.fromkeys(annual_candidate_titles + timeline_probe_titles)),
        json_reader=reader,
    )

    def _is_clean_candidate(title: str) -> tuple[bool, str, dict[str, str]]:
        meta = extracts.get(_norm_key(title), {})
        resolved = meta.get("title") or title
        meta_desc = f"{meta.get('extract') or ''} {meta.get('description') or ''}"
        if (
            meta.get("disambiguation") == "1"
            or is_noise_wiki_article(resolved)
            or is_nsfw_or_adult_article(resolved, meta_desc)
        ):
            return False, resolved, meta
        return True, resolved, meta

    # 3. Build 12-month timeline strip (#1 verified clean topic per month).
    monthly_timeline: list[dict] = []
    for m in months:
        chosen: tuple[str, int, dict[str, str]] | None = None
        for raw_title, views in month_lists.get(m, [])[:8]:
            ok, resolved, meta = _is_clean_candidate(raw_title)
            if ok:
                chosen = (resolved, views, meta)
                break
        if chosen is None:
            continue
        resolved, views, meta = chosen
        cat_id = classify_pulse_category(resolved, meta.get("extract") or "", meta.get("description") or "")
        cat_meta = CATEGORY_META[cat_id]
        monthly_timeline.append({
            "month_key": f"{year:04d}-{m:02d}",
            "month_num": m,
            "month_short_tr": SHORT_MONTH_NAMES_TR[m],
            "month_short_en": SHORT_MONTH_NAMES_EN[m],
            "month_label_tr": f"{MONTH_NAMES_TR[m]} {year}",
            "month_label_en": f"{MONTH_NAMES_EN[m]} {year}",
            "topic": resolved,
            "wiki_article": resolved,
            "views_total": views,
            "category": cat_id,
            "category_label_tr": cat_meta["label_tr"],
            "category_label_en": cat_meta["label_en"],
            "category_color": cat_meta["color"],
        })

    # 4. Select top verified annual candidates (merging redirects that map to the same canonical title).
    clean_annual_map: dict[str, tuple[str, dict[int, int], dict[str, str]]] = {}
    for nk in annual_candidate_keys:
        raw_title = topic_best_display[nk][0]
        ok, resolved, meta = _is_clean_candidate(raw_title)
        if not ok:
            continue
        rk = _norm_key(resolved)
        if rk in clean_annual_map:
            prev_title, prev_by_m, prev_meta = clean_annual_map[rk]
            merged = dict(prev_by_m)
            for m_num, m_views in topic_month_views[nk].items():
                merged[m_num] = merged.get(m_num, 0) + m_views
            clean_annual_map[rk] = (prev_title, merged, prev_meta)
        else:
            clean_annual_map[rk] = (resolved, dict(topic_month_views[nk]), meta)
        if len(clean_annual_map) >= PULSE_TOP_LIMIT + 4:
            break

    clean_annual = sorted(
        clean_annual_map.values(),
        key=lambda tup: (sum(tup[1].values()), len(tup[1])),
        reverse=True,
    )[: PULSE_TOP_LIMIT + 2]
    top_titles = [title for title, _, _ in clean_annual]

    # 5. Parallel enrichment: optional 60-min cached yearly Google Trends + locale langlinks.
    trends_signals: dict[str, dict] = {}
    langlink_map: dict[str, str] = {}
    if clean_annual:
        epool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pulse-year-enrich")
        try:
            trends_fut = (
                epool.submit(
                    _fetch_annual_trends_signals,
                    top_titles[:PULSE_TOP_LIMIT],
                    geo,
                    period,
                    start_iso,
                    end_iso,
                    trends_key,
                    trends_runner=trends_runner,
                    target_points=len(months),
                )
                if trends_key is not None
                else None
            )
            ll_fut = (
                epool.submit(_fetch_langlink_map, edition, lang, top_titles, json_reader=reader)
                if edition != lang
                else None
            )
            futs_e = [f for f in (trends_fut, ll_fut) if f is not None]
            if futs_e:
                wait_futures(futs_e, timeout=9.0)
            if trends_fut is not None and trends_fut.done():
                try:
                    trends_signals = trends_fut.result(timeout=0) or {}
                except Exception:
                    trends_signals = {}
            if ll_fut is not None and ll_fut.done():
                try:
                    langlink_map = ll_fut.result(timeout=0) or {}
                except Exception:
                    langlink_map = {}
        finally:
            epool.shutdown(wait=False, cancel_futures=True)

    # 6. Resolve 100% locale-matched 1-sentence descriptions (langlinks + 1 batched Gemini translation).
    locale_extracts: dict[str, dict[str, str]] = {}
    if edition != lang and langlink_map:
        target_titles = list(dict.fromkeys(langlink_map.values()))
        locale_extracts = _fetch_batch_extracts(lang, target_titles, json_reader=reader)

    pending_translations: dict[str, str] = {}
    resolved_summaries: dict[str, str] = {}
    for title, _, meta in clean_annual:
        nk = _norm_key(title)
        raw_src = meta.get("extract") or meta.get("description") or ""
        if edition == lang:
            if raw_src:
                resolved_summaries[nk] = _trim_clean(raw_src, 220)
        else:
            ll_title = langlink_map.get(nk)
            if ll_title:
                ll_meta = locale_extracts.get(_norm_key(ll_title), {})
                native_text = ll_meta.get("extract") or ll_meta.get("description") or ""
                if native_text:
                    resolved_summaries[nk] = _trim_clean(native_text, 220)
                    continue
            if raw_src:
                pending_translations[title] = _trim_clean(raw_src, 200)

    if pending_translations and provider is not None:
        translated = _translate_summaries_batch(pending_translations, lang, provider)
        for title in pending_translations:
            nk = _norm_key(title)
            if nk in translated:
                resolved_summaries[nk] = translated[nk]

    # 7. Assemble Top 10 Annual Topic cards with 12-month sparkline, peak month, and persistence badges.
    sparkline_dates = [f"{year:04d}-{m:02d}" for m in months]
    end_d_obj = date.fromisoformat(end_iso)
    topics: list[dict] = []
    for idx, (title, by_month, meta) in enumerate(clean_annual, start=1):
        nk = _norm_key(title)
        raw_extract = meta.get("extract") or meta.get("description") or ""
        raw_desc = meta.get("description") or ""
        cat_id = classify_pulse_category(title, raw_extract, raw_desc)
        cat_meta = CATEGORY_META[cat_id]

        sparkline = [int(by_month.get(m, 0)) for m in months]
        views_total = sum(sparkline)
        if views_total <= 0:
            continue
        peak_month_num, peak_views = max(((m, by_month.get(m, 0)) for m in months), key=lambda pair: pair[1])
        peak_month = f"{year:04d}-{peak_month_num:02d}"
        peak_date_obj = min(end_d_obj, date(year, peak_month_num, 15))
        peak_date = peak_date_obj.isoformat()
        months_active = sum(1 for v in sparkline if v > 0)
        months_covered = len(months)
        p_tier, p_tr, p_en = _persistence_meta(months_active)

        mean_monthly = views_total / max(1, months_covered)
        surge_ratio = round(peak_views / max(1.0, mean_monthly), 2)
        mid = max(1, len(sparkline) // 2)
        first_avg = sum(sparkline[:mid]) / max(1, len(sparkline[:mid]))
        second_avg = sum(sparkline[mid:]) / max(1, len(sparkline[mid:]))
        if first_avg >= 10:
            lift_pct = round(max(-99.0, min(999.0, ((second_avg - first_avg) / first_avg) * 100.0)), 1)
        else:
            lift_pct = round(max(-99.0, min(999.0, (surge_ratio - 1.0) * 100.0)), 1)

        tr_sig = trends_signals.get(nk) or {}
        t_peak_val = tr_sig.get("trends_peak")
        has_trends = isinstance(t_peak_val, (int, float)) and float(t_peak_val) > 0

        # Single-month generic single-word crawler spike guard
        is_single_word_concept = " " not in title and ":" not in title and not any(ch.isdigit() for ch in title)
        if months_active == 1 and is_single_word_concept and has_trends and float(t_peak_val) < 25.0:
            continue

        fallback_summary = (
            f"{title} — {year} yılında {cat_meta['label_tr'].lower()} başlığında öne çıkan konu."
            if lang == "tr"
            else f"{title} — prominent {cat_meta['label_en'].lower()} topic across {year}."
        )
        summary = resolved_summaries.get(nk) or fallback_summary
        if is_nsfw_or_adult_article(title, summary):
            continue

        encoded = quote(title.replace(" ", "_"), safe="")
        topics.append({
            "rank": idx,
            "topic": title,
            "wiki_article": title,
            "wiki_edition": edition,
            "article_url": f"https://{edition}.wikipedia.org/wiki/{encoded}",
            "category": cat_id,
            "category_label_tr": cat_meta["label_tr"],
            "category_label_en": cat_meta["label_en"],
            "category_color": cat_meta["color"],
            "summary": summary,
            "views_total": views_total,
            "peak_date": peak_date,
            "peak_month": peak_month,
            "peak_month_label_tr": f"{SHORT_MONTH_NAMES_TR[peak_month_num]} {year}",
            "peak_month_label_en": f"{SHORT_MONTH_NAMES_EN[peak_month_num]} {year}",
            "peak_views": peak_views,
            "surge_ratio": surge_ratio,
            "lift_pct": lift_pct,
            "months_active": months_active,
            "months_covered": months_covered,
            "persistence_tier": p_tier,
            "persistence_label_tr": p_tr,
            "persistence_label_en": p_en,
            "signal_mode": "dual" if has_trends else "wiki_only",
            "fusion_score": 0.0,
            "trends_peak": t_peak_val if has_trends else None,
            "trends_avg": tr_sig.get("trends_avg") if has_trends else None,
            "trends_delta_pct": tr_sig.get("trends_delta_pct") if has_trends else None,
            "trends_sparkline": list(tr_sig.get("trends_sparkline") or []) if has_trends else [],
            "sparkline": sparkline,
            "sparkline_dates": sparkline_dates,
        })
        if len(topics) >= PULSE_TOP_LIMIT:
            break

    # Compute transparent composite score (55% Wiki + 45% Trends when available) and rank cleanly.
    if topics:
        max_log_views = max(math.log1p(max(1, t["views_total"])) for t in topics) or 1.0
        max_months = max(1, max(t["months_active"] for t in topics))
        trends_peaks = [
            float(t["trends_peak"])
            for t in topics
            if isinstance(t.get("trends_peak"), (int, float)) and t["trends_peak"] > 0
        ]
        max_trends_peak = max(trends_peaks) if trends_peaks else 0.0
        for item in topics:
            vol_norm = (math.log1p(max(1, item["views_total"])) / max_log_views) * 100.0
            persist_norm = (item["months_active"] / max_months) * 100.0
            wiki_score = max(1.0, min(100.0, 0.78 * vol_norm + 0.22 * persist_norm))
            t_peak = item.get("trends_peak")
            if isinstance(t_peak, (int, float)) and t_peak > 0 and max_trends_peak > 0:
                peak_norm = (float(t_peak) / max_trends_peak) * 100.0
                avg_norm = min(100.0, float(item.get("trends_avg") or peak_norm))
                trends_score = 0.65 * peak_norm + 0.35 * avg_norm
                item["fusion_score"] = round(max(1.0, min(100.0, 0.55 * wiki_score + 0.45 * trends_score)), 1)
            else:
                item["fusion_score"] = round(wiki_score, 1)

        topics.sort(key=lambda item: (item["views_total"], item["fusion_score"]), reverse=True)
        for i, item in enumerate(topics, start=1):
            item["rank"] = i

    cat_counts: dict[PulseCategoryId, int] = {}
    for item in topics:
        cid = item["category"]
        cat_counts[cid] = cat_counts.get(cid, 0) + 1
    total_cats = max(1, len(topics))
    category_mix = sorted(
        (
            {
                "id": cid,
                "label_tr": CATEGORY_META[cid]["label_tr"],
                "label_en": CATEGORY_META[cid]["label_en"],
                "color": CATEGORY_META[cid]["color"],
                "count": cnt,
                "share_percent": round((cnt / total_cats) * 100.0, 1),
            }
            for cid, cnt in cat_counts.items()
        ),
        key=lambda item: (item["count"], item["id"]),
        reverse=True,
    )

    total_views = sum(t["views_total"] for t in topics)
    top_topic = topics[0] if topics else None
    most_persistent = max(topics, key=lambda t: (t["months_active"], t["views_total"])) if topics else None
    fastest_rising = max(topics, key=lambda t: (t["surge_ratio"], t["peak_views"])) if topics else None
    trends_matched_count = sum(1 for t in topics if t.get("signal_mode") == "dual")

    covered_tr = f"{SHORT_MONTH_NAMES_TR[months[0]]}–{SHORT_MONTH_NAMES_TR[months[-1]]} {year}" if months else str(year)
    covered_en = f"{SHORT_MONTH_NAMES_EN[months[0]]}–{SHORT_MONTH_NAMES_EN[months[-1]]} {year}" if months else str(year)

    result = {
        "granularity": "yearly",
        "region": region,
        "region_label_tr": cfg["label_tr"],
        "region_label_en": cfg["label_en"],
        "wiki_edition": edition,
        "wiki_source_label_tr": cfg["wiki_label_tr"],
        "wiki_source_label_en": cfg["wiki_label_en"],
        "geo": geo,
        "period": period,
        "period_label_tr": period_tr,
        "period_label_en": period_en,
        "start": start_iso,
        "end": end_iso,
        "available_periods": available_pulse_periods(today=today),
        "monthly_timeline": monthly_timeline,
        "topics": topics,
        "headline_stats": {
            "top_topic": {
                "topic": top_topic["topic"],
                "views_total": top_topic["views_total"],
                "fusion_score": top_topic["fusion_score"],
                "trends_peak": top_topic["trends_peak"],
                "trends_delta_pct": top_topic["trends_delta_pct"],
                "category": top_topic["category"],
                "category_label_tr": top_topic["category_label_tr"],
                "category_label_en": top_topic["category_label_en"],
                "months_active": top_topic["months_active"],
                "months_covered": top_topic["months_covered"],
            } if top_topic else None,
            "most_persistent_topic": {
                "topic": most_persistent["topic"],
                "months_active": most_persistent["months_active"],
                "months_covered": most_persistent["months_covered"],
                "views_total": most_persistent["views_total"],
                "persistence_label_tr": most_persistent["persistence_label_tr"],
                "persistence_label_en": most_persistent["persistence_label_en"],
            } if most_persistent else None,
            "fastest_rising": {
                "topic": fastest_rising["topic"],
                "surge_ratio": fastest_rising["surge_ratio"],
                "peak_date": fastest_rising["peak_date"],
                "peak_month_label_tr": fastest_rising["peak_month_label_tr"],
                "peak_month_label_en": fastest_rising["peak_month_label_en"],
                "lift_pct": fastest_rising["lift_pct"],
            } if fastest_rising else None,
            "total_views": total_views,
            "topic_count": len(topics),
            "months_covered": len(months),
            "months_covered_label_tr": covered_tr,
            "months_covered_label_en": covered_en,
            "trends_matched_count": trends_matched_count,
            "category_mix": category_mix,
        },
        "trends_enriched": trends_matched_count > 0,
        "cached": False,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    return result


def build_monthly_pulse(
    *,
    region: PulseRegion = "global",
    period: str = "last30",
    locale: Literal["tr", "en"] = "tr",
    trends_key: SecretStr | None = None,
    provider: EventAnalystProvider | None = None,
    json_reader=None,
    trends_runner=run_live_trends_graph,
    today: date | None = None,
) -> dict:
    """Build the Monthly or Yearly Pulse board (zero GPU work, 15-min in-RAM TTL cache)."""
    reader = json_reader or read_json
    if region not in REGION_CONFIG:
        raise ValueError("invalid_region")
    lang: Literal["tr", "en"] = "tr" if locale == "tr" else "en"
    start_iso, end_iso, period_tr, period_en = resolve_period_bounds(period, today=today)

    cache_key = (region, period, lang)
    cached = _ttl_get(_PULSE_BOARD_CACHE, cache_key)
    if cached is not None:
        return {**cached, "cached": True}

    annual_match = _ANNUAL_PERIOD_RE.fullmatch(period)
    if annual_match:
        latest = today or (datetime.now(UTC).date() - timedelta(days=2))
        result = _build_annual_pulse(
            region=region,
            period=period,
            year=int(annual_match.group(1)),
            lang=lang,
            start_iso=start_iso,
            end_iso=end_iso,
            period_tr=period_tr,
            period_en=period_en,
            latest=latest,
            trends_key=trends_key,
            provider=provider,
            json_reader=reader,
            trends_runner=trends_runner,
            today=today,
        )
        if result["topics"]:
            _ttl_put(_PULSE_BOARD_CACHE, cache_key, result)
        return result

    cfg = REGION_CONFIG[region]
    edition = cfg["edition"]
    geo = cfg["geo"]

    latest_ref = today or (datetime.now(UTC).date() - timedelta(days=2))
    raw_top = _fetch_top_articles_raw(
        edition, period, start_iso, end_iso, json_reader=reader, latest_date=latest_ref
    )
    candidate_titles = [t for t, _ in raw_top]
    extracts = _fetch_batch_extracts(edition, candidate_titles, json_reader=reader)

    # Filter out disambiguation pages, NSFW/adult content (title + extract/description), and redirected noise titles.
    # Keep a small buffer (+4) so the single-day crawler spike guard still yields a full Top 10.
    clean_candidates: list[tuple[str, int, dict[str, str]]] = []
    for title, raw_views in raw_top:
        meta = extracts.get(_norm_key(title), {})
        resolved_title = meta.get("title") or title
        meta_desc = f"{meta.get('extract') or ''} {meta.get('description') or ''}"
        if (
            meta.get("disambiguation") == "1"
            or is_noise_wiki_article(resolved_title)
            or is_nsfw_or_adult_article(resolved_title, meta_desc)
        ):
            continue
        clean_candidates.append((resolved_title, raw_views, meta))
        if len(clean_candidates) >= PULSE_TOP_LIMIT + 4:
            break

    top_titles = [title for title, _, _ in clean_candidates]

    # Parallel enrichment: daily Wikipedia curves + optional Google Trends signals + native locale langlinks
    curves: dict[str, dict] = {}
    trends_signals: dict[str, dict] = {}
    langlink_map: dict[str, str] = {}

    if clean_candidates:
        pool = ThreadPoolExecutor(max_workers=5, thread_name_prefix="pulse-enrich")
        try:
            curve_futs = {
                pool.submit(_fetch_article_curve, edition, title, start_iso, end_iso, json_reader=reader): title
                for title in top_titles
            }
            trends_fut = (
                pool.submit(
                    _fetch_trends_signals,
                    top_titles,
                    geo,
                    start_iso,
                    end_iso,
                    trends_key,
                    trends_runner=trends_runner,
                )
                if trends_key is not None
                else None
            )
            ll_fut = (
                pool.submit(_fetch_langlink_map, edition, lang, top_titles, json_reader=reader)
                if edition != lang
                else None
            )
            all_futs = list(curve_futs.keys())
            if trends_fut is not None:
                all_futs.append(trends_fut)
            if ll_fut is not None:
                all_futs.append(ll_fut)
            wait_futures(all_futs, timeout=9.0)
            for fut, title in curve_futs.items():
                if fut.done():
                    try:
                        val = fut.result(timeout=0)
                        if isinstance(val, dict):
                            curves[title] = val
                    except Exception:
                        pass
            if trends_fut is not None and trends_fut.done():
                try:
                    trends_signals = trends_fut.result(timeout=0) or {}
                except Exception:
                    trends_signals = {}
            if ll_fut is not None and ll_fut.done():
                try:
                    langlink_map = ll_fut.result(timeout=0) or {}
                except Exception:
                    langlink_map = {}
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    # Resolve 100% locale-matched 1-sentence descriptions when Wikipedia edition != UI locale
    locale_extracts: dict[str, dict[str, str]] = {}
    if edition != lang and langlink_map:
        target_titles = list(dict.fromkeys(langlink_map.values()))
        locale_extracts = _fetch_batch_extracts(lang, target_titles, json_reader=reader)

    pending_translations: dict[str, str] = {}
    resolved_summaries: dict[str, str] = {}
    for title, _, meta in clean_candidates:
        nk = _norm_key(title)
        raw_src = meta.get("extract") or meta.get("description") or ""
        if edition == lang:
            if raw_src:
                resolved_summaries[nk] = _trim_clean(raw_src, 220)
        else:
            ll_title = langlink_map.get(nk)
            if ll_title:
                ll_meta = locale_extracts.get(_norm_key(ll_title), {})
                native_text = ll_meta.get("extract") or ll_meta.get("description") or ""
                if native_text:
                    resolved_summaries[nk] = _trim_clean(native_text, 220)
                    continue
            if raw_src:
                pending_translations[title] = _trim_clean(raw_src, 200)

    if pending_translations and provider is not None:
        translated = _translate_summaries_batch(pending_translations, lang, provider)
        for title in pending_translations:
            nk = _norm_key(title)
            if nk in translated:
                resolved_summaries[nk] = translated[nk]

    topics: list[dict] = []
    crawler_filtered: list[dict] = []
    for idx, (title, raw_views, meta) in enumerate(clean_candidates, start=1):
        nk = _norm_key(title)
        curve = curves.get(title)
        raw_extract = meta.get("extract") or meta.get("description") or ""
        raw_desc = meta.get("description") or ""
        cat_id = classify_pulse_category(title, raw_extract, raw_desc)
        cat_meta = CATEGORY_META[cat_id]

        views_total = int(curve["views_total"]) if curve else int(raw_views)
        peak_date = str(curve["peak_date"]) if curve else end_iso
        peak_views = int(curve["peak_views"]) if curve else int(raw_views)
        surge_ratio = float(curve["surge_ratio"]) if curve else 1.0
        lift_pct = float(curve["lift_pct"]) if curve else 0.0
        sparkline = list(curve["sparkline"]) if curve else [int(raw_views)]
        encoded = quote(title.replace(" ", "_"), safe="")

        tr_sig = trends_signals.get(nk) or {}
        fallback_summary = (
            f"{title} — {period_tr} döneminde {cat_meta['label_tr'].lower()} gündeminde öne çıkan başlık."
            if lang == "tr"
            else f"{title} — high-attention {cat_meta['label_en'].lower()} topic during {period_en}."
        )
        summary = resolved_summaries.get(nk) or fallback_summary

        # Single-day crawler/bot spike guard: if a broad single-word encyclopedia page has >85%
        # of its entire 30-day Wikipedia views on a single day while Google Trends stays flat (<30),
        # treat it as crawler noise rather than a genuine public trend.
        t_peak_val = tr_sig.get("trends_peak")
        is_single_word_concept = " " not in title and ":" not in title and not any(ch.isdigit() for ch in title)
        one_day_share = peak_views / max(1, views_total)
        is_crawler_spike = (
            bool(curve)
            and is_single_word_concept
            and one_day_share > 0.85
            and isinstance(t_peak_val, (int, float))
            and float(t_peak_val) < 30.0
        )

        card = {
            "rank": idx,
            "topic": title,
            "wiki_article": title,
            "wiki_edition": edition,
            "article_url": f"https://{edition}.wikipedia.org/wiki/{encoded}",
            "category": cat_id,
            "category_label_tr": cat_meta["label_tr"],
            "category_label_en": cat_meta["label_en"],
            "category_color": cat_meta["color"],
            "summary": summary,
            "views_total": views_total,
            "peak_date": peak_date,
            "peak_views": peak_views,
            "surge_ratio": surge_ratio,
            "lift_pct": lift_pct,
            "fusion_score": 0.0,
            "signal_mode": "dual" if (isinstance(t_peak_val, (int, float)) and float(t_peak_val) > 0) else "wiki_only",
            "trends_peak": t_peak_val,
            "trends_avg": tr_sig.get("trends_avg"),
            "trends_delta_pct": tr_sig.get("trends_delta_pct"),
            "trends_sparkline": list(tr_sig.get("trends_sparkline") or []),
            "sparkline": sparkline,
        }
        if is_nsfw_or_adult_article(title, summary):
            continue
        if is_crawler_spike:
            crawler_filtered.append(card)
        else:
            topics.append(card)

    topics = topics[:PULSE_TOP_LIMIT]
    cat_counts: dict[PulseCategoryId, int] = {}
    for item in topics:
        cid = item["category"]
        cat_counts[cid] = cat_counts.get(cid, 0) + 1

    # Compute transparent Dual-Source Fused Attention Score (55% normalized Wiki + 45% normalized Trends)
    if topics:
        max_log_views = max(math.log1p(max(1, t["views_total"])) for t in topics) or 1.0
        max_surge_span = max(1.0, max(t["surge_ratio"] for t in topics) - 1.0)
        trends_peaks = [
            float(t["trends_peak"])
            for t in topics
            if isinstance(t.get("trends_peak"), (int, float)) and t["trends_peak"] > 0
        ]
        max_trends_peak = max(trends_peaks) if trends_peaks else 0.0

        for item in topics:
            vol_norm = (math.log1p(max(1, item["views_total"])) / max_log_views) * 100.0
            surge_norm = min(100.0, (max(0.0, item["surge_ratio"] - 1.0) / max_surge_span) * 100.0)
            wiki_score = max(1.0, min(100.0, 0.72 * vol_norm + 0.28 * surge_norm))
            t_peak = item.get("trends_peak")
            if isinstance(t_peak, (int, float)) and t_peak > 0 and max_trends_peak > 0:
                peak_norm = (float(t_peak) / max_trends_peak) * 100.0
                delta_val = float(item.get("trends_delta_pct") or 0.0)
                momentum_norm = max(0.0, min(100.0, 50.0 + delta_val * 0.4))
                trends_score = 0.72 * peak_norm + 0.28 * momentum_norm
                item["fusion_score"] = round(max(1.0, min(100.0, 0.55 * wiki_score + 0.45 * trends_score)), 1)
            else:
                item["fusion_score"] = round(wiki_score, 1)

        if trends_peaks:
            topics.sort(key=lambda item: (item["fusion_score"], item["views_total"]), reverse=True)
        elif all(t["views_total"] > 0 for t in topics):
            topics.sort(key=lambda item: item["views_total"], reverse=True)
        for i, item in enumerate(topics, start=1):
            item["rank"] = i

    total_views = sum(t["views_total"] for t in topics)
    top_topic = topics[0] if topics else None
    fastest_rising = max(topics, key=lambda t: (t["surge_ratio"], t["lift_pct"])) if topics else None
    trends_matched_count = sum(
        1 for t in topics if isinstance(t.get("trends_peak"), (int, float)) and t["trends_peak"] > 0
    )

    total_cats = max(1, len(topics))
    category_mix = sorted(
        (
            {
                "id": cid,
                "label_tr": CATEGORY_META[cid]["label_tr"],
                "label_en": CATEGORY_META[cid]["label_en"],
                "color": CATEGORY_META[cid]["color"],
                "count": cnt,
                "share_percent": round((cnt / total_cats) * 100.0, 1),
            }
            for cid, cnt in cat_counts.items()
        ),
        key=lambda item: (item["count"], item["id"]),
        reverse=True,
    )

    result = {
        "granularity": "monthly",
        "region": region,
        "region_label_tr": cfg["label_tr"],
        "region_label_en": cfg["label_en"],
        "wiki_edition": edition,
        "wiki_source_label_tr": cfg["wiki_label_tr"],
        "wiki_source_label_en": cfg["wiki_label_en"],
        "geo": geo,
        "period": period,
        "period_label_tr": period_tr,
        "period_label_en": period_en,
        "start": start_iso,
        "end": end_iso,
        "available_periods": available_pulse_periods(today=today),
        "monthly_timeline": [],
        "topics": topics,
        "headline_stats": {
            "top_topic": {
                "topic": top_topic["topic"],
                "views_total": top_topic["views_total"],
                "fusion_score": top_topic["fusion_score"],
                "trends_peak": top_topic["trends_peak"],
                "trends_delta_pct": top_topic["trends_delta_pct"],
                "category": top_topic["category"],
                "category_label_tr": top_topic["category_label_tr"],
                "category_label_en": top_topic["category_label_en"],
            } if top_topic else None,
            "fastest_rising": {
                "topic": fastest_rising["topic"],
                "surge_ratio": fastest_rising["surge_ratio"],
                "peak_date": fastest_rising["peak_date"],
                "lift_pct": fastest_rising["lift_pct"],
            } if fastest_rising else None,
            "total_views": total_views,
            "topic_count": len(topics),
            "trends_matched_count": trends_matched_count,
            "category_mix": category_mix,
        },
        "trends_enriched": trends_matched_count > 0,
        "cached": False,
        "generated_at": datetime.now(UTC).isoformat(),
    }

    if topics:
        _ttl_put(_PULSE_BOARD_CACHE, cache_key, result)
    return result


class PulseExplainInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    topic: str = Field(min_length=2, max_length=140)
    wiki_article: str | None = Field(default=None, max_length=200)
    region: PulseRegion = "global"
    period: str = "last30"
    locale: Literal["tr", "en"] = "tr"
    peak_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("topic")
    @classmethod
    def clean_topic(cls, value: str) -> str:
        cleaned = " ".join(unicodedata.normalize("NFC", value).split())
        if len(cleaned) < 2:
            raise ValueError("invalid_topic")
        return cleaned

    @field_validator("period")
    @classmethod
    def check_period(cls, value: str) -> str:
        if not _PERIOD_RE.fullmatch(value):
            raise ValueError("invalid_period")
        return value


class PulseStreamInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    topic: str = Field(min_length=2, max_length=140)
    language: Literal["tr", "en"] = "tr"
    locale: Literal["tr", "en"] | None = None
    limit: int = Field(default=PULSE_STREAM_EXCERPT_LIMIT, ge=3, le=12)

    @field_validator("topic")
    @classmethod
    def clean_topic(cls, value: str) -> str:
        cleaned = " ".join(unicodedata.normalize("NFC", value).split())
        if len(cleaned) < 2:
            raise ValueError("invalid_topic")
        return cleaned


def _fetch_wiki_context_and_links(
    edition: str,
    title: str,
    *,
    json_reader=read_json,
) -> tuple[str, list[str]]:
    """Return (short_intro_extract, [linked_article_titles...]) for a Wikipedia page."""
    params = urlencode({
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "prop": "extracts|links",
        "exintro": 1,
        "exsentences": 2,
        "explaintext": 1,
        "pllimit": 40,
        "plnamespace": 0,
        "redirects": 1,
        "titles": title,
    })
    url = f"https://{edition}.wikipedia.org/w/api.php?{params}"
    try:
        payload = json_reader(url)
    except Exception:
        return "", []
    pages = (payload.get("query") or {}).get("pages") if isinstance(payload, dict) else None
    if not isinstance(pages, list) or not pages or not isinstance(pages[0], dict):
        return "", []
    page = pages[0]
    extract = " ".join(str(page.get("extract") or "").split())[:420]
    links: list[str] = []
    for item in page.get("links") or []:
        if isinstance(item, dict) and isinstance(item.get("title"), str):
            lt = item["title"].strip()
            if lt and not is_noise_wiki_article(lt):
                links.append(lt)
    return extract, links


def _discover_ripple_candidates(
    topic: str,
    evidence_items: list[dict],
    wiki_links: list[str],
    wiki_extract: str,
) -> list[str]:
    """Mine 2–4 distinct real connected entity candidates from dated news headlines + Wikipedia links."""
    stops = set(combined_stop_words())
    topic_norm = _norm_key(topic)
    topic_tokens = {tok for tok in re.findall(r"(?u)\b[^\W\d_]{2,}\b", topic_norm)}
    publishers = {_norm_key(str(ev.get("publisher") or "")) for ev in evidence_items}

    scores: dict[str, tuple[str, int]] = {}

    def _add(raw_name: str, weight: int) -> None:
        cleaned = " ".join(unicodedata.normalize("NFC", raw_name).split()).strip(" .,:;–—-")
        if not cleaned or len(cleaned) < 3 or len(cleaned) > 64:
            return
        if is_noise_wiki_article(cleaned):
            return
        norm = _norm_key(cleaned)
        if not norm or norm == topic_norm or norm in publishers or norm in _GENERIC_RIPPLE_ENTITIES:
            return
        if norm in topic_norm or topic_norm in norm:
            # Skip near-identical substrings of the topic itself
            if len(norm) <= len(topic_norm) + 3:
                return
        toks = re.findall(r"(?u)\b[^\W\d_]{2,}\b", norm)
        if not toks or all(t in stops or t in topic_tokens or t in _GENERIC_RIPPLE_ENTITIES for t in toks):
            return
        prev = scores.get(norm)
        if prev is None:
            scores[norm] = (cleaned, weight)
        else:
            scores[norm] = (prev[0], prev[1] + weight)

    news_blob_norm = _norm_key(" ".join(
        f"{ev.get('title', '')} {ev.get('snippet', '')}" for ev in evidence_items
    ))
    extract_norm = _norm_key(wiki_extract)

    # 1. Highest priority: Wikipedia outlinks explicitly co-occurring in dated Google News headlines!
    for link in wiki_links:
        ln = _norm_key(link)
        if not ln or len(ln) < 3 or ln in _GENERIC_RIPPLE_ENTITIES:
            continue
        if ln in news_blob_norm:
            _add(link, 8)
        elif ln in extract_norm:
            _add(link, 2)

    # 2. Named entities co-occurring in dated news headlines (heavily prioritized over raw bio links)
    for ev in evidence_items:
        title = str(ev.get("title") or "")
        for match in _ENTITY_PHRASE_RE.finditer(title):
            phrase = match.group(1)
            # Ignore sentence-initial single generic words
            if match.start() == 0 and " " not in phrase and len(phrase) < 6:
                continue
            _add(phrase, 5)

    # 3. Fallback: remaining non-generic Wikipedia links only if fewer than 3 strong candidates found
    if len(scores) < 3:
        for link in wiki_links[:14]:
            _add(link, 1)

    ranked = sorted(scores.values(), key=lambda pair: (pair[1], len(pair[0])), reverse=True)
    return [name for name, _ in ranked[:6]]


def _timing_relation(topic_peak: str | None, concept_peak: str | None) -> Literal["simultaneous", "sequential_1_2d", "co_elevated"]:
    if not topic_peak or not concept_peak:
        return "co_elevated"
    try:
        delta = abs((date.fromisoformat(concept_peak[:10]) - date.fromisoformat(topic_peak[:10])).days)
    except ValueError:
        return "co_elevated"
    if delta <= 1:
        return "simultaneous"
    if delta <= 3:
        return "sequential_1_2d"
    return "co_elevated"


def _pulse_explain_prompt(language: Literal["tr", "en"], topic: str, evidence_ids: list[str]) -> str:
    allowed = ", ".join(evidence_ids) if evidence_ids else "none"
    if language == "tr":
        return (
            f"Sen Hissiyat'ın Kanıta Dayalı Gündem ve Zincirleme İlgi Analistisin. '{topic}' kavramına "
            "neden ilginin arttığını ve onunla birlikte hangi bağlantılı kavramların yükseldiğini "
            "YALNIZCA sağlanan tarihli haber kanıtları ve ölçülmüş Wikipedia verilerine dayanarak açıkla.\n"
            "KESİN KURALLAR:\n"
            f"1. KULLANILABİLİR KANIT KİMLİKLERİ: [{allowed}]. Metinde yalnızca bu kimliklere [E1] biçiminde atıf yap; "
            "asla uydurma kanıt numarası veya dış bilgi ekleme.\n"
            "2. BİLİMSEL DÜRÜSTLÜK: Mutlak nedensellik iddia etme; 'ilgi artışı şu gelişmelerle örtüştü / tetiklendi' "
            "ve 'bu kavrama ilginin artmasıyla birlikte şu kavrama da ilgi yükseldi' gibi dürüst bir dil kullan.\n"
            "3. TAMAMEN TÜRKÇE, DOĞAL VE AKICI GAZETECİLİK ÜSLUBU: 2–3 net cümlelik `why_spiked` yaz.\n"
            "4. `ripple_explanations` nesnesinde sağlanan her `ripple_concepts` kavram adı için 1 net Türkçe cümle yaz.\n"
            "YALNIZCA bu JSON şemasını döndür:\n"
            "{\n"
            '  "why_spiked": "Bu kavrama ilgi arttı çünkü... [E1] ...",\n'
            '  "ripple_explanations": {"Bağlantılı Kavram": "Bu kavrama ilginin artmasıyla birlikte... [E2]"},\n'
            '  "caveat": "1 cümlelik metodolojik sınır notu (eşzamanlılık nedensellik kanıtlamaz)"\n'
            "}"
        )
    return (
        f"You are Hissiyat's Evidence-Gated Public-Attention & Spillover Analyst. Explain why interest in '{topic}' "
        "rose and how connected concepts surged alongside it, grounded STRICTLY in the supplied dated news evidence "
        "and measured Wikipedia view curves.\n"
        "STRICT RULES:\n"
        f"1. ALLOWED EVIDENCE IDS: [{allowed}]. Cite ONLY these IDs inline as [E1]; never fabricate facts or citations.\n"
        "2. SCIENTIFIC HONESTY: Never assert unproven absolute causation; use honest catalyst/co-movement phrasing.\n"
        "3. SHARP JOURNALISTIC ENGLISH: Write a crisp 2–3 sentence `why_spiked` explanation.\n"
        "4. In `ripple_explanations`, provide one crisp sentence per supplied concept in `ripple_concepts`.\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "why_spiked": "Interest surged alongside... [E1] ...",\n'
        '  "ripple_explanations": {"Connected Concept": "As attention to the topic rose, interest in... [E2]"},\n'
        '  "caveat": "1-sentence methodological caveat (co-movement does not prove causation)"\n'
        "}"
    )


def _strip_invalid_citations(text: str, valid_ids: set[str]) -> str:
    def _repl(match: re.Match[str]) -> str:
        eid = f"E{match.group(1)}"
        return f"[{eid}]" if eid in valid_ids else ""

    cleaned = _CITE_RE.sub(_repl, text)
    return " ".join(cleaned.split())


def explain_pulse_topic(
    payload: PulseExplainInput,
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
    json_reader=read_json,
    news_fetcher=fetch_google_news_rss,
    today: date | None = None,
) -> dict:
    """On-demand evidence-gated 'Why did interest spike?' + verified Ripple/Spillover concepts."""
    started = time.perf_counter()
    lang: Literal["tr", "en"] = "tr" if payload.locale == "tr" else "en"
    cfg = REGION_CONFIG[payload.region]
    edition = cfg["edition"]
    geo = cfg["geo"]
    wiki_title = (payload.wiki_article or payload.topic).strip()
    start_iso, end_iso, period_tr, period_en = resolve_period_bounds(payload.period, today=today)
    center_date = payload.peak_date or end_iso
    is_annual = payload.period.startswith("year-")
    if is_annual:
        center_d = date.fromisoformat(center_date)
        ripple_start_iso = max(date.fromisoformat(start_iso), center_d - timedelta(days=15)).isoformat()
        ripple_end_iso = min(date.fromisoformat(end_iso), center_d + timedelta(days=15)).isoformat()
        news_window_days = 14
    else:
        ripple_start_iso = start_iso
        ripple_end_iso = end_iso
        news_window_days = 7

    cache_key = (_norm_key(payload.topic), payload.region, payload.period, lang, center_date)
    if provider_error is None:
        cached = _ttl_get(_PULSE_EXPLAIN_CACHE, cache_key)
        if cached is not None:
            return {**cached, "cached": True}

    # Step 1: Parallel evidence gathering (Google News RSS + Wikipedia intro & links)
    news_items: list[dict] = []
    wiki_extract = ""
    wiki_links: list[str] = []

    pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pulse-ev")
    try:
        f_news = pool.submit(
            news_fetcher,
            payload.topic,
            center_date,
            language=lang if payload.region == "TR" else cfg["news_lang"],
            geography=None if geo == "worldwide" else geo,
            window_days=news_window_days,
        )
        f_wiki = pool.submit(_fetch_wiki_context_and_links, edition, wiki_title, json_reader=json_reader)
        wait_futures((f_news, f_wiki), timeout=6.0)
        if f_news.done():
            try:
                news_items = list(f_news.result(timeout=0) or [])
            except Exception:
                news_items = []
        if f_wiki.done():
            try:
                wiki_extract, wiki_links = f_wiki.result(timeout=0)
            except Exception:
                wiki_extract, wiki_links = "", []
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    # Deduplicate and number E1..E6 dated evidence cards
    evidence_cards: list[dict] = []
    seen_urls: set[str] = set()
    for item in news_items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        title = str(item.get("title") or "").strip()
        if not url or not title or url in seen_urls:
            continue
        seen_urls.add(url)
        eid = f"E{len(evidence_cards) + 1}"
        evidence_cards.append({
            "id": eid,
            "source_type": item.get("source_type") or "google_news",
            "publisher": str(item.get("publisher") or "News"),
            "published_date": str(item.get("published_date") or center_date)[:10],
            "title": scrub_pii(title)[:180],
            "url": url,
            "snippet": scrub_pii(str(item.get("snippet") or ""))[:220],
        })
        if len(evidence_cards) >= 6:
            break

    # Step 2: Discover and verify Ripple / Connected Concepts with real Wikimedia Pageviews curves (NSFW-shielded)
    candidates = [
        c for c in _discover_ripple_candidates(payload.topic, evidence_cards, wiki_links, wiki_extract)
        if not is_nsfw_or_adult_article(c)
    ]
    ripple_extracts = _fetch_batch_extracts(edition, candidates, json_reader=json_reader) if candidates else {}
    candidates = [
        c for c in candidates
        if not is_nsfw_or_adult_article(
            c,
            f"{ripple_extracts.get(_norm_key(c), {}).get('extract', '')} {ripple_extracts.get(_norm_key(c), {}).get('description', '')}",
        )
    ]
    verified_ripples: list[dict] = []
    if candidates:
        rpool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="pulse-ripple")
        try:
            rfuts = {
                rpool.submit(_fetch_article_curve, edition, cand, ripple_start_iso, ripple_end_iso, json_reader=json_reader): cand
                for cand in candidates
            }
            wait_futures(rfuts.keys(), timeout=6.0)
            for fut, cand in rfuts.items():
                if not fut.done():
                    continue
                try:
                    curve = fut.result(timeout=0)
                except Exception:
                    continue
                if not curve or curve["views_total"] <= 0:
                    continue
                min_ripple_views = 1000 if edition == "en" else 300
                if curve["views_total"] < min_ripple_views:
                    continue
                rel = _timing_relation(payload.peak_date, curve["peak_date"])
                verified_ripples.append({
                    "concept": cand,
                    "wiki_article": cand,
                    "views_total": curve["views_total"],
                    "peak_date": curve["peak_date"],
                    "surge_ratio": curve["surge_ratio"],
                    "lift_pct": curve["lift_pct"],
                    "sparkline": curve["sparkline"],
                    "timing_relation": rel,
                    "explanation": "",
                })
        finally:
            rpool.shutdown(wait=False, cancel_futures=True)

    verified_ripples.sort(key=lambda r: (r["surge_ratio"], r["lift_pct"], r["views_total"]), reverse=True)
    verified_ripples = verified_ripples[:4]

    # Step 3: Claim-gated Gemini synthesis (with clean deterministic fallback if key missing/error)
    valid_eids = {ev["id"] for ev in evidence_cards}
    ai_status: Literal["verified", "key_missing", "provider_error"] = "key_missing"
    model_used: str | None = None
    ai_error: dict | None = None
    why_spiked = ""
    ripple_notes: dict[str, str] = {}
    caveat = ""
    llm_ms = 0

    if provider_error is not None:
        ai_status = "provider_error"
        model_used = getattr(provider, "model", None)
        ai_error = provider_error.public(model=model_used)
    elif provider is not None:
        llm_input = {
            "topic": payload.topic,
            "region": cfg["label_tr"] if lang == "tr" else cfg["label_en"],
            "period": period_tr if lang == "tr" else period_en,
            "peak_date": center_date,
            "wiki_summary": wiki_extract,
            "evidence_cards": evidence_cards,
            "ripple_concepts": [
                {
                    "concept": r["concept"],
                    "views_total": r["views_total"],
                    "peak_date": r["peak_date"],
                    "surge_ratio": r["surge_ratio"],
                    "lift_pct": r["lift_pct"],
                    "timing_relation": r["timing_relation"],
                }
                for r in verified_ripples
            ],
        }
        llm_start = time.perf_counter()
        try:
            raw = provider.analyze(_pulse_explain_prompt(lang, payload.topic, sorted(valid_eids)), llm_input)
            llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
            why_spiked = _normalize_punctuation(_strip_invalid_citations(
                _sanitize_monolingual_prose(scrub_pii(str(raw.get("why_spiked") or "")), lang),
                valid_eids,
            ))[:900]
            raw_ripples = raw.get("ripple_explanations")
            if isinstance(raw_ripples, dict):
                for k, v in raw_ripples.items():
                    if isinstance(k, str) and isinstance(v, str) and v.strip():
                        ripple_notes[_norm_key(k)] = _normalize_punctuation(_strip_invalid_citations(
                            _sanitize_monolingual_prose(scrub_pii(v), lang),
                            valid_eids,
                        ))[:320]
            caveat = _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(raw.get("caveat") or "")), lang))[:360]
            if why_spiked:
                ai_status = "verified"
                model_used = provider.model
            else:
                ai_status = "provider_error"
                model_used = provider.model
                ai_error = {"code": "gemini_invalid_output", "http_status": 200, "detail": "Empty synthesis.", "model": provider.model}
        except AnalystError as err:
            llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
            ai_status = "provider_error"
            model_used = provider.model
            ai_error = err.public(model=provider.model)
        except Exception as err:
            llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
            ai_status = "provider_error"
            model_used = provider.model
            secret = provider._secret() if hasattr(provider, "_secret") else None
            ai_error = AnalystError("gemini_unavailable", 502, detail=sanitize_detail(f"{type(err).__name__}: {err}", secret)).public(model=provider.model)

    # Deterministic fallback copy so evidence + verified ripples always render cleanly even without Gemini key
    if not why_spiked:
        if evidence_cards:
            top_ev = evidence_cards[0]
            if lang == "tr":
                why_spiked = (
                    f"{payload.topic} konusundaki ilgi artışı, {top_ev['published_date']} tarihli "
                    f"“{top_ev['title']}” ({top_ev['publisher']}) [E1] başta olmak üzere dönem içindeki haber akışıyla örtüşüyor."
                )
            else:
                why_spiked = (
                    f"Rising attention to {payload.topic} coincided with dated coverage including "
                    f"“{top_ev['title']}” ({top_ev['publisher']}, {top_ev['published_date']}) [E1]."
                )
        elif wiki_extract:
            why_spiked = wiki_extract
        else:
            why_spiked = (
                f"{payload.topic} için {period_tr} penceresinde belirgin okuma ilgisi ölçüldü; bu tarih aralığında eşleşen haber başlığı sınırlı kaldı."
                if lang == "tr"
                else f"Elevated readership for {payload.topic} was recorded in {period_en}, though dated news matches in this window were sparse."
            )

    for ripple in verified_ripples:
        note = ripple_notes.get(_norm_key(ripple["concept"]))
        if not note:
            rel = ripple["timing_relation"]
            if lang == "tr":
                rel_txt = "aynı gün/ertesi gün eşzamanlı" if rel == "simultaneous" else ("1–3 gün ardışık" if rel == "sequential_1_2d" else "aynı dönem içinde")
                note = f"{payload.topic} gündemiyle {rel_txt} olarak {ripple['concept']} başlığında da okuma hareketliliği ölçüldü ({ripple['surge_ratio']}× zirve)."
            else:
                rel_txt = "synchronously" if rel == "simultaneous" else ("within 1–3 days" if rel == "sequential_1_2d" else "within the same window")
                note = f"Alongside {payload.topic}, readership for {ripple['concept']} also rose {rel_txt} ({ripple['surge_ratio']}× peak)."
        ripple["explanation"] = note

    default_caveat = (
        "Tarihli haber başlıkları ve eşzamanlı Wikipedia okuma artışları olası gündem tetikleyicilerini gösterir; tek başına mutlak nedensellik kanıtlamaz."
        if lang == "tr"
        else "Dated news coverage and co-rising Wikipedia pageviews highlight plausible catalysts and co-movement; they do not prove absolute causation."
    )

    result = {
        "topic": payload.topic,
        "wiki_article": wiki_title,
        "region": payload.region,
        "period": payload.period,
        "locale": lang,
        "peak_date": center_date,
        "ai_status": ai_status,
        "model_used": model_used,
        "ai_error": ai_error,
        "why_spiked": why_spiked,
        "ripple_concepts": verified_ripples,
        "evidence_cards": evidence_cards,
        "caveat": caveat or default_caveat,
        "cached": False,
        "timing_ms": {
            "llm_ms": llm_ms,
            "total_ms": max(0, int(round((time.perf_counter() - started) * 1000))),
        },
    }

    if ai_status in ("verified", "key_missing"):
        _ttl_put(_PULSE_EXPLAIN_CACHE, cache_key, result)
    return result


def _collective_discourse_prompt(ui_locale: Literal["tr", "en"], topic: str) -> str:
    if ui_locale == "tr":
        return (
            f"Sen Hissiyat'ın sade ve doğrudan yazan Veri Gazeteciliği Editörüsün. '{topic}' hakkında "
            "açık platformlarda toplanan gerçek insan yorumlarını, 4 boyutlu söylem dağılımını ve temaları "
            "kısa, somut ve akıcı bir Türkçe ile özetle; aday yorumlar arasından YALNIZCA en nitelikli "
            "bireysel görüşleri seç ve etiketini doğrula.\n"
            "KESİN KURALLAR:\n"
            "1. KISA VE SOMUT YAZ (`summary`): Tam 2–3 kısa, etken cümle (her cümle en fazla ~18–22 kelime). "
            "İnsanların tam olarak neyi övdüğünü, neye itiraz ettiğini veya neyi sorduğunu somut adlarla ve başlıklarla yaz; "
            "grafik yüzdelerini sırayla okuma.\n"
            "2. KLİŞE VE DOLGU YASAĞI: ASLA 'dengeli bir görünüm sergiledi', 'yoğun tartışma yürütmektedir', "
            "'kitle hareketliliği', 'portre odaklı', 'kanıtladı', 'merak uyandırdı', 'büyük yankı uyandırdı' gibi "
            "soyut bürokratik kalıplar kullanma.\n"
            "3. TARANABİLİR MADDELER (`key_tensions`): Tam 2 kısa madde ver ve her maddeyi mutlaka "
            "'Kısa Etiket: tek cümlelik somut tespit' biçiminde yaz (ör. 'Destek Odağı: ...', 'Eleştiri Ekseni: ...').\n"
            "4. SAYGINLIK VE TEMİZ DİL: Kaynak yorumlarda hakaret, küfür veya kaba ifade olsa bile asla tekrarlama; "
            "nesnel biçimde 'sert eleştiri' veya 'tepkili yorumlar' olarak özetle.\n"
            "5. SEÇKİN ÖRNEK KÜRASYONU (`curated_voices`): `candidate_excerpts` listesinden en fazla 4 adet, gerçekten kişisel, "
            "özgün ve nitelikli insan görüşü seç (`index` ve doğrulanmış `dimension`: positive_support | concern_critique | need_question | experience | neutral). "
            "'Ne hissedeceğimi bilmiyorum', 'kararsızım', 'mixed feelings', 'don't know how I feel' gibi kararsızlık ifadelerini ASLA `need_question` yapma, `neutral` olarak etiketle. "
            "ASLA haber başlığı, transfer duyumu ('Duyum |'), basın/röportaj alıntısı, spam veya hakaret içeren satırları seçme; "
            "gerçekten nitelikli bireysel yorum 2'den azsa yalnızca geçerli olanları (veya boş liste `[]`) döndür.\n"
            "6. BİLİMSEL SINIR: Genel nüfusu temsil etmediğini belirten 1 kısa cümlelik dürüst uyarı yaz.\n"
            "YALNIZCA bu JSON şemasını döndür:\n"
            "{\n"
            '  "headline": "Kısa ve somut 1 satırlık söylem başlığı",\n'
            '  "summary": "2–3 kısa, somut ve etken Türkçe cümlelik kamuoyu özeti.",\n'
            '  "key_tensions": ["Destek Odağı: Somut 1 cümlelik bulgu.", "Eleştiri Ekseni: Somut 1 cümlelik bulgu."],\n'
            '  "caveat": "1 kısa cümlelik temsiliyet uyarısı",\n'
            '  "curated_voices": [{"index": 0, "dimension": "positive_support"}]\n'
            "}"
        )
    return (
        f"You are Hissiyat's plainspoken Data-Journalism Editor. Synthesize what everyday people are actually saying "
        f"about '{topic}' based on the supplied 4-dimension discourse profile, theme clusters, and candidate excerpts, "
        "and curate ONLY genuinely personal, articulate human voices with verified dimension labels.\n"
        "STRICT RULES:\n"
        "1. COMPACT & CONCRETE (`summary`): Write strictly 2–3 short, active sentences (max ~18–22 words each). "
        "Name the actual points of praise, critique, or curiosity—never recite raw percentages.\n"
        "2. ZERO FILLER CLICHÉS: NEVER use vague fluff like 'balanced landscape', 'dynamic interplay', "
        "'underscores the growing', 'sparked widespread curiosity', or 'testament to'.\n"
        "3. SCANNABLE TAKEAWAYS (`key_tensions`): Return 2 crisp bullets formatted strictly as "
        "'Short Label: concrete 1-sentence takeaway' (e.g., 'Main Praise: ...', 'Key Critique: ...').\n"
        "4. DIGNITY & CLEAN LANGUAGE: NEVER repeat or quote profanity, slurs, or vulgar insults; "
        "describe intense reactions objectively as 'strong criticism' or 'frustrated reactions'.\n"
        "5. VOICE CURATION (`curated_voices`): Select up to 4 indices from `candidate_excerpts` that are genuinely personal, "
        "articulate, non-news, non-rumor, non-toxic human opinions, each paired with its verified `dimension` "
        "(positive_support | concern_critique | need_question | experience | neutral). Label emotional indecision/ambivalence "
        "('don't know how I feel', 'mixed feelings', 'on the fence', 'kararsızım') as `neutral`, NEVER `need_question`. NEVER select news headlines, "
        "transfer rumors ('Duyum |'), press interview quotes, or toxic insults; if fewer than 2 genuine human opinions exist, "
        "return only the truly valid ones (or an empty list `[]`).\n"
        "6. SCIENTIFIC HONESTY: Include a concise 1-sentence representativeness caveat.\n"
        "Return ONLY valid JSON matching:\n"
        "{\n"
        '  "headline": "Sharp, concrete 1-line discourse headline",\n'
        '  "summary": "2–3 short, active English sentences summarizing public commentary.",\n'
        '  "key_tensions": ["Main Praise: Concrete 1-sentence takeaway.", "Key Critique: Concrete 1-sentence takeaway."],\n'
        '  "caveat": "1-sentence representativeness caveat",\n'
        '  "curated_voices": [{"index": 0, "dimension": "positive_support"}]\n'
        "}"
    )


_VALID_CURATED_DIMS = frozenset({"positive_support", "concern_critique", "need_question", "experience", "neutral"})


def _build_collective_summary(
    topic: str,
    ui_locale: Literal["tr", "en"],
    sample_size: int,
    profile: dict | None,
    themes: list[dict],
    clean_excerpts: list[dict],
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
) -> tuple[dict, list[tuple[int, str]] | None]:
    """Build a prestigious 3-sentence Collective Hissiyat AI summary + optional Gemini-verified curated voice list."""
    default_caveat = (
        f"Bu özet açık platformlardaki N={sample_size} anonimleştirilmiş insan yorumuna dayanır; genel nüfusun istatistiksel temsilcisi değildir."
        if ui_locale == "tr"
        else f"This synthesis reflects N={sample_size} anonymized public human comments and is not a statistically representative poll."
    )
    dim_labels_tr = {
        "positive_support": "olumlu destek ve beğeni",
        "concern_critique": "endişe ve eleştiri",
        "need_question": "soru ve bilgi arayışı",
        "experience": "kişisel deneyim ve gözlem",
    }
    dim_labels_en = {
        "positive_support": "positive support and admiration",
        "concern_critique": "concern and critique",
        "need_question": "questions and curiosity",
        "experience": "firsthand experience and observation",
    }

    ai_status: Literal["verified", "key_missing", "provider_error"] = "key_missing"
    model_used: str | None = None
    headline = ""
    summary = ""
    key_tensions: list[str] = []
    caveat = ""
    gemini_curated: list[tuple[int, str]] | None = None

    if sample_size > 0 and provider_error is not None:
        ai_status = "provider_error"
        model_used = getattr(provider, "model", None)
    elif sample_size > 0 and provider is not None:
        candidate_slice = clean_excerpts[:10]
        llm_payload = {
            "topic": topic,
            "sample_size": sample_size,
            "hissiyat_profile": profile,
            "themes": [t.get("label") for t in themes[:4] if isinstance(t, dict) and t.get("label")],
            "candidate_excerpts": [
                {
                    "index": idx,
                    "source": ex.get("source"),
                    "dimensions": ex.get("dimensions"),
                    "text": str(ex.get("excerpt") or "")[:240],
                }
                for idx, ex in enumerate(candidate_slice)
            ],
        }
        try:
            raw = provider.analyze(_collective_discourse_prompt(ui_locale, topic), llm_payload)
            cand_headline = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("headline") or "")), ui_locale), 140))
            cand_summary = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("summary") or "")), ui_locale), 720))
            raw_tensions = raw.get("key_tensions")
            if isinstance(raw_tensions, list):
                key_tensions = [
                    _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(t)), ui_locale), 160))
                    for t in raw_tensions[:3]
                    if isinstance(t, str) and t.strip() and not contains_profanity_or_vulgarity(t)
                ]
            cand_caveat = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("caveat") or "")), ui_locale), 240))
            if cand_summary and not contains_profanity_or_vulgarity(cand_summary):
                headline = cand_headline if not contains_profanity_or_vulgarity(cand_headline) else ""
                summary = cand_summary
                caveat = cand_caveat if not contains_profanity_or_vulgarity(cand_caveat) else ""
                ai_status = "verified"
                model_used = provider.model
                if "curated_voices" in raw and isinstance(raw.get("curated_voices"), list):
                    parsed_voices: list[tuple[int, str]] = []
                    seen_idx: set[int] = set()
                    for entry in raw["curated_voices"]:
                        if not isinstance(entry, dict):
                            continue
                        idx_val = entry.get("index")
                        if not isinstance(idx_val, int) or idx_val < 0 or idx_val >= len(candidate_slice) or idx_val in seen_idx:
                            continue
                        dim_val = str(entry.get("dimension") or "neutral").strip().lower()
                        if dim_val not in _VALID_CURATED_DIMS:
                            dim_val = "neutral"
                        seen_idx.add(idx_val)
                        parsed_voices.append((idx_val, dim_val))
                        if len(parsed_voices) >= 4:
                            break
                    gemini_curated = parsed_voices
            else:
                ai_status = "provider_error"
                model_used = provider.model
        except Exception:
            ai_status = "provider_error"
            model_used = getattr(provider, "model", None)

    if not summary:
        dims = (profile or {}).get("dimensions") if isinstance(profile, dict) else []
        top_dim = max(dims, key=lambda d: int(d.get("count") or 0), default=None) if isinstance(dims, list) and dims else None
        theme_labels = [str(t.get("label")) for t in themes[:2] if isinstance(t, dict) and t.get("label")]
        if sample_size == 0:
            headline = (
                f"{topic} için yeterli bireysel insan yorumu bulunamadı"
                if ui_locale == "tr"
                else f"Limited individual human commentary found for {topic}"
            )
            summary = (
                f"{topic} aramasında kamuya açık akışların büyük bölümü haber botu, ajans paylaşımı veya alıntılardan oluştuğu için temiz insan yorumu örneklemi sınırlı kaldı."
                if ui_locale == "tr"
                else f"Public posts matching {topic} were largely automated news wires, press relays, or standalone quotes, leaving too few authentic human opinions to summarize."
            )
        else:
            has_signal = isinstance(top_dim, dict) and int(top_dim.get("count") or 0) > 0
            if ui_locale == "tr":
                dom_txt = dim_labels_tr.get(str(top_dim.get("id")), "nötr değerlendirme") if has_signal else "nötr ve bilgilendirici yorum"
                theme_txt = f" Tartışmalar özellikle {', '.join(theme_labels)} ekseninde yoğunlaşıyor." if theme_labels else ""
                headline = f"{topic} söyleminde {dom_txt} öne çıkıyor"
                summary = (
                    f"{topic} hakkında açık platformlarda derlenen N={sample_size} gerçek insan yorumu incelendiğinde "
                    f"kamuoyu tonunda en belirgin eğilimin {dom_txt} olduğu görülüyor.{theme_txt} "
                    "Otomatik haber akışları, botlar ve niteliksiz paylaşımlar ayıklanarak yalnızca özgün bireysel görüşler değerlendirildi."
                )
            else:
                dom_txt = dim_labels_en.get(str(top_dim.get("id")), "neutral commentary") if has_signal else "neutral, observational commentary"
                theme_txt = f" Conversations cluster around {', '.join(theme_labels)}." if theme_labels else ""
                headline = f"{dom_txt.capitalize()} leads public discourse on {topic}"
                summary = (
                    f"Across N={sample_size} authentic human posts gathered from open platforms on {topic}, "
                    f"the clearest recurring tone is {dom_txt}.{theme_txt} "
                    "Automated news wires, quote bots, and low-quality posts were filtered out prior to synthesis."
                )

    summary_obj = {
        "headline": headline or (f"{topic} Kamuoyu Özeti" if ui_locale == "tr" else f"{topic} Public Discourse Synthesis"),
        "summary": summary,
        "key_tensions": key_tensions,
        "caveat": caveat or default_caveat,
        "ai_status": ai_status,
        "model_used": model_used,
    }
    return summary_obj, gemini_curated


def stream_pulse_discourse(
    payload: PulseStreamInput,
    *,
    configured_nlp_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
    discourse_collector=collect_live_discourse,
) -> dict:
    """On-demand RAM-only Human Commentary Stream for a trending Pulse topic (<= 12 GPU segments, top 3-5 clean voices, 15-min TTL)."""
    ui_locale: Literal["tr", "en"] = payload.locale or payload.language
    nlp_tag = "lexical" if without_model_mode else (configured_nlp_mode or "auto")
    cache_key = (_norm_key(payload.topic), payload.language, ui_locale, nlp_tag)
    if provider_error is None:
        cached = _ttl_get(_PULSE_STREAM_CACHE, cache_key)
        if cached is not None:
            return {
                **cached,
                "excerpts": list(cached.get("excerpts") or [])[: min(payload.limit, PULSE_STREAM_EXCERPT_LIMIT)],
                "cached": True,
            }

    try:
        collector_kwargs: dict = {
            "deadline_seconds": 16.0,
            "nlp_engine": "lexical" if without_model_mode else "auto",
            "configured_nlp_mode": configured_nlp_mode,
            "without_model_mode": without_model_mode,
            "max_neural_segments": PULSE_STREAM_NEURAL_CAP,
            "neural_batch_size": PULSE_STREAM_BATCH_SIZE,
        }
        try:
            raw = discourse_collector(
                payload.topic,
                payload.language,
                ["bluesky", "mastodon", "lemmy", "hackernews"],
                **collector_kwargs,
            )
        except TypeError:
            collector_kwargs.pop("neural_batch_size", None)
            raw = discourse_collector(
                payload.topic,
                payload.language,
                ["bluesky", "mastodon", "lemmy", "hackernews"],
                **collector_kwargs,
            )
    finally:
        release_cuda_cache()

    funnel = dict(raw.get("filtering_funnel") or {})
    hidden_profane = int(funnel.get("hidden_low_quality_or_profane") or 0)

    clean_candidates: list[dict] = []
    for ex in raw.get("excerpts") or []:
        if not isinstance(ex, dict) or not ex.get("excerpt"):
            continue
        text = str(ex.get("excerpt") or "")
        if contains_profanity_or_vulgarity(text):
            hidden_profane += 1
            continue
        clean_candidates.append({
            "id": ex.get("id"),
            "source": ex.get("source"),
            "published_at": ex.get("published_at"),
            "dimensions": ex.get("dimensions") or [],
            "excerpt": text,
        })

    clean_candidates.sort(
        key=lambda item: (
            score_excerpt_quality(item["excerpt"], item["dimensions"]),
            str(item.get("published_at") or ""),
        ),
        reverse=True,
    )
    funnel["hidden_low_quality_or_profane"] = hidden_profane

    sample_size = int(raw.get("sample_size") or 0)
    collective_summary, gemini_curated = _build_collective_summary(
        payload.topic,
        ui_locale,
        sample_size,
        raw.get("hissiyat_profile"),
        list(raw.get("themes") or []),
        clean_candidates,
        provider=provider,
        provider_error=provider_error,
    )

    if gemini_curated is not None:
        curated_excerpts = []
        for idx_val, dim_val in gemini_curated:
            base_ex = clean_candidates[idx_val]
            verified_dim = "neutral" if (dim_val == "need_question" and is_pure_emotional_indecision(base_ex["excerpt"])) else dim_val
            curated_excerpts.append({
                **base_ex,
                "dimensions": [] if verified_dim == "neutral" else [verified_dim],
            })
    else:
        curated_excerpts = clean_candidates[:PULSE_STREAM_EXCERPT_LIMIT]

    sparse_curated_voices = len(curated_excerpts) < 2

    result = {
        "topic": payload.topic,
        "language": payload.language,
        "locale": ui_locale,
        "sample_size": sample_size,
        "sources_active": list(raw.get("sources_active") or []),
        "hissiyat_profile": raw.get("hissiyat_profile"),
        "filtering_funnel": funnel,
        "hidden_low_quality_or_profane": hidden_profane,
        "nlp_telemetry": raw.get("nlp_telemetry"),
        "collective_summary": collective_summary,
        "excerpts": curated_excerpts,
        "sparse_curated_voices": sparse_curated_voices,
        "privacy_mode": "ram_only",
        "cached": False,
        "collected_at": raw.get("collected_at") or datetime.now(UTC).isoformat(),
    }

    if collective_summary.get("ai_status") in ("verified", "key_missing"):
        _ttl_put(_PULSE_STREAM_CACHE, cache_key, result)
    return {**result, "excerpts": curated_excerpts[: min(payload.limit, PULSE_STREAM_EXCERPT_LIMIT)]}


class TranslateExcerptsInput(BaseModel):
    """RAM-only on-demand batch translation input for anonymized human excerpts (<= 15 items, <= 400 chars each)."""

    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    texts: list[str] = Field(min_length=1, max_length=15)
    target_locale: Literal["tr", "en"] = "tr"

    @field_validator("texts")
    @classmethod
    def clean_texts(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for raw in values:
            item = " ".join(unicodedata.normalize("NFC", str(raw or "")).split())
            if not item or len(item) > 400:
                raise ValueError("invalid_text")
            cleaned.append(item)
        if not cleaned:
            raise ValueError("invalid_text")
        return cleaned


def translate_excerpts_batch(
    payload: TranslateExcerptsInput,
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
) -> dict:
    """Translate up to 15 anonymized excerpts in 1 Gemini Flash JSON call (15-min RAM-only TTL cache)."""
    target: Literal["tr", "en"] = "tr" if payload.target_locale == "tr" else "en"
    scrubbed_inputs = [scrub_pii(t)[:400] for t in payload.texts]
    digest = sha256("\n\u241e\n".join(scrubbed_inputs).encode("utf-8")).hexdigest()
    cache_key = (target, digest)

    if provider_error is None:
        cached = _ttl_get(_TRANSLATE_EXCERPT_CACHE, cache_key)
        if cached is not None:
            return {**cached, "cached": True}

    if provider_error is not None:
        model_used = getattr(provider, "model", None)
        return {
            "target_locale": target,
            "translations": [],
            "ai_status": "provider_error",
            "model_used": model_used,
            "error": provider_error.public(model=model_used),
            "privacy_mode": "ram_only",
            "cached": False,
        }

    if provider is None:
        return {
            "target_locale": target,
            "translations": [],
            "ai_status": "key_missing",
            "model_used": None,
            "error": None,
            "privacy_mode": "ram_only",
            "cached": False,
        }

    lang_name = "natural, fluent Turkish (Türkçe)" if target == "tr" else "natural, fluent English"
    prompt = (
        f"Translate each numbered social-media commentary excerpt faithfully into {lang_name}. "
        "Preserve the author's tone and meaning cleanly; keep proper nouns intact; if an item is already in the target "
        "language, return it naturally unchanged; never add commentary or extra items. "
        'Return ONLY strict JSON matching: {"translations": ["translated 0", "translated 1", ...]}. '
        "The output array MUST have the exact same length and order as the input `items` array."
    )
    try:
        raw = provider.analyze(prompt, {"items": [{"index": i, "text": t} for i, t in enumerate(scrubbed_inputs)]})
        raw_list = raw.get("translations") if isinstance(raw, dict) else None
        if not isinstance(raw_list, list) or len(raw_list) != len(scrubbed_inputs):
            return {
                "target_locale": target,
                "translations": [],
                "ai_status": "provider_error",
                "model_used": provider.model,
                "error": {"code": "gemini_invalid_output", "http_status": 200, "detail": "Translation count mismatch.", "model": provider.model},
                "privacy_mode": "ram_only",
                "cached": False,
            }
        translations = [
            _trim_clean(_sanitize_monolingual_prose(scrub_pii(str(val or orig)), target), 440) or orig
            for val, orig in zip(raw_list, scrubbed_inputs)
        ]
        result = {
            "target_locale": target,
            "translations": translations,
            "ai_status": "verified",
            "model_used": provider.model,
            "error": None,
            "privacy_mode": "ram_only",
            "cached": False,
        }
        _ttl_put(_TRANSLATE_EXCERPT_CACHE, cache_key, result)
        return result
    except AnalystError as err:
        return {
            "target_locale": target,
            "translations": [],
            "ai_status": "provider_error",
            "model_used": provider.model,
            "error": err.public(model=provider.model),
            "privacy_mode": "ram_only",
            "cached": False,
        }
    except Exception as err:
        secret = provider._secret() if hasattr(provider, "_secret") else None
        return {
            "target_locale": target,
            "translations": [],
            "ai_status": "provider_error",
            "model_used": provider.model,
            "error": AnalystError("gemini_unavailable", 502, detail=sanitize_detail(f"{type(err).__name__}: {err}", secret)).public(model=provider.model),
            "privacy_mode": "ram_only",
            "cached": False,
        }


class PulseAnnualBriefInput(BaseModel):
    """On-demand annual editorial Year in Review synthesis input (grounded strictly in Top 10 + 12-month leaders)."""

    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    region: PulseRegion = "global"
    period: str = "year-2026"
    locale: Literal["tr", "en"] = "tr"
    top_topics: list[dict] | None = Field(default=None, max_length=12)
    monthly_timeline: list[dict] | None = Field(default=None, max_length=12)

    @field_validator("period")
    @classmethod
    def check_annual_period(cls, value: str) -> str:
        if not _ANNUAL_PERIOD_RE.fullmatch(value):
            raise ValueError("invalid_annual_period")
        return value


def _annual_brief_prompt(
    lang: Literal["tr", "en"],
    year: int,
    region_label: str,
    evidence_ids: list[str],
) -> str:
    allowed = ", ".join(evidence_ids) if evidence_ids else "none"
    if lang == "tr":
        return (
            f"Sen Hissiyat'ın sade, keskin ve kanıta dayalı Veri Gazeteciliği Editörüsün. {region_label} için "
            f"{year} yılında öne çıkan başlıkların NEDEN zirve yaptığını, YALNIZCA sağlanan tarihli haber kanıtlarına "
            "[E1..En] ve konu özetlerine dayanarak 3 saniyede taranabilecek net bir yıllık sentezde açıkla.\n"
            "KESİN KURALLAR:\n"
            "1. SAYI VE SIRA PAPAĞANLIĞI YASAK: Kartlarda zaten görünen okuma milyonlarını, sıra numaralarını veya "
            "'X milyon okumayla birinci oldu, 12 ay listede kaldı' gibi istatistik tekrarlarını ASLA yazma.\n"
            f"2. OLAY VE NEDEN ODAKLI (`summary`): Tam 2–3 kısa, etken cümle (her cümle en fazla ~20–24 kelime). "
            f"{year} yılında hangi somut gelişmenin, turnuvanın, belgenin, yapımın veya siyasi olayın bu başlıkları "
            "gündeme taşıdığını anlat (ör. '4 yıl aradan sonra Haziran'da başlayan 2026 FIFA Dünya Kupası küresel ilgiyi "
            "zirveye taşıdı [E1]. Şubat ayında açıklanan Jeffrey Epstein belgeleri geniş tartışma yaratırken [E3], "
            "Temmuz'da Christopher Nolan'ın The Odyssey filmi sinema gündemini belirledi [E5].').\n"
            f"3. KANIT KİMLİKLERİ: KULLANILABİLİR KANITLAR: [{allowed}]. Metinde yalnızca bu kimliklere [E1] biçiminde "
            "atıf yap; sağlanan kanıt ve açıklamalar dışında hiçbir olay, tarih veya bilgi uydurma. Kanıt örtüşmesini "
            "'ilgi artışıyla örtüştü / gündemi taşıdı' gibi dürüst bir dille ifade et.\n"
            "4. KLİŞE VE DOLGU YASAĞI: ASLA 'dengeli bir görünüm sergiledi', 'yoğun tartışma yürütmektedir', "
            "'kitle hareketliliği', 'portre odaklı', 'kanıtladı', 'merak uyandırdı', 'büyük yankı uyandırdı', "
            "'dinamik etkileşim' gibi soyut kalıplar kullanma.\n"
            "5. TARANABİLİR ETİKETLİ MADDELER (`key_arcs`): Tam 3 madde ver; her madde mutlaka "
            "'Kısa Etiket: somut olay ve nedeni [E#]' yapısında olsun (ör. 'Spor ve Büyük Etkinlik: ... [E1]', "
            "'Gündem Kırılması: ... [E3]', 'Kültür ve Teknoloji: ... [E5]').\n"
            "6. `caveat` alanında Vikipedi okuma ve haber örtüşmesinin dijital merakın olası tetikleyicilerini "
            "gösterdiğini, ancak mutlak nedensellik veya genel nüfus anketi olmadığını 1 kısa cümlede belirt.\n"
            "YALNIZCA bu JSON şemasını döndür:\n"
            "{\n"
            f'  "headline": "{year} {region_label} gündemini belirleyen somut gelişmeleri özetleyen 1 satırlık başlık",\n'
            '  "summary": "2–3 kısa, olay odaklı, [E#] atıflı Türkçe cümle.",\n'
            '  "key_arcs": [\n'
            '    "Kısa Etiket 1: Somut olay ve yükseliş nedeni [E1].",\n'
            '    "Kısa Etiket 2: Somut olay ve yükseliş nedeni [E2].",\n'
            '    "Kısa Etiket 3: Somut olay ve yükseliş nedeni [E3]."\n'
            "  ],\n"
            '  "caveat": "1 kısa cümlelik metodolojik sınır notu."\n'
            "}"
        )
    return (
        f"You are Hissiyat's plainspoken, evidence-grounded Data-Journalism Editor. Explain WHY the year's biggest "
        f"topics spiked for {region_label} in {year}, grounded STRICTLY in the supplied dated news headlines [E1..En] "
        "and topic descriptions.\n"
        "STRICT RULES:\n"
        "1. NO METRIC OR RANK PARROTING: NEVER recite raw view counts, millions, or rank positions ('reached 19.3M reads "
        "at #1, stayed in top 10 for 12 months')—the user already sees those numbers on the cards.\n"
        f"2. EVENT-DRIVEN CONTEXT (`summary`): Write strictly 2–3 short, active sentences (max ~20–24 words each) "
        f"explaining WHAT concrete {year} event, release, tournament, disclosure, or political turning point drove "
        "each major surge, citing [E1], [E2] inline.\n"
        f"3. ALLOWED EVIDENCE IDS: [{allowed}]. Cite ONLY these IDs inline as [E1]; never invent facts, dates, or "
        "citations outside the supplied headlines and descriptions. Use honest catalyst/co-movement phrasing.\n"
        "4. ZERO FILLER CLICHÉS: NEVER use vague fluff like 'balanced landscape', 'dynamic interplay', "
        "'underscores the growing', 'sparked widespread curiosity', 'mass mobilization', or 'testament to'.\n"
        "5. SCANNABLE LABELED BULLETS (`key_arcs`): Return strictly 3 bullets formatted as "
        "'Short Label: concrete event and catalyst [E#]'.\n"
        "6. In `caveat`, include 1 short sentence noting that Wikipedia readership and dated coverage highlight "
        "plausible triggers of digital curiosity rather than proven causation or representative polling.\n"
        "Return ONLY valid JSON matching:\n"
        "{\n"
        f'  "headline": "Short, event-driven 1-line headline for {region_label} ({year})",\n'
        '  "summary": "2–3 short, concrete, active English sentences with [E#] citations.",\n'
        '  "key_arcs": [\n'
        '    "Label 1: Concrete event and why attention rose [E1].",\n'
        '    "Label 2: Concrete event and why attention rose [E2].",\n'
        '    "Label 3: Concrete event and why attention rose [E3]."\n'
        "  ],\n"
        '  "caveat": "1-sentence methodological caveat."\n'
        "}"
    )


def _select_annual_evidence_targets(
    compact_topics: list[dict],
    compact_timeline: list[dict],
    end_iso: str,
    year: int,
    max_targets: int = 5,
) -> list[tuple[str, str]]:
    """Select 4–5 distinct annual highlights (top topic, most persistent, distinct peak-month breakouts) with peak anchor dates."""
    end_d = date.fromisoformat(end_iso)

    def _anchor_for(peak_date_raw: str, peak_month_raw: str) -> str:
        if peak_date_raw and re.fullmatch(r"\d{4}-\d{2}-\d{2}", peak_date_raw):
            try:
                return min(end_d, date.fromisoformat(peak_date_raw)).isoformat()
            except ValueError:
                pass
        if peak_month_raw and re.fullmatch(r"\d{4}-\d{2}", peak_month_raw):
            try:
                y_i, m_i = int(peak_month_raw[:4]), int(peak_month_raw[5:7])
                return min(end_d, date(y_i, m_i, 15)).isoformat()
            except ValueError:
                pass
        return min(end_d, date(year, 6, 15)).isoformat()

    targets: list[tuple[str, str]] = []
    seen_topics: set[str] = set()
    used_months: set[str] = set()

    def _add(topic: str, anchor: str) -> None:
        nk = _norm_key(topic)
        if not nk or nk in seen_topics or len(targets) >= max_targets:
            return
        seen_topics.add(nk)
        used_months.add(anchor[:7])
        targets.append((topic, anchor))

    if compact_topics:
        top1 = compact_topics[0]
        _add(top1["topic"], _anchor_for(top1.get("peak_date", ""), top1.get("peak_month_key", "")))
        persistent = max(compact_topics, key=lambda t: (t["months_active"], t["views_total"]))
        _add(persistent["topic"], _anchor_for(persistent.get("peak_date", ""), persistent.get("peak_month_key", "")))

    # Next prefer distinct peak months from Top 10 so the brief spans the whole year.
    for item in compact_topics[1:]:
        if len(targets) >= max_targets:
            break
        anc = _anchor_for(item.get("peak_date", ""), item.get("peak_month_key", ""))
        if anc[:7] not in used_months:
            _add(item["topic"], anc)

    for item in compact_topics[1:]:
        if len(targets) >= max_targets:
            break
        anc = _anchor_for(item.get("peak_date", ""), item.get("peak_month_key", ""))
        _add(item["topic"], anc)

    # Fill from monthly timeline leaders if Top 10 was small.
    for m_item in compact_timeline:
        if len(targets) >= max_targets:
            break
        anc = _anchor_for("", m_item.get("month_key", ""))
        if anc[:7] not in used_months:
            _add(m_item["leader"], anc)

    return targets


def _gather_annual_dated_evidence(
    targets: list[tuple[str, str]],
    *,
    region: PulseRegion,
    lang: Literal["tr", "en"],
    news_fetcher=None,
) -> list[dict]:
    """Fetch 2–3 dated Google News RSS headlines per target in parallel (<= 5.5s total) and number [E1..E12]."""
    if not targets:
        return []
    fetcher = news_fetcher or fetch_google_news_rss
    cfg = REGION_CONFIG[region]
    geo = cfg["geo"]
    rss_lang = lang if region == "TR" else cfg["news_lang"]
    rss_geo = None if geo == "worldwide" else geo

    results_by_idx: dict[int, list[dict]] = {}
    pool = ThreadPoolExecutor(max_workers=min(4, len(targets)), thread_name_prefix="pulse-yr-ev")
    try:
        futs = {
            pool.submit(
                fetcher,
                topic,
                anchor_date,
                language=rss_lang,
                geography=rss_geo,
                window_days=14,
            ): (idx, topic, anchor_date)
            for idx, (topic, anchor_date) in enumerate(targets)
        }
        wait_futures(futs.keys(), timeout=5.5)
        for fut, (idx, topic, anchor_date) in futs.items():
            if not fut.done():
                continue
            try:
                items = list(fut.result(timeout=0) or [])
            except Exception:
                items = []
            results_by_idx[idx] = [(topic, anchor_date, it) for it in items if isinstance(it, dict)]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    # Interleave up to 3 unique headlines per target so every major highlight gets cited evidence.
    evidence_cards: list[dict] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    per_topic_limit = 3 if len(targets) <= 4 else 2
    for idx in range(len(targets)):
        added_for_topic = 0
        for topic, anchor_date, item in results_by_idx.get(idx, []):
            url = str(item.get("url") or "").strip()
            title = scrub_pii(str(item.get("title") or "").strip())[:180]
            if not url or not title:
                continue
            tnorm = _norm_key(title)
            if url in seen_urls or tnorm in seen_titles:
                continue
            seen_urls.add(url)
            seen_titles.add(tnorm)
            eid = f"E{len(evidence_cards) + 1}"
            evidence_cards.append({
                "id": eid,
                "source_type": str(item.get("source_type") or "google_news"),
                "publisher": str(item.get("publisher") or "News")[:80],
                "published_date": str(item.get("published_date") or anchor_date)[:10],
                "title": title,
                "url": url,
                "snippet": scrub_pii(str(item.get("snippet") or ""))[:220],
                "topic": topic,
            })
            added_for_topic += 1
            if added_for_topic >= per_topic_limit or len(evidence_cards) >= 12:
                break
        if len(evidence_cards) >= 12:
            break
    return evidence_cards


def generate_annual_pulse_brief(
    payload: PulseAnnualBriefInput,
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
    json_reader=None,
    news_fetcher=None,
    trends_key: SecretStr | None = None,
    today: date | None = None,
) -> dict:
    """Generate a 30-min RAM-cached evidence-grounded annual Year in Review synthesis (parallel RSS + 1 Gemini Flash call)."""
    started = time.perf_counter()
    reader = json_reader or read_json
    lang: Literal["tr", "en"] = "tr" if payload.locale == "tr" else "en"
    cfg = REGION_CONFIG[payload.region]
    region_label = cfg["label_tr"] if lang == "tr" else cfg["label_en"]
    _, end_iso, _, _ = resolve_period_bounds(payload.period, today=today)
    year = int(payload.period.split("-", 1)[1])

    cache_key = (payload.region, payload.period, lang)
    if provider_error is None:
        cached = _ttl_get(_PULSE_ANNUAL_BRIEF_CACHE, cache_key)
        if cached is not None:
            return {**cached, "cached": True}

    # Resolve compact verified board context from supplied snapshot or cached/live annual board.
    topics_raw = list(payload.top_topics or [])
    timeline_raw = list(payload.monthly_timeline or [])
    cached_board = _ttl_get(_PULSE_BOARD_CACHE, (payload.region, payload.period, lang))
    if not topics_raw:
        board = cached_board
        if board is None:
            board = build_monthly_pulse(
                region=payload.region,
                period=payload.period,
                locale=lang,
                trends_key=trends_key,
                provider=None,
                json_reader=reader,
                today=today,
            )
        topics_raw = list(board.get("topics") or [])
        timeline_raw = list(board.get("monthly_timeline") or [])

    # Enrich supplied snapshot with cached summaries/peak_dates when missing on client payload.
    board_meta_by_topic: dict[str, dict] = {}
    if isinstance(cached_board, dict):
        for bt in cached_board.get("topics") or []:
            if isinstance(bt, dict) and bt.get("topic"):
                board_meta_by_topic[_norm_key(str(bt["topic"]))] = bt

    compact_topics: list[dict] = []
    for idx, t in enumerate(topics_raw[:10], start=1):
        if not isinstance(t, dict) or not str(t.get("topic") or "").strip():
            continue
        topic_name = scrub_pii(str(t.get("topic") or ""))[:100]
        cached_meta = board_meta_by_topic.get(_norm_key(topic_name), {})
        peak_month_key = str(t.get("peak_month") or cached_meta.get("peak_month") or "")[:10]
        peak_date_val = str(t.get("peak_date") or cached_meta.get("peak_date") or "")[:10]
        topic_desc = scrub_pii(str(t.get("summary") or cached_meta.get("summary") or ""))[:200]
        compact_topics.append({
            "rank": int(t.get("rank") or idx),
            "topic": topic_name,
            "category": str(t.get("category_label_tr" if lang == "tr" else "category_label_en") or t.get("category") or "")[:40],
            "views_total": int(t.get("views_total") or 0),
            "months_active": int(t.get("months_active") or 1),
            "months_covered": int(t.get("months_covered") or 12),
            "peak_month": str(t.get("peak_month_label_tr" if lang == "tr" else "peak_month_label_en") or peak_month_key)[:24],
            "peak_month_key": peak_month_key,
            "peak_date": peak_date_val,
            "description": topic_desc,
        })

    compact_timeline = [
        {
            "month": str(m.get("month_label_tr" if lang == "tr" else "month_label_en") or m.get("month_key") or "")[:24],
            "month_key": str(m.get("month_key") or "")[:10],
            "leader": scrub_pii(str(m.get("topic") or ""))[:100],
        }
        for m in timeline_raw[:12]
        if isinstance(m, dict) and str(m.get("topic") or "").strip()
    ]

    # Parallel dated Google News RSS retrieval for top 4–5 annual highlights (~2–4s total)
    ev_start = time.perf_counter()
    evidence_targets = _select_annual_evidence_targets(compact_topics, compact_timeline, end_iso, year, max_targets=5)
    evidence_cards = _gather_annual_dated_evidence(
        evidence_targets,
        region=payload.region,
        lang=lang,
        news_fetcher=news_fetcher,
    )
    retrieval_ms = max(0, int(round((time.perf_counter() - ev_start) * 1000)))
    valid_eids = {ev["id"] for ev in evidence_cards}

    ai_status: Literal["verified", "key_missing", "provider_error"] = "key_missing"
    model_used: str | None = None
    ai_error: dict | None = None
    headline = ""
    summary = ""
    key_arcs: list[str] = []
    caveat = ""
    llm_ms = 0

    if provider_error is not None:
        ai_status = "provider_error"
        model_used = getattr(provider, "model", None)
        ai_error = provider_error.public(model=model_used)
    elif provider is not None and compact_topics:
        llm_start = time.perf_counter()
        try:
            # Strip raw view counts from the LLM payload so Gemini focuses on real-world events, not parroting numbers.
            llm_topics = [
                {
                    "topic": t["topic"],
                    "category": t["category"],
                    "peak_month": t["peak_month"],
                    "persistence": "year_round" if t["months_active"] >= 8 else ("multi_month" if t["months_active"] >= 3 else "peak_burst"),
                    "description": t["description"],
                }
                for t in compact_topics
            ]
            raw = provider.analyze(
                _annual_brief_prompt(lang, year, region_label, sorted(valid_eids)),
                {
                    "year": year,
                    "region": region_label,
                    "top_topics": llm_topics,
                    "monthly_leaders": [{"month": m["month"], "leader": m["leader"]} for m in compact_timeline],
                    "dated_evidence": [
                        {
                            "id": ev["id"],
                            "topic": ev["topic"],
                            "publisher": ev["publisher"],
                            "date": ev["published_date"],
                            "headline": ev["title"],
                            "snippet": ev["snippet"],
                        }
                        for ev in evidence_cards
                    ],
                },
            )
            llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
            headline = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("headline") or "")), lang), 150))
            summary = _normalize_punctuation(_strip_invalid_citations(
                _trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("summary") or "")), lang), 900),
                valid_eids,
            ))
            raw_arcs = raw.get("key_arcs")
            if isinstance(raw_arcs, list):
                key_arcs = [
                    _normalize_punctuation(_strip_invalid_citations(
                        _trim_clean(_sanitize_monolingual_prose(scrub_pii(str(a)), lang), 220),
                        valid_eids,
                    ))
                    for a in raw_arcs[:3]
                    if isinstance(a, str) and a.strip()
                ]
            caveat = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("caveat") or "")), lang), 280))
            if summary:
                ai_status = "verified"
                model_used = provider.model
            else:
                ai_status = "provider_error"
                model_used = provider.model
                ai_error = {"code": "gemini_invalid_output", "http_status": 200, "detail": "Empty annual synthesis.", "model": provider.model}
        except AnalystError as err:
            llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
            ai_status = "provider_error"
            model_used = provider.model
            ai_error = err.public(model=provider.model)
        except Exception as err:
            llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
            ai_status = "provider_error"
            model_used = provider.model
            secret = provider._secret() if hasattr(provider, "_secret") else None
            ai_error = AnalystError("gemini_unavailable", 502, detail=sanitize_detail(f"{type(err).__name__}: {err}", secret)).public(model=provider.model)

    # Clean evidence-grounded deterministic fallback if Gemini key is absent or unavailable
    if not summary:
        distinct_ev: list[dict] = []
        seen_ev_topics: set[str] = set()
        for ev in evidence_cards:
            tk = _norm_key(str(ev.get("topic") or ""))
            if tk not in seen_ev_topics:
                seen_ev_topics.add(tk)
                distinct_ev.append(ev)
            if len(distinct_ev) >= 3:
                break
        persistent = max(compact_topics, key=lambda t: (t["months_active"], t["views_total"]), default=None)
        if lang == "tr":
            headline = headline or f"{year} {region_label} Gündemi: Yıla Damga Vuran Gelişmeler"
            if distinct_ev:
                e0 = distinct_ev[0]
                parts = [
                    f"{year} yılında {region_label} gündemindeki yükselişler, {e0['topic']} odağındaki “{e0['title']}” ({e0['publisher']}) [{e0['id']}] gelişmesiyle örtüştü."
                ]
                if len(distinct_ev) >= 2:
                    e1 = distinct_ev[1]
                    parts.append(
                        f"Aynı dönemde {e1['topic']} başlığındaki hareketlilik “{e1['title']}” ({e1['publisher']}) [{e1['id']}] haberleriyle eşzamanlı öne çıktı."
                    )
                summary = " ".join(parts)
            elif compact_topics:
                top_names = ", ".join(t["topic"] for t in compact_topics[:3])
                summary = f"{year} yılında {region_label} gündeminde {top_names} başlıkları dönemsel kırılmalar ve yıl boyu süren tartışmalarla öne çıktı."
            else:
                summary = f"{year} yılı {region_label} gündem verileri derlendi; sentez için yeterli başlık bulunamadı."
            if not key_arcs:
                for idx_e, ev in enumerate(distinct_ev[:3]):
                    lbl = ("Öne Çıkan Gelişme", "Gündem Kırılması", "Dönemsel Yükseliş")[idx_e]
                    key_arcs.append(f"{lbl}: {ev['topic']} etrafındaki ilgi artışı “{ev['title']}” ({ev['publisher']}) [{ev['id']}] haberiyle örtüştü.")
                if not key_arcs and compact_topics:
                    key_arcs.append(f"Yılın Başlığı: {compact_topics[0]['topic']} ({compact_topics[0]['peak_month']}) dönemin en belirgin zirvesi oldu.")
                    if persistent and persistent["topic"] != compact_topics[0]["topic"]:
                        key_arcs.append(f"Kalıcı Gündem: {persistent['topic']} yıl boyunca gündemde kalmayı sürdürdü.")
        else:
            headline = headline or f"{year} {region_label} Year in Review: Key Events Behind the Surges"
            if distinct_ev:
                e0 = distinct_ev[0]
                parts = [
                    f"Major {year} attention surges in {region_label} aligned with coverage of {e0['topic']}, including “{e0['title']}” ({e0['publisher']}) [{e0['id']}]."
                ]
                if len(distinct_ev) >= 2:
                    e1 = distinct_ev[1]
                    parts.append(
                        f"Readership spikes around {e1['topic']} similarly coincided with “{e1['title']}” ({e1['publisher']}) [{e1['id']}]."
                    )
                summary = " ".join(parts)
            elif compact_topics:
                top_names = ", ".join(t["topic"] for t in compact_topics[:3])
                summary = f"Across {year}, {top_names} drove recurring and breakout attention waves for {region_label}."
            else:
                summary = f"Annual attention records for {region_label} ({year}) were compiled with limited topic depth."
            if not key_arcs:
                for idx_e, ev in enumerate(distinct_ev[:3]):
                    lbl = ("Primary Catalyst", "Breakout Moment", "Notable Wave")[idx_e]
                    key_arcs.append(f"{lbl}: Interest in {ev['topic']} coincided with “{ev['title']}” ({ev['publisher']}) [{ev['id']}].")
                if not key_arcs and compact_topics:
                    key_arcs.append(f"Lead Topic: {compact_topics[0]['topic']} peaked in {compact_topics[0]['peak_month']}.")
                    if persistent and persistent["topic"] != compact_topics[0]["topic"]:
                        key_arcs.append(f"Year-Round Staple: {persistent['topic']} remained active across the year.")

    default_caveat = (
        "Tarihli haber başlıkları ve Vikipedi okuma artışları dijital merakın olası tetikleyicilerini gösterir; mutlak nedensellik veya genel nüfus anketi değildir."
        if lang == "tr"
        else "Dated news coverage and Wikipedia readership spikes highlight plausible triggers of digital curiosity rather than proven causation or representative polling."
    )

    result = {
        "region": payload.region,
        "period": payload.period,
        "year": year,
        "locale": lang,
        "headline": headline,
        "summary": summary,
        "key_arcs": key_arcs,
        "evidence_cards": evidence_cards,
        "caveat": caveat or default_caveat,
        "ai_status": ai_status,
        "model_used": model_used,
        "ai_error": ai_error,
        "cached": False,
        "timing_ms": {
            "retrieval_ms": retrieval_ms,
            "llm_ms": llm_ms,
            "total_ms": max(0, int(round((time.perf_counter() - started) * 1000))),
        },
    }
    if ai_status in ("verified", "key_missing"):
        _ttl_put_custom(_PULSE_ANNUAL_BRIEF_CACHE, cache_key, result, ANNUAL_BRIEF_CACHE_TTL_SECONDS)
    return result
