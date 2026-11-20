"""Local text intake and disclosure-limited exploratory analysis."""

import base64
import binascii
from collections import Counter
import csv
from datetime import date
from hashlib import sha256
import io
import re
from typing import Literal
import unicodedata
from urllib.parse import urlsplit
import warnings

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.local_text_analysis import DISPLAY_TERMS
from app.core.civil_comments import URL as CIVIL_PILOT_REFERENCE
from app.core.topic_model import NMF_MAX_ITER, SEED, fit_nmf, grouping_agreement

MAX_FILE = 720 * 1024
MAX_BASE64 = 4 * (MAX_FILE // 3)
MAX_UPLOAD_BODY = MAX_BASE64 + 4096
MAX_ROWS = 400
MAX_TEXT = 1800
MIN_SUPPORT = 3
MIN_TOPICS = 12
REQUIRED = {"text", "language", "kind"}
COLUMNS = REQUIRED | {"date"}
KINDS = {"post", "comment", "document"}
LANGUAGES = {"en", "tr", "und"}
WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
RISK = re.compile(r"@|https?\s*:|www\.|[<>]|\b\d(?:[ .()+-]*\d){5,}|"
                  r"\b(?:my name is|i live at|adım|adresim|telefonum)\b", re.IGNORECASE)
SECRET = re.compile(r"AIza[A-Za-z0-9_-]{35}|github_pat_[A-Za-z0-9_]{25,}|gh[pousr]_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_-]{28,}")
VOCAB = {
    "en": DISPLAY_TERMS | frozenset("housing family rent care hospital bus parks news food safety music art science paper time".split()),
    "tr": frozenset("aile bakım başvuru beceri belge bilgi bütçe çalışma destek ders eğitim erişim geri bildirim güvenlik"
                    " hastane iş kariyer kaynak konut kurs kütüphane maliyet okul ödeme öğrenme proje randevu sağlık"
                    " servis süreç takım tavsiye topluluk ulaşım ücret uygulama yardım yemek yazılım".split()),
}
PHRASES = {"en": ("job opportunities", "library access", "skills training", "health care", "public transport", "housing cost"),
           "tr": ("iş fırsatı", "kütüphane erişim", "beceri eğitim", "sağlık hizmeti", "toplu ulaşım", "konut maliyet")}


class TextStudyError(ValueError):
    pass


class TextScope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    source: Literal["text"]
    policy: Literal["owner_authored", "cc0_reviewed", "cc_by_4_reviewed", "fictional", "civil_pilot"]
    reference: str = Field(min_length=4, max_length=220)
    review: str = Field(pattern=r"^[A-Z][A-Z0-9-]{3,31}$")
    attested: Literal[True]
    language: Literal["en", "tr"]
    question: Literal["terms", "topics"]
    content: Literal["all", "post", "comment", "document"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    start: str | None = None
    end: str | None = None

    @model_validator(mode="after")
    def verify_scope(self):
        if self.policy == "civil_pilot":
            if (self.reference != CIVIL_PILOT_REFERENCE or self.review != "B4B-CIVIL-01"
                    or self.language != "en" or self.content != "comment"
                    or self.start and self.start < "2015-01-01" or self.end and self.end > "2017-12-31"):
                raise ValueError("invalid_text_reference")
        elif self.policy in {"owner_authored", "fictional"}:
            if not re.fullmatch(r"[A-Z][A-Z0-9-]{3,47}", self.reference):
                raise ValueError("invalid_text_reference")
        else:
            # Public provenance only. It is displayed as text and never fetched.
            parts = urlsplit(self.reference)
            if not (parts.scheme == "https" and re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,24}", parts.netloc)
                    and not parts.netloc.endswith((".local", ".localhost", ".internal", ".test", ".invalid", ".example"))
                    and re.fullmatch(r"/[A-Za-z0-9._~/-]{1,150}", parts.path)
                    and self.reference == f"https://{parts.netloc}{parts.path}" and not SECRET.search(parts.path)):
                raise ValueError("invalid_text_reference")
        if bool(self.start) != bool(self.end) or self.start == "" or self.end == "":
            raise ValueError("invalid_text_dates")
        if self.start is not None and checked_date(self.start) > checked_date(self.end):
            raise ValueError("invalid_text_dates")
        if self.question == "topics" and self.language != "en":
            raise ValueError("text_method_unavailable")
        return self


def checked_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise TextStudyError("invalid_text_dates")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise TextStudyError("invalid_text_dates") from None


def decode_upload(encoded):
    try:
        data = base64.b64decode(encoded, validate=True)
        if not 0 < len(data) <= MAX_FILE or base64.b64encode(data).decode("ascii") != encoded:
            raise TextStudyError("invalid_text_file")
        return data
    except (ValueError, binascii.Error):
        raise TextStudyError("invalid_text_file") from None


def normalize(text, language):
    normalized = unicodedata.normalize("NFKC", text)
    if language == "tr":
        normalized = normalized.translate(str.maketrans({"I": "ı", "İ": "i"}))
    return " ".join(normalized.casefold().split())


def prepare_text(scope, data):
    if sha256(data).hexdigest() != scope.sha256:
        raise TextStudyError("text_file_changed")
    counts = dict.fromkeys(("records", "excluded_scope", "missing", "sensitive", "unusable", "duplicates", "eligible"), 0)
    kinds, languages, dates = Counter(), Counter(), []
    selected_dates, documents, exact = [], [], set()
    try:
        decoded = data.decode("utf-8-sig", errors="strict")
        if "\x00" in decoded:
            raise TextStudyError("invalid_text_file")
        reader = csv.reader(io.StringIO(decoded, newline=""), strict=True)
        header = next(reader, [])
        if len(set(header)) != len(header) or not REQUIRED <= set(header) <= COLUMNS:
            raise TextStudyError("invalid_text_columns")
        for cells in reader:
            counts["records"] += 1
            if counts["records"] > MAX_ROWS or len(cells) != len(header):
                raise TextStudyError("invalid_text_rows")
            row = dict(zip(header, cells, strict=True))
            language, kind, text = row["language"], row["kind"], row["text"]
            if language not in LANGUAGES or kind not in KINDS or len(text) > MAX_TEXT:
                raise TextStudyError("invalid_text_rows")
            recorded = row.get("date") or None
            if recorded:
                checked_date(recorded)
                dates.append(recorded)
            languages[language] += 1
            kinds[kind] += 1
            if (language != scope.language or (scope.content != "all" and scope.content != kind)
                    or (scope.start and (not recorded or not scope.start <= recorded <= scope.end))):
                counts["excluded_scope"] += 1
                continue
            clean = normalize(text, language)
            tokens = WORD.findall(clean)
            if not clean:
                counts["missing"] += 1
            elif RISK.search(clean) or SECRET.search(text) or any(
                unicodedata.category(char) in {"Cc", "Cf"} and char not in "\t\r\n" for char in text
            ):
                counts["sensitive"] += 1
            elif len(tokens) < 3:
                counts["unusable"] += 1
            elif clean in exact:
                counts["duplicates"] += 1
            else:
                exact.add(clean)
                documents.append(tokens)
                if recorded:
                    selected_dates.append(recorded)
                counts["eligible"] += 1
    except (UnicodeError, csv.Error):
        raise TextStudyError("invalid_text_file") from None
    if not counts["records"]:
        raise TextStudyError("invalid_text_rows")
    # Prioritize privacy and reproducibility. Only curated labels can leave the processor.
    metadata = {"counts": counts, "languages": dict(languages), "kinds": dict(kinds),
                "dated": len(dates), "first": min(dates, default=None), "last": max(dates, default=None),
                "eligible_dated": len(selected_dates), "eligible_first": min(selected_dates, default=None),
                "eligible_last": max(selected_dates, default=None)}
    return metadata, documents


def term_study(documents, language):
    vocabulary = VOCAB[language]
    phrases = set(PHRASES[language])
    counts, alternative = Counter(), Counter()
    seen = set()
    for document in documents:
        terms = set(document) & vocabulary
        terms.update({f"{a} {b}" for a, b in zip(document, document[1:])} & phrases)
        counts.update(terms)
        signature = tuple(document)
        if signature not in seen:
            alternative.update(terms)
            seen.add(signature)
    ordered = sorted((term for term, count in counts.items() if count >= MIN_SUPPORT),
                     key=lambda term: (-counts[term], term))[:12]
    return {"items": [{"term": term, "documents": counts[term],
                      "alternative": alternative[term] if alternative[term] >= MIN_SUPPORT else None} for term in ordered],
            "denominator": len(documents), "alternative_denominator": len(seen)}


def topic_study(documents):
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from threadpoolctl import threadpool_limits

    if len(documents) < MIN_TOPICS:
        return {"status": "too_few_documents"}
    vocabulary = sorted(VOCAB["en"])
    inputs = [" ".join(document) for document in documents]
    matrix = TfidfVectorizer(vocabulary=vocabulary).fit_transform(inputs)
    usable = np.asarray(matrix.getnnz(axis=1) > 0)
    if usable.sum() < MIN_TOPICS:
        return {"status": "too_few_features", "modeled": int(usable.sum())}
    matrix = matrix[usable]
    features = np.asarray(matrix.getnnz(axis=0) > 0)
    if features.sum() < 2 or len({tuple(row) for row in (matrix > 0).toarray()}) < 3:
        return {"status": "too_few_features", "modeled": int(usable.sum())}
    with threadpool_limits(limits=2), warnings.catch_warnings(record=True):
        warnings.simplefilter("always")
        labels, weights, iterations = fit_nmf(matrix[:, features], 2)
        common = np.asarray(matrix.getnnz(axis=0) >= 2)
        agreement = None
        if common.sum() >= 2:
            comparison, _, _ = fit_nmf(matrix[:, common], 2)
            agreement = grouping_agreement(labels, comparison)
        initialization = []
        for seed in (17, 101):
            alternative, _, runs = fit_nmf(matrix[:, features], 2, seed=seed, init="random")
            initialization.append({"seed": seed, **grouping_agreement(labels, alternative),
                                   "iteration_limit": runs >= NMF_MAX_ITER})
    vocabulary = np.asarray(vocabulary)[features]
    active = matrix[:, features]
    groups = []
    for group in range(2):
        block = active[labels == group]
        if block.shape[0] < MIN_SUPPORT:
            return {"status": "small_groups", "modeled": int(usable.sum())}
        local_support = np.asarray(block.getnnz(axis=0))
        columns = [index for index in np.argsort(-weights[group], kind="stable")
                   if weights[group][index] > 0 and local_support[index] >= MIN_SUPPORT][:4]
        pair_support = (int(block[:, columns[0]].multiply(block[:, columns[1]]).getnnz())
                        if len(columns) >= 2 else None)
        groups.append({"documents": int(block.shape[0]), "terms": vocabulary[columns].tolist(),
                       "pair_support": pair_support if pair_support is not None and pair_support >= MIN_SUPPORT else None})
    return {"status": "exploratory", "modeled": int(usable.sum()), "groups": groups,
            "unassigned": int((labels == -1).sum()), "agreement": agreement, "initialization": initialization,
            "iteration_limit": iterations >= NMF_MAX_ITER, "seed": SEED, "k": 2}


def analyze_text_study(scope, data):
    metadata, documents = prepare_text(scope, data)
    findings = term_study(documents, scope.language) if scope.question == "terms" else topic_study(documents)
    sufficient = bool(findings["items"]) if scope.question == "terms" else findings["status"] == "exploratory"
    return {"version": "local_text_study_v1", "scope": scope.model_dump(), "fictional": scope.policy == "fictional",
            "metadata": metadata, "findings": findings,
            "evidence": {"coverage": "TEXT-01", "analysis": "TEXT-02"},
            "status": "completed" if sufficient else "insufficient"}
