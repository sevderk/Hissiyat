"""In-memory PII and direct-identifier scrubbing for transient public discourse texts."""

import html
import re

_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", re.UNICODE)
# Matches full Unicode @handles (including Turkish ı, İ, ğ, ş, ö, ü, ç) and federated @user@instance.tld handles,
# without swallowing sentence-ending punctuation like '.' in "Merhaba @Vikiyılmaz.".
_HANDLE_RE = re.compile(
    r"(?<![\w/])@[\w]+(?:[.-]+[\w]+)*(?:@[\w]+(?:[.-]+[\w]+)*\.[A-Za-z]{2,})?(?!\w)",
    re.UNICODE,
)
# Matches Reddit/Lemmy/forum user pings like u/username or /u/username without eating trailing punctuation.
_USER_PING_RE = re.compile(r"(?<![\w/])/?u/[\w]+(?:[.-]+[\w]+)*(?!\w)", re.IGNORECASE | re.UNICODE)
_URL_RE = re.compile(r"https?://\S+|\bwww\.\S+", re.IGNORECASE)
# Bare truncated links without scheme (e.g. "geliyor.com/turkiye/...", "ntv.com.tr/haber/...", "bit.ly/abc", "youtu.be/xyz")
_BARE_DOMAIN_RE = re.compile(
    r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){1,6}"
    r"(?:com|org|net|edu|gov|io|co|ai|app|dev|me|tv|info|biz|xyz|news|social|online|world|ly|gl|tr|uk|de|fr|eu|us|be)"
    r"(?:\.[a-z]{2})?(?:/[^\s<>()\"']*)?\b",
    re.IGNORECASE,
)
# General ReDoS-safe bare URL / shortlink pattern (strictly O(N), zero nested quantifiers).
# Catches arbitrary domain.tld/path shortlinks (e.g. boxd.it/hPy1RN, share.google/abc, t.co/xyz, nyti.ms/4ab)
# without touching decimals (3.14/2), abbreviations (e.g./foo), or normal prose (and/or).
_BARE_SHORTLINK_RE = re.compile(
    r"(?<![\w@.-])[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?)?"
    r"\.[a-z]{2,12}/[A-Za-z0-9_~./%+?&=:#-]{2,160}",
    re.IGNORECASE,
)
_STRAY_SCHEME_RE = re.compile(r"\bhttps?\b\s*:?\s*(?://)?", re.IGNORECASE)
_LINK_EMOJI_RE = re.compile(r"🔗\s*[-–—:]*\s*")
# Relative URL paths and UTM/tracking query strings left behind after domain/link stripping
# (e.g., "/other-sports/qatar-gp-2026-preview-...?utm_source=dlvr.it&utm_medium=mastodon").
_RELATIVE_URL_PATH_RE = re.compile(
    r"(?:^|\s)/[a-z0-9][a-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{6,}(?=\s|$)",
    re.IGNORECASE,
)
_UTM_QUERY_RE = re.compile(
    r"[?&](?:utm_[a-z_]+|fbclid|gclid|ref|source)=[^\s<>\"']+",
    re.IGNORECASE,
)
# Truncated Mastodon/RSS URL path slugs left without a domain (e.g. "- arda-guler-ve-vinicius-tercihine-dair-net-mesaj/")
# Strictly linear O(N): no nested quantifiers or variable-length lookaheads.
_URL_SLUG_RE = re.compile(
    r"(?:^|\s)(?:[-–—]\s*)?[a-z0-9]{1,40}(?:-[a-z0-9]{1,40}){3,20}/?(?=\s|$|[.,!?;:])",
    re.IGNORECASE,
)
_TRUNCATED_HASHTAG_RE = re.compile(r"(?:^|\s)#[\wçğıöşüÇĞİŞÖÜ]*(?:\.{2,}|…)\s*$", re.UNICODE)
_TRAILING_HASHTAGS_RE = re.compile(r"(?:\s+#[\wçğıöşüÇĞİŞÖÜ]+){3,}\s*$", re.UNICODE)
# Strictly flat O(N) character class — never nest quantifiers like (?:\s*[-]+)+$ (ReDoS GIL lock on horizontal rules).
_TRAILING_DASH_RE = re.compile(r"[\s\-–—|•·/]+$")
_WIKI_USER_RE = re.compile(
    r"\b(?:User(?:[ _]talk)?|Kullanıcı(?:[ _]mesaj)?|Special|Özel|Üye)\s*:\s*[^\s,;()\[\]|<>]+",
    re.IGNORECASE | re.UNICODE,
)
_WIKI_SIG_RE = re.compile(r"\(UTC\)|--\s*~{3,5}", re.IGNORECASE)
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_PHONE_RE = re.compile(r"(?<!\w)\+?\d(?:[\s().-]{0,3}\d){8,16}(?!\w)")
_BIDI_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
# Complete or truncated Markdown images & link stubs (e.g., `![Image 2](`, `![alt](url)`, `![] (`, trailing `](`).
_MD_IMAGE_RE = re.compile(r"!\[[^\]\n]{0,160}\]\s*\([^)\n]{0,400}\)?", re.IGNORECASE)
_MD_IMAGE_STUB_RE = re.compile(r"!\[[^\]\n]{0,160}\](?:\s*\()?", re.IGNORECASE)
_MD_LINK_RE = re.compile(r"\[([^\[\]\n]{1,120})\]\s*\((?:https?://|www\.)[^)\n]{0,400}\)?", re.IGNORECASE)
_MD_DANGLING_LINK_RE = re.compile(r"\]\s*\(\s*\)?")
_DANGLING_PUNCT_RE = re.compile(r"\s+([.,!?;:])")


