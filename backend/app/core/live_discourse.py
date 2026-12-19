"""Live public discourse collector, strict TR/EN language filtering, bilingual Hissiyat NLP, and Gemini brief."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import UTC, datetime
from hashlib import sha256
import random
import re
import threading
import time
from typing import Literal
import unicodedata
from urllib.parse import quote
import warnings

from app.core.event_analyst import AnalystError, EventAnalystProvider, call_provider_analyze, sanitize_detail
from app.core.expression_signals import (
    classify_hissiyat_dimensions,
    hissiyat_profile,
    is_pure_emotional_indecision,
)
from app.core.hybrid_nlp import NlpEngineRequest, classify_hissiyat_batch, configured_nlp_engine_mode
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
CURATION_CACHE_TTL = 15 * 60
CURATION_CACHE_MAX_ENTRIES = 128
SOCIAL_RETRY_MAX_ATTEMPTS = 2
SOCIAL_RETRY_BASE_SECONDS = 0.4
SOCIAL_RETRY_JITTER_SECONDS = 0.4
_WIKI_PAREN_DISAMBIG_RE = re.compile(r"\s*\([^()]{1,48}\)\s*$")
_SEARCH_OPERATOR_PUNCT_RE = re.compile(r'[:;/|—–"“”]+')
PUBLIC_DISCOURSE_SOURCES = ("bluesky", "mastodon", "lemmy", "hackernews")
DISCOURSE_SOURCES = (*PUBLIC_DISCOURSE_SOURCES, "wikimedia_talk")
DiscourseSourceName = Literal["bluesky", "mastodon", "lemmy", "hackernews", "wikimedia_talk"]

# Bluesky AppView (`api.bsky.app`) serves unauthenticated searchPosts with HTTP 200,
# whereas `public.api.bsky.app` returns edge HTTP 403 Forbidden for searchPosts.
BSKY_PRIMARY_SEARCH_ENDPOINT = "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts"
MASTODON_INSTANCES = ("https://mastodon.social", "https://mastodon.online")
HN_SEARCH_BY_DATE_ENDPOINT = "https://hn.algolia.com/api/v1/search_by_date"
HN_SEARCH_ENDPOINT = "https://hn.algolia.com/api/v1/search"

DEFAULT_MAX_PER_SOURCE = 60
BSKY_MAX_RAW_POSTS = 160
BSKY_MAX_PAGES = 3
MAX_EXCERPTS = 25
MAX_EDITORIAL_EXCERPTS = 10
EXCERPT_MAX_CHARS = 280
USER_AGENT = "HissiyatResearch/1.0 (https://github.com/sevderk/Hissiyat; academic research)"

_CACHE_LOCK = threading.Lock()
_DISCOURSE_CACHE: dict[tuple, tuple[float, dict]] = {}
_COLLECTIVE_CURATION_CACHE: dict[tuple, tuple[float, tuple[dict, list[tuple[int, str]] | None]]] = {}

# Exclusive Turkish letters (never appear in English, German, French, or Spanish).
_TR_EXCLUSIVE_CHARS = frozenset("ğĞıİşŞ")
_TR_ALL_DIACRITICS = frozenset("çğışöüÇĞİŞÖÜ")
_GERMAN_CHARS = frozenset("ßäÄ")
# Vietnamese-exclusive letters & tone-marked vowels (never appear in Turkish or English).
_VIETNAMESE_CHARS_RE = re.compile(
    r"[ăđơưĂĐƠƯảãạắằẳẵặấầẩẫậẻẽẹếềểễệỉĩịỏõọốồổỗộớờởỡợủũụứừửữựỷỹỵ]"
)
_FOREIGN_SIGNATURE_WORDS = frozenset({
    "con", "del", "los", "las", "para", "por", "decimos", "también", "tambien",
    "pero", "muy", "sobre", "según", "segun", "ingles", "inglés", "porque",
    "les", "des", "dans", "pour", "avec", "mais", "sont", "cette", "não", "della",
})

_TR_WORDS = frozenset({
    "ve", "bir", "bu", "için", "icin", "ile", "ama", "fakat", "ancak", "çok", "cok", "daha", "gibi", "olarak",
    "kadar", "değil", "degil", "var", "yok", "olan", "oldu", "olur", "olmuş", "olduğu", "nasıl", "nasil", "neden",
    "niye", "şimdi", "simdi", "bence", "gerçekten", "gercekten", "arkadaşlar", "türkiye", "turkiye", "istanbul",
    "ankara", "izmir", "evet", "hayır", "artık", "artik", "benim", "bizim", "onun", "bunlar", "şöyle", "böyle",
    "sonra", "önce", "üzerine", "göre", "karşı", "çünkü", "cunku", "zaten", "sadece", "hem", "veya", "yine",
    "bile", "her", "hiç", "hic", "tüm", "bütün", "kendi", "arasında", "hakkında", "tarafından", "bugün", "bugun",
    "yarın", "dün", "güzel", "guzel", "iyi", "kötü", "kotu", "büyük", "küçük", "yeni", "eski", "insan", "insanlar",
    "ülke", "şehir", "harika", "efsane", "helal", "olsun", "mutlu", "oyuncu", "yetenek", "maç", "mac", "gol",
    "asist", "bambaşka", "bambaska", "keşke", "keske", "valla", "vallahi", "abi", "hocam", "hoca", "takım",
    "takim", "oynadı", "oynadi", "oynuyor", "müthiş", "muthis", "süper", "bravo", "tebrikler", "kral", "sanki",
})
_TR_SUFFIX_RE = re.compile(
    r"(?:[iıuü]yor\w*|acak\w*|ecek\w*|dığını|diğini|duğunu|düğünü|ması\b|mesi\b|lardan\b|lerden\b|"
    r"ların\b|lerin\b|daki\b|deki\b|taki\b|teki\b|mıyorum|miyorum|mıyor|miyor|yorum\b|yoruz\b)\b"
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
    "los", "las", "del", "por", "con", "una", "para", "como", "pero", "más", "esta", "este",
    "son", "está", "não", "che", "della", "decimos", "también", "tambien", "muy", "sobre",
    "según", "segun", "ingles", "inglés", "porque", "cuando", "donde", "mejor", "partido",
})


def clear_discourse_cache() -> None:
    with _CACHE_LOCK:
        _DISCOURSE_CACHE.clear()
        _COLLECTIVE_CURATION_CACHE.clear()


def _tokenize_lower(text: str) -> list[str]:
    lowered = text.replace("İ", "i").replace("I", "ı").lower()
    return re.findall(r"(?u)\b[^\W\d_]{2,}\b", lowered)


def detect_language(text: str) -> Literal["tr", "en", "other", "unknown"]:
    """Strict Turkish vs English vs foreign-language classifier."""
    if not text:
        return "unknown"
    if any(ch in _GERMAN_CHARS for ch in text) or _VIETNAMESE_CHARS_RE.search(text):
        return "other"

    tr_exclusive = sum(1 for ch in text if ch in _TR_EXCLUSIVE_CHARS)
    tr_diacritics = sum(1 for ch in text if ch in _TR_ALL_DIACRITICS)
    tokens = _tokenize_lower(text)
    token_set = set(tokens)

    # Clear Spanish / French / Portuguese function-word signature (>= 2 hits) rejects foreign leaks
    # even when mixed with English words (e.g., "Con Vinícius Júnior... en ingles le decimos...").
    if tr_exclusive == 0 and len(token_set & _FOREIGN_SIGNATURE_WORDS) >= 2:
        return "other"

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
    # For Turkish, accept explicit `tr` declaration when diacritics exist OR zero foreign/English stopwords appear.
    decl = (declared_language or "").lower().split("-")[0]
    if target_language == "tr":
        if decl != "tr":
            return False
        if any(ch in _TR_ALL_DIACRITICS for ch in text):
            return True
        tokens = set(_tokenize_lower(text))
        return not (tokens & (_EN_WORDS | _OTHER_EURO_WORDS))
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
    # Automated trend-scraper / SEO / RSS news-wire, gambling & cross-posting bot services
    r"#trends?\s+today\s+for\b|\btrending\s+now\s+in\b|\btop\s+\d+\s+trends\b|"
    r"\bdetaylar\s+(?:sitede|haberimizde|linkte|biyografide|bio['’]?da)\b|"
    r"\bhaberin\s+devam[ıi]\s*(?:sitede|linkte|için|icin)?\b|\bdevam[ıi]\s+sitede\b|"
    r"\bdevam[ıi]\s+(?:x['’]?te|twitter['’]?da|i[çc]in)\s*:?|"
    r"(?:^|\s)#(?:t[üu]rk[çc]ehaber|sondakikahaber|haberbot|rssbot|newsbot)\b|"
    r"\bread\s+more\s+at\b|\bfull\s+story\s+(?:here|at)\b|"
    r"utm_source=(?:dlvr\.it|ifttt|zapier|hootsuite|buffer|rss)\b|\bdlvr\.it\b|"
    r"utm_medium=mastodon\b|\b(?:via|powered\s+by)\s+(?:dlvr\.it|ifttt|zapier)\b|"
    # Pirate movie / streaming SEO spam & automated AI/bot footer signatures
    r"\bt[üu]rk[çc]e\s+dublaj\b|\bhd\s+izle\b|\bfull\s+izle\b|\btek\s+par[çc]a\s+izle\b|"
    r"\baltyaz[ıi]l[ıi]\s+izle\b|\bwatch\s+online\s+free\b|\bfull\s+movie\s+hd\b|"
    r"\bile\s+[üu]retilmi[şs]\s+ve\s+yay[ıi]nlanm[ıi][şs]t[ıi]r\b|\botomatik\s+olarak\s+yay[ıi]nlanm[ıi][şs]t[ıi]r\b|"
    r"\bgenerated\s+and\s+posted\s+by\b|\bautomated\s+post\s+by\b|"
    r"^\s*(?:duyum|video\s*&\s*bilgi|son\s+dakika|özel\s+haber|ozel\s+haber|özel)\s*[|:\-–—]|"
    r"\bw88(?:\s+dark)?\b|\b1xbet\b|\bbet365\b|\bcasino\b|\bslots?\b|\bcanl[ıi]\s+bahis\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)
_PROMO_OR_LIVESTREAM_RE = re.compile(
    r"(?:"
    r"🚨\s*live\b|\bgoing\s+live\b|\bnow\s+live\b|\bwe['’]?re\s+live\b|\bi['’]?m\s+live\b|"
    r"\bjoin\s+us\s*!|\bjoin\s+me\b[^\n]{0,65}\b(?:at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)|on\s+the\b)|"
    r"\bon\s+the\s+[^\n]{2,42}\bchannel\b|\bjust\s+chatting\b|\btwitch(?:\.tv)?\b|"
    r"\bart\s+commissions?\b|\bcommissions?\s+(?:are\s+)?open\b|"
    r"\bsubscribe\s+to\s+(?:my|our)\b|\bcheck\s+out\s+(?:my|our)\s+(?:new\s+)?(?:video|stream|podcast|channel)\b|"
    r"\bcanl[ıi]\s+yay[ıi]nday[ıi]z\b|\byay[ıi]n\s+ba[şs]lad[ıi]\b|\babone\s+olun\b|"
    r"\b[çc]ekili[şs](?:imiz)?\s+(?:ba[şs]lad[ıi]|var|kat[ıi]l)\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)

_PLAIN_OBITUARY_RE = re.compile(
    r"(?:"
    r"\bvefat\s+etti\b|\byasamini\s+yitirdi\b|\bhayatini\s+kaybetti\b|"
    r"\bson\s+yolculuguna\s+ugurland\w*|\byasinda\s+(?:vefat|hayatini\s+kaybetti|yasamini\s+yitirdi)\b|"
    r"\bpassed\s+away\s+at\b|\bdie[ds]\s+at\s+(?:age\s+)?\d{2,3}\b|\bdead\s+at\s+\d{2,3}\b|"
    r"\bson\s+dakika\b"
    r")",
    re.IGNORECASE,
)

_FORMATION_RE = re.compile(r"\(\s*[345]-[1-5]-[1-5](?:-[1-3])?\s*\)")
_LINEUP_SLOT_RE = re.compile(r"(?:^|\s)(?:[1-9]|1[01])[-.)]\s*[^\s\d]{2,}")
_INLINE_HASHTAG_RE = re.compile(r"#[\wçğıöşüÇĞİŞÖÜ]+", re.UNICODE)
_URL_FRAGMENT_TOKENS = frozenset({"http", "https", "www", "com", "org", "net", "html", "amp", "utm", "href"})

_FOLD_MAP = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
    "â": "a", "î": "i", "û": "u",
})


def _fold_tr_ascii(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("İ", "i").replace("I", "ı").lower().translate(_FOLD_MAP)


# Strict in-RAM news/portal/aggregator/bot account gate (inspected transiently & discarded before scrub).
# Intentionally excludes generic fan words (spor, futbol, sports, football, official) so real fans survive.
_NEWS_BOT_EXACT_TOKENS = frozenset({
    "haber", "haberler", "haberleri", "news", "gazete", "gazetesi", "ajans", "ajansi",
    "bot", "rss", "feed", "tv", "press", "media", "journal", "times", "daily", "wire",
    "portal", "desk", "updates", "sofascore", "whoscored", "fotmob", "breaking", "alerts",
    "sondakika", "breakingnews", "ajansspor", "ntvspor", "trtspor", "stargazete", "fanatik",
    "fotomaç", "fotomac", "sporx", "mackolik", "marca", "espn", "reuters", "anadoluajansi",
})
_NEWS_BOT_COMPOUND_SUFFIX_RE = re.compile(
    r"(?:^[a-z0-9]{2,}(?:haber|haberler|haberleri|news|gazete|gazetesi|ajans|bot|rss|feed|"
    r"press|media|times|daily|wire|portal|desk|updates|alerts|sofascore|tv)$|"
    r"^(?:haber|news|gazete|ajans|breaking|sofascore|rss|feed)[a-z0-9]{2,}$)"
)


def is_news_or_bot_account(*identifiers: str | None, is_bot_flag: bool = False) -> bool:
    """Transiently inspect author handle/display name in RAM to reject news portals & bots.

    Privacy invariant: inputs are never stored, logged, returned, or exported.
    """
    if is_bot_flag:
        return True
    for raw in identifiers:
        if not raw or not isinstance(raw, str):
            continue
        folded = _fold_tr_ascii(raw)
        # Strip common social host suffixes (bsky.social, mastodon.social, etc.) before inspecting.
        primary = re.sub(r"\.(?:bsky\.social|mastodon\.\w+|social|online|world|app|com|org|net|tr)\b", "", folded)
        tokens = [t for t in re.split(r"[^a-z0-9]+", primary) if t]
        for tok in tokens:
            if tok in _NEWS_BOT_EXACT_TOKENS:
                return True
            if _NEWS_BOT_COMPOUND_SUFFIX_RE.match(tok):
                return True
    return False


_FIRST_PERSON_HUMAN_RE = re.compile(
    r"\b(?:"
    # Turkish 1st-person opinion / viewing / emotion verbs, pronouns & fan voice
    r"ben\b|bence\b|benim\b|bana\b|biz\b|bizce\b|bizim\b|"
    r"izliyorum|izledim|izledik|gordum|gorduk|dusunu\w*|sanmiyorum|saniyorum|"
    r"bayildim|sevindim|uzuldum|begendim|begeniyorum|destekliyorum|korkuyorum|"
    r"inaniyorum|inanamiyorum|hissediyorum|istiyorum|bekliyorum|biliyorum|bilmiyorum|"
    r"edebildigimizi|dusunmuyorum|bizzat|sahsen|keske\b|yaa+\b|valla\w*|harbiden\b|"
    r"helal\b|efsane\b|harika\b|muhtesem\b|muthis\b|bravo\b|"
    # English 1st-person commentary & expressive human slang (never match Turkish apostrophe suffixes like Güler'i)
    r"(?<!['’])\bi\b|(?<!['’])\bi'(?:m|ve|d|ll)\b|my\b|me\b|we\b|we're\b|our\b|"
    r"honestly\b|personally\b|imo\b|imho\b|ngl\b|tbh\b|bro\b|man\b|omg\b|wtf\b|na+h+\b|"
    r"love\b|loved\b|hate\b|hated\b|wish\b|hope\b|think\b|thought\b|feel\b|felt\b|unreal\b"
    r")",
    re.IGNORECASE,
)

_NEWS_URL_PATH_RE = re.compile(
    r"(?:/(?:haber|haberler|spor|futbol|news|sport|sports|football|soccer|article|articles|"
    r"story|stories|match|live|202\d/\d{2})/|"
    r"(?:reuters|bbc|espn|marca|as\.com|goal\.com|theathletic|skysports|guardian|"
    r"ntvspor|fanatik|fotomac|sporx|hurriyet|milliyet|sabah|sozcu|stargazete|cumhuriyet|"
    r"haberturk|cnnturk|trthaber|trtspor|aa\.com\.tr|beinsports|sofascore|fotmob|whoscored)\.)",
    re.IGNORECASE,
)

_LINK_DROP_BOILERPLATE_RE = re.compile(
    r"(?:"
    r"\b(?:read|more\s+on\s+[a-z0-9._-]+|daha\s+fazlas[ıi]|detaylar|devam[ıi]|source|via)\s*:|"
    r"\bmore\s+at\s+the\s+link\b|\bfull\s+(?:story|report|article)\b|\blink\s+in\s+(?:bio|thread)\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)


def _extract_bluesky_external_uri(post: dict) -> str | None:
    """Return external link-card URI transiently in RAM (never stored or returned)."""
    if not isinstance(post, dict):
        return None
    for container in (post.get("embed"), (post.get("record") or {}).get("embed")):
        if not isinstance(container, dict):
            continue
        etype = str(container.get("$type") or "")
        if "embed.external" in etype:
            ext = container.get("external")
            if isinstance(ext, dict) and isinstance(ext.get("uri"), str):
                return ext["uri"]
        if "recordWithMedia" in etype:
            media = container.get("media")
            if isinstance(media, dict) and "embed.external" in str(media.get("$type") or ""):
                ext = media.get("external")
                if isinstance(ext, dict) and isinstance(ext.get("uri"), str):
                    return ext["uri"]
    return None


def _is_bluesky_link_card_news_drop(post: dict, raw_text: str, cleaned_text: str) -> bool:
    """Exclude pure link-drop news cards lacking genuine first-person commentary."""
    uri = _extract_bluesky_external_uri(post)
    if not uri:
        return False
    folded = _fold_tr_ascii(cleaned_text)
    if _FIRST_PERSON_HUMAN_RE.search(folded):
        return False
    # Pure link-card shares with boilerplate or known news-portal URLs are news drops.
    if _LINK_DROP_BOILERPLATE_RE.search(raw_text) or _LINK_DROP_BOILERPLATE_RE.search(cleaned_text):
        return True
    if _NEWS_URL_PATH_RE.search(uri):
        return True
    return False


def _is_passing_analogy_only(phrase_pat: str, t_folded: str) -> bool:
    """Return True if the topic only appears inside a passing analogy or pet/musical namesake anecdote."""
    analogy_pat = (
        r"\b(?:(?:robotic|ai|digital|modern|local|human)\s+)?equivalent\s+of\s+(?:a|an)\s+"
        + phrase_pat
    )
    pet_or_namesake_pat = (
        r"\b(?:dog|cat|puppy|kitten|pet|horse|hamster|parrot|goldfish|turtle)\s+(?:is\s+)?(?:called|named)\s+"
        + phrase_pat
        + r"|\bnamed\s+(?:my|our|his|her|their|the)\s+(?:dog|cat|puppy|kitten|pet|horse)\s+"
        + phrase_pat
        + r"|\bnamed\s+after\s+(?:the\s+musical\b(?:[^\n.!?;]{0,50}"
        + phrase_pat
        + r")?|[^\n.!?;]{0,60}"
        + phrase_pat
        + r")"
    )
    matched_any = False
    stripped = t_folded
    for pat in (analogy_pat, pet_or_namesake_pat):
        if re.search(pat, stripped):
            matched_any = True
            stripped = re.sub(pat, " ", stripped)
    if not matched_any:
        return False
    return not bool(re.search(phrase_pat, stripped))


def matches_query_relevance(query: str, text: str) -> bool:
    """Enforce strict adjacent phrase match for multi-word queries (allowing TR suffixes/apostrophes)."""
    q_folded = _fold_tr_ascii(normalize_discourse_search_query(query))
    q_words = [w for w in re.findall(r"[a-z0-9]+", q_folded) if len(w) >= 2]
    if not q_words:
        return True
    t_folded = _fold_tr_ascii(text)
    if len(q_words) >= 2:
        # Adjacent phrase allowing spaces, punctuation, apostrophes, or Turkish case suffixes on final word.
        phrase_pat = r"\b" + r"[\s'’.\-_]+".join(re.escape(w) for w in q_words) + r"[a-z0-9]*\b"
        if re.search(phrase_pat, t_folded):
            return not _is_passing_analogy_only(phrase_pat, t_folded)
        # Also allow compact hashtag form like #ardaguler.
        compact = "".join(q_words)
        if len(compact) >= 5 and re.search(rf"(?:^|[^a-z0-9])#?{re.escape(compact)}[a-z0-9]*\b", t_folded):
            return True
        return False
    # Single-word query: require whole-word stem match.
    single_pat = rf"\b{re.escape(q_words[0])}[a-z0-9]*\b"
    if re.search(single_pat, t_folded):
        return not _is_passing_analogy_only(single_pat, t_folded)
    return False


_MINUTE_STAMP_RE = re.compile(r"\b\d{1,3}(?:\+\d{1,2})?['’](?:\s|$|[.,)\-])")
_SCORELINE_RE = re.compile(r"\b\d{1,2}\s*[-–:]\s*\d{1,2}\b")
_FLAG_PREFIX_RE = re.compile(r"^\s*(?:[🚨⚡📊📈🏁⚽🏎📰•▪]\ufe0f?\s*)*[\U0001F1E6-\U0001F1FF]{2}\s+")
_FLAG_ANY_RE = re.compile(r"[\U0001F1E6-\U0001F1FF]{2}")
_STAT_MILESTONE_WIRE_RE = re.compile(
    r"(?:\bin\s+20\d{2},?\s+.{2,80}\bbecame\s+the\s+(?:only|first|youngest)\b|"
    r"\b(?:only|first|youngest)\s+(?:driver|player|rookie|athlete)\s+(?:in\s+history|ever|since\s+\d{4}|to\s+(?:win|score|finish|lead))\b)",
    re.IGNORECASE,
)
_NEWS_DIGEST_PUBLISHER_RE = re.compile(
    r"\b(?:daily\s+mail|huffpost(?:\s+uk|\s+us)?|bbc\s+sport|bbc\s+news|sky\s+sports?|the\s+guardian|"
    r"the\s+telegraph|the\s+times|the\s+sun|express|mirror|independent|espn|reuters|associated\s+press|"
    r"autosport|motorsport(?:\.com)?|planetf1|racefans|the\s+race|marca|diario\s+as|gazzetta|l['’]equipe|"
    r"cnn|fox\s+news|nbc\s+news|new\s+york\s+times|washington\s+post|bloomberg|financial\s+times|"
    r"hürriyet|milliyet|sabah|sözcü|ntv\s*spor|trt\s*spor|fanatik|fotomaç)\s*:",
    re.IGNORECASE | re.UNICODE,
)
_BRACKET_CLUB_PREFIX_RE = re.compile(r"^\s*\[[A-Z0-9]{2,8}\]\s+")
_WIRE_DASH_LEAD_RE = re.compile(r"^\s*[A-ZÇĞİÖŞÜ][\w\s.'-]{2,34}\s+[—–]\s+", re.UNICODE)
# Third-person press-conference / interview quote relay bots
# (e.g., `1/2 🚨 🇹🇷 José Mourinho: "..."`, `🚨 Fede Valverde: "..."`, `🤍 🐢 Kylian Mbappé on ...: "..."`).
_PRESS_QUOTE_RELAY_RE = re.compile(
    r'^\s*(?:[^\w\s]\s*|\d/\d\s*|[\U0001F1E6-\U0001F1FF]{2}\s*)*'
    r'[A-ZÇĞİÖŞÜ][^\n:]{2,64}:\s*["“«]',
    re.UNICODE,
)
# Journalist / reporter interview-quote relays
# (e.g., `Asked Lewis Hamilton about his recent trip to Egypt and the Rafah border: "..."`,
# `I spoke to X about ...: "..."`, `... ile konuştuk: "..."`).
_REPORTER_INTERVIEW_RELAY_RE = re.compile(
    r'^\s*(?:[^\w\s]\s*|\d/\d\s*)*'
    r'(?:'
    r'(?:(?:i|we)\s+)?(?:asked|spoke\s+(?:to|with)|caught\s+up\s+with|interviewed|chatted\s+with|talked\s+to)\s+'
    r'[^\n"“«]{2,160}?\b(?:about|on|regarding|after|ahead\s+of)\b[^\n"“«]{0,160}?["“«]'
    r'|'
    r'[^\n"“«]{2,80}?\b(?:ile\s+konu[şs]tu[km]?|ile\s+g[öo]r[üu][şs]t[üu][km]?|[\'’]a\s+.{2,60}\bsordu[km]?)\s*:\s*["“«]'
    r')',
    re.IGNORECASE | re.UNICODE,
)
# News aggregators, press-conference / YouTube / podcast relays & third-person 🗣️ press blurbs.
_AGGREGATOR_OR_PRESS_RELAY_RE = re.compile(
    r"(?:"
    r"^\s*(?:[^\w\s]\s*)*developing\s*[·|:\-–—]|"
    r"\breported\s+by\s+[^\n]{2,90}?\band\s+\d+\s+more\s+outlets?\b|"
    r"\blive\s+map\s*:|"
    r"\bfia\s+drivers['’]?\s+press\s+conference\b|"
    r"\b(?:pre|post)[- ]?(?:race|match|qualifying)\s+press\s+conference\b|"
    r"\byoutube\s+video\s+by\b|"
    r"\breferring\s+to\s+[^\n]{1,90}?\bpodcast\b|"
    r"^\s*(?:[^\w\s]\s*)*🗣️|"
    r"\breflects\s+on\s+[^\n]{2,90}?\band\s+remains\s+confident\b|"
    r"\bon\s+proving\s+(?:his|her|their)\s+doubters\s+wrong\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)
_MATCH_HEADLINE_SCORE_RE = re.compile(
    r"(?:^|[\n|·:]\s*)[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\s]{1,22}\s+\d{1,2}\s*[-–]\s*\d{1,2}\s+[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\s]{1,22}(?:\s*$|[\s|·,:–—\-])",
    re.UNICODE,
)
# Direct interview quote relays (e.g., `Berke Özer: — Evet benim yapmış olduğum bir hata var...`)
# and ALL-CAPS news bulletin prefixes (e.g., `G20'NİN ZİRVESİ: ...`, `SON DAKİKA: ...`).
_INTERVIEW_QUOTE_DASH_RE = re.compile(
    r'^\s*(?:[^\w\s]\s*)*[A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+){1,2}\s*:\s*[—–\-""“«]',
    re.UNICODE,
)
_ALLCAPS_HEADER_PREFIX_RE = re.compile(
    r"^\s*(?:[^\w\s]\s*)*[A-ZÇĞİÖŞÜ0-9][A-ZÇĞİÖŞÜ0-9\s'’]{5,34}:\s",
    re.UNICODE,
)
_TABLOID_BULLETIN_UNCONDITIONAL_RE = re.compile(
    r"(?:\ben\s+iyi\s+futbolcusu\s+secildi\b|\bayin(?:in)?\s+futbolcusu\b|"
    r"\bmuthis\s+hamle\s+geldi\b|\bresmi\s+macta\s+gorev\s+yapti\b)",
    re.IGNORECASE,
)
# Standalone attributed quote posts (e.g. `"You're only supposed to blow the bloody doors off!" — Michael Caine`,
# `"Some men just want to watch the world burn." --Michael Caine`)
_STANDALONE_QUOTE_RE = re.compile(
    r'^\s*["“«>].{10,320}(?:—|–|--)\s*[A-ZÇĞİÖŞÜ][^\n]{2,48}\s*$',
    re.UNICODE | re.DOTALL,
)

# Deterministic bilingual profanity, slur & crude vulgarity display shield.
# Preserves statistical honesty in aggregate N while keeping displayed excerpts clean and scholarly.
_PROFANITY_OR_VULGARITY_RE = re.compile(
    r"(?:"
    # Turkish explicit profanity, slurs & crude anatomical insults (keeps `ç` on `piç` to avoid matching EN `pic`)
    r"\borospu\w*|\bpiç(?:i|in|ine|ini|ler|leri|liği|ligi|sin|tir)?\b|"
    r"\bamk\b|\baq\b|\bo\.?ç\.?\b|\bam[ıi]na\s*koy\w*|\bam[ıi]n[ıi]\b|"
    r"\bsiktir\w*|\bsik(?:im|in|eyim|er|erim|ti|tim|miş|mis|ik|ko|iş)\w*|"
    r"\byarr?ak\w*|\bg[öo]t(?:[üu]|[üu]n|[üu]ne|[üu]n[üu]|veren\w*|l[üu]k\w*|ler\w*)\b|"
    r"\bpu[şs]t\w*|\bibne\w*|\bpezevenk\w*|\bkahpe\w*|\bs[üu]rt[üu]k\w*|"
    r"\b31\s*[çc]ek\w*|\botuz\s*bir\s*[çc]ek\w*|\bt[ıi]rr[ıi]k\w*|"
    r"\bboktan\w*|\bbok\s+gibi\b|\bgerizekal[ıi]\w*|\bsalak(?:lar|s[ıi]n|[çc]a)?\b|"
    r"\bmal\s+(?:m[ıi]s[ıi]n|m[ıi]|herif|adam)\b|"
    r"\bvatan\s+haini\w*|\bhain\s+k[öo]pek\w*|\b[şs]erefsiz\w*|\bal[çc]ak(?:lar|s[ıi]n)?\b|"
    # English explicit profanity, compound/inflected swear words, slurs & crude abuse
    r"\b(?:mother)?fuck(?:ing|in['’]?|ed|er|ers|s|off|wad|wit)?\b|"
    r"\b(?:dog|bull|horse|dip|bat|ape|chick|dumb|holy)?shit(?:ty|ting|s|head|show|post\w*|hole|stain)?\b|"
    r"\bbitch(?:es|ing|y)?\b|\bcunt(?:s)?\b|\bdick(?:head|s)?\b|\bcock(?:sucker|s)?\b|"
    r"\basshole(?:s)?\b|\barsehole(?:s)?\b|\bbastard(?:s)?\b|\bwhore(?:s)?\b|\bslut(?:s|ty)?\b|"
    r"\bmoron(?:s|ic)?\b|\bretard(?:ed|s)?\b|"
    r"\bgenital(?:\s+cuff|ia|s)?\b|\bpenis(?:es)?\b|\bvagina(?:l|s)?\b|\btesticle(?:s)?\b|"
    r"\bnigg(?:er|a)s?\b|\bfaggot(?:s)?\b|\bkike(?:s)?\b|\bspic(?:s)?\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)


def contains_profanity_or_vulgarity(text: str) -> bool:
    """Return True if text contains explicit TR/EN profanity, slurs, or crude vulgarity."""
    if not text or not isinstance(text, str):
        return False
    return bool(_PROFANITY_OR_VULGARITY_RE.search(text))


def score_excerpt_quality(text: str, dimensions: list[str] | tuple[str, ...] = ()) -> float:
    """Score human excerpt quality to surface articulate, substantive, clean voices first."""
    cleaned = " ".join(str(text or "").split())
    if not cleaned or contains_profanity_or_vulgarity(cleaned):
        return -100.0
    score = 0.0
    length = len(cleaned)
    if 75 <= length <= 280:
        score += 3.0
    elif 45 <= length <= 340:
        score += 1.6
    elif length < 30:
        score -= 2.0
    if cleaned[-1] in ".!?…":
        score += 1.0
    if dimensions:
        score += 2.0 + min(0.5, 0.4 * (len(dimensions) - 1))
    folded = _fold_tr_ascii(cleaned)
    if _FIRST_PERSON_HUMAN_RE.search(folded):
        score += 1.2
    words = re.findall(r"(?u)\b\w{2,}\b", cleaned)
    if len(words) >= 12:
        score += 1.0
    elif len(words) < 6:
        score -= 1.2
    hashtags = len(_INLINE_HASHTAG_RE.findall(cleaned))
    if hashtags >= 3:
        score -= 1.5 * (hashtags - 2)
    letters = [ch for ch in cleaned if ch.isalpha()]
    if len(letters) >= 20:
        upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
        if upper_ratio > 0.45:
            score -= 2.5
    return round(score, 3)

_SCORE_TICKER_RE = re.compile(
    r"(?:"
    r"\bgo{3,}l\w*|\b(?:ft|ht)\s*[·|:\-]\s*|\bfull\s*time\b|\bhalf\s*time\b|"
    r"\bsubstitution\s+\d{1,3}|\bkick[- ]?off\b|\bstarting\s+xi\b|"
    r"\b(?:goal|assist|scored)\s+by\b|\byellow\s+card\b|\bred\s+card\b|"
    r"\btop\s+rated\s*:|\b(?:sofascore|whoscored|fotmob)\b|"
    r"\b\d+\s+goals?\s*(?:and|&|\+)\s*\d+\s+assists?\b|"
    r"\b\d+\s+gol\s*(?:ve|&|\+)\s*\d+\s+asist\b|"
    r"\breaches\s+\d+\s+g/a\b|\b\d+\s+g/a\b|🅰️|"
    r"\bin\s+his\s+last\s+\w+\s+.{0,45}\bgames?\s*:|"
    r"\bscores?\s+stoppage[- ]time\s+winner\b|"
    r"\bstuns\s+\w+\s+with\s+a\s+(?:rocket|screamer|curler|free[- ]kick|volley|golazo)\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)

_WIRE_AND_JOURNALISM_RE = re.compile(
    r"(?:"
    # Syndication & news-wire tags
    r"(?:^|\s)[|(/-]\s*(?:aa|dha|iha|reuters|afp|ap)\s*[|)/]?\s*$|"
    r"(?:^|\s)#(?:gununozeti|stargazete|sondakika|haberler|sporhaberleri|futbolhaberleri|breakingnews)\b|"
    r"\bdaha\s+fazlasi\s*:|\bread\s*:|\bmore\s+on\s+[a-z0-9._-]{2,24}\s*:|\bmore\s+at\s+the\s+link\b|"
    # Turkish sports journalism, contract announcements & official-account shares
    r"\bteknik\s+direktoru\b|\bdegerlendirmeler\s+yapti\b|\baciklamalarda\s+bulundu\b|"
    r"\belestiriler(?:e|ine)\s+yanit\b|\bsebebini\s+acikladi\b|\bdinlendirme\s+plani\b|"
    r"\bsorular(?:i|ini)?\s+yanitladi\b|\bo\s+soruya\s+(?:yanit|cevap)\b|\bimzaladi\b|"
    r"\bharekete\s+gecti\b|\btransfer\s+iddiasi\b|\bresmen\s+aciklandi\b|\bkadrodan\s+cikarildi\b|"
    r"\bilk\s+11['’]?(?:de|i)\s+belli\s+oldu\b|\bkarsilasmasinda\s+sahaya\s+cikti\b|"
    r"\b(?:krizi|ayrilik|transfer|sok|veda)\s+mi\s*\?|"
    r"\bresmi\s+hesabindan\b.{0,80}\bpaylasim\w*|"
    r"\bodulu\b.{0,80}\b(?:torenle\s+)?verildi\b|\btorenle\s+verildi\b|\bodulune\s+layik\s+goruldu\b|"
    r"\ben\s+iyi\s+futbolcusu\s+secildi\b|\bayin(?:in)?\s+futbolcusu\b|\bmuthis\s+hamle\s+geldi\b|\bresmi\s+macta\s+gorev\s+yapti\b|"
    r"\b20\d{2}['’]?(?:ye|ya|e|a)\s+kadar\s+[a-z0-9\s]{2,32}['’]?(?:de|da|te|ta)\s*[!.]?\s*$|"
    # English sports journalism, wire leads & highlight/article promos
    r"\bhead\s+coach\s+\w+\s+(?:said|spoke|confirmed|addressed)\b|"
    r"\baccording\s+to\s+(?:marca|espn|fabrizio|diario|the\s+athletic|reuters|bbc|sky\s+sports)\b|"
    r"\bhas\s+reportedly\s+(?:agreed|decided|planned|signed)\b|"
    r"\bofficial\s+(?:statement|document|announcement|fia\s+document)\s*:|"
    r"\bfull\s+match\s+report\b|\bmatch\s+preview\b|"
    r"\bmatchups?\s+that\s+decide\s+it\b|\bdeserves\s+its\s+own\s+highlight\s+reel\b|"
    r"(?:[:\-–—]\s*|\b)ranked\s*$|"
    r"(?:^|[.!?\n]\s*)thoughts\s*\?\s*$"
    r")",
    re.IGNORECASE,
)


def is_news_or_ticker_post(raw_text: str, cleaned_text: str) -> bool:
    """Deterministically exclude live score tickers, wire bots, flag-translated headlines, and press journalism."""
    if not cleaned_text:
        return True
    if _SCORE_TICKER_RE.search(raw_text) or _SCORE_TICKER_RE.search(cleaned_text):
        return True
    # Minute-stamped goal lists (e.g., 51' ... 65' ... 71') or scoreline + minute ticker
    minute_stamps = _MINUTE_STAMP_RE.findall(raw_text)
    if len(minute_stamps) >= 2:
        return True
    if len(minute_stamps) >= 1 and _SCORELINE_RE.search(raw_text) and not _FIRST_PERSON_HUMAN_RE.search(_fold_tr_ascii(cleaned_text)):
        return True
    # Bracketed club wire prefix, dash-separated match wire header, or press-quote relay bots
    if _BRACKET_CLUB_PREFIX_RE.search(raw_text) or _WIRE_DASH_LEAD_RE.search(raw_text):
        return True
    if _PRESS_QUOTE_RELAY_RE.search(raw_text) or _PRESS_QUOTE_RELAY_RE.search(cleaned_text):
        return True
    if _REPORTER_INTERVIEW_RELAY_RE.search(raw_text) or _REPORTER_INTERVIEW_RELAY_RE.search(cleaned_text):
        return True
    if _AGGREGATOR_OR_PRESS_RELAY_RE.search(raw_text) or _AGGREGATOR_OR_PRESS_RELAY_RE.search(cleaned_text):
        return True
    if _STANDALONE_QUOTE_RE.search(raw_text) or _STANDALONE_QUOTE_RE.search(cleaned_text):
        return True
    if _INTERVIEW_QUOTE_DASH_RE.search(raw_text) or _INTERVIEW_QUOTE_DASH_RE.search(cleaned_text):
        return True
    if _ALLCAPS_HEADER_PREFIX_RE.search(raw_text) or _ALLCAPS_HEADER_PREFIX_RE.search(cleaned_text):
        return True

    folded_raw = _fold_tr_ascii(raw_text)
    folded_clean = _fold_tr_ascii(cleaned_text)
    if _TABLOID_BULLETIN_UNCONDITIONAL_RE.search(folded_raw) or _TABLOID_BULLETIN_UNCONDITIONAL_RE.search(folded_clean):
        return True
    has_human_voice = bool(_FIRST_PERSON_HUMAN_RE.search(folded_clean))

    # Bare match scoreline headline (e.g., "Elche 2-3 Real Madrid") without personal commentary
    if _MATCH_HEADLINE_SCORE_RE.search(cleaned_text) and not has_human_voice:
        return True

    # Multi-article news digest roundups (e.g., "Daily Mail: ... - HuffPost UK: ...")
    if len(_NEWS_DIGEST_PUBLISHER_RE.findall(raw_text)) >= 2 or len(_NEWS_DIGEST_PUBLISHER_RE.findall(cleaned_text)) >= 2:
        return True

    # Flag-prefixed machine-translated wire / stat bots (e.g., "^🇹🇷 ...", "^🇮🇹 In 2026, Kimi Antonelli became...")
    if _FLAG_PREFIX_RE.search(raw_text) and not has_human_voice:
        return True
    if _FLAG_ANY_RE.search(raw_text[:28]) and _STAT_MILESTONE_WIRE_RE.search(cleaned_text) and not has_human_voice:
        return True

    # Standalone obituary / death-notice wire bulletins lacking personal first-person reflection
    if (_PLAIN_OBITUARY_RE.search(folded_raw) or _PLAIN_OBITUARY_RE.search(folded_clean)) and not has_human_voice:
        return True

    # News-wire syndication & sports-journalism lead patterns (keep if a human quotes with clear 1st-person voice)
    if _WIRE_AND_JOURNALISM_RE.search(folded_raw) or _WIRE_AND_JOURNALISM_RE.search(folded_clean):
        if not has_human_voice:
            return True
    return False


def _is_lineup_dump(text: str) -> bool:
    """Detect bare tactical football lineup dumps like '(4-2-3-1) 1-Courtois 2-Carvajal ... 10-Arda'."""
    slots = len(_LINEUP_SLOT_RE.findall(text))
    if slots >= 5:
        return True
    if _FORMATION_RE.search(text) and slots >= 3:
        return True
    return False


def is_spam_or_ad_post(raw_text: str, cleaned_text: str) -> bool:
    """Filter out commercial listings, livestream/channel self-promos, RSS bots, lineup dumps, and tag dumps."""
    if not cleaned_text:
        return True
    if _AD_OR_BOT_RE.search(raw_text) or _AD_OR_BOT_RE.search(cleaned_text):
        return True
    if _PROMO_OR_LIVESTREAM_RE.search(raw_text) or _PROMO_OR_LIVESTREAM_RE.search(cleaned_text):
        return True
    if _is_lineup_dump(raw_text) or _is_lineup_dump(cleaned_text):
        return True
    # Reject bare photo/tag dumps where stripping #hashtags leaves fewer than 4 real words.
    without_tags = _INLINE_HASHTAG_RE.sub(" ", cleaned_text)
    real_words = [w for w in re.findall(r"(?u)\b[^\W\d_]{2,}\b", without_tags) if w.lower() not in _URL_FRAGMENT_TOKENS]
    if len(real_words) < 4:
        return True
    return False


def normalize_discourse_search_query(query: str) -> str:
    """Normalize display topic into an operator-safe social search query (preserving display title separately)."""
    cleaned = " ".join(unicodedata.normalize("NFC", str(query or "")).split())
    if not cleaned:
        return ""
    stripped = _WIKI_PAREN_DISAMBIG_RE.sub("", cleaned).strip()
    candidate = stripped if len(stripped) >= 2 else cleaned
    candidate = _SEARCH_OPERATOR_PUNCT_RE.sub(" ", candidate)
    candidate = " ".join(candidate.split()).strip()
    return candidate if len(candidate) >= 2 else cleaned


def _is_transient_social_error(err: ResearchError) -> bool:
    if err.code in ("provider_timeout", "rate_limited"):
        return True
    if err.code == "provider_unavailable" and (err.upstream_status is None or err.upstream_status >= 500):
        return True
    return False


def _fetch_social_json_with_retry(
    endpoint: str,
    params: dict,
    *,
    fetcher=None,
    user_agent: str = USER_AGENT,
    timeout: float = 8.0,
    max_attempts: int = SOCIAL_RETRY_MAX_ATTEMPTS,
) -> object:
    """Bounded transient retry (default 2 attempts with brief jittered backoff) for open social connectors."""
    attempts = max(1, int(max_attempts))
    for attempt in range(attempts):
        try:
            if fetcher is not None:
                return fetcher(endpoint, params)
            return fetch_json(endpoint, params, user_agent=user_agent, timeout=timeout)
        except ResearchError as err:
            if attempt + 1 < attempts and _is_transient_social_error(err):
                if SOCIAL_RETRY_BASE_SECONDS > 0:
                    delay = SOCIAL_RETRY_BASE_SECONDS + random.uniform(0.0, max(0.0, SOCIAL_RETRY_JITTER_SECONDS))
                    time.sleep(delay)
                continue
            raise
    raise ResearchError("provider_unavailable", 502)


def collect_bluesky_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    max_items: int = DEFAULT_MAX_PER_SOURCE,
    fetcher=None,
) -> dict:
    """Collect public Bluesky posts with paginated over-fetching and strict Human-Only funnel gates."""
    search_query = normalize_discourse_search_query(query)
    limit = max(1, min(80, max_items))
    endpoints = (BSKY_PRIMARY_SEARCH_ENDPOINT,) if fetcher is not None else (
        BSKY_PRIMARY_SEARCH_ENDPOINT,
        BSKY_PUBLIC_FALLBACK_ENDPOINT,
    )

    def _call_page(params: dict) -> tuple[list, str | None]:
        last_err: ResearchError | None = None
        for ep in endpoints:
            try:
                payload = _fetch_social_json_with_retry(
                    ep, params, fetcher=fetcher, user_agent=USER_AGENT, timeout=7.5,
                )
                posts = payload.get("posts") if isinstance(payload, dict) else None
                if isinstance(posts, list):
                    cursor = payload.get("cursor") if isinstance(payload.get("cursor"), str) else None
                    return posts, cursor
            except ResearchError as err:
                last_err = err
                continue
        if last_err is not None:
            raise last_err
        return [], None

    raw_posts: list[dict] = []
    seen_uris: set[str] = set()
    bsky_deadline = time.monotonic() + 6.5

    def _append_unique(batch: list) -> int:
        added = 0
        for post in batch:
            if not isinstance(post, dict):
                continue
            uri = post.get("uri")
            if uri and uri in seen_uris:
                continue
            if uri:
                seen_uris.add(uri)
            raw_posts.append(post)
            added += 1
        return added

    try:
        cursor: str | None = None
        for page_idx in range(BSKY_MAX_PAGES):
            if page_idx > 0 and (not cursor or len(raw_posts) >= BSKY_MAX_RAW_POSTS or time.monotonic() >= bsky_deadline):
                break
            params: dict = {"q": search_query, "lang": language, "sort": "latest", "limit": 100}
            if cursor:
                params["cursor"] = cursor
            try:
                page_posts, next_cursor = _call_page(params)
            except ResearchError:
                # Bluesky public AppView allows unauthenticated page 1 (limit=100) but often
                # returns HTTP 403 on cursor-paginated page 2+: keep already-fetched posts!
                if page_idx > 0 and raw_posts:
                    break
                raise
            if not page_posts or _append_unique(page_posts) == 0:
                break
            cursor = next_cursor
            if fetcher is not None and not next_cursor:
                break
    except ResearchError as err:
        if err.code in ("provider_auth_required", "provider_denied"):
            return {
                "items": [], "status": "auth_required", "count": 0, "error": err.code,
                "funnel": {"raw_fetched": 0, "excluded_irrelevant": 0, "excluded_news_bots": 0},
            }
        raise

    # Fetch top-engaged posts in the target language (no cursor -> works unauthenticated with HTTP 200
    # and yields much higher authentic human-to-bot density than `latest` alone).
    if len(raw_posts) < BSKY_MAX_RAW_POSTS and time.monotonic() < bsky_deadline:
        if fetcher is None or len(raw_posts) < 45:
            try:
                top_posts, _ = _call_page({"q": search_query, "lang": language, "sort": "top", "limit": 100})
            except ResearchError:
                top_posts = []
            _append_unique(top_posts)

    # Supplement within target language FIRST:
    # For Turkish queries with diacritics (e.g. "Arda Güler"), many Turkish fans write ASCII ("Arda Guler");
    # fetch ASCII-folded posts WITH explicit lang="tr" before ever touching unfiltered global feeds.
    ascii_variant = _fold_tr_ascii(search_query)
    if language == "tr" and ascii_variant != search_query.lower() and len(raw_posts) < BSKY_MAX_RAW_POSTS and time.monotonic() < bsky_deadline:
        if fetcher is None or len(raw_posts) < 45:
            for sort_mode in ("latest", "top"):
                if len(raw_posts) >= BSKY_MAX_RAW_POSTS or time.monotonic() >= bsky_deadline:
                    break
                try:
                    extra, _ = _call_page({"q": ascii_variant, "lang": "tr", "sort": sort_mode, "limit": 60})
                except ResearchError:
                    extra = []
                _append_unique(extra)
                if fetcher is not None:
                    break

    # Only fall back to unfiltered (no-lang) search when language-scoped pool is critically thin (< 8),
    # preventing foreign-language posts (Spanish, Vietnamese, etc.) from flooding TR or EN studies.
    if len(raw_posts) < 8 and time.monotonic() < bsky_deadline:
        try:
            extra, _ = _call_page({"q": search_query, "sort": "latest", "limit": 40})
        except ResearchError:
            extra = []
        _append_unique(extra)

    items: list[dict] = []
    seen_fp: set[str] = set()
    raw_fetched = 0
    excluded_irrelevant = 0
    excluded_news_bots = 0

    for post in raw_posts:
        if len(items) >= limit:
            break
        if bluesky_is_restricted(post):
            continue
        record = normalize_post(post)
        if record is None:
            continue
        raw_fetched += 1

        # Transient pre-scrub author check in RAM ONLY — author strings are discarded immediately after scrub!
        author = post.get("author") if isinstance(post, dict) else None
        handle = author.get("handle") if isinstance(author, dict) else None
        display = author.get("displayName") if isinstance(author, dict) else None
        if is_news_or_bot_account(handle, display):
            excluded_news_bots += 1
            continue

        cleaned = redact_author(scrub_pii(record.body), handle, display)
        visible_excerpt = _shorten_excerpt(cleaned, EXCERPT_MAX_CHARS)
        if len(visible_excerpt) < 15:
            excluded_irrelevant += 1
            continue
        decl_lang = record.languages[0] if record.languages else None
        if not matches_study_language(visible_excerpt, language, decl_lang):
            excluded_irrelevant += 1
            continue
        if not matches_query_relevance(query, visible_excerpt):
            excluded_irrelevant += 1
            continue
        if (
            is_spam_or_ad_post(record.body, visible_excerpt)
            or is_news_or_ticker_post(record.body, visible_excerpt)
            or _is_bluesky_link_card_news_drop(post, record.body, visible_excerpt)
        ):
            excluded_news_bots += 1
            continue

        fp = visible_excerpt.casefold()
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        items.append({
            "source": "bluesky",
            "published_at": record.published_at.isoformat(),
            "language": language,
            "text": visible_excerpt,
        })
    return {
        "items": items,
        "status": "ok" if items else "empty",
        "count": len(items),
        "funnel": {
            "raw_fetched": raw_fetched,
            "excluded_irrelevant": excluded_irrelevant,
            "excluded_news_bots": excluded_news_bots,
        },
    }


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
    search_query = normalize_discourse_search_query(query)
    limit = max(1, min(50, max_items))
    tags = _hashtag_candidates(search_query)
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
                payload = _fetch_social_json_with_retry(
                    endpoint, {"limit": 25}, fetcher=fetcher, user_agent=USER_AGENT, timeout=4.0,
                )
            except ResearchError:
                continue
            if isinstance(payload, list):
                raw_statuses.extend(item for item in payload if isinstance(item, dict))
        if len(raw_statuses) >= limit * 2:
            break

    items: list[dict] = []
    seen_fp: set[str] = set()
    raw_fetched = 0
    excluded_irrelevant = 0
    excluded_news_bots = 0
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
        raw_fetched += 1
        account = status.get("account") if isinstance(status.get("account"), dict) else {}
        acct = account.get("acct")
        username = account.get("username")
        display = account.get("display_name")
        if is_news_or_bot_account(acct, username, display, is_bot_flag=bool(account.get("bot"))):
            excluded_news_bots += 1
            continue
        cleaned = redact_author(scrub_pii(content), acct, username, display)
        visible_excerpt = _shorten_excerpt(cleaned, EXCERPT_MAX_CHARS)
        if len(visible_excerpt) < 18:
            excluded_irrelevant += 1
            continue
        decl_lang = status.get("language") if isinstance(status.get("language"), str) else None
        if not matches_study_language(visible_excerpt, language, decl_lang) or not matches_query_relevance(query, visible_excerpt):
            excluded_irrelevant += 1
            continue
        if is_spam_or_ad_post(content, visible_excerpt) or is_news_or_ticker_post(content, visible_excerpt):
            excluded_news_bots += 1
            continue
        fp = visible_excerpt.casefold()
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        pub = publication_time(status.get("created_at")) or datetime.now(UTC)
        items.append({
            "source": "mastodon",
            "published_at": pub.isoformat(),
            "language": language,
            "text": visible_excerpt,
        })
    return {
        "items": items,
        "status": "ok" if items else "empty",
        "count": len(items),
        "funnel": {
            "raw_fetched": raw_fetched,
            "excluded_irrelevant": excluded_irrelevant,
            "excluded_news_bots": excluded_news_bots,
        },
    }


def collect_lemmy_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    max_items: int = DEFAULT_MAX_PER_SOURCE,
    fetcher=None,
) -> dict:
    """Collect BOTH Lemmy Comments and Posts (federated public visibility + strict TR/EN language gate)."""
    search_query = normalize_discourse_search_query(query)
    limit = max(1, min(50, max_items))
    per_call = min(25, limit)

    raw_batches: list[tuple[list, bool]] = []
    for search_type, is_comment, sort_mode in (
        ("Comments", True, "New"),
        ("Posts", False, "TopMonth"),
    ):
        try:
            payload = _fetch_social_json_with_retry(
                LEMMY_SEARCH_ENDPOINT,
                {
                    "q": search_query,
                    "type_": search_type,
                    "listing_type": "All",
                    "sort": sort_mode,
                    "limit": per_call,
                },
                fetcher=fetcher,
                user_agent=USER_AGENT,
            )
        except ResearchError:
            continue
        key = "comments" if is_comment else "posts"
        views = payload.get(key) if isinstance(payload, dict) else None
        if isinstance(views, list):
            raw_batches.append((views, is_comment))

    items: list[dict] = []
    seen_fp: set[str] = set()
    raw_fetched = 0
    excluded_irrelevant = 0
    excluded_news_bots = 0
    for views, is_comment in raw_batches:
        for view in views:
            if len(items) >= limit:
                break
            record, restricted = normalize_lemmy_post(view, comment=is_comment, allow_federated=True)
            if restricted or record is None:
                continue
            raw_fetched += 1
            creator = view.get("creator") if isinstance(view, dict) else None
            creator_name = creator.get("name") if isinstance(creator, dict) else None
            creator_bot = bool(creator.get("bot_account")) if isinstance(creator, dict) else False
            if is_news_or_bot_account(creator_name, is_bot_flag=creator_bot):
                excluded_news_bots += 1
                continue
            cleaned = redact_author(scrub_pii(record.body), creator_name)
            visible_excerpt = _shorten_excerpt(cleaned, EXCERPT_MAX_CHARS)
            if (
                len(visible_excerpt) < 15
                or not matches_study_language(visible_excerpt, language)
                or not matches_query_relevance(query, visible_excerpt)
            ):
                excluded_irrelevant += 1
                continue
            if is_spam_or_ad_post(record.body, visible_excerpt) or is_news_or_ticker_post(record.body, visible_excerpt):
                excluded_news_bots += 1
                continue
            fp = visible_excerpt.casefold()
            if fp in seen_fp:
                continue
            seen_fp.add(fp)
            items.append({
                "source": "lemmy",
                "published_at": record.published_at.isoformat(),
                "language": language,
                "text": visible_excerpt,
            })
    return {
        "items": items,
        "status": "ok" if items else "empty",
        "count": len(items),
        "funnel": {
            "raw_fetched": raw_fetched,
            "excluded_irrelevant": excluded_irrelevant,
            "excluded_news_bots": excluded_news_bots,
        },
    }


def collect_hackernews_posts(
    query: str,
    language: Literal["tr", "en"],
    *,
    max_items: int = DEFAULT_MAX_PER_SOURCE,
    fetcher=None,
) -> dict:
    """Collect zero-auth Hacker News comments and stories via the official Algolia JSON API."""
    search_query = normalize_discourse_search_query(query)
    limit = max(1, min(50, max_items))
    hits: list[dict] = []

    for endpoint, params in (
        (HN_SEARCH_BY_DATE_ENDPOINT, {"query": search_query, "tags": "comment", "hitsPerPage": min(30, limit)}),
        (HN_SEARCH_ENDPOINT, {"query": search_query, "tags": "story", "hitsPerPage": 15}),
    ):
        try:
            payload = _fetch_social_json_with_retry(
                endpoint, params, fetcher=fetcher, user_agent=USER_AGENT,
            )
        except ResearchError:
            continue
        batch = payload.get("hits") if isinstance(payload, dict) else None
        if isinstance(batch, list):
            hits.extend(item for item in batch if isinstance(item, dict))

    items: list[dict] = []
    seen_fp: set[str] = set()
    raw_fetched = 0
    excluded_irrelevant = 0
    excluded_news_bots = 0
    for hit in hits:
        if len(items) >= limit:
            break
        raw_text = hit.get("comment_text") or (
            f"{hit.get('title') or ''} {hit.get('story_text') or ''}".strip()
        )
        if not isinstance(raw_text, str) or not raw_text.strip():
            continue
        raw_fetched += 1
        author = hit.get("author") if isinstance(hit.get("author"), str) else None
        if is_news_or_bot_account(author):
            excluded_news_bots += 1
            continue
        cleaned = redact_author(scrub_pii(raw_text), author)
        visible_excerpt = _shorten_excerpt(cleaned, EXCERPT_MAX_CHARS)
        if (
            len(visible_excerpt) < 20
            or not matches_query_relevance(query, visible_excerpt)
            or not matches_study_language(visible_excerpt, language)
        ):
            excluded_irrelevant += 1
            continue
        if is_spam_or_ad_post(raw_text, visible_excerpt) or is_news_or_ticker_post(raw_text, visible_excerpt):
            excluded_news_bots += 1
            continue
        fp = visible_excerpt.casefold()
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        pub = publication_time(hit.get("created_at")) or datetime.now(UTC)
        items.append({
            "source": "hackernews",
            "published_at": pub.isoformat(),
            "language": language,
            "text": visible_excerpt,
        })
    return {
        "items": items,
        "status": "ok" if items else "empty",
        "count": len(items),
        "funnel": {
            "raw_fetched": raw_fetched,
            "excluded_irrelevant": excluded_irrelevant,
            "excluded_news_bots": excluded_news_bots,
        },
    }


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
    nlp_engine: NlpEngineRequest = "auto",
    configured_nlp_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
    max_neural_segments: int | None = None,
    neural_batch_size: int | None = None,
) -> dict:
    """Collect transient live public discourse across open platforms with separated Wikipedia Editorial Talk."""
    search_query = normalize_discourse_search_query(query)
    ordered_sources = tuple(src for src in DISCOURSE_SOURCES if src in sources)
    if not ordered_sources:
        ordered_sources = ("bluesky", "mastodon", "lemmy")
    normalized_wiki = (wiki_title or "").strip()
    effective_cfg = configured_nlp_mode or configured_nlp_engine_mode()
    cache_key = (
        search_query.casefold(),
        language,
        ordered_sources,
        normalized_wiki.casefold(),
        nlp_engine,
        effective_cfg,
        bool(without_model_mode),
    )

    if fetchers is None:
        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _DISCOURSE_CACHE.get(cache_key)
            if cached is not None and now < cached[0]:
                return {**cached[1], "query": query, "cached": True}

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

    raw_fetched_total = 0
    excluded_irrelevant_total = 0
    excluded_news_bots_total = 0

    for src in ordered_sources:
        res = raw_results.get(src, {"items": [], "status": "error", "count": 0})
        src_funnel = res.get("funnel") if isinstance(res.get("funnel"), dict) else {}
        if src != "wikimedia_talk":
            raw_fetched_total += int(src_funnel.get("raw_fetched", len(res.get("items") or [])) or 0)
            excluded_irrelevant_total += int(src_funnel.get("excluded_irrelevant", 0) or 0)
            excluded_news_bots_total += int(src_funnel.get("excluded_news_bots", 0) or 0)
        status_entry = {"status": res.get("status", "empty"), "count": 0}
        if res.get("error"):
            status_entry["error"] = res["error"]
        if src == "wikimedia_talk" and res.get("page_url"):
            talk_metadata = {"talk_title": res.get("talk_title"), "page_url": res.get("page_url")}
            status_entry["talk_title"] = res.get("talk_title")
            status_entry["page_url"] = res.get("page_url")
        for item in res.get("items") or []:
            raw_clean = scrub_pii(item.get("text", ""))
            text = _shorten_excerpt(raw_clean, EXCERPT_MAX_CHARS) if src != "wikimedia_talk" else raw_clean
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

    # Prioritize authentic conversational human posts ahead of the GPU scoring cap (top 48)
    # while keeping recency tie-breaking cleanly intact.
    if len(public_items) > 48:
        def _human_signal_priority(entry: dict) -> tuple[int, str]:
            txt = entry.get("text") or ""
            folded = _fold_tr_ascii(txt)
            score = 0
            if _FIRST_PERSON_HUMAN_RE.search(folded):
                score += 3
            if "?" in txt or "!" in txt:
                score += 1
            if 35 <= len(txt) <= 280:
                score += 1
            return (score, str(entry.get("published_at") or ""))

        public_items.sort(key=_human_signal_priority, reverse=True)

    # Keep Wikipedia editorial chatter separated from general public-opinion themes whenever open social/forum posts exist!
    editorial_separated = bool(public_items and editorial_items)
    candidate_pool = public_items if public_items else editorial_items

    candidate_texts = [item["text"] for item in candidate_pool]
    classify_kwargs: dict = {
        "topic": query,
        "requested_engine": nlp_engine,
        "configured_mode": effective_cfg,
        "without_model_mode": without_model_mode,
        "exclude_news_bots": bool(public_items),
    }
    if max_neural_segments is not None:
        classify_kwargs["max_neural_segments"] = max(1, int(max_neural_segments))
    if neural_batch_size is not None:
        classify_kwargs["batch_size"] = max(1, int(neural_batch_size))
    nlp = classify_hissiyat_batch(
        candidate_texts,
        language,
        **classify_kwargs,
    )

    raw_kept = nlp.get("kept_indices")
    kept_indices: list[int] = list(raw_kept) if raw_kept is not None else list(range(len(candidate_pool)))
    excluded_neural_news = int((nlp.get("nlp_telemetry") or {}).get("excluded_neural_news", 0) or 0)
    analyzed_pool = [candidate_pool[i] for i in kept_indices]
    texts = [item["text"] for item in analyzed_pool]

    profile = nlp["hissiyat_profile"]
    seg_labels = list(nlp["segment_labels"])
    seg_provenances = list(nlp["segment_provenances"])
    kept_neural_scored = list(nlp.get("kept_neural_scored") or [False] * len(analyzed_pool))
    kept_post_types = list(nlp.get("kept_post_types") or ["personal_opinion"] * len(analyzed_pool))
    kept_confidences = list(nlp.get("kept_confidences") or ["medium"] * len(analyzed_pool))
    theme_data = extract_bilingual_themes(texts, language, query=query)

    # Re-sync per-source counts when Layer 2 Qwen2.5 excluded residual news/bot/promo/off-topic posts.
    if excluded_neural_news > 0 and public_items:
        for src in PUBLIC_DISCOURSE_SOURCES:
            if src in source_counts:
                kept_cnt = sum(1 for item in analyzed_pool if item["source"] == src)
                source_counts[src] = kept_cnt
                if src in source_status:
                    source_status[src]["count"] = kept_cnt
                    if kept_cnt == 0 and source_status[src].get("status") == "ok":
                        source_status[src]["status"] = "empty"

    # Quality-over-quantity gate: surface ONLY profanity-free, personal_opinion voices with high/medium confidence.
    # Never pad displayed cards with low-confidence or unscored tail items when GPU scoring ran!
    excerpt_rows = list(zip(analyzed_pool, seg_labels, seg_provenances, kept_neural_scored, kept_post_types, kept_confidences))
    clean_rows = [row for row in excerpt_rows if not contains_profanity_or_vulgarity(row[0]["text"])]
    hidden_low_quality_or_profane = len(excerpt_rows) - len(clean_rows)

    quality_rows = [
        row for row in clean_rows
        if row[4] == "personal_opinion" and row[5] in ("high", "medium")
    ]
    if nlp.get("gpu_accelerated"):
        # Strictly prefer GPU-verified personal_opinion items with high/medium confidence (never pad with unscored/low).
        gpu_verified_rows = [row for row in quality_rows if row[3]]
        candidate_display = gpu_verified_rows if gpu_verified_rows else quality_rows
    else:
        candidate_display = quality_rows

    display_rows = sorted(
        candidate_display,
        key=lambda row: (
            1 if row[3] else 0,
            1 if row[5] == "high" else 0,
            score_excerpt_quality(row[0]["text"], row[1]),
            str(row[0].get("published_at") or ""),
        ),
        reverse=True,
    )

    excerpts = [
        {
            "id": f"P{idx}",
            "source": item["source"],
            "published_at": item["published_at"],
            "dimensions": dims,
            "provenance": prov,
            "excerpt": _shorten_excerpt(item["text"]),
        }
        for idx, (item, dims, prov, _gpu_ok, _ptype, _conf) in enumerate(display_rows[:MAX_EXCERPTS], 1)
    ]

    editorial_excerpts = [
        {
            "id": f"E{idx}",
            "source": "wikimedia_talk",
            "published_at": item["published_at"],
            "dimensions": classify_hissiyat_dimensions(item["text"]),
            "provenance": "lexical" if classify_hissiyat_dimensions(item["text"]) else "neutral",
            "excerpt": _shorten_excerpt(item["text"]),
        }
        for idx, item in enumerate(editorial_items[:MAX_EDITORIAL_EXCERPTS], 1)
    ] if editorial_separated else []

    active_sources = [src for src, cnt in source_counts.items() if cnt > 0]
    analyzed_sources = [src for src in active_sources if (src != "wikimedia_talk" or not public_items)]

    filtering_funnel = {
        "raw_fetched": max(raw_fetched_total, len(candidate_texts)),
        "excluded_irrelevant": excluded_irrelevant_total,
        "excluded_news_bots": excluded_news_bots_total,
        "excluded_neural_news": excluded_neural_news,
        "hidden_low_quality_or_profane": hidden_low_quality_or_profane,
        "human_sample_n": len(texts),
    }
    total_filtered_news = excluded_news_bots_total + excluded_neural_news
    low_human_sample = len(texts) < 5 and (total_filtered_news > 0 or filtering_funnel["raw_fetched"] > 0)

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
        "filtering_funnel": filtering_funnel,
        "low_human_sample": low_human_sample,
        "hissiyat_profile": profile,
        "nlp_engine": nlp["nlp_engine"],
        "gpu_accelerated": nlp["gpu_accelerated"],
        "model_label_tr": nlp["model_label_tr"],
        "model_label_en": nlp["model_label_en"],
        "nlp_telemetry": nlp["nlp_telemetry"],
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

    # Forbid negative caching: never cache empty/upstream-failure results so retries recover immediately.
    any_public_error = any(
        (source_status.get(src) or {}).get("status") == "error"
        for src in ordered_sources
        if src != "wikimedia_talk"
    )
    if fetchers is None and (len(texts) > 0 or (len(editorial_items) > 0 and not any_public_error)):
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
        if len(text) < 20 or contains_profanity_or_vulgarity(text):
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


_ABBREV_END_RE = re.compile(r"(?:\b(?:d|jr|sr|dr|st|mr|mrs|ms|prof|vs|vb|ö|m\.ö|m\.s)\.|,\s*jr\.)$", re.IGNORECASE)
_VALID_CURATED_DIMS = frozenset({"positive_support", "concern_critique", "need_question", "experience", "neutral"})


def _trim_clean(text: str, max_chars: int = 220) -> str:
    """Trim text cleanly at a sentence or word boundary — NEVER cuts mid-word or at abbreviations."""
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


def _collective_discourse_prompt(ui_locale: Literal["tr", "en"], topic: str, max_curated: int = 8) -> str:
    if ui_locale == "tr":
        return (
            f"Sen Hissiyat'ın sade ve doğrudan yazan Veri Gazeteciliği Editörüsün. '{topic}' hakkında "
            "açık platformlarda toplanan gerçek insan yorumlarını, 4 boyutlu söylem dağılımını ve temaları "
            "kısa, somut ve akıcı bir Türkçe ile özetle; ayrıca aday yorumlar arasından YALNIZCA en nitelikli "
            "bireysel görüşleri seç ve her birinin İLETİŞİM AMACINA (anahtar kelimelere değil!) göre doğru etiketini belirle.\n"
            "KESİN KURALLAR:\n"
            "1. İSTATİSTİK PAPAĞANLIĞI YASAK (`summary`): Tam 2–3 kısa, etken cümle (her cümle en fazla ~18–22 kelime). "
            "İnsanların tam olarak neyi övdüğünü, neye itiraz ettiğini veya neyi sorduğunu somut başlıklarla yaz; "
            "grafik yüzdelerini, oranları veya ham sayımları ASLA cümle içinde tekrarlama. "
            "Türkçe cümlelere 'Need & Question', 'Concern & Critique', 'Positive & Support', 'Experience' gibi İngilizce etiketler KARIŞTIRMA.\n"
            "2. KLİŞE VE DOLGU YASAĞI: ASLA 'dengeli bir görünüm sergiledi', 'yoğun tartışma yürütmektedir', "
            "'kitle hareketliliği', 'portre odaklı', 'kanıtladı', 'merak uyandırdı', 'büyük yankı uyandırdı' gibi "
            "soyut bürokratik kalıplar kullanma.\n"
            "3. TARANABİLİR MADDELER (`key_tensions`): Tam 2–3 kısa madde ver ve her maddeyi mutlaka "
            "'Kısa Etiket: tek cümlelik somut tespit' biçiminde yaz (ör. 'Destek Odağı: ...', 'Eleştiri Ekseni: ...').\n"
            "4. SAYGINLIK VE TEMİZ DİL: Kaynak yorumlarda hakaret, küfür veya kaba ifade olsa bile asla tekrarlama; "
            "nesnel biçimde 'sert eleştiri' veya 'tepkili yorumlar' olarak özetle.\n"
            f"5. ANLAMSAL KÜRASYON VE NİTELİK KAPISI (`curated_voices`): `candidate_excerpts` listesinden en fazla {max_curated} adet, "
            "gerçekten kişisel, temiz ve DOĞRUDAN konu hakkındaki insan görüşlerini seç (`index` ve iletişim amacına göre tek `dimension`: "
            "positive_support | concern_critique | need_question | experience | neutral). "
            "ETİKETLEME VE ELEME SINIRLARI: "
            "(a) HEDEF KONU KOŞULU: Duygu veya eleştiri BAŞKA bir konuya yönelikse (ör. GTA VI yerine Ace Combat 8'e üzülmek) o satırı KESİNLİKLE SEÇME. "
            "(b) DENGELİ İZLEME / DENEYİM: 'Dün akşam izledim, sevenler sever sevmeyenler sevmez' veya 'İzlemeye gidiyorum, eleştirmen değilim' gibi dengeli ya da heyecanlı izleme yorumları ASLA `concern_critique` değildir (`experience` veya `positive_support` yap). "
            "(c) ALINTI DEĞİL YAZAR DURUŞU: Boykot çağrısı içinde başkasının olumlu sözünü alıntılamak `concern_critique`tir, `positive_support` değildir. "
            "(d) CANLI YAYIN / VEFAT / SPAM ELEME: Canlı yayın/kanal promosyonlarını ('🚨LIVE', 'Join us!', 'abone olun'), düz vefat ilanlarını ('83 yaşında vefat etti'), haber başlıklarını, basın alıntılarını veya hakaretleri ASLA seçme. "
            "(e) NİCELİK DEĞİL NİTELİK: Listeyi doldurmak için düşük nitelikli veya şüpheli satırları ASLA ekleme; yalnızca 2 veya 3 temiz, doğru etiketli yorum varsa SADECE onları döndür (2'den azsa yalnızca geçerli olanları veya `[]` döndür).\n"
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
        "and curate ONLY genuinely personal, articulate human voices with semantically verified communicative-intent labels.\n"
        "STRICT RULES:\n"
        "1. NO METRIC RECITATION (`summary`): Write strictly 2–3 short, active sentences (max ~18–22 words each). "
        "Name the actual points of praise, critique, or curiosity—never recite raw percentages, bar counts, or platform totals.\n"
        "2. ZERO FILLER CLICHÉS: NEVER use vague fluff like 'balanced landscape', 'dynamic interplay', "
        "'underscores the growing', 'sparked widespread curiosity', or 'testament to'.\n"
        "3. SCANNABLE TAKEAWAYS (`key_tensions`): Return 2–3 crisp bullets formatted strictly as "
        "'Short Label: concrete 1-sentence takeaway' (e.g., 'Main Praise: ...', 'Key Critique: ...').\n"
        "4. DIGNITY & CLEAN LANGUAGE: NEVER repeat or quote profanity, slurs, or vulgar insults; "
        "describe intense reactions objectively as 'strong criticism' or 'frustrated reactions'.\n"
        f"5. SEMANTIC VOICE CURATION & QUALITY GATE (`curated_voices`): Select up to {max_curated} indices from `candidate_excerpts` "
        "that are genuinely personal, clean, articulate human opinions directly ABOUT the target topic, each paired with its "
        "single best communicative-intent `dimension` (positive_support | concern_critique | need_question | experience | neutral). "
        "STRICT BOUNDARIES: "
        "(a) TARGET-SPECIFIC RELEVANCE: If the sentiment or critique targets a DIFFERENT subject (e.g., sad about Ace Combat 8 while mentioning GTA VI in passing), EXCLUDE it completely. "
        "(b) BALANCED VIEWING / EXCITEMENT: Watching/playing something and giving a balanced 'if you like X you'll like it, if not you won't' review or 'Time to watch! Not a critic!' anticipation is `experience` or `positive_support`, NEVER `concern_critique`. 'Overdelivered on expectations' is `positive_support`, NEVER `concern_critique`. "
        "(c) AUTHOR STANCE OVER QUOTES: Judge the author's own intent (e.g., a boycott call quoting someone's praise is `concern_critique`, NOT `positive_support`). "
        "(d) ZERO PROMO / OBITUARY / NEWS: NEVER select livestream/channel promos ('🚨LIVE', 'Join us!', 'channel'), plain obituary notices ('vefat etti', 'dies at age'), news wires, press quotes, or profanity. "
        "(e) QUALITY OVER QUANTITY: NEVER pad the list with weak, low-confidence, or questionable posts; if only 2 or 3 genuinely clean voices exist, return ONLY those (or `[]` if none).\n"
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


def build_collective_discourse_curation(
    topic: str,
    ui_locale: Literal["tr", "en"],
    sample_size: int,
    profile: dict | None,
    themes: list[dict],
    clean_excerpts: list[dict],
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
    max_curated: int = 8,
) -> tuple[dict, list[tuple[int, str]] | None, dict | None]:
    """Single Source of Truth for collective AI discourse synthesis + semantic voice curation (15-min RAM TTL cache)."""
    lang: Literal["tr", "en"] = "tr" if ui_locale == "tr" else "en"
    candidate_slice = clean_excerpts[:18]
    digest_input = "\n".join(str(ex.get("excerpt") or "")[:160] for ex in candidate_slice)
    digest = sha256(digest_input.encode("utf-8")).hexdigest()[:16]
    prov_tag = getattr(provider, "model", None) or ("err" if provider_error is not None else "none")
    cache_key = (topic.casefold(), lang, sample_size, max_curated, prov_tag, digest)

    if provider_error is None and provider is not None:
        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _COLLECTIVE_CURATION_CACHE.get(cache_key)
            if cached is not None and now < cached[0]:
                cached_summary, cached_voices = cached[1]
                return dict(cached_summary), (list(cached_voices) if cached_voices is not None else None), None

    default_caveat = (
        f"Bu özet açık platformlardaki N={sample_size} anonimleştirilmiş insan yorumuna dayanır; genel nüfusun istatistiksel temsilcisi değildir."
        if lang == "tr"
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
    ai_error: dict | None = None
    headline = ""
    summary = ""
    key_tensions: list[str] = []
    caveat = ""
    gemini_curated: list[tuple[int, str]] | None = None

    if sample_size > 0 and provider_error is not None:
        ai_status = "provider_error"
        model_used = getattr(provider, "model", None)
        ai_error = provider_error.public(model=model_used)
    elif sample_size > 0 and provider is not None:
        # Deliberately omit preliminary keyword `dimensions`, `source_counts`, and raw `hissiyat_profile`
        # so Gemini classifies purely from semantic communicative intent and never recites raw bar stats!
        candidate_entries = [
            {
                "index": idx,
                "source": ex.get("source"),
                "text": str(ex.get("excerpt") or "")[:240],
            }
            for idx, ex in enumerate(candidate_slice)
        ]
        llm_payload = {
            "topic": topic[:120],
            "sample_size": sample_size,
            "themes": [t.get("label") for t in themes[:4] if isinstance(t, dict) and t.get("label")],
            "candidate_excerpts": candidate_entries,
            "representative_posts": [entry["text"] for entry in candidate_entries],
        }
        try:
            raw = call_provider_analyze(
                provider,
                _collective_discourse_prompt(lang, topic, max_curated=max_curated),
                llm_payload,
                tier="lightweight",
            )
            cand_headline = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("headline") or "")), lang), 150))
            cand_summary = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("summary") or "")), lang), 720))
            raw_tensions = raw.get("key_tensions") or raw.get("dominant_themes")
            if isinstance(raw_tensions, list):
                key_tensions = [
                    _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(t)), lang), 180))
                    for t in raw_tensions[:4]
                    if isinstance(t, str) and t.strip() and not contains_profanity_or_vulgarity(t)
                ]
            cand_caveat = _normalize_punctuation(_trim_clean(_sanitize_monolingual_prose(scrub_pii(str(raw.get("caveat") or "")), lang), 260))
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
                        if len(parsed_voices) >= max_curated:
                            break
                    gemini_curated = parsed_voices
            else:
                ai_status = "provider_error"
                model_used = provider.model
                ai_error = {"code": "gemini_invalid_output", "http_status": 200, "detail": "Empty discourse summary.", "model": provider.model}
        except AnalystError as err:
            ai_status = "provider_error"
            model_used = provider.model
            ai_error = err.public(model=provider.model)
        except Exception as err:
            ai_status = "provider_error"
            model_used = getattr(provider, "model", None)
            secret = provider._secret() if hasattr(provider, "_secret") else None
            ai_error = AnalystError("gemini_unavailable", 502, detail=sanitize_detail(f"{type(err).__name__}: {err}", secret)).public(model=model_used)

    if not summary:
        dims = (profile or {}).get("dimensions") if isinstance(profile, dict) else []
        top_dim = max(dims, key=lambda d: int(d.get("count") or 0), default=None) if isinstance(dims, list) and dims else None
        theme_labels = [str(t.get("label")) for t in themes[:2] if isinstance(t, dict) and t.get("label")]
        if sample_size == 0:
            headline = (
                f"{topic} için yeterli bireysel insan yorumu bulunamadı"
                if lang == "tr"
                else f"Limited individual human commentary found for {topic}"
            )
            summary = (
                f"{topic} aramasında açık akışların büyük bölümü haber botu, ajans paylaşımı veya alıntılardan oluştuğu için temiz insan yorumu örneklemi sınırlı kaldı."
                if lang == "tr"
                else f"Public posts matching {topic} were largely automated news wires, press relays, or standalone quotes, leaving too few authentic human opinions to summarize."
            )
        else:
            has_signal = isinstance(top_dim, dict) and int(top_dim.get("count") or 0) > 0
            if lang == "tr":
                dom_txt = dim_labels_tr.get(str(top_dim.get("id")), "nötr değerlendirme") if has_signal else "nötr ve bilgilendirici yorum"
                theme_txt = f" Tartışmalar özellikle {', '.join(theme_labels)} ekseninde yoğunlaşıyor." if theme_labels else ""
                headline = f"{topic} söyleminde {dom_txt} öne çıkıyor"
                summary = (
                    f"{topic} hakkında derlenen N={sample_size} insan yorumunda en belirgin eğilim {dom_txt} oldu.{theme_txt} "
                    "Otomatik haber akışları, botlar ve niteliksiz paylaşımlar ayıklanarak yalnızca bireysel görüşler değerlendirildi."
                )
            else:
                dom_txt = dim_labels_en.get(str(top_dim.get("id")), "neutral commentary") if has_signal else "neutral, observational commentary"
                theme_txt = f" Conversations cluster around {', '.join(theme_labels)}." if theme_labels else ""
                headline = f"{dom_txt.capitalize()} leads public discourse on {topic}"
                summary = (
                    f"Across N={sample_size} authentic human posts on {topic}, the clearest recurring tone is {dom_txt}.{theme_txt} "
                    "Automated news wires, quote bots, and low-quality posts were filtered out prior to synthesis."
                )

    summary_obj = {
        "headline": headline or (f"{topic} Kamuoyu Özeti" if lang == "tr" else f"{topic} Public Discourse Synthesis"),
        "summary": summary,
        "key_tensions": key_tensions,
        "caveat": caveat or default_caveat,
        "ai_status": ai_status,
        "model_used": model_used,
    }
    if ai_status == "verified":
        now = time.monotonic()
        with _CACHE_LOCK:
            if len(_COLLECTIVE_CURATION_CACHE) >= CURATION_CACHE_MAX_ENTRIES:
                expired = [k for k, (exp, _) in _COLLECTIVE_CURATION_CACHE.items() if now >= exp]
                for k in expired:
                    _COLLECTIVE_CURATION_CACHE.pop(k, None)
                if len(_COLLECTIVE_CURATION_CACHE) >= CURATION_CACHE_MAX_ENTRIES:
                    oldest = min(_COLLECTIVE_CURATION_CACHE.items(), key=lambda pair: pair[1][0])[0]
                    _COLLECTIVE_CURATION_CACHE.pop(oldest, None)
            _COLLECTIVE_CURATION_CACHE[cache_key] = (
                now + CURATION_CACHE_TTL,
                (dict(summary_obj), list(gemini_curated) if gemini_curated is not None else None),
            )
    return summary_obj, gemini_curated, ai_error


def enrich_discourse_with_semantic_curation(
    discourse: dict,
    *,
    ui_locale: Literal["tr", "en"] | None = None,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
    max_curated: int = 8,
    preserve_full_excerpts_when_no_provider: bool = True,
) -> dict:
    """Apply the unified SSOT profanity shield, Gemini collective summary, and semantic voice curation to any discourse payload."""
    topic = str(discourse.get("query") or discourse.get("topic") or "")
    discourse_lang: Literal["tr", "en"] = "tr" if discourse.get("language") == "tr" else "en"
    resolved_locale: Literal["tr", "en"] = "tr" if (ui_locale or discourse_lang) == "tr" else "en"

    funnel = dict(discourse.get("filtering_funnel") or {})
    hidden_profane = int(funnel.get("hidden_low_quality_or_profane") or 0)

    clean_candidates: list[dict] = []
    for ex in discourse.get("excerpts") or []:
        if not isinstance(ex, dict) or not ex.get("excerpt"):
            continue
        text = str(ex.get("excerpt") or "")
        if contains_profanity_or_vulgarity(text) or is_spam_or_ad_post(text, text) or is_news_or_ticker_post(text, text):
            hidden_profane += 1
            continue
        clean_candidates.append({
            "id": ex.get("id"),
            "source": ex.get("source"),
            "published_at": ex.get("published_at"),
            "dimensions": list(ex.get("dimensions") or []),
            **({"provenance": ex["provenance"]} if "provenance" in ex else {}),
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

    sample_size = int(discourse.get("sample_size") or 0)
    collective_summary, gemini_curated, _ai_err = build_collective_discourse_curation(
        topic,
        resolved_locale,
        sample_size,
        discourse.get("hissiyat_profile"),
        list(discourse.get("themes") or []),
        clean_candidates,
        provider=provider,
        provider_error=provider_error,
        max_curated=max_curated,
    )

    if gemini_curated is not None:
        # Semantic AI authority: Gemini's verified communicative-intent label completely replaces
        # any preliminary lexical/rule tags on every displayed curated excerpt!
        curated_excerpts = []
        for idx_val, dim_val in gemini_curated:
            base_ex = clean_candidates[idx_val]
            verified_dim = (
                "neutral"
                if (dim_val == "need_question" and is_pure_emotional_indecision(base_ex["excerpt"]))
                else dim_val
            )
            curated_excerpts.append({
                **base_ex,
                "dimensions": [] if verified_dim == "neutral" else [verified_dim],
                "provenance": "neural" if verified_dim != "neutral" else "neutral",
            })
        semantic_curated = True
    else:
        limit = MAX_EXCERPTS if preserve_full_excerpts_when_no_provider else max_curated
        curated_excerpts = clean_candidates[:limit]
        semantic_curated = False

    return {
        **discourse,
        "filtering_funnel": funnel,
        "hidden_low_quality_or_profane": hidden_profane,
        "collective_summary": collective_summary,
        "excerpts": curated_excerpts,
        "semantic_curated": semantic_curated,
        "sparse_curated_voices": len(curated_excerpts) < 2,
        "privacy_mode": "ram_only",
    }


def generate_discourse_brief(
    run: dict,
    language: Literal["tr", "en"],
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
) -> dict:
    """Unified SSOT Gemini discourse brief (reuses collective curation prompt & 15-min RAM cache)."""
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

    clean_excerpts = [
        ex for ex in (data.get("excerpts") or [])
        if isinstance(ex, dict) and ex.get("excerpt") and not contains_profanity_or_vulgarity(str(ex.get("excerpt") or ""))
    ]

    llm_start = time.perf_counter()
    summary_obj, _curated, ai_err = build_collective_discourse_curation(
        str(data.get("query") or "")[:120],
        lang,
        sample_size,
        data.get("hissiyat_profile"),
        list(data.get("themes") or []),
        clean_excerpts,
        provider=provider,
        provider_error=provider_error,
        max_curated=8,
    )
    llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))

    if summary_obj.get("ai_status") != "verified":
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": summary_obj.get("model_used") or provider.model,
            "ai_error": ai_err or {"code": "gemini_invalid_output", "http_status": 200, "detail": "Empty discourse summary.", "model": provider.model},
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }

    return {
        **base,
        "ai_status": "verified",
        "model_used": summary_obj.get("model_used") or provider.model,
        "ai_error": None,
        "brief": {
            "headline": summary_obj["headline"],
            "summary": summary_obj["summary"],
            "dominant_themes": list(summary_obj.get("key_tensions") or []),
            "caveat": summary_obj["caveat"],
        },
        "timing_ms": _timing(llm_ms),
    }
