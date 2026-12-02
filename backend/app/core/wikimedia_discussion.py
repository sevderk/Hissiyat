"""Parameterized Wikipedia Talk / Tartışma snapshots via Wikimedia DiscussionTools Action API."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
import re
from typing import Literal
from urllib.parse import quote

from app.core.pii_scrub import redact_author, scrub_pii
from app.core.research import (
    MAX_POSTS, WIKI_PAGE, WIKI_TITLE, Record, ResearchError, ResearchRequest, bounds, fetch_json, publication_time,
)
from app.core.text_segments import MAX_DOCUMENT_CHARS

ENDPOINT = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "HissiyatResearch/0.1 (https://github.com/sevderk/Hissiyat)"
PARAMETERS = {"action": "discussiontoolspageinfo", "page": WIKI_TITLE, "format": "json", "formatversion": "2",
              "prop": "threaditemshtml|transcludedfrom", "threaditemsflags": "excludesignatures", "maxlag": "5"}
MAX_THREAD_ITEMS = 2000
PLAIN_TAGS = frozenset({"b", "br", "code", "div", "em", "i", "p", "span", "strong", "s", "sub", "sup", "u"})
PERSONAL_OR_IMPORTED = re.compile(
    r"@|https?://|\bwww\.|\b(?:user(?: talk)?|special):|\(UTC\)|\b(?:phone|e-?mail|address|password):|"
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b|(?:\d[\s()+.-]*){7,}|"
    r"\b(?:quoted? (?:from|by)|copied from|according to|full name|home address|my phone|contact me)\b|[\"“”]",
    re.IGNORECASE,
)
ENGLISH_MARKERS = frozenset("the a an and is are was were that this with from for of have it they you to but would".split())


def format_talk_title(title: str, edition: Literal["en", "tr"] = "en") -> str:
    """Normalize an article or talk title to 'Talk:<Title>' (en) or 'Tartışma:<Title>' (tr)."""
    cleaned = " ".join(title.replace("_", " ").strip().split())
    for prefix in ("Talk:", "Tartışma:", "talk:", "tartışma:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):].strip()
            break
    namespace = "Tartışma" if edition == "tr" else "Talk"
    return f"{namespace}:{cleaned}"


def talk_page_urls(title: str, edition: Literal["en", "tr"] = "en") -> tuple[str, str]:
    talk_title = format_talk_title(title, edition)
    slug = quote(talk_title.replace(" ", "_"), safe=":")
    return (
        f"https://{edition}.wikipedia.org/wiki/{slug}",
        f"https://{edition}.wikipedia.org/w/index.php?title={slug}&action=history",
    )


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "table"):
            self._skip_depth += 1
        elif tag in ("br", "p", "div", "li", "dd", "dt"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "table") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in ("p", "div", "li"):
            self.parts.append(" ")

    def handle_data(self, data):
        if self._skip_depth == 0:
            self.parts.append(data)


_EDITORIAL_BOILERPLATE_RE = re.compile(
    r"(?:"
    # English Wikipedia housekeeping / template / protection / bot meta-chatter
    r"\badd picture\b|\bsemi-protected\b|\bextended-confirmed\b|\bedit request\b|"
    r"\binfobox\b|\bwikify\b|\bcitation needed\b|\bgood article\b|\bfeatured article\b|"
    r"\bmerge (?:into|with|from)\b|\bproposed deletion\b|\bspeedy deletion\b|"
    r"\bwikiproject\b|\bbot report\b|\bexternal links modified\b|\bcommons category\b|"
    r"\bdisambiguation\b|\bmove request\b|\breverted\b|\bvandalism\b|\bwp:[a-z0-9_-]+|\bmos:[a-z0-9_-]+|"
    r"\barchive\s*\d+\b|\btranscluded from\b|\btemplate:\w+|"
    # Turkish Wikipedia housekeeping / template / protection / bot meta-chatter
    r"\bmadde birleştir\w*|\bbirleştirilmeli\w*|\bkaynak belirt\w*|\bkaynaksız\b|"
    r"\bsilinmeye aday\b|\bhızlı sil\w*|\bbilgi kutusu\b|\byarı korumalı\b|\bkoruma altına\b|"
    r"\bmadde adı\b|\bbaşlık taşıma\b|\bil ve şehir ayrımı\b|\banlam ayrımı\b|"
    r"\bdevriye\b|\bvandalizm\b|\btelif ihlali\b|\btartışma arşivi\b|\bbot bildirim\w*|"
    r"\bkategori:\w+|\bşablon:\w+|\bvp:[a-zçğıöşü0-9_-]+|\bmadde geçmişi\b"
    r")",
    re.IGNORECASE | re.UNICODE,
)
_NAV_MENU_RE = re.compile(r"(?:\b\w(?:[\w ]{0,18}\w)?\s*[·|•]\s*){2,6}\w[\w ]{0,19}", re.UNICODE)


def is_editorial_boilerplate(text: str) -> bool:
    """Return True if a Talk comment is Wikipedia formatting/template/housekeeping meta-chatter."""
    if not text:
        return True
    if _EDITORIAL_BOILERPLATE_RE.search(text):
        return True
    if _NAV_MENU_RE.search(text):
        return True
    lower = text.lower()
    if "article" in lower and "unlock" in lower:
        return True
    return False


def clean_talk_comment(html_body: object, author: object = None, *, filter_boilerplate: bool = True) -> str | None:
    """Extract clean bilingual (TR/EN) plain text from a DiscussionTools HTML comment and scrub PII."""
    if not isinstance(html_body, str) or not 0 < len(html_body) <= 8000:
        return None
    parser = _TextExtractor()
    parser.feed(html_body)
    parser.close()
    raw_text = " ".join("".join(parser.parts).split())
    scrubbed = scrub_pii(raw_text)
    if isinstance(author, str) and author.strip():
        scrubbed = redact_author(scrubbed, author)
    letters = [ch for ch in scrubbed if ch.isalpha()]
    words = scrubbed.split()
    if len(scrubbed) < 20 or len(letters) < 14 or len(words) < 4:
        return None
    if filter_boilerplate and is_editorial_boilerplate(scrubbed):
        return None
    return scrubbed[:MAX_DOCUMENT_CHARS]


class PlainComment(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.open_tags: list[str] = []
        self.ambiguous = False

    def handle_starttag(self, tag, attrs):
        # Accept simple formatting only. Links, quotes, signatures, templates, and embedded media are excluded.
        if tag not in PLAIN_TAGS or any(name not in ("id", "class", "data-parsoid", "dir") for name, _ in attrs):
            self.ambiguous = True
        if tag in ("br", "p", "div"):
            self.parts.append(" ")
        if tag != "br":
            self.open_tags.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag != "br":
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.open_tags or self.open_tags.pop() != tag:
            self.ambiguous = True
        if tag in ("p", "div"):
            self.parts.append(" ")

    def handle_data(self, data):
        self.parts.append(data)

    def handle_comment(self, data):
        self.ambiguous = True


def plain_english(body: object) -> str | None:
    if not isinstance(body, str) or not 0 < len(body) <= 4000:
        return None
    parser = PlainComment()
    parser.feed(body)
    parser.close()
    text = " ".join("".join(parser.parts).split())
    words = set(re.findall(r"\b[a-z]+\b", text.lower()))
    letters = [char for char in text if char.isalpha()]
    if (parser.ambiguous or parser.open_tags or not 0 < len(text) <= MAX_DOCUMENT_CHARS or len(words & ENGLISH_MARKERS) < 3
            or sum(char.isascii() for char in letters) < .9 * len(letters)
            or "<" in text or ">" in text or PERSONAL_OR_IMPORTED.search(text)):
        return None
    return text


def comment_items(threads: list) -> list[dict]:
    pending = [(item, True) for item in reversed(threads)]
    comments = []
    visited = 0
    while pending:
        item, heading_context = pending.pop()
        visited += 1
        if visited + len(pending) > MAX_THREAD_ITEMS:
            raise ResearchError("invalid_response", 502, 200)
        if not isinstance(item, dict) or not isinstance(replies := item.get("replies"), list):
            raise ResearchError("invalid_response", 502, 200)
        if item.get("type") == "comment" and not heading_context:
            comments.append(item)
        elif item.get("type") != "heading" or not heading_context:
            raise ResearchError("invalid_response", 502, 200)
        pending.extend((reply, False) for reply in reversed(replies))
    return comments


def parse_discussion(payload: object, scope: ResearchRequest) -> tuple[list[Record], tuple[int, int, int, int, int]]:
    if not isinstance(payload, dict) or "continue" in payload or "warnings" in payload:
        raise ResearchError("invalid_response", 502, 200)
    if isinstance(error := payload.get("error"), dict):
        if error.get("code") in ("nosuchrevid", "missingcontent", "missingtitle"):
            raise ResearchError("discussion_missing", 422, 200)
        raise ResearchError("provider_unavailable", 502, 200)
    module = payload.get("discussiontoolspageinfo")
    if not isinstance(module, dict) or not isinstance(threads := module.get("threaditemshtml"), list):
        raise ResearchError("invalid_response", 502, 200)
    locations = module.get("transcludedfrom")
    if not isinstance(locations, dict) and not (locations == [] and not threads):
        raise ResearchError("invalid_response", 502, 200)

    items = comment_items(threads)
    if not items:
        return [], (0, 0, 0, 0, 0)
    start, end = bounds(scope)
    dated = [(item, publication_time(item.get("timestamp"))) for item in items]
    ids = Counter(item["id"] for item in items if isinstance(item.get("id"), str))
    in_window = [(item, stamp) for item, stamp in dated if stamp is not None and start <= stamp < end]
    in_window.sort(key=lambda pair: pair[1], reverse=True)
    # Prioritize dated items in scope, then use any spare budget to account for unclassifiable or outside-date records.
    remainder = [(item, stamp) for item, stamp in dated if stamp is None or not start <= stamp < end]
    sampled = (in_window + remainder)[:MAX_POSTS]
    records = []
    outside = invalid = duplicate = excluded = 0
    seen_text = set()
    for item, stamp in sampled:
        identifier = item.get("id")
        author = item.get("author")
        if stamp is None or not isinstance(identifier, str) or not identifier.startswith("c-") or len(identifier) > 512:
            invalid += 1
        elif not start <= stamp < end:
            outside += 1
        elif ids[identifier] > 1:
            duplicate += 1
        elif (locations.get(identifier) is not False or item.get("warnings") or not (text := plain_english(item.get("html")))
              or not isinstance(author, str) or not author.strip()
              or re.search(r"(?<!\w)" + re.escape(author.replace("_", " ").strip()) + r"(?!\w)", text, re.IGNORECASE)):
            excluded += 1
        elif text.casefold() in seen_text:
            duplicate += 1
        else:
            seen_text.add(text.casefold())
            # DiscussionTools IDs can embed contributor names. Keep them request-local and attribute at page level.
            records.append(Record("wikimedia", WIKI_PAGE, stamp, text, ("en",), kind="comment"))
    return records, (len(sampled), outside, invalid, duplicate, excluded)


def fetch_discussion(scope: ResearchRequest) -> tuple[list[Record], tuple[int, int, int, int, int]]:
    edition: Literal["en", "tr"] = "tr" if scope.language == "tr" else "en"
    talk_title = scope.query if scope.query == WIKI_TITLE and edition == "en" else format_talk_title(scope.query, edition)
    endpoint = f"https://{edition}.wikipedia.org/w/api.php"
    params = {**PARAMETERS, "page": talk_title}
    payload = fetch_json(endpoint, params, user_agent=USER_AGENT)
    if talk_title == WIKI_TITLE and edition == "en":
        return parse_discussion(payload, scope)
    page_url, _ = talk_page_urls(talk_title, edition)
    parsed = parse_article_talk_payload(payload, edition=edition, page_url=page_url, max_items=MAX_POSTS)
    start, end = bounds(scope)
    records: list[Record] = []
    outside = 0
    for item in parsed["items"]:
        ts = publication_time(item["published_at"]) or datetime.now(UTC)
        if not start <= ts < end:
            outside += 1
            continue
        records.append(Record("wikimedia", page_url, ts, item["text"], (edition,), kind="comment"))
    return records, (len(parsed["items"]), outside, 0, 0, 0)


def parse_article_talk_payload(
    payload: object,
    *,
    edition: Literal["en", "tr"],
    page_url: str,
    max_items: int = MAX_POSTS,
    max_age_days: int | None = 540,
) -> dict:
    """Parse DiscussionTools JSON into anonymized bilingual comments, filtering stale/meta boilerplate."""
    if not isinstance(payload, dict):
        return {"items": [], "status": "error", "page_url": page_url}
    if isinstance(error := payload.get("error"), dict):
        if error.get("code") in ("nosuchrevid", "missingcontent", "missingtitle"):
            return {"items": [], "status": "no_talk_page", "page_url": page_url}
        return {"items": [], "status": "error", "page_url": page_url}
    module = payload.get("discussiontoolspageinfo")
    if not isinstance(module, dict) or not isinstance(threads := module.get("threaditemshtml"), list):
        return {"items": [], "status": "empty", "page_url": page_url}
    try:
        raw_comments = comment_items(threads)
    except ResearchError:
        return {"items": [], "status": "error", "page_url": page_url}

    dated: list[tuple[dict, datetime | None]] = [
        (item, publication_time(item.get("timestamp"))) for item in raw_comments
    ]
    dated.sort(key=lambda pair: pair[1] or datetime.min.replace(tzinfo=UTC), reverse=True)
    cutoff = (datetime.now(UTC) - timedelta(days=max_age_days)) if max_age_days is not None else None

    items: list[dict] = []
    seen: set[str] = set()
    filtered_meta = 0
    for item, stamp in dated:
        if len(items) >= max_items:
            break
        if cutoff is not None and stamp is not None and stamp < cutoff:
            filtered_meta += 1
            continue
        cleaned = clean_talk_comment(item.get("html"), item.get("author"), filter_boilerplate=True)
        if not cleaned:
            filtered_meta += 1
            continue
        fp = cleaned.casefold()
        if fp in seen:
            continue
        seen.add(fp)
        items.append({
            "source": "wikimedia_talk",
            "published_at": (stamp or datetime.now(UTC)).isoformat(),
            "language": edition,
            "text": cleaned,
            "page_url": page_url,
            "editorial": True,
        })
    status = "ok" if items else ("editorial_filtered" if filtered_meta > 0 else "empty")
    return {"items": items, "status": status, "page_url": page_url, "filtered_count": filtered_meta}


def fetch_article_talk(
    title: str,
    edition: Literal["en", "tr"] = "en",
    *,
    max_items: int = MAX_POSTS,
    max_age_days: int | None = 540,
    fetcher=None,
) -> dict:
    """Fetch and scrub public Talk / Tartışma comments for any Wikipedia article in tr or en."""
    talk_title = format_talk_title(title, edition)
    page_url, history_url = talk_page_urls(talk_title, edition)
    endpoint = f"https://{edition}.wikipedia.org/w/api.php"
    params = {
        "action": "discussiontoolspageinfo",
        "page": talk_title,
        "format": "json",
        "formatversion": "2",
        "prop": "threaditemshtml",
        "threaditemsflags": "excludesignatures",
        "maxlag": "5",
    }
    transport = fetcher or (lambda ep, prm: fetch_json(ep, prm, user_agent=USER_AGENT))
    payload = transport(endpoint, params)
    parsed = parse_article_talk_payload(
        payload, edition=edition, page_url=page_url, max_items=max_items, max_age_days=max_age_days
    )
    return {**parsed, "talk_title": talk_title, "history_url": history_url}