def _replace_slug_if_alpha(match: re.Match[str]) -> str:
    token = match.group(0)
    return " " if any(ch.isalpha() for ch in token) else token


def scrub_pii(text: str) -> str:
    """Remove Unicode @handles, emails, URLs, bare domains, phone numbers, IPs, u/pings, and wiki signatures."""
    if not isinstance(text, str) or not text:
        return ""
    cleaned = html.unescape(text)
    cleaned = _BIDI_RE.sub("", cleaned)
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _MD_IMAGE_RE.sub(" ", cleaned)
    cleaned = _MD_IMAGE_STUB_RE.sub(" ", cleaned)
    cleaned = _MD_LINK_RE.sub(r" \1 ", cleaned)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _MD_DANGLING_LINK_RE.sub(" ", cleaned)
    cleaned = _EMAIL_RE.sub(" ", cleaned)
    cleaned = _HANDLE_RE.sub(" ", cleaned)
    cleaned = _USER_PING_RE.sub(" ", cleaned)
    cleaned = _BARE_SHORTLINK_RE.sub(" ", cleaned)
    cleaned = _BARE_DOMAIN_RE.sub(" ", cleaned)
    cleaned = _RELATIVE_URL_PATH_RE.sub(" ", cleaned)
    cleaned = _UTM_QUERY_RE.sub(" ", cleaned)
    cleaned = _STRAY_SCHEME_RE.sub(" ", cleaned)
    cleaned = _LINK_EMOJI_RE.sub(" ", cleaned)
    cleaned = _URL_SLUG_RE.sub(_replace_slug_if_alpha, cleaned)
    cleaned = _WIKI_USER_RE.sub(" ", cleaned)
    cleaned = _WIKI_SIG_RE.sub(" ", cleaned)
    cleaned = _IPV4_RE.sub(" ", cleaned)
    cleaned = _PHONE_RE.sub(" ", cleaned)
    cleaned = _TRUNCATED_HASHTAG_RE.sub("", cleaned)
    cleaned = _TRAILING_HASHTAGS_RE.sub("", cleaned)
    cleaned = " ".join(cleaned.split())
    cleaned = _TRAILING_DASH_RE.sub("", cleaned)
    cleaned = _DANGLING_PUNCT_RE.sub(r"\1", cleaned)
    return cleaned.strip(" -–—|")


def redact_author(text: str, *identifiers: str | None) -> str:
    """Remove direct author names or handles from an already-scrubbed text string."""
    cleaned = text
    for raw in identifiers:
        if not isinstance(raw, str):
            continue
        candidate = raw.strip().lstrip("@")
        if len(candidate) < 3:
            continue
        variants = {candidate, candidate.replace("_", " "), candidate.split("@")[0], candidate.split(".")[0]}
        for variant in variants:
            if len(variant) >= 3:
                cleaned = re.sub(
                    r"(?<!\w)" + re.escape(variant) + r"(?!\w)",
                    " ",
                    cleaned,
                    flags=re.IGNORECASE | re.UNICODE,
                )
    cleaned = " ".join(cleaned.split())
    cleaned = _DANGLING_PUNCT_RE.sub(r"\1", cleaned)
    return cleaned.strip()
