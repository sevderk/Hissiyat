"""Deterministic Claim Verification Gate for the Contextual AI Event Analyst.

Runs server-side on EVERY LLM response before it reaches the browser:
  1. Zero fabricated URLs: detects and blocks any URL invented by the LLM; clickable
     source links/publishers/dates are attached strictly from server-side E1..En records.
  2. Strict evidence_ids binding: every hypothesis must cite >= 1 valid E_i ID.
  3. Date & numeric cross-check: drops claims containing ungrounded ISO dates, foreign
     years, or fabricated numbers absent from both series metrics and cited E_i snippets.
  4. Honest abstention & scientific discipline: abstains cleanly when zero verified
     claims remain and always emits verification_stats + non_causation_notice.
"""

from datetime import date, timedelta
import math
import re

ALLOWED_RELATIONSHIPS = frozenset({
    "possible_catalyst",
    "concurrent_coverage",
    "editorial_update",
    "contextual_background",
})

_URL_RE = re.compile(r"(?:https?://[^\s)\]}>\"']+|www\.[^\s)\]}>\"']+)", re.IGNORECASE)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b")
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_MONTH_MAP: dict[str, int] = {
    # Turkish (full + common 3-letter abbreviations + ASCII foldings)
    "ocak": 1, "oca": 1,
    "şubat": 2, "subat": 2, "şub": 2, "sub": 2,
    "mart": 3, "mar": 3,
    "nisan": 4, "nis": 4,
    "mayıs": 5, "mayis": 5,
    "haziran": 6, "haz": 6,
    "temmuz": 7, "tem": 7,
    "ağustos": 8, "agustos": 8, "ağu": 8, "agu": 8,
    "eylül": 9, "eylul": 9, "eyl": 9,
    "ekim": 10, "eki": 10,
    "kasım": 11, "kasim": 11, "kas": 11,
    "aralık": 12, "aralik": 12, "ara": 12,
    # English (full + common abbreviations)
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
_MONTH_PATTERN = "|".join(sorted(_MONTH_MAP, key=len, reverse=True))
# Matches "1 Kasım 2026", "1 Kasım 2026'da", "2 Kas", "1 November 2026"
_DMY_DATE_RE = re.compile(
    rf"(?<!\d)(\d{{1,2}})\s+({_MONTH_PATTERN})(?:\b|['’])(?:\s*((?:19|20)\d{{2}})\b)?",
    re.IGNORECASE,
)
# Matches "November 1, 2026", "Nov 1 2026", "November 1st", "October 19"
_MDY_DATE_RE = re.compile(
    rf"\b({_MONTH_PATTERN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s*,?\s*((?:19|20)\d{{2}}))?\b",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_/-])(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)(%?)(?![A-WYZa-wyz0-9_/-])(?![xX][A-Za-z0-9_])"
)

NON_CAUSATION_NOTICE = {
    "tr": "Zaman içindeki örtüşme kanıtlanmış nedensellik değildir. Gösterilen hipotezler tarih eşleşmeli açık kaynaklara dayalı keşifsel açıklamalardır.",
    "en": "Temporal overlap is not proven causation. These hypotheses are exploratory explanations grounded in dated open sources.",
}

ABSTAIN_COPY = {
    "tr": {
        "headline": "Bu tarih için doğrulanabilir açık kaynak olayı bulunamadı",
        "summary": "Seçilen tarih penceresinde (±2 gün) taranan açık kaynaklarda istatistiksel hareketle güvenilir biçimde eşleşen doğrulanmış bir olay kaydı bulunamadı. Sistem, kanıt olmadan neden uydurmaktan kaçındı.",
        "uncertainty": "Açık kaynak kapsamı (Wikipedia düzenlemeleri ve Google Haberler RSS) tüm yerel, sektörel veya sosyal medya kaynaklı olayları yakalamayabilir.",
    },
    "en": {
        "headline": "No corroborated dated event found in open sources for this window",
        "summary": "Open sources scanned within the ±2-day window did not yield verified dated claims matching this movement. The analyst abstained rather than inventing an unsupported cause.",
        "uncertainty": "Open-source coverage (Wikipedia revisions and Google News RSS) may not capture every niche, regional, or social-media-driven spike.",
    },
}

