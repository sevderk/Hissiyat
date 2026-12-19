"""Milestone 7 (Phase B1): Text & Article Pattern Lab Engine.

Provides multi-format ingestion (pasted prose, .txt, .md, .csv, .pdf), smart
article/corpus segmentation, immediate in-RAM PII scrubbing, a pluggable
M8-ready bilingual Hissiyat NLP interface (`classify_segments`), document
progression flow bins (up to 12 ordered sections), bilingual TF-IDF/NMF themes,
and optional Gemini journalistic synthesis.

Privacy invariant:
- Raw uploaded bytes/documents are NEVER retained after in-memory extraction.
- Every segment passes through `scrub_pii` immediately on ingestion.
- Saving to PostgreSQL or exporting strips `segments` completely, retaining
  only anonymized aggregates, flow_bins, theme clusters, keywords, and briefs.
"""

import base64
import binascii
import csv
from datetime import UTC, datetime
import io
import math
import re
import statistics
import time
from typing import Literal
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.event_analyst import AnalystError, EventAnalystProvider, call_provider_analyze, sanitize_detail
from app.core.hybrid_nlp import NlpEngineRequest, classify_hissiyat_batch
from app.core.live_discourse import (
    _normalize_punctuation,
    _sanitize_monolingual_prose,
    detect_language,
    extract_bilingual_themes,
)
from app.core.pii_scrub import scrub_pii

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB decoded file cap
MAX_BASE64_CHARS = 7_000_000        # ~5.25 MB base64 envelope cap
MAX_CHARS = 150_000                 # Character safety ceiling
MAX_SEGMENTS = 600                  # Bounded segment ceiling for fast TF-IDF/NMF
MAX_DISPLAY_SEGMENTS = 250          # Transient in-RAM UI segment inspection cap
SEGMENT_PREVIEW_CHARS = 420
WORDS_PER_MINUTE = 210
MAX_FLOW_BINS = 12
DIMENSIONS_ORDER = ("experience", "need_question", "concern_critique", "positive_support")
ALLOWED_EXTENSIONS = frozenset({".txt", ".md", ".markdown", ".csv", ".pdf"})

_PREFERRED_CSV_COLUMNS = (
    "text", "body", "content", "comment", "comments", "message", "response",
    "answer", "feedback", "review", "note", "notes", "excerpt", "statement",
    "paragraph", "metin", "yorum", "icerik", "içerik", "cevap", "yanit", "yanıt",
    "gorus", "görüş", "aciklama", "açıklama", "mesaj", "not",
)

# Strictly linear O(N) markdown cleanup patterns (zero nested quantifiers).
_MD_CODE_FENCE_RE = re.compile(r"```[^\n]*\n[\s\S]*?```")
_MD_INLINE_CODE_RE = re.compile(r"`([^`\n]{1,120})`")
_MD_IMAGE_RE = re.compile(r"!\[([^\]\n]{0,160})\]\([^)\n]{1,400}\)")
_MD_LINK_RE = re.compile(r"\[([^\]\n]{1,200})\]\([^)\n]{1,400}\)")
_MD_HEADING_PREFIX_RE = re.compile(r"(?m)^[ \t]{0,3}#{1,6}[ \t]+")
_MD_QUOTE_PREFIX_RE = re.compile(r"(?m)^[ \t]{0,3}>[ \t]?")
_MD_HRULE_RE = re.compile(r"(?m)^[ \t]{0,3}(?:[-*_][ \t]*){3,}$")
_MD_LIST_BULLET_RE = re.compile(r"(?m)^[ \t]{0,4}(?:[-*+]|\d{1,3}[.)])[ \t]+")
_MD_EMPHASIS_RE = re.compile(r"[*_~]{1,3}")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")
_WORD_RE = re.compile(r"(?u)\b[^\W\d_]{2,}\b")


class TextLabError(ValueError):
    """Domain-specific validation/parsing error mapped to fixed workspace error codes."""

    def __init__(self, code: str, status: int = 422):
        super().__init__(code)
        self.code = code
        self.status = status


class TextLabInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    title: str | None = Field(default=None, max_length=160)
    language: Literal["auto", "tr", "en"] = "auto"
    segmentation: Literal["auto", "article", "corpus"] = "auto"
    text: str | None = Field(default=None, max_length=MAX_CHARS + 5000)
    file_base64: str | None = Field(default=None, max_length=MAX_BASE64_CHARS)
    file_name: str | None = Field(default=None, max_length=200)
    csv_column: str | None = Field(default=None, max_length=120)
    engine: Literal["auto", "lexical", "hybrid_gpu"] = "auto"
    nlp_engine: Literal["auto", "lexical", "hybrid_gpu"] | None = None

    @field_validator("title", "file_name", "csv_column")
    @classmethod
    def clean_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(unicodedata.normalize("NFC", value).split())
        cleaned = "".join(ch for ch in cleaned if not unicodedata.category(ch).startswith("C"))
        return cleaned or None

    @model_validator(mode="after")
    def require_input_source(self):
        has_text = isinstance(self.text, str) and bool(self.text.strip())
        has_file = isinstance(self.file_base64, str) and bool(self.file_base64.strip())
        if not has_text and not has_file:
            raise ValueError("text_lab_empty_input")
        return self


def _infer_format(file_name: str | None, has_file: bool) -> Literal["paste", "txt", "md", "csv", "pdf"]:
    if not has_file:
        return "paste"
    name = (file_name or "").strip().lower()
    if name.endswith(".pdf"):
        return "pdf"
    if name.endswith(".csv"):
        return "csv"
    if name.endswith(".md") or name.endswith(".markdown"):
        return "md"
    if name.endswith(".txt") or "." not in name:
        return "txt"
    ext = "." + name.rsplit(".", 1)[-1]
    if ext not in ALLOWED_EXTENSIONS:
        raise TextLabError("text_lab_unsupported_format", 422)
    return "txt"


def _decode_bytes(file_base64: str) -> bytes:
    cleaned = "".join(file_base64.split())
    try:
        raw = base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError):
        raise TextLabError("text_lab_invalid_file", 422) from None
    if not raw:
        raise TextLabError("text_lab_empty_input", 422)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise TextLabError("too_large", 413)
    return raw


