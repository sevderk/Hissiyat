"""Hybrid Lexical + Local RTX GPU Qwen2.5-Instruct Hissiyat Engine (Milestone 8 — hybrid_gpu_v2).

Combines hardened Layer 1 deterministic lexical precision (`lexical_v1`) with Layer 2
local instruction-tuned multilingual LLM classification (`Qwen/Qwen2.5-3B-Instruct` in
4-bit NF4 via bitsandbytes, with automatic fallback to `Qwen/Qwen2.5-1.5B-Instruct` in
native FP16) running locally on CUDA under `torch.inference_mode()`.

Key capabilities:
- Pragmatic Turkish + English stance understanding (idioms, sports slang awe, subtle
  admiration, genuine critique, first-person experience, authentic questions).
- Second-pass `is_news_or_bot` gate that removes subtle third-person sports journalism,
  score tickers, and clickbait headlines from Live Discourse (`exclude_news_bots=True`),
  while preserving all segments cleanly in Text & Article Lab (`exclude_news_bots=False`).
- Authoritative neural veto of lexical false positives plus neural promotion ("Neural Lift").

Privacy invariant: all inference runs strictly on transient in-RAM strings; zero raw
posts, documents, or author handles are logged, written to disk, or persisted.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
import json
import os
import re
import sys
import threading
import time
from typing import Literal

from app.core.expression_signals import (
    _HISSIYAT_RULES,
    classify_hissiyat_dimensions,
    is_pure_emotional_indecision,
)

DEFAULT_HYBRID_MODEL_ID = "Qwen/Qwen2.5-3B-Instruct"
FALLBACK_FP16_MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
HYBRID_DIMENSIONS: tuple[str, ...] = tuple(dim_id for dim_id, _ in _HISSIYAT_RULES)
_VALID_DIM_SET = frozenset(HYBRID_DIMENSIONS)

MAX_NEURAL_SEGMENTS = 48
DEFAULT_BATCH_SIZE = 16
DEFAULT_MAX_NEW_TOKENS = 64
DEFAULT_INFERENCE_BUDGET_SECONDS = 28.0

NlpEngineRequest = Literal["auto", "hybrid_gpu", "lexical"]
SegmentProvenance = Literal["lexical", "neural", "hybrid", "neutral"]

# Injectable structured batch scorer for fast deterministic unit tests:
# returns list of {"is_news_or_bot": bool, "labels": list[str]} aligned 1:1 with input texts.
NeuralBatchScorerFn = Callable[[Sequence[str]], list[dict]]

_MODEL_LOCK = threading.Lock()
_INFERENCE_LOCK = threading.Lock()
_GPU_INFO_CACHE: tuple[bool, str | None] | None = None
_LOADED_MODEL: dict[str, object] | None = None
_TEST_NEURAL_SCORER: NeuralBatchScorerFn | None = None
_WARMUP_STARTED = False

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)

_COMPACT_LABEL_MAP: dict[str, str] = {
    "p": "positive_support",
    "pos": "positive_support",
    "positive_support": "positive_support",
    "c": "concern_critique",
    "con": "concern_critique",
    "concern_critique": "concern_critique",
    "q": "need_question",
    "need_question": "need_question",
    "e": "experience",
    "exp": "experience",
    "experience": "experience",
}

VALID_POST_TYPES = frozenset({
    "personal_opinion",
    "news_or_obituary",
    "promo_or_livestream",
    "off_topic_mention",
})
VALID_CONFIDENCES = frozenset({"high", "medium", "low"})

_LEGACY_KIND_TO_POST_TYPE: dict[str, str] = {
    "personal_opinion": "personal_opinion",
    "human_about_topic": "personal_opinion",
    "news_or_obituary": "news_or_obituary",
    "news_or_bot": "news_or_obituary",
    "news": "news_or_obituary",
    "bot": "news_or_obituary",
    "obituary": "news_or_obituary",
    "promo_or_livestream": "promo_or_livestream",
    "promo": "promo_or_livestream",
    "livestream": "promo_or_livestream",
    "off_topic_mention": "off_topic_mention",
    "off_topic_analogy": "off_topic_mention",
    "off_topic": "off_topic_mention",
    "analogy": "off_topic_mention",
}

_DOCUMENT_SYSTEM_PROMPT = """Classify one Turkish or English text segment by communicative intent into strict JSON:
{"post_type": "personal_opinion", "primary_dimension": "neutral", "confidence": "high"}

1. "post_type" MUST be one of:
- "personal_opinion": Authentic human opinion, reflection, praise, critique, question, or firsthand account.
- "news_or_obituary": News wire/headline, transfer/contract bulletin, press-quote relay, stat sheet, match score, or plain death/obituary notice ("83 yaşında vefat etti", "dies at age").
- "promo_or_livestream": Livestream/channel promotion ("🚨LIVE", "going live", "join us on the channel", "subscribe", "abone olun", "canlı yayındayız"), giveaway, or commercial ad.
- "off_topic_mention": Unrelated subject or passing metaphor.