PLATEAU_ABSTAIN_COPY = {
    "tr": {
        "headline": "Çok günlük görüntüleme platosu — eşzamanlı haber veya düzenleme artışı saptanmadı",
        "summary": "Seçilen tarih çok günlük yüksek bir görüntüleme platosunun içinde yer alıyor; ancak bu pencerede ne doğrulanmış bir son dakika haberi ne de maddede eşzamanlı bir düzenleme hareketliliği saptandı. Bu örüntü tekil bir haber olayından ziyade platform yönlendirmesi, uygulama ön-yüklemesi veya otomatik/bot trafik artışına işaret edebilir.",
        "uncertainty": "Çok günlük kutu tipi (boxcar) görüntüleme platoları Wikipedia'da sıklıkla mobil uygulama, arama motoru bilgi kartı veya otomatik istemci trafiğinden kaynaklanabilir.",
    },
    "en": {
        "headline": "Sustained multi-day view plateau — no concurrent news or edit burst found",
        "summary": "The selected date sits inside a sustained multi-day pageview plateau with minimal concurrent Wikipedia edits and no corroborated breaking news in open sources. This pattern resembles platform referral, app prefetch, or automated/bot traffic rather than a single breaking event.",
        "uncertainty": "Sustained boxcar-shaped Wikipedia pageview plateaus with near-zero editorial activity often reflect automated client, knowledge-panel, or app traffic rather than organic news-driven reading.",
    },
}


def _clean_text(value: object, max_len: int = 600) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:max_len].strip()


def _parse_numeric_token(token: str) -> list[float]:
    """Parse both English (1,234.56) and Turkish (1.234,56) formatted numbers into float candidates."""
    candidates: set[float] = set()
    raw = token.strip()
    if not raw:
        return []
    # Case 1: Thousands-separated integer (e.g. 145,452 or 145.452)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw):
        candidates.add(float(raw.replace(",", "")))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
        candidates.add(float(raw.replace(".", "")))
    # Case 2: Mixed thousands + decimal (1,234.56 or 1.234,56)
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            try:
                candidates.add(float(raw.replace(".", "").replace(",", ".")))
            except ValueError:
                pass
        else:
            try:
                candidates.add(float(raw.replace(",", "")))
            except ValueError:
                pass
    elif "," in raw:
        try:
            candidates.add(float(raw.replace(",", ".")))
        except ValueError:
            pass
    else:
        try:
            candidates.add(float(raw))
        except ValueError:
            pass
    return [val for val in candidates if math.isfinite(val)]


def _extract_numbers_from_text(text: str) -> list[tuple[list[float], bool, str]]:
    """Return list of (candidate_values, is_percent, raw_token) for numbers found in text."""
    # Exclude ISO dates so 2026-09-14 doesn't pollute numeric checks
    scrubbed = _ISO_DATE_RE.sub(" ", text)
    results: list[tuple[list[float], bool, str]] = []
    for match in _NUMBER_RE.finditer(scrubbed):
        raw, pct = match.group(1), bool(match.group(2))
        parsed = _parse_numeric_token(raw)
        if parsed:
            results.append((parsed, pct, raw))
    return results