def _decode_text_bytes(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise TextLabError("text_lab_invalid_encoding", 422)


def _extract_pdf_text(raw: bytes) -> str:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:
        raise TextLabError("text_lab_pdf_unavailable", 503) from None

    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            try:
                status = reader.decrypt("")
            except Exception:
                status = 0
            if not status:
                raise TextLabError("text_lab_pdf_encrypted", 422)
        pages_text: list[str] = []
        total_len = 0
        for page in reader.pages:
            try:
                page_txt = page.extract_text() or ""
            except Exception:
                page_txt = ""
            cleaned_page = page_txt.strip()
            if cleaned_page:
                pages_text.append(cleaned_page)
                total_len += len(cleaned_page)
                if total_len >= MAX_CHARS + 2000:
                    break
    except TextLabError:
        raise
    except (PdfReadError, ValueError, KeyError, IndexError, OSError):
        raise TextLabError("text_lab_invalid_pdf", 422) from None

    joined = "\n\n".join(pages_text).strip()
    if not joined:
        raise TextLabError("text_lab_pdf_no_text", 422)
    return joined


def _extract_csv_rows(raw: bytes, requested_column: str | None) -> tuple[list[str], str]:
    decoded = _decode_text_bytes(raw)
    sample = decoded[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        if sample.count(";") > sample.count(","):
            delimiter = ";"

    reader = csv.reader(io.StringIO(decoded), delimiter=delimiter)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise TextLabError("text_lab_empty_input", 422)

    header = [cell.strip() for cell in rows[0]]
    data_rows = rows[1:] if len(rows) > 1 else rows
    # Detect whether row 0 looks like a real header (non-empty short labels vs long prose)
    has_header = (
        len(rows) > 1
        and all(0 < len(col) <= 64 for col in header if col)
        and sum(len(col) for col in header) / max(1, len(header)) < 36
    )

    if not has_header:
        if requested_column:
            raise TextLabError("text_lab_csv_column_not_found", 422)
        best_idx = 0
        best_len = -1.0
        max_cols = max(len(r) for r in rows)
        for col_idx in range(max_cols):
            vals = [r[col_idx].strip() for r in rows[:200] if col_idx < len(r) and r[col_idx].strip()]
            avg = sum(len(v) for v in vals) / max(1, len(vals))
            if avg > best_len:
                best_len = avg
                best_idx = col_idx
        extracted = [r[best_idx].strip() for r in rows if best_idx < len(r) and r[best_idx].strip()]
        return extracted, f"column_{best_idx + 1}"

    chosen_idx: int | None = None
    chosen_name = header[0] or "column_1"

    if requested_column:
        req_fold = requested_column.casefold()
        for idx, name in enumerate(header):
            if name.casefold() == req_fold:
                chosen_idx = idx
                chosen_name = name
                break
        if chosen_idx is None:
            raise TextLabError("text_lab_csv_column_not_found", 422)
    else:
        for pref in _PREFERRED_CSV_COLUMNS:
            for idx, name in enumerate(header):
                if name.casefold() == pref or pref in name.casefold():
                    chosen_idx = idx
                    chosen_name = name
                    break
            if chosen_idx is not None:
                break
        if chosen_idx is None:
            best_score = -1.0
            for idx, name in enumerate(header):
                vals = [
                    r[idx].strip()
                    for r in data_rows[:200]
                    if idx < len(r) and r[idx].strip()
                ]
                if not vals:
                    continue
                alpha_vals = [v for v in vals if any(ch.isalpha() for ch in v)]
                if not alpha_vals:
                    continue
                avg_len = sum(len(v) for v in alpha_vals) / len(alpha_vals)
                score = avg_len * (len(alpha_vals) / len(vals))
                if score > best_score:
                    best_score = score
                    chosen_idx = idx
                    chosen_name = name or f"column_{idx + 1}"

    if chosen_idx is None:
        raise TextLabError("text_lab_empty_input", 422)

    extracted = [
        r[chosen_idx].strip()
        for r in data_rows
        if chosen_idx < len(r) and r[chosen_idx].strip()
    ]
    if not extracted:
        raise TextLabError("text_lab_empty_input", 422)
    return extracted, chosen_name


def _extract_heading_hint(raw_text: str) -> str | None:
    """Pull a concise title candidate from the first markdown heading or short lead line."""
    for line in raw_text.splitlines()[:12]:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            candidate = _MD_HEADING_PREFIX_RE.sub("", stripped).strip(" #*_-:")
            if 3 <= len(candidate) <= 120:
                return scrub_pii(candidate)[:120]
        if 6 <= len(stripped) <= 90 and not stripped.endswith(","):
            return scrub_pii(stripped)[:120]
        break
    return None


def _clean_markdown_prose(text: str) -> str:
    """Remove markdown syntax noise while keeping readable prose & paragraph structure."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _MD_CODE_FENCE_RE.sub("\n", cleaned)
    cleaned = _MD_IMAGE_RE.sub(r"\1", cleaned)
    cleaned = _MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = _MD_INLINE_CODE_RE.sub(r"\1", cleaned)
    cleaned = _MD_HRULE_RE.sub("\n", cleaned)
    cleaned = _MD_HEADING_PREFIX_RE.sub("", cleaned)
    cleaned = _MD_QUOTE_PREFIX_RE.sub("", cleaned)
    cleaned = _MD_LIST_BULLET_RE.sub("", cleaned)
    cleaned = _MD_EMPHASIS_RE.sub("", cleaned)
    return cleaned


def _split_long_paragraph(paragraph: str, *, target_chars: int = 420) -> list[str]:
    if len(paragraph) <= target_chars * 1.6:
        return [paragraph]
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(paragraph) if s.strip()]
    if len(sentences) <= 2:
        return [paragraph]
    chunks: list[str] = []
    buf: list[str] = []
    buf_len = 0
    for sent in sentences:
        if buf and buf_len + len(sent) > target_chars:
            chunks.append(" ".join(buf))
            buf = [sent]
            buf_len = len(sent)
        else:
            buf.append(sent)
            buf_len += len(sent) + 1
    if buf:
        chunks.append(" ".join(buf))
    return chunks


def _choose_segmentation(
    requested: Literal["auto", "article", "corpus"],
    input_mode: Literal["paste", "txt", "md", "csv", "pdf"],
    raw_text: str,
) -> Literal["article", "corpus"]:
    if requested != "auto":
        return requested
    if input_mode == "csv":
        return "corpus"
    non_empty_lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if len(non_empty_lines) >= 4:
        blank_lines = sum(1 for ln in raw_text.splitlines() if not ln.strip())
        median_len = statistics.median(len(ln) for ln in non_empty_lines)
        # Multi-line survey notes / bullet lists: many short lines with few blank paragraph breaks
        if median_len <= 145 and blank_lines < len(non_empty_lines) * 0.35:
            return "corpus"
    return "article"


def _segment_text(
    raw_text: str,
    mode: Literal["article", "corpus"],
    *,
    is_markdown: bool = False,
) -> list[str]:
    prepared = _clean_markdown_prose(raw_text) if is_markdown else raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if mode == "corpus":
        raw_units = [ln.strip() for ln in prepared.splitlines() if ln.strip()]
    else:
        paragraphs = [
            " ".join(block.split())
            for block in re.split(r"\n[ \t]*\n+", prepared)
            if block.strip()
        ]
        # If there are very few paragraph breaks in a long article, split on single newlines or sentences.
        if len(paragraphs) <= 2 and len(prepared) > 700:
            line_blocks = [ln.strip() for ln in prepared.splitlines() if ln.strip()]
            if len(line_blocks) >= 3:
                paragraphs = line_blocks
        raw_units = []
        for para in paragraphs:
            raw_units.extend(_split_long_paragraph(para))

    scrubbed_units: list[str] = []
    for unit in raw_units:
        clean = scrub_pii(unit)
        if len(clean) < 10 or not any(ch.isalpha() for ch in clean):
            continue
        scrubbed_units.append(clean)
        if len(scrubbed_units) >= MAX_SEGMENTS:
            break
    return scrubbed_units


def _resolve_language(
    requested: Literal["auto", "tr", "en"],
    segments: list[str],
) -> tuple[Literal["tr", "en"], bool]:
    if requested in ("tr", "en"):
        return requested, False
    sample_text = " ".join(segments[:25])
    tr_votes = 0
    en_votes = 0
    for seg in segments[:40]:
        det = detect_language(seg)
        if det == "tr":
            tr_votes += 1
        elif det == "en":
            en_votes += 1
    if tr_votes > en_votes:
        return "tr", True
    if en_votes > tr_votes:
        return "en", True
    overall = detect_language(sample_text)
    return ("tr" if overall == "tr" else "en"), True


def classify_segments(
    segments: list[str],
    language: Literal["tr", "en"],
    *,
    engine: NlpEngineRequest = "auto",
    configured_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
) -> dict:
    """Pluggable bilingual Hissiyat segment classifier (Layer 1 Lexical + Layer 2 RTX GPU NLI)."""
    return classify_hissiyat_batch(
        segments,
        language,
        requested_engine=engine,
        configured_mode=configured_mode,
        without_model_mode=without_model_mode,
        exclude_news_bots=False,
    )


def build_flow_bins(
    segment_labels: list[list[str]],
    *,
    max_bins: int = MAX_FLOW_BINS,
) -> list[dict]:
    """Divide ordered segments into up to 12 progression bins tracking Hissiyat density from 0% to 100%."""
    n = len(segment_labels)
    if n == 0:
        return []
    num_bins = min(max_bins, n)
    bins: list[dict] = []
    for idx in range(num_bins):
        start_i = math.floor(idx * n / num_bins)
        end_i = math.floor((idx + 1) * n / num_bins)
        if end_i <= start_i:
            end_i = min(n, start_i + 1)
        chunk = segment_labels[start_i:end_i]
        total = len(chunk)
        counts = {dim: 0 for dim in DIMENSIONS_ORDER}
        neutral = 0
        for labels in chunk:
            if not labels:
                neutral += 1
            else:
                for dim in labels:
                    if dim in counts:
                        counts[dim] += 1
        # Normalized stacked shares summing cleanly to 100% for visual stacked-flow rendering
        total_tags = sum(counts.values()) + neutral
        denom = total_tags if total_tags > 0 else 1
        shares = {dim: round(counts[dim] / denom * 100.0, 1) for dim in DIMENSIONS_ORDER}
        neutral_share = round(neutral / denom * 100.0, 1)
        signal_count = total - neutral
        bins.append({
            "bin_index": idx + 1,
            "label_tr": f"Bölüm {idx + 1}",
            "label_en": f"Section {idx + 1}",
            "start_pct": round(start_i / n * 100.0, 1),
            "end_pct": round(end_i / n * 100.0, 1),
            "segment_count": total,
            "signal_density_pct": round(signal_count / total * 100.0, 1) if total > 0 else 0.0,
            "counts": {**counts, "neutral_informational": neutral},
            "shares": {**shares, "neutral_informational": neutral_share},
        })
    return bins


def _dominant_dimension(profile: dict) -> dict | None:
    dims = [d for d in (profile.get("dimensions") or []) if int(d.get("count") or 0) > 0]
    if dims:
        top = max(dims, key=lambda d: (int(d.get("count") or 0), float(d.get("share_percent") or 0.0)))
        return {"id": top["id"], "count": int(top["count"]), "share_percent": float(top["share_percent"])}
    neutral_cnt = int(profile.get("neutral_informational_count", 0) or 0)
    neutral_pct = float(profile.get("neutral_informational_percent", 0.0) or 0.0)
    if neutral_cnt > 0:
        return {"id": "neutral_informational", "count": neutral_cnt, "share_percent": neutral_pct}
    return None


def _caveat_for(language: Literal["tr", "en"], n_segments: int, seg_mode: str, nlp_engine: str) -> str:
    if language == "tr":
        unit = "paragraf/bölüm" if seg_mode == "article" else "kayıt/satır"
        return (
            f"Bu analiz yalnızca yüklenen veya yapıştırılan metindeki N={n_segments} anonimleştirilmiş {unit} "
            f"üzerinden ({nlp_engine}) hesaplanmıştır; ham metinler kalıcı veritabanına veya dışa aktarımlara yazılmaz."
        )
    unit = "paragraphs/sections" if seg_mode == "article" else "items/rows"
    return (
        f"This analysis reflects N={n_segments} anonymized {unit} from the supplied document ({nlp_engine}); "
        "raw uploaded text and segments are never persisted to PostgreSQL or exported files."
    )


def analyze_text_lab(
    payload: TextLabInput,
    *,
    configured_nlp_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
) -> dict:
    """Ingest, scrub PII in RAM, segment, score Hissiyat + progression flow + themes, and return result."""
    has_file = bool(payload.file_base64 and payload.file_base64.strip())
    input_mode = _infer_format(payload.file_name, has_file)
    csv_column_used: str | None = None
    truncated = False
    raw_heading_hint: str | None = None
    segments: list[str] = []

    if input_mode == "csv":
        raw_bytes = _decode_bytes(payload.file_base64 or "")
        rows, csv_column_used = _extract_csv_rows(raw_bytes, payload.csv_column)
        total_chars = 0
        for row in rows:
            if total_chars + len(row) > MAX_CHARS:
                truncated = True
                break
            clean = scrub_pii(row)
            if len(clean) >= 10 and any(ch.isalpha() for ch in clean):
                segments.append(clean)
                total_chars += len(row)
                if len(segments) >= MAX_SEGMENTS:
                    truncated = True
                    break
        segmentation_used: Literal["article", "corpus"] = (
            "article" if payload.segmentation == "article" else "corpus"
        )
    else:
        if input_mode == "pdf":
            raw_text = _extract_pdf_text(_decode_bytes(payload.file_base64 or ""))
        elif has_file:
            raw_text = _decode_text_bytes(_decode_bytes(payload.file_base64 or ""))
        else:
            raw_text = payload.text or ""

        if len(raw_text) > MAX_CHARS:
            raw_text = raw_text[:MAX_CHARS]
            truncated = True
        raw_heading_hint = _extract_heading_hint(raw_text)
        segmentation_used = _choose_segmentation(payload.segmentation, input_mode, raw_text)
        segments = _segment_text(
            raw_text,
            segmentation_used,
            is_markdown=(input_mode in ("md", "paste", "txt")),
        )

    if not segments:
        raise TextLabError("text_lab_too_short", 422)

    resolved_lang, auto_detected = _resolve_language(payload.language, segments)

    # Derive clean non-PII display title
    if payload.title:
        title = scrub_pii(payload.title)[:140]
    elif input_mode == "md" and raw_heading_hint:
        title = raw_heading_hint[:140]
    elif payload.file_name:
        stem = payload.file_name.rsplit(".", 1)[0].replace("_", " ").replace("-", " ")
        title = scrub_pii(" ".join(stem.split()))[:140] or ("Metin Analizi" if resolved_lang == "tr" else "Text Analysis")
    elif raw_heading_hint:
        title = raw_heading_hint[:140]
    else:
        title = "Metin & Makale Analizi" if resolved_lang == "tr" else "Text & Article Analysis"

    requested_engine: NlpEngineRequest = payload.nlp_engine or payload.engine
    nlp = classify_segments(
        segments,
        resolved_lang,
        engine=requested_engine,
        configured_mode=configured_nlp_mode,
        without_model_mode=without_model_mode,
    )
    seg_labels: list[list[str]] = nlp["segment_labels"]
    seg_provenances: list[str] = nlp["segment_provenances"]
    profile: dict = nlp["hissiyat_profile"]
    flow_bins = build_flow_bins(seg_labels)
    theme_data = extract_bilingual_themes(segments, resolved_lang, query="", max_clusters=4)

    word_count = sum(len(_WORD_RE.findall(seg)) for seg in segments)
    reading_minutes = max(1.0, round(word_count / WORDS_PER_MINUTE, 1)) if word_count > 0 else 0.5
    neutral_cnt = int(profile.get("neutral_informational_count", 0) or 0)
    signal_density_pct = round(((len(segments) - neutral_cnt) / len(segments)) * 100.0, 1) if segments else 0.0

    # Transient in-RAM scrubbed segments (ALWAYS stripped on PostgreSQL save & export!)
    total_n = len(segments)
    display_segments = []
    for idx, (seg_text, dims, prov) in enumerate(
        zip(segments[:MAX_DISPLAY_SEGMENTS], seg_labels[:MAX_DISPLAY_SEGMENTS], seg_provenances[:MAX_DISPLAY_SEGMENTS]),
        1,
    ):
        preview = seg_text if len(seg_text) <= SEGMENT_PREVIEW_CHARS else (
            seg_text[:SEGMENT_PREVIEW_CHARS].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
        )
        pos_pct = round(((idx - 1) / (total_n - 1)) * 100.0, 1) if total_n > 1 else 100.0
        display_segments.append({
            "id": f"S{idx}",
            "index": idx,
            "pos_pct": pos_pct,
            "dimensions": dims,
            "provenance": prov,
            "text": preview,
        })

    return {
        "title": title,
        "input_mode": input_mode,
        "segmentation": segmentation_used,
        "language": resolved_lang,
        "language_auto_detected": auto_detected,
        "csv_column": csv_column_used,
        "truncated": truncated,
        "nlp_engine": nlp["nlp_engine"],
        "gpu_accelerated": nlp["gpu_accelerated"],
        "model_label_tr": nlp["model_label_tr"],
        "model_label_en": nlp["model_label_en"],
        "nlp_telemetry": nlp["nlp_telemetry"],
        "segment_count": total_n,
        "word_count": word_count,
        "estimated_reading_minutes": reading_minutes,
        "signal_density_pct": signal_density_pct,
        "dominant_dimension": _dominant_dimension(profile),
        "hissiyat_profile": profile,
        "flow_bins": flow_bins,
        "theme_method": theme_data["method"],
        "themes": theme_data["themes"],
        "top_keywords": theme_data["top_keywords"],
        "segments": display_segments,
        "excerpts_stripped_on_save": False,
        "caveat": _caveat_for(resolved_lang, total_n, segmentation_used, nlp["nlp_engine"]),
        "collected_at": datetime.now(UTC).isoformat(),
    }


def _select_diverse_segments(segments: list[dict], limit: int = 18) -> list[str]:
    """Sample up to 18 PII-scrubbed segments spanning start/middle/end and Hissiyat dimensions."""
    if not segments:
        return []
    chosen: list[str] = []
    seen: set[str] = set()

    def _add(item: dict) -> bool:
        txt = str(item.get("text") or "").strip()
        if not txt or txt in seen:
            return False
        seen.add(txt)
        chosen.append(txt[:280])
        return len(chosen) >= limit

    # First pick across every Hissiyat dimension
    for dim in DIMENSIONS_ORDER:
        for item in segments:
            if dim in (item.get("dimensions") or []):
                if _add(item):
                    return chosen
                break
    # Then sample evenly across document progression (beginning -> middle -> end)
    step = max(1, len(segments) // max(1, limit - len(chosen)))
    for item in segments[::step]:
        if _add(item):
            return chosen
    for item in segments:
        if _add(item):
            return chosen
    return chosen


def _text_brief_prompt(language: Literal["tr", "en"], n_segments: int, seg_mode: str) -> str:
    if language == "tr":
        kind_tr = "makale/doküman" if seg_mode == "article" else "metin/anket derlemesi"
        return (
            f"Sen Hissiyat'ın Metin ve Makale Araştırma Analistisin. Verilen {kind_tr} için TÜM alanları %100 doğal, "
            "akıcı, gazetecilik ve akademik rapor kalitesinde Türkçe yaz.\n"
            "KESİN YAZIM KURALLARI:\n"
            "1. İSTATİSTİK PAPAĞANLIĞI YASAK: Üstteki kartlarda ve grafiklerde zaten gösterilen yüzdeleri, "
            "segment adetlerini veya kelime sayılarını ASLA cümle içinde tekrarlama (örneğin '%45 endişe', "
            "'18 segment', 'Bölüm 3'te %60' gibi mekanik sayı dökümü yazma). Metnin ton değişimini nitel ve akıcı anlat.\n"
            "2. İNGİLİZCE ETİKET SIZINTISI YASAK: Türkçe cümlelerin içine ASLA 'Experience', 'Need & Question', "
            "'Concern & Critique', 'Positive & Support', 'neutral_informational' gibi İngilizce terimler karıştırma.\n"
            "3. SOMUT İÇERİK & AKIŞ SENTEZİ: Kısa, sade ve aktif cümleler (en fazla ~20 sözcük) kullan. "
            "Sana verilen anonim segment örneklerini, tema kümelerini ve metin içi akış özetini okuyarak bu metnin "
            "gerçekte hangi ana argümanları, gerilimleri, soruları veya deneyimleri ortaya koyduğunu ve tonun "
            "başlangıçtan sona nasıl değiştiğini 2–3 somut cümlede özetle. `dominant_themes` alanında her biri "
            "`Kısa Etiket: tek cümlelik somut bulgu` biçiminde 3 taranabilir madde yaz. "
            "'dengeli bir görünüm sergiledi', 'yoğun tartışma yürütmektedir', 'merak uyandırdı', 'kanıtladı' gibi soyut dolgu kalıplarını YASAKLA.\n"
            "4. UYDURMA YASAK: Verilen metinde geçmeyen hiçbir bilgi, kişi, tarih veya kaynağı uydurma.\n"
            f"5. SINIR NOTU: Örneklem büyüklüğünü (N={n_segments} segment) ve bağlam sınırını YALNIZCA `caveat` alanına "
            "tek bir sade cümle olarak yaz.\n"
            "YALNIZCA geçerli JSON döndür:\n"
            "{\n"
            '  "headline": "Metnin ana eksenini özetleyen çarpıcı 1 cümlelik başlık",\n'
            '  "summary": "Metnin ana fikirlerini, gerilimlerini ve başlangıçtan sona ton değişimini sentezleyen 3-4 akıcı Türkçe cümle (yüzde/sayı dökümü olmadan)",\n'
            '  "dominant_themes": ["Somut bulgu/gerilim 1", "Somut bulgu/gerilim 2", "Somut bulgu/gerilim 3"],\n'
            '  "caveat": "1 cümlelik kapsam ve metodolojik sınır notu"\n'
            "}"
        )
    kind_en = "article/document" if seg_mode == "article" else "text/survey corpus"
    return (
        f"You are Hissiyat's Text & Article Research Analyst. Write ALL fields strictly in sharp, natural, "
        f"journalistic English for this {kind_en}.\n"
        "STRICT WRITING RULES:\n"
        "1. NO METRIC RECITATION: NEVER recite percentages, segment counts, or word counts already shown in the UI "
        "cards and charts above (e.g. NEVER write '45% concern', '18 segments', or '60% in Section 3'). Describe tonal "
        "shifts qualitatively in crisp prose.\n"
        "2. NO INTERNAL LABELS OR FOREIGN TERMS: Never leak raw internal field names or Turkish labels into English.\n"
        "3. CONCRETE CONTENT & ARC SYNTHESIS: Use short, plainspoken active sentences (max ~20 words). "
        "Read the supplied anonymized segment excerpts, theme clusters, and document progression flow closely. "
        "Synthesize the core arguments, recurring tensions, lived experiences, and tonal shift from opening to closing "
        "in 2–3 concrete sentences, plus 3 scannable bullets in `dominant_themes` formatted strictly as "
        "`Short Label: one-sentence concrete takeaway`. "
        "BAN filler clichés ('balanced landscape', 'dynamic interplay', 'underscores the growing', 'sparked widespread discussion').\n"
        "4. ZERO HALLUCINATION: Never invent facts, people, dates, URLs, or claims absent from the supplied text.\n"
        f"5. CAVEAT PLACEMENT: Keep the 1-sentence scope/sample boundary (N={n_segments} segments) strictly inside `caveat`.\n"
        "Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "headline": "Crisp 1-sentence editorial takeaway capturing the text\'s core axis",\n'
        '  "summary": "3-4 concrete, journalistic sentences synthesizing key themes, tensions, and progression arc (without reciting chart percentages)",\n'
        '  "dominant_themes": ["Key finding or tension 1", "Key finding or tension 2", "Key finding or tension 3"],\n'
        '  "caveat": "1-sentence scope and methodological boundary note"\n'
        "}"
    )


def generate_text_lab_brief(
    run: dict,
    language: Literal["tr", "en"],
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
) -> dict:
    """Generate journalistic Gemini synthesis for a completed `text_lab` run."""
    started = time.perf_counter()
    lang: Literal["tr", "en"] = "tr" if language == "tr" else "en"
    data = (run.get("result") or {}).get("data") or {}
    seg_count = int(data.get("segment_count") or 0)
    seg_mode = str(data.get("segmentation") or "article")
    base = {
        "mode": "text_brief",
        "language": lang,
        "segment_count": seg_count,
        "nlp_engine": data.get("nlp_engine") or "lexical_v1",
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

    if seg_count < 1:
        return {
            **base,
            "ai_status": "insufficient_sample",
            "model_used": provider.model,
            "ai_error": None,
            "brief": None,
            "timing_ms": _timing(),
        }

    flow_summary = []
    for b in (data.get("flow_bins") or [])[:12]:
        counts = b.get("counts") or {}
        top_dim = max(
            DIMENSIONS_ORDER,
            key=lambda d: int(counts.get(d, 0) or 0),
        )
        flow_summary.append({
            "section": b.get("label_tr" if lang == "tr" else "label_en") or f"Section {b.get('bin_index', 1)}",
            "dominant_tone": top_dim if int(counts.get(top_dim, 0) or 0) > 0 else "neutral",
        })

    llm_input = {
        "title": str(data.get("title") or "")[:140],
        "document_mode": seg_mode,
        "document_language": data.get("language") or lang,
        "theme_clusters": [
            {
                "label": str(t.get("label") or "")[:80],
                "keywords": (t.get("keywords") or [])[:5],
            }
            for t in (data.get("themes") or [])[:4]
        ],
        "top_keywords": [item.get("term") for item in (data.get("top_keywords") or [])[:14] if item.get("term")],
        "progression_arc": flow_summary,
        "representative_segments": _select_diverse_segments(data.get("segments") or [], limit=18),
    }

    llm_start = time.perf_counter()
    try:
        raw = call_provider_analyze(provider, _text_brief_prompt(lang, seg_count, seg_mode), llm_input, tier="synthesis")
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

    headline = _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(raw.get("headline") or "")), lang))[:240]
    summary = _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(raw.get("summary") or "")), lang))[:1400]
    dominant = [
        _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(item)), lang))[:200]
        for item in (raw.get("dominant_themes") or [])
        if isinstance(item, str) and item.strip()
    ][:5]
    caveat = _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(raw.get("caveat") or "")), lang))[:400] or data.get("caveat", "")

    if not summary:
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": provider.model,
            "ai_error": {"code": "gemini_invalid_output", "http_status": 200, "detail": "Empty text synthesis summary.", "model": provider.model},
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }

    return {
        **base,
        "ai_status": "verified",
        "model_used": provider.model,
        "ai_error": None,
        "brief": {
            "headline": headline or summary.split(".")[0],
            "summary": summary,
            "dominant_themes": dominant,
            "caveat": caveat,
        },
        "timing_ms": _timing(llm_ms),
    }