2. "primary_dimension" MUST be ONE label ("neutral" if post_type != "personal_opinion"):
- "positive_support": Genuine praise, excitement, anticipation, pride, or endorsement ("overdelivered on expectations", "Time to watch... Not a critic!", "göğsüm kabarıyor").
- "experience": Firsthand viewing, playing, visiting, or balanced personal review ("I saw X last night. If you like these films, you'll probably like it", "izledim", "denedim"). Balanced "if you like X you'll like it" takes are "experience" or "neutral", NOT "concern_critique".
- "concern_critique": Author's own clear criticism, complaint, worry, boycott call, or sarcasm. Judge the AUTHOR'S stance, NOT quoted speech inside the post (e.g., a boycott quoting someone's praise is "concern_critique").
- "need_question": Genuine factual question, advice/help request, or poll ("Sizce ... mı?", "Who finishes higher?"). NOT rhetorical stream hooks or emotional ambivalence ("don't know how I feel", "kararsızım" -> "neutral").
- "neutral": Plain balanced observation, announcement, or mixed remark without clear stance.

3. "confidence": "high" | "medium" | "low".

Examples:
"I saw Avengers Doomsday last night. If you like Marvel films, you will probably like this. If you do not, you probably won't." -> {"post_type": "personal_opinion", "primary_dimension": "experience", "confidence": "high"}
"Time to watch AVENGERS DOOMSDAY! Not a critic, I will let ya know my honest opinions in 3 hrs!" -> {"post_type": "personal_opinion", "primary_dimension": "positive_support", "confidence": "high"}
"My takeaway is that Grand Theft Auto VI overdelivered on expectations and drove record spending." -> {"post_type": "personal_opinion", "primary_dimension": "positive_support", "confidence": "high"}
"Sleepy almıyoruz diye Bingo da almayın, 'ülke 50 yıl ileri gitti' diye laf etmişti." -> {"post_type": "personal_opinion", "primary_dimension": "concern_critique", "confidence": "high"}
"Ulan haberleri okudukça göğsüm kabarıyor utanmasam ağlıcam" -> {"post_type": "personal_opinion", "primary_dimension": "positive_support", "confidence": "high"}
"Ünlü oyuncu 83 yaşında vefat etti." -> {"post_type": "news_or_obituary", "primary_dimension": "neutral", "confidence": "high"}
"🚨LIVE! How do you get to 100%? Join us on the channel now!" -> {"post_type": "promo_or_livestream", "primary_dimension": "neutral", "confidence": "high"}
Output ONLY the JSON object."""

_TOPIC_SYSTEM_PROMPT = """Classify one Turkish or English post for the given Topic by communicative intent. Output ONLY strict JSON:
{"post_type": "personal_opinion", "primary_dimension": "neutral", "confidence": "high"}

1. "post_type" MUST be one of:
- "personal_opinion": Authentic human praise, critique, firsthand experience, question, or balanced take actually ABOUT Topic.
- "news_or_obituary": News headline, transfer/contract bulletin, press/interview quote relay, score ticker, or plain obituary notice ("83 yaşında vefat etti", "hayatını kaybetti", "passed away at").
- "promo_or_livestream": Livestream/channel self-promo ("🚨LIVE", "going live", "join me at 6 PM on the channel", "subscribe", "canlı yayındayız", "abone olun"), giveaway, or ad spam.
- "off_topic_mention": The author's main sentiment or subject is a DIFFERENT topic (e.g., sad about Ace Combat 8 while only mentioning GTA VI in passing, or using Topic purely as an analogy).

2. "primary_dimension" MUST be ONE best label toward Topic ("neutral" if post_type != "personal_opinion"):
- "positive_support": Genuine praise, excitement, anticipation, pride, or strong endorsement ABOUT Topic ("overdelivered on expectations", "Time to watch... Not a critic!", "göğsüm kabarıyor", "not of this earth").
- "experience": Firsthand viewing, playing, using, or balanced personal review ABOUT Topic ("I saw X last night. If you like Marvel films you'll like it, if not you won't", "izledim", "kullandım"). Balanced "if you like X" reviews are "experience" or "neutral", NOT "concern_critique".
- "concern_critique": Author's own clear criticism, worry, disappointment, boycott, or sarcasm ABOUT Topic. Always judge the AUTHOR'S stance over any quoted words inside the post.
- "need_question": Genuine factual question, advice request, or poll ABOUT Topic ("Who finishes higher?", "Sizce ... mı?"). NOT rhetorical stream hooks ("How do you get to 100%? Join us!") or emotional indecision ("don't know how I feel", "kararsızım" -> "neutral").
- "neutral": Plain informational or undecided human remark about Topic.

3. "confidence": "high" | "medium" | "low".

Examples:
Topic: Avengers: Doomsday | Post: "I saw Avengers Doomsday last night. If you like Marvel films, you will probably like this. If you do not like Marvel films, you probably won't." -> {"post_type": "personal_opinion", "primary_dimension": "experience", "confidence": "high"}
Topic: Avengers: Doomsday | Post: "Time to watch AVENGERS DOOMSDAY! Not a critic, I will let ya know my honest opinions in 3 hrs!" -> {"post_type": "personal_opinion", "primary_dimension": "positive_support", "confidence": "high"}
Topic: Grand Theft Auto VI | Post: "My takeaway from the month is that Grand Theft Auto VI overdelivered on expectations, leading to record spending." -> {"post_type": "personal_opinion", "primary_dimension": "positive_support", "confidence": "high"}
Topic: Grand Theft Auto VI | Post: "Even though GTA VI swept The Game Awards, I'm still sad that Ace Combat 8 didn't win Best Sound Design." -> {"post_type": "off_topic_mention", "primary_dimension": "neutral", "confidence": "high"}
Topic: Bingo | Post: "Sleepy almıyoruz diye Bingo da almayın, 'ülke 50 yıl ileri gitti' diye laf etmişti." -> {"post_type": "personal_opinion", "primary_dimension": "concern_critique", "confidence": "high"}
Topic: Arda Güler | Post: "Ulan haberleri okudukça göğsüm kabarıyor utanmasam ağlıcam" -> {"post_type": "personal_opinion", "primary_dimension": "positive_support", "confidence": "high"}
Topic: Haldun Dormen | Post: "Usta tiyatrocu 83 yaşında vefat etti, başımız sağ olsun." -> {"post_type": "news_or_obituary", "primary_dimension": "neutral", "confidence": "high"}
Topic: Grand Theft Auto VI | Post: "🚨LIVE! How do you get to 100%? Join us on the channel!" -> {"post_type": "promo_or_livestream", "primary_dimension": "neutral", "confidence": "high"}
Output ONLY the JSON object."""

_SYSTEM_PROMPT = _DOCUMENT_SYSTEM_PROMPT


def set_test_neural_scorer(scorer: NeuralBatchScorerFn | None) -> None:
    """Test hook to inject a deterministic structured batch scorer without loading PyTorch."""
    global _TEST_NEURAL_SCORER
    _TEST_NEURAL_SCORER = scorer


def reset_hybrid_nlp_state() -> None:
    """Reset cached GPU probe and loaded model references (for tests)."""
    global _GPU_INFO_CACHE, _LOADED_MODEL, _WARMUP_STARTED
    with _MODEL_LOCK:
        _GPU_INFO_CACHE = None
        _LOADED_MODEL = None
        _WARMUP_STARTED = False


def start_background_gpu_warmup(model_id: str | None = None) -> bool:
    """Pre-load Qwen2.5-Instruct into VRAM on a daemon thread during server startup.

    Skipped automatically under pytest or when no CUDA device is available.
    """
    global _WARMUP_STARTED
    if os.environ.get("PYTEST_CURRENT_TEST") or "pytest" in sys.modules:
        return False
    if _LOADED_MODEL is not None:
        return False
    gpu_ok, _ = probe_gpu_environment()
    if not gpu_ok:
        return False
    with _MODEL_LOCK:
        if _WARMUP_STARTED or _LOADED_MODEL is not None:
            return False
        _WARMUP_STARTED = True

    target_model = (model_id or "").strip() or configured_hybrid_model_id()

    def _runner() -> None:
        try:
            _ensure_qwen_model(target_model)
        except Exception:
            pass

    thread = threading.Thread(target=_runner, name="hissiyat-gpu-warmup", daemon=True)
    thread.start()
    return True


def configured_nlp_engine_mode() -> NlpEngineRequest:
    """Read configured workspace NLP mode from HISSIYAT_NLP_ENGINE (defaults to safe lexical)."""
    raw = (os.environ.get("HISSIYAT_NLP_ENGINE") or "lexical").strip().lower()
    if raw in ("hybrid_gpu", "hybrid", "gpu"):
        return "hybrid_gpu"
    if raw == "auto":
        return "auto"
    return "lexical"


def _has_bitsandbytes() -> bool:
    try:
        import bitsandbytes  # type: ignore[import-not-found]  # noqa: F401
        return True
    except Exception:
        return False


def configured_hybrid_model_id() -> str:
    explicit = (os.environ.get("HISSIYAT_HYBRID_MODEL_ID") or "").strip()
    if explicit:
        return explicit
    return DEFAULT_HYBRID_MODEL_ID if _has_bitsandbytes() else FALLBACK_FP16_MODEL_ID


def probe_gpu_environment(*, force_refresh: bool = False) -> tuple[bool, str | None]:
    """Detect whether CUDA is available via PyTorch without crashing on CPU-only installs."""
    global _GPU_INFO_CACHE
    if _GPU_INFO_CACHE is not None and not force_refresh:
        return _GPU_INFO_CACHE
    try:
        import torch  # type: ignore[import-not-found]

        if torch.cuda.is_available():
            try:
                name = str(torch.cuda.get_device_name(0))
            except Exception:
                name = "NVIDIA CUDA GPU"
            _GPU_INFO_CACHE = (True, name)
            return _GPU_INFO_CACHE
    except Exception:
        pass
    _GPU_INFO_CACHE = (False, None)
    return _GPU_INFO_CACHE


def is_hybrid_model_loaded() -> bool:
    return _LOADED_MODEL is not None


def release_cuda_cache() -> bool:
    """Release unused CUDA allocator cache cleanly after multi-topic batches."""
    try:
        import torch  # type: ignore[import-not-found]

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            return True
    except Exception:
        pass
    return False


def get_nlp_capabilities(*, configured_mode: NlpEngineRequest | None = None, without_model_mode: bool = False) -> dict:
    """Build the `/capabilities` `nlp` metadata block."""
    mode = configured_mode or configured_nlp_engine_mode()
    gpu_available, gpu_name = probe_gpu_environment()
    loaded_id = str(_LOADED_MODEL["model_id"]) if _LOADED_MODEL and _LOADED_MODEL.get("model_id") else None
    model_id = loaded_id or configured_hybrid_model_id()
    hybrid_enabled = (mode in ("hybrid_gpu", "auto")) and not without_model_mode and gpu_available
    return {
        "active_engine": "hybrid_gpu_v2" if hybrid_enabled else "lexical_v1",
        "configured_mode": mode,
        "gpu_available": gpu_available,
        "gpu_name": gpu_name,
        "model_id": model_id,
        "model_loaded": is_hybrid_model_loaded(),
        "quantization": str(_LOADED_MODEL["quantization"]) if _LOADED_MODEL and _LOADED_MODEL.get("quantization") else ("4bit-nf4" if _has_bitsandbytes() else "fp16"),
        "without_model_mode": bool(without_model_mode),
    }


def _ensure_qwen_model(model_id: str) -> dict[str, object]:
    """Thread-safe lazy singleton loader for Qwen2.5-Instruct (4-bit NF4 or native FP16) on CUDA."""
    global _LOADED_MODEL
    if _LOADED_MODEL is not None and _LOADED_MODEL.get("requested_model_id") == model_id:
        return _LOADED_MODEL

    # Avoid sporadic Windows hf_xet hangs during first-time weight downloads.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

    with _MODEL_LOCK:
        if _LOADED_MODEL is not None and _LOADED_MODEL.get("requested_model_id") == model_id:
            return _LOADED_MODEL

        import torch  # type: ignore[import-not-found]
        from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore[import-not-found]

        if not torch.cuda.is_available():
            raise RuntimeError("cuda_unavailable")

        actual_model_id = model_id
        quantization = "fp16"
        model = None
        tokenizer = None

        def _load_tokenizer(mid: str):
            try:
                return AutoTokenizer.from_pretrained(mid, local_files_only=True)
            except Exception:
                return AutoTokenizer.from_pretrained(mid)

        def _load_causal_lm(mid: str, **kwargs):
            for local_only in (True, False):
                try:
                    return AutoModelForCausalLM.from_pretrained(
                        mid, use_kernels=False, local_files_only=local_only, **kwargs
                    )
                except TypeError:
                    try:
                        return AutoModelForCausalLM.from_pretrained(mid, local_files_only=local_only, **kwargs)
                    except Exception:
                        if not local_only:
                            raise
                except Exception:
                    if not local_only:
                        raise

        # Prefer 4-bit NF4 for 3B+ models on 6 GB VRAM GPUs (RTX 3060 ~2.0-2.3 GB VRAM).
        prefer_4bit = _has_bitsandbytes() and ("3b" in model_id.lower() or "7b" in model_id.lower())
        if prefer_4bit:
            try:
                from transformers import BitsAndBytesConfig  # type: ignore[import-not-found]

                qcfg = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_use_double_quant=True,
                    bnb_4bit_compute_dtype=torch.float16,
                )
                tokenizer = _load_tokenizer(actual_model_id)
                model = _load_causal_lm(
                    actual_model_id,
                    quantization_config=qcfg,
                    device_map="auto",
                )
                quantization = "4bit-nf4"
            except Exception:
                # Fall back cleanly to compact 1.5B in native FP16 (~3.0 GB VRAM, zero bnb dependency).
                actual_model_id = FALLBACK_FP16_MODEL_ID
                model = None
                tokenizer = None

        if model is None:
            tokenizer = _load_tokenizer(actual_model_id)
            try:
                model = _load_causal_lm(actual_model_id, dtype=torch.float16)
            except TypeError:
                model = _load_causal_lm(actual_model_id, torch_dtype=torch.float16)
            model.to("cuda")
            quantization = "fp16"

        model.eval()
        if getattr(tokenizer, "pad_token_id", None) is None and getattr(tokenizer, "eos_token_id", None) is not None:
            tokenizer.pad_token = tokenizer.eos_token
        tokenizer.padding_side = "left"

        gpu_name = str(torch.cuda.get_device_name(0))
        _LOADED_MODEL = {
            "requested_model_id": model_id,
            "model_id": actual_model_id,
            "quantization": quantization,
            "tokenizer": tokenizer,
            "model": model,
            "device_label": f"cuda:0 ({gpu_name})",
        }
        return _LOADED_MODEL


def parse_qwen_batch_json(raw_text: str, expected_len: int) -> list[dict] | None:
    """Parse structured Qwen2.5 JSON batch output into aligned [{is_news_or_bot, labels}, ...] dicts."""
    if not raw_text or not raw_text.strip():
        return None
    candidate = raw_text.strip()
    fence = _CODE_FENCE_RE.search(candidate)
    if fence:
        candidate = fence.group(1).strip()

    parsed = None
    for slice_text in (candidate,):
        try:
            parsed = json.loads(slice_text)
            break
        except ValueError:
            pass
    if parsed is None:
        start = candidate.find("[")
        end = candidate.rfind("]")
        if start != -1 and end > start:
            try:
                parsed = json.loads(candidate[start : end + 1])
            except ValueError:
                parsed = None
    if isinstance(parsed, dict):
        for key in ("items", "results", "posts", "classifications"):
            if isinstance(parsed.get(key), list):
                parsed = parsed[key]
                break
    if not isinstance(parsed, list):
        return None

    by_id: dict[int, dict] = {}
    fallback_seq: list[dict] = []
    for pos, entry in enumerate(parsed):
        if not isinstance(entry, dict):
            continue
        raw_labels = entry.get("labels") if "labels" in entry else entry.get("l")
        if not isinstance(raw_labels, list):
            raw_labels = []
        clean_labels: list[str] = []
        for lbl in raw_labels:
            key = str(lbl or "").strip().lower()
            mapped = _COMPACT_LABEL_MAP.get(key)
            if mapped and mapped in _VALID_DIM_SET and mapped not in clean_labels:
                clean_labels.append(mapped)
        raw_news = entry.get("is_news_or_bot") if "is_news_or_bot" in entry else entry.get("n", False)
        if isinstance(raw_news, str):
            is_news = raw_news.strip().lower() in ("1", "true", "yes")
        else:
            is_news = bool(raw_news)
        raw_off_topic = entry.get("off_topic") if "off_topic" in entry else entry.get("o", False)
        if isinstance(raw_off_topic, str):
            is_off_topic = raw_off_topic.strip().lower() in ("1", "true", "yes")
        else:
            is_off_topic = bool(raw_off_topic)
        if "about_topic" in entry:
            raw_about = entry.get("about_topic")
            if isinstance(raw_about, str):
                about_topic = raw_about.strip().lower() not in ("0", "false", "no")
            else:
                about_topic = bool(raw_about)
            if not about_topic:
                is_off_topic = True
        raw_kind = str(entry.get("kind") or "").strip().lower()
        if raw_kind in ("news_or_bot", "news", "bot", "off_topic_analogy", "off_topic", "analogy"):
            is_off_topic = True
        is_excluded = is_news or is_off_topic
        if is_excluded:
            clean_labels = []
        normalized = {
            "is_news_or_bot": is_excluded,
            "labels": clean_labels[:2],
        }
        fallback_seq.append(normalized)
        raw_id = entry.get("id") if "id" in entry else entry.get("i")
        if isinstance(raw_id, int) and 0 <= raw_id < expected_len:
            by_id[raw_id] = normalized
        elif isinstance(raw_id, str) and raw_id.isdigit() and 0 <= int(raw_id) < expected_len:
            by_id[int(raw_id)] = normalized

    if not by_id and len(fallback_seq) < max(1, expected_len // 2):
        return None

    aligned: list[dict] = []
    for idx in range(expected_len):
        if idx in by_id:
            aligned.append(by_id[idx])
        elif idx < len(fallback_seq):
            aligned.append(fallback_seq[idx])
        else:
            aligned.append({"is_news_or_bot": False, "labels": []})
    return aligned


def _normalize_qwen_entry(parsed: dict) -> dict:
    """Normalize either new structured schema (post_type/primary_dimension/confidence) or legacy schema."""
    clean_labels: list[str] = []
    if "primary_dimension" in parsed:
        raw_pd = str(parsed.get("primary_dimension") or "").strip().lower()
        mapped_pd = _COMPACT_LABEL_MAP.get(raw_pd)
        if mapped_pd and mapped_pd in _VALID_DIM_SET:
            clean_labels.append(mapped_pd)
    raw_labels = parsed.get("labels") if "labels" in parsed else parsed.get("l")
    if isinstance(raw_labels, list):
        for lbl in raw_labels:
            key = str(lbl or "").strip().lower()
            mapped = _COMPACT_LABEL_MAP.get(key)
            if mapped and mapped in _VALID_DIM_SET and mapped not in clean_labels:
                clean_labels.append(mapped)

    raw_pt = str(parsed.get("post_type") or "").strip().lower()
    raw_kind = str(parsed.get("kind") or "").strip().lower()
    post_type = _LEGACY_KIND_TO_POST_TYPE.get(raw_pt) or _LEGACY_KIND_TO_POST_TYPE.get(raw_kind) or "personal_opinion"

    raw_news = parsed.get("is_news_or_bot") if "is_news_or_bot" in parsed else parsed.get("n", False)
    if isinstance(raw_news, str):
        is_news = raw_news.strip().lower() in ("1", "true", "yes")
    else:
        is_news = bool(raw_news)
    if is_news and post_type == "personal_opinion":
        post_type = "news_or_obituary"

    raw_off_topic = parsed.get("off_topic") if "off_topic" in parsed else parsed.get("o", False)
    if isinstance(raw_off_topic, str):
        is_off_topic = raw_off_topic.strip().lower() in ("1", "true", "yes")
    else:
        is_off_topic = bool(raw_off_topic)
    if "about_topic" in parsed:
        raw_about = parsed.get("about_topic")
        if isinstance(raw_about, str):
            about_topic = raw_about.strip().lower() not in ("0", "false", "no")
        else:
            about_topic = bool(raw_about)
        if not about_topic:
            is_off_topic = True
    if is_off_topic and post_type == "personal_opinion":
        post_type = "off_topic_mention"

    is_excluded = post_type != "personal_opinion"
    if is_excluded:
        clean_labels = []
    primary_dim = clean_labels[0] if clean_labels else "neutral"

    raw_conf = str(parsed.get("confidence") or "high").strip().lower()
    confidence = raw_conf if raw_conf in VALID_CONFIDENCES else "medium"
    return {
        "post_type": post_type,
        "primary_dimension": primary_dim,
        "confidence": confidence,
        "is_news_or_bot": is_excluded,
        "labels": clean_labels[:2],
    }


def parse_qwen_single_json(raw_text: str) -> dict | None:
    """Parse one structured Qwen2.5 JSON object into {post_type, primary_dimension, confidence, is_news_or_bot, labels}."""
    if not raw_text or not raw_text.strip():
        return None
    candidate = raw_text.strip()
    fence = _CODE_FENCE_RE.search(candidate)
    if fence:
        candidate = fence.group(1).strip()

    parsed = None
    try:
        parsed = json.loads(candidate)
    except ValueError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(candidate[start : end + 1])
            except ValueError:
                parsed = None
    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
        parsed = parsed[0]
    if not isinstance(parsed, dict):
        return None
    return _normalize_qwen_entry(parsed)


def _build_qwen_messages(text: str, topic: str | None = None) -> list[dict[str, str]]:
    """Build isolated system/user chat messages (topic-conditioned when `topic` is set)."""
    clean_topic = " ".join(str(topic or "").split()).strip()[:120]
    snippet = text[:420]
    if clean_topic:
        return [
            {"role": "system", "content": _TOPIC_SYSTEM_PROMPT},
            {"role": "user", "content": f"Topic: {clean_topic}\nPost: {snippet}"},
        ]
    return [
        {"role": "system", "content": _DOCUMENT_SYSTEM_PROMPT},
        {"role": "user", "content": snippet},
    ]


def _score_qwen_cuda(
    texts: Sequence[str],
    *,
    model_id: str,
    topic: str | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
    budget_seconds: float = DEFAULT_INFERENCE_BUDGET_SECONDS,
) -> tuple[list[dict], str, str, str]:
    """Run deterministic 1-post-per-prompt GPU-batched classification on CUDA with Qwen2.5-Instruct.

    Each post is classified in its own isolated prompt inside a parallel GPU batch (`batch_size=16`,
    `max_new_tokens=64`) — eliminating cross-post autoregressive bleed while supporting topic-conditioned
    stance when `topic` is supplied (Live Discourse / 360°) and general-document mode when `topic=None`.
    """
    import torch  # type: ignore[import-not-found]

    bundle = _ensure_qwen_model(model_id)
    tokenizer = bundle["tokenizer"]
    model = bundle["model"]
    actual_model_id = str(bundle["model_id"])
    quantization = str(bundle["quantization"])
    device_label = str(bundle["device_label"])

    # Measure inference budget strictly after one-time model weight loading completes.
    started = time.perf_counter()
    results: list[dict] = []
    step = max(1, int(batch_size))

    with _INFERENCE_LOCK:
        for offset in range(0, len(texts), step):
            if (time.perf_counter() - started) > budget_seconds:
                raise TimeoutError("inference_timeout")
            chunk = texts[offset : offset + step]
            prompts = [
                tokenizer.apply_chat_template(
                    _build_qwen_messages(txt, topic=topic),
                    tokenize=False,
                    add_generation_prompt=True,
                )
                for txt in chunk
            ]

            encoded = tokenizer(
                prompts,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=1536,
            )
            encoded = {k: v.to(model.device) for k, v in encoded.items()}
            prompt_width = encoded["input_ids"].shape[1]

            with torch.inference_mode():
                gen_ids = model.generate(
                    **encoded,
                    max_new_tokens=max_new_tokens,
                    do_sample=False,
                    use_cache=True,
                    pad_token_id=tokenizer.pad_token_id,
                    eos_token_id=tokenizer.eos_token_id,
                )

            for row_idx, txt in enumerate(chunk):
                output_text = tokenizer.decode(gen_ids[row_idx][prompt_width:], skip_special_tokens=True)
                parsed = parse_qwen_single_json(output_text)
                if parsed is None:
                    # Never abort the whole run on one malformed output; fall back to lexical for this item.
                    parsed = {
                        "is_news_or_bot": False,
                        "labels": classify_hissiyat_dimensions(txt),
                        "_chunk_fallback": True,
                    }
                results.append(parsed)

    return results, device_label, actual_model_id, quantization


def _build_profile_from_labels(segment_labels: Sequence[Sequence[str]]) -> dict:
    counts = {dim_id: 0 for dim_id in HYBRID_DIMENSIONS}
    unclassified = 0
    for dims in segment_labels:
        if not dims:
            unclassified += 1
        for dim_id in dims:
            if dim_id in counts:
                counts[dim_id] += 1
    total = len(segment_labels)
    dimensions = [
        {
            "id": dim_id,
            "count": counts[dim_id],
            "share_percent": round(counts[dim_id] / total * 100.0, 1) if total > 0 else 0.0,
        }
        for dim_id in HYBRID_DIMENSIONS
    ]
    neutral_pct = round(unclassified / total * 100.0, 1) if total > 0 else 0.0
    return {
        "total_analyzed": total,
        "multi_label": True,
        "unclassified_count": unclassified,
        "neutral_informational_count": unclassified,
        "neutral_informational_percent": neutral_pct,
        "dimensions": dimensions,
    }


def short_model_tag(model_id: str | None) -> str:
    if not model_id:
        return "Qwen2.5"
    tail = model_id.rsplit("/", 1)[-1]
    return tail.replace("-Instruct", "")


def engine_labels(telemetry: dict) -> tuple[str, str]:
    """Return bilingual (TR, EN) display badges for the active NLP engine telemetry."""
    if telemetry.get("gpu_accelerated") and str(telemetry.get("engine") or "").startswith("hybrid_gpu"):
        device = str(telemetry.get("device") or "CUDA GPU")
        short_gpu = device
        if "(" in device and ")" in device:
            short_gpu = device.split("(", 1)[1].rsplit(")", 1)[0]
        short_gpu = short_gpu.replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "").strip()
        mtag = short_model_tag(telemetry.get("model_id"))
        return (
            f"Hibrit GPU · {mtag} ({short_gpu})",
            f"Hybrid GPU · {mtag} ({short_gpu})",
        )
    return (
        "Sözlük Tabanlı Hissiyat v1 (CPU)",
        "Lexical Hissiyat v1 (CPU)",
    )


def classify_hissiyat_batch(
    texts: Sequence[str],
    language: Literal["tr", "en"] = "tr",
    *,
    topic: str | None = None,
    requested_engine: NlpEngineRequest = "auto",
    configured_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
    exclude_news_bots: bool = False,
    model_id: str | None = None,
    neural_scorer: NeuralBatchScorerFn | None = None,
    max_neural_segments: int = MAX_NEURAL_SEGMENTS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    budget_seconds: float = DEFAULT_INFERENCE_BUDGET_SECONDS,
) -> dict:
    """Unified Layer 1 (Lexical) + Layer 2 (Local RTX GPU Qwen2.5-Instruct) batch classifier.

    When `exclude_news_bots=True` (Live Discourse / 360°), items flagged `is_news_or_bot=True`
    by Qwen2.5 are returned in `excluded_news_indices` so callers can remove them from `N`
    before computing the human Hissiyat profile & themes.
    When `exclude_news_bots=False` (Text & Article Lab), zero segments are dropped; analytical
    or journalistic paragraphs stay in the document flow with neutral `[]` labels.
    """
    _ = language
    started = time.perf_counter()
    text_list = [str(t or "") for t in texts]
    n_total = len(text_list)

    # Layer 1: Hardened deterministic bilingual lexical pass.
    lexical_labels: list[list[str]] = [classify_hissiyat_dimensions(t) for t in text_list]

    env_mode = configured_mode or configured_nlp_engine_mode()
    active_model_id = model_id or configured_hybrid_model_id()

    fallback_reason: str | None = None
    want_hybrid = False

    if requested_engine == "lexical":
        want_hybrid = False
    elif requested_engine == "hybrid_gpu":
        if without_model_mode:
            fallback_reason = "disabled_without_model"
        else:
            want_hybrid = True
    else:
        if without_model_mode or env_mode == "lexical":
            want_hybrid = False
            if without_model_mode and env_mode != "lexical":
                fallback_reason = "disabled_without_model"
        else:
            want_hybrid = True

    scorer = neural_scorer if neural_scorer is not None else _TEST_NEURAL_SCORER

    final_labels: list[list[str]] = [list(dims) for dims in lexical_labels]
    provenances: list[SegmentProvenance] = [
        "lexical" if dims else "neutral" for dims in lexical_labels
    ]
    post_types: list[str] = ["personal_opinion"] * n_total
    confidences: list[str] = ["medium"] * n_total
    is_news_flags: list[bool] = [False] * n_total
    neural_scored_flags: list[bool] = [False] * n_total
    excluded_news_indices: list[int] = []
    neural_promoted_count = 0
    lexical_vetoed_count = 0
    used_hybrid = False
    device_label = "cpu"
    resolved_model_id: str | None = None
    quantization: str | None = None

    if want_hybrid and n_total > 0:
        target_count = min(n_total, max(1, int(max_neural_segments)))
        target_idxs = list(range(target_count))
        target_texts = [text_list[i] for i in target_idxs]

        try:
            if scorer is not None:
                neural_started = time.perf_counter()
                scored_batch = scorer(target_texts)
                if (time.perf_counter() - neural_started) > budget_seconds:
                    raise TimeoutError("inference_timeout")
                if len(scored_batch) != len(target_texts):
                    raise ValueError("scorer_length_mismatch")
                gpu_avail, gpu_name = probe_gpu_environment()
                device_label = f"cuda:0 ({gpu_name})" if gpu_avail and gpu_name else "cuda:0 (mock-gpu)"
                resolved_model_id = active_model_id
                quantization = "4bit-nf4"
            else:
                gpu_avail, _ = probe_gpu_environment()
                if not gpu_avail:
                    raise RuntimeError("cuda_unavailable")
                scored_batch, device_label, resolved_model_id, quantization = _score_qwen_cuda(
                    target_texts,
                    model_id=active_model_id,
                    topic=topic,
                    batch_size=batch_size,
                    budget_seconds=budget_seconds,
                )

            used_hybrid = True
            for idx, item in zip(target_idxs, scored_batch):
                if not isinstance(item, dict):
                    continue
                if item.get("_chunk_fallback"):
                    confidences[idx] = "low"
                    continue
                norm = _normalize_qwen_entry(item)
                neural_scored_flags[idx] = True
                post_type = norm["post_type"]
                confidence = norm["confidence"]
                post_types[idx] = post_type
                confidences[idx] = confidence
                is_excluded = bool(norm["is_news_or_bot"]) or post_type != "personal_opinion"
                qwen_dims = list(norm["labels"])
                if "need_question" in qwen_dims and is_pure_emotional_indecision(text_list[idx]):
                    qwen_dims = [d for d in qwen_dims if d != "need_question"]
                lex_dims = lexical_labels[idx]
                lex_set = set(lex_dims)

                if is_excluded:
                    is_news_flags[idx] = True
                    if lex_dims:
                        lexical_vetoed_count += 1
                    final_labels[idx] = []
                    provenances[idx] = "neutral"
                    if exclude_news_bots:
                        excluded_news_indices.append(idx)
                    continue

                # Semantic-first authority: Qwen2.5's communicative-intent verdict completely replaces
                # preliminary lexical keyword tags — NEVER union legacy lexical matches back in.
                final_dims = list(qwen_dims)
                final_set = set(final_dims)

                final_labels[idx] = final_dims
                if lex_set - final_set:
                    lexical_vetoed_count += 1

                if not final_dims:
                    provenances[idx] = "neutral"
                elif lex_set & final_set:
                    provenances[idx] = "hybrid"
                else:
                    provenances[idx] = "neural"
                    if not lex_dims:
                        neural_promoted_count += 1
        except TimeoutError:
            fallback_reason = "inference_timeout"
        except RuntimeError as err:
            code = str(err).strip() or "cuda_unavailable"
            fallback_reason = code if code in ("cuda_unavailable", "inference_timeout") else "model_runtime_error"
        except Exception as err:
            name = type(err).__name__.lower()
            if "outofmemory" in name or "oom" in str(err).lower():
                fallback_reason = "gpu_oom"
            elif "localentrynotfound" in name or "connection" in name or "offline" in str(err).lower():
                fallback_reason = "model_weights_unavailable"
            else:
                fallback_reason = "neural_engine_unavailable"

    excluded_set = set(excluded_news_indices)
    kept_indices = [i for i in range(n_total) if i not in excluded_set]
    kept_labels = [final_labels[i] for i in kept_indices]
    kept_provenances = [provenances[i] for i in kept_indices]
    kept_neural_scored = [neural_scored_flags[i] for i in kept_indices]
    kept_post_types = [post_types[i] for i in kept_indices]
    kept_confidences = [confidences[i] for i in kept_indices]
    lexical_labeled_count = sum(
        1 for i in kept_indices
        if lexical_labels[i] and (not used_hybrid or (set(lexical_labels[i]) & set(final_labels[i])))
    )

    inference_ms = max(0, int(round((time.perf_counter() - started) * 1000)))
    profile = _build_profile_from_labels(kept_labels)
    telemetry = {
        "engine": "hybrid_gpu_v2" if used_hybrid else "lexical_v1",
        "model_id": resolved_model_id if used_hybrid else None,
        "quantization": quantization if used_hybrid else None,
        "device": device_label if used_hybrid else "cpu",
        "gpu_accelerated": bool(used_hybrid),
        "inference_ms": inference_ms,
        "lexical_labeled_count": lexical_labeled_count,
        "neural_promoted_count": neural_promoted_count,
        "lexical_vetoed_count": lexical_vetoed_count,
        "excluded_neural_news": len(excluded_news_indices),
        "fallback_reason": fallback_reason,
    }
    label_tr, label_en = engine_labels(telemetry)
    return {
        "nlp_engine": telemetry["engine"],
        "gpu_accelerated": telemetry["gpu_accelerated"],
        "model_label_tr": label_tr,
        "model_label_en": label_en,
        "nlp_telemetry": telemetry,
        "segment_labels": kept_labels,
        "segment_provenances": kept_provenances,
        "kept_indices": kept_indices,
        "kept_neural_scored": kept_neural_scored,
        "kept_post_types": kept_post_types,
        "kept_confidences": kept_confidences,
        "excluded_news_indices": excluded_news_indices,
        "is_news_flags": is_news_flags,
        "hissiyat_profile": profile,
    }