def _collect_numbers_from_structure(obj: object, out: set[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)) and math.isfinite(obj):
        val = float(obj)
        out.add(val)
        out.add(abs(val))
        out.add(round(val))
        out.add(round(val, 1))
        out.add(round(val, 2))
        if val != 0:
            # Allow percentage representation of ratios (e.g. ratio 2.5 -> 150% increase or 250%)
            out.add(round(val * 100, 1))
            out.add(round((val - 1.0) * 100, 1))
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_numbers_from_structure(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_numbers_from_structure(v, out)
    elif isinstance(obj, str):
        for candidates, _, _ in _extract_numbers_from_text(obj):
            out.update(candidates)


def _tr_lower(word: str) -> str:
    return word.replace("İ", "i").replace("I", "ı").lower()


def _extract_natural_dates(text: str) -> list[tuple[int, int, int | None]]:
    """Return list of (month, day, optional_year) parsed from natural TR/EN date expressions."""
    folded = _tr_lower(text)
    found: list[tuple[int, int, int | None]] = []
    for match in _DMY_DATE_RE.finditer(folded):
        day = int(match.group(1))
        month = _MONTH_MAP.get(match.group(2))
        year = int(match.group(3)) if match.group(3) else None
        if month and 1 <= day <= 31:
            found.append((month, day, year))
    for match in _MDY_DATE_RE.finditer(folded):
        month = _MONTH_MAP.get(match.group(1))
        day = int(match.group(2))
        year = int(match.group(3)) if match.group(3) else None
        if month and 1 <= day <= 31:
            found.append((month, day, year))
    return found


def _collect_dates_from_structure(obj: object, dates: set[str], years: set[str]) -> None:
    if isinstance(obj, str):
        for d in _ISO_DATE_RE.findall(obj):
            dates.add(d)
            years.add(d[:4])
        for y in _YEAR_RE.findall(obj):
            years.add(y)
        for month, day, year in _extract_natural_dates(obj):
            if year is not None:
                try:
                    iso = date(year, month, day).isoformat()
                except ValueError:
                    continue
                dates.add(iso)
                years.add(str(year))
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_dates_from_structure(v, dates, years)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_dates_from_structure(v, dates, years)


def _expand_date_neighborhood(dates: set[str], radius: int = 3) -> set[str]:
    expanded = set(dates)
    for iso in list(dates):
        try:
            d = date.fromisoformat(iso)
        except ValueError:
            continue
        for delta in range(-radius, radius + 1):
            expanded.add((d + timedelta(days=delta)).isoformat())
    return expanded


def _strip_and_audit_urls(text: str, allowed_urls: set[str]) -> tuple[str, int]:
    """Strip inline URLs from LLM text and count any fabricated URL not in server E1..En."""
    fabricated = 0
    cleaned = text

    def replace_md(match):
        nonlocal fabricated
        label, url = match.group(1), match.group(2).rstrip(".,;:")
        if url not in allowed_urls:
            fabricated += 1
        return label

    cleaned = _MD_LINK_RE.sub(replace_md, cleaned)

    def replace_raw(match):
        nonlocal fabricated
        url = match.group(0).rstrip(".,;:")
        if url not in allowed_urls:
            fabricated += 1
        return ""

    cleaned = _URL_RE.sub(replace_raw, cleaned)
    cleaned = " ".join(cleaned.split()).strip()
    return cleaned, fabricated


def _number_is_grounded(
    value: float, is_percent: bool, allowed_numbers: set[float], allowed_years: set[str], allowed_days: set[int]
) -> bool:
    # Years are checked by the date/year check separately.
    if not is_percent and value.is_integer() and 1900 <= int(value) <= 2100 and str(int(value)) in allowed_years:
        return True
    # Tiny grammatical counts (0..5, e.g. "1 day before", "2 sources") unless expressed as a percentage.
    if not is_percent and value.is_integer() and 0 <= int(value) <= 5:
        return True
    # Day-of-month numbers belonging to actual grounded dates (e.g. "15 October" when 2026-10-15 is grounded).
    if not is_percent and value.is_integer() and int(value) in allowed_days:
        return True
    for ref in allowed_numbers:
        if abs(value - ref) <= max(0.5, 0.015 * abs(ref)):
            return True
    return False


def _days_from_dates(dates: set[str]) -> set[int]:
    days: set[int] = set()
    for iso in dates:
        try:
            days.add(int(iso[8:10]))
        except (ValueError, IndexError):
            pass
    return days


def _dates_are_grounded(text: str, allowed_dates: set[str], allowed_years: set[str]) -> bool:
    for found_date in _ISO_DATE_RE.findall(text):
        if found_date not in allowed_dates:
            return False
    for found_year in _YEAR_RE.findall(text):
        if allowed_years and found_year not in allowed_years:
            return False
    if allowed_dates:
        allowed_md = {(int(iso[5:7]), int(iso[8:10])) for iso in allowed_dates if len(iso) >= 10}
        for month, day, year in _extract_natural_dates(text):
            if year is not None:
                try:
                    iso = date(year, month, day).isoformat()
                except ValueError:
                    return False
                if iso not in allowed_dates:
                    return False
            elif (month, day) not in allowed_md:
                return False
    return True


def _numbers_are_grounded(
    text: str, allowed_numbers: set[float], allowed_years: set[str], allowed_days: set[int]
) -> bool:
    for candidates, is_pct, _ in _extract_numbers_from_text(text):
        if not any(_number_is_grounded(val, is_pct, allowed_numbers, allowed_years, allowed_days) for val in candidates):
            return False
    return True


def verify_event_analysis(
    raw_output: object,
    evidence: list[dict],
    series_facts: dict,
    language: str = "en",
) -> dict:
    """Deterministically verify every claim, citation, URL, date, and number in LLM output."""
    lang = "tr" if language == "tr" else "en"
    evidence_by_id = {item["id"]: item for item in evidence if isinstance(item, dict) and isinstance(item.get("id"), str)}
    allowed_urls = {item["url"].rstrip(".,;:") for item in evidence_by_id.values() if isinstance(item.get("url"), str)}

    base_numbers: set[float] = set()
    base_dates: set[str] = set()
    base_years: set[str] = set()
    _collect_numbers_from_structure(series_facts, base_numbers)
    _collect_dates_from_structure(series_facts, base_dates, base_years)
    for item in evidence_by_id.values():
        _collect_dates_from_structure(item.get("published_date", ""), base_dates, base_years)
    global_dates = _expand_date_neighborhood(base_dates, radius=3)

    all_evidence_numbers = set(base_numbers)
    all_evidence_years = set(base_years)
    for item in evidence_by_id.values():
        _collect_numbers_from_structure(item.get("title", ""), all_evidence_numbers)
        _collect_numbers_from_structure(item.get("snippet", ""), all_evidence_numbers)
        _collect_dates_from_structure(item.get("title", ""), global_dates, all_evidence_years)
        _collect_dates_from_structure(item.get("snippet", ""), global_dates, all_evidence_years)

    fabricated_urls_blocked = 0
    claims_dropped = 0
    drop_reasons: list[str] = []

    if not isinstance(raw_output, dict):
        raw_output = {}

    raw_headline = _clean_text(raw_output.get("headline"), 220)
    raw_summary = _clean_text(raw_output.get("summary"), 900)
    raw_div = _clean_text(raw_output.get("divergence_or_lag_insight"), 500)
    raw_uncertainty = _clean_text(raw_output.get("uncertainty_note"), 500)

    headline, fab = _strip_and_audit_urls(raw_headline, allowed_urls)
    fabricated_urls_blocked += fab
    summary, fab = _strip_and_audit_urls(raw_summary, allowed_urls)
    fabricated_urls_blocked += fab
    divergence_insight, fab = _strip_and_audit_urls(raw_div, allowed_urls)
    fabricated_urls_blocked += fab
    uncertainty_note, fab = _strip_and_audit_urls(raw_uncertainty, allowed_urls)
    fabricated_urls_blocked += fab

    global_days = _days_from_dates(global_dates)
    # Verify numeric & date integrity of top-level prose too
    if headline and (not _dates_are_grounded(headline, global_dates, all_evidence_years)
                     or not _numbers_are_grounded(headline, all_evidence_numbers, all_evidence_years, global_days)):
        headline = ""
    if summary and (not _dates_are_grounded(summary, global_dates, all_evidence_years)
                    or not _numbers_are_grounded(summary, all_evidence_numbers, all_evidence_years, global_days)):
        summary = ""
    if divergence_insight and (not _dates_are_grounded(divergence_insight, global_dates, all_evidence_years)
                               or not _numbers_are_grounded(divergence_insight, all_evidence_numbers, all_evidence_years, global_days)):
        divergence_insight = ""

    raw_hypotheses = raw_output.get("hypotheses")
    verified_hypotheses: list[dict] = []
    if isinstance(raw_hypotheses, list):
        for entry in raw_hypotheses[:6]:
            if not isinstance(entry, dict):
                claims_dropped += 1
                drop_reasons.append("malformed_hypothesis")
                continue
            raw_claim = _clean_text(entry.get("claim"), 500)
            claim, fab = _strip_and_audit_urls(raw_claim, allowed_urls)
            fabricated_urls_blocked += fab
            if fab > 0:
                claims_dropped += 1
                drop_reasons.append("fabricated_url")
                continue
            if not claim:
                claims_dropped += 1
                drop_reasons.append("empty_claim")
                continue

            raw_ids = entry.get("evidence_ids")
            if not isinstance(raw_ids, list):
                claims_dropped += 1
                drop_reasons.append("missing_evidence_ids")
                continue
            valid_ids = list(dict.fromkeys(
                eid for eid in raw_ids if isinstance(eid, str) and eid in evidence_by_id
            ))
            if not valid_ids:
                claims_dropped += 1
                drop_reasons.append("ungrounded_evidence_id")
                continue

            # Build per-claim grounding set from series_facts + ONLY the cited evidence cards
            claim_numbers = set(base_numbers)
            claim_dates = set(global_dates)
            claim_years = set(base_years)
            for eid in valid_ids:
                ev = evidence_by_id[eid]
                _collect_numbers_from_structure(ev.get("title", ""), claim_numbers)
                _collect_numbers_from_structure(ev.get("snippet", ""), claim_numbers)
                _collect_dates_from_structure(ev.get("published_date", ""), claim_dates, claim_years)
                _collect_dates_from_structure(ev.get("title", ""), claim_dates, claim_years)
                _collect_dates_from_structure(ev.get("snippet", ""), claim_dates, claim_years)

            if not _dates_are_grounded(claim, claim_dates, claim_years):
                claims_dropped += 1
                drop_reasons.append("ungrounded_date")
                continue
            if not _numbers_are_grounded(claim, claim_numbers, claim_years, _days_from_dates(claim_dates)):
                claims_dropped += 1
                drop_reasons.append("ungrounded_number")
                continue

            rel = entry.get("relationship")
            relationship = rel if isinstance(rel, str) and rel in ALLOWED_RELATIONSHIPS else "concurrent_coverage"
            sources = [
                {
                    "id": evidence_by_id[eid]["id"],
                    "source_type": evidence_by_id[eid]["source_type"],
                    "title": evidence_by_id[eid]["title"],
                    "publisher": evidence_by_id[eid]["publisher"],
                    "published_date": evidence_by_id[eid]["published_date"],
                    "url": evidence_by_id[eid]["url"],
                }
                for eid in valid_ids
            ]
            verified_hypotheses.append({
                "claim": claim,
                "evidence_ids": valid_ids,
                "relationship": relationship,
                "sources": sources,
            })

    follow_ups: list[dict] = []
    raw_follow_ups = raw_output.get("follow_up_questions")
    if isinstance(raw_follow_ups, list):
        for item in raw_follow_ups[:3]:
            if not isinstance(item, dict):
                continue
            label, fab1 = _strip_and_audit_urls(_clean_text(item.get("label"), 160), allowed_urls)
            rationale, fab2 = _strip_and_audit_urls(_clean_text(item.get("rationale"), 240), allowed_urls)
            fabricated_urls_blocked += fab1 + fab2
            if label and fab1 == 0 and fab2 == 0:
                follow_ups.append({"label": label, "rationale": rationale})

    abstained = bool(raw_output.get("abstained")) or len(evidence_by_id) == 0 or len(verified_hypotheses) == 0
    is_low_edit_plateau = bool((series_facts.get("wiki_edit_context") or {}).get("sustained_plateau_low_edits"))
    if abstained:
        verified_hypotheses = []
        template = PLATEAU_ABSTAIN_COPY[lang] if is_low_edit_plateau else ABSTAIN_COPY[lang]
        headline = template["headline"]
        summary = template["summary"]
        uncertainty_note = uncertainty_note or template["uncertainty"]
    else:
        if not headline:
            headline = verified_hypotheses[0]["claim"][:140]
        if not summary:
            summary = " ".join(h["claim"] for h in verified_hypotheses[:2])
        if not uncertainty_note:
            uncertainty_note = ABSTAIN_COPY[lang]["uncertainty"]

    return {
        "headline": headline,
        "summary": summary,
        "hypotheses": verified_hypotheses,
        "divergence_or_lag_insight": divergence_insight or None,
        "uncertainty_note": uncertainty_note,
        "follow_up_questions": follow_ups,
        "abstained": abstained,
        "non_causation_notice": NON_CAUSATION_NOTICE[lang],
        "verification_stats": {
            "sources_scanned": len(evidence_by_id),
            "claims_verified": len(verified_hypotheses),
            "claims_dropped": claims_dropped,
            "fabricated_urls_blocked": fabricated_urls_blocked,
            "drop_reasons": drop_reasons,
        },
    }
