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

_DOCUMENT_SYSTEM_PROMPT = """Classify one Turkish or English text segment into strict JSON:
{"is_news_or_bot": false, "labels": []}

1. "is_news_or_bot": true ONLY for news headlines, contract/transfer announcements ("2032'ye kadar Real Madrid'de!", "resmi hesabından paylaşımı"), press-quote relays ("Mourinho: \"...\""), stat sheets ("15 G/A", "🅰️"), match headlines ("Elche 2-3 Real Madrid"), highlight promos, or gambling/ad spam. Set false for ANY human opinion, praise, critique, question, or experience.
2. "labels": 0–2 items from ["positive_support", "concern_critique", "need_question", "experience"] ([] if is_news_or_bot is true or neutral):
- "positive_support": Praise, pride, admiration, awe, gratitude, excitement. TR idioms: "göğsüm kabarıyor", "utanmasam ağlıcam", "gurur", "ayrıcalık", "helal olsun", "çok iyi top oynadı", "tebrik". EN idioms: "not of this earth", "top two ... not second", "excellent game", "incredibly proud", "ripped ... open".
- "concern_critique": Author's own criticism, frustration, anger, worry, or complaint ("starting ... is insane", "doomed to failure", "sinir bozucu", "berbat").
- "need_question": Author's genuine factual/help question or advice request ("Sizce ... mı?", "Should he start?"). NEVER use for emotional indecision/ambivalence ("Still don't know how I feel", "mixed feelings", "on the fence", "ne hissedeceğimi bilmiyorum", "kararsızım", "emin değilim") — those are neutral [].
- "experience": STRICT! ONLY when author explicitly describes their OWN firsthand activity/viewing/usage ("izledim", "izliyorum", "gittim", "denedim", "kullandım", "I watched", "I tried", "I used", "I went"). NEVER use "experience" for general opinions, praise, pride, or commentary!

Examples:
"Ulan haberleri okudukça göğsüm kabarıyor utanmasam ağlıcam" -> {"is_news_or_bot": false, "labels": ["positive_support"]}
"Arda Guler is top two chance creator itw and he is not second" -> {"is_news_or_bot": false, "labels": ["positive_support"]}
"canlı maçı izliyorum, arda çok iyi top oynadı tebrik ediyorum" -> {"is_news_or_bot": false, "labels": ["experience", "positive_support"]}
"Arda Güler, 2032'ye kadar Real Madrid'de!" -> {"is_news_or_bot": true, "labels": []}
Output ONLY the JSON object."""

_TOPIC_SYSTEM_PROMPT = """Classify one Turkish or English post for the given Topic. Output ONLY strict JSON:
{"kind": "human_about_topic", "labels": []}

1. "kind" MUST be one of:
- "news_or_bot": News headlines, contract/transfer posts ("2032'ye kadar Real Madrid'de!"), journalist interview relays ("Asked X about...: \"...\""), press quotes ("Name: \"...\""), stat sheets ("15 G/A"), match scores, or ad/gambling spam.
- "off_topic_analogy": The main subject is NOT Topic — even if the author has a strong opinion ("Unpopular take:", complaint, hypothetical) about ANOTHER subject (FSD/self-driving, AI, Lemmy/Fediverse, unrelated celebrities like "Jim Carrey ... or X designing clothes" or "Elon Musk ... I imagine X", or whether the author could drive a race car) and only mentions Topic as a passing metaphor ("equivalent of a X"), analogy, or side list item ("two dozen X subs").
- "human_about_topic": Genuine human praise, critique, question, experience, or direct remark actually ABOUT Topic itself.

2. "labels": 0–2 from ["positive_support", "concern_critique", "need_question", "experience"] scored ONLY toward Topic. MUST be [] if kind != "human_about_topic" OR if the post is a plain neutral remark ("X said something like that too I think.").
- "positive_support": Praise, pride, awe, admiration ABOUT Topic (TR: "göğsüm kabarıyor", "utanmasam ağlıcam", "ayrıcalık", "bu ayrıcalığı idrak edebildiğimizi düşünmüyorum", "çok iyi top oynadı", "tebrik"; EN: "not of this earth", "top two ... not second", "excellent game", "masterclass").
- "concern_critique": Criticism, disappointment, frustration, worry ABOUT Topic. NEVER use for neutral match predictions, polls, or head-to-head questions ("One point separates ... Who finishes higher on Sunday?").
- "need_question": Genuine factual/help question, poll, or prediction prompt ABOUT Topic ("Who finishes higher on Sunday?", "Sizce ... mı?"). NEVER use for emotional indecision or ambivalence ("Still don't know how I feel about X", "mixed feelings", "on the fence", "torn between", "ne hissedeceğimi bilmiyorum", "kararsızım", "emin değilim", "kafam karışık") — return [] instead.
- "experience": ONLY author's explicit firsthand viewing/usage involving Topic ("izledim", "izliyorum", "izlemiş olduk", "I watched", "I went"). NEVER for opinions or hypotheticals.

Examples:
Topic: Arda Güler | Post: "Ulan haberleri okudukça göğsüm kabarıyor utanmasam ağlıcam" -> {"kind": "human_about_topic", "labels": ["positive_support"]}
Topic: Arda Güler | Post: "neyse arda güler izlemiş olduk en azından güzel oldu" -> {"kind": "human_about_topic", "labels": ["experience", "positive_support"]}
Topic: Kimi Antonelli | Post: "Honestly Antonelli's qualifying pace has been really disappointing this season." -> {"kind": "human_about_topic", "labels": ["concern_critique"]}
Topic: Kimi Antonelli | Post: "One point separates Antonelli and Russell in the standings. Who finishes higher on Sunday?" -> {"kind": "human_about_topic", "labels": ["need_question"]}
Topic: Max Verstappen | Post: "Asked Max Verstappen about his recent trip: \"We need urgent action.\"" -> {"kind": "news_or_bot", "labels": []}
Topic: Max Verstappen | Post: "Unpopular take: Even with perfect FSD (robotic equivalent of a Max Verstappen in every car), crashes still happen." -> {"kind": "off_topic_analogy", "labels": []}
Topic: Max Verstappen | Post: "Jim Carrey painting or Max Verstappen designing clothes — celebrities trying random hobbies." -> {"kind": "off_topic_analogy", "labels": []}
Topic: Max Verstappen | Post: "On Lemmy you can enjoy: broken federation and two dozen Max Verstappen subs" -> {"kind": "off_topic_analogy", "labels": []}
Topic: Max Verstappen | Post: "Max Verstappen said something like that too I think." -> {"kind": "human_about_topic", "labels": []}
Topic: Avengers: Doomsday | Post: "Still don't know how I feel about Avengers: Doomsday honestly." -> {"kind": "human_about_topic", "labels": []}"""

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


def parse_qwen_single_json(raw_text: str) -> dict | None:
    """Parse one structured Qwen2.5 JSON object into {is_news_or_bot, labels}."""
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

    raw_labels = parsed.get("labels") if "labels" in parsed else parsed.get("l")
    if not isinstance(raw_labels, list):
        raw_labels = []
    clean_labels: list[str] = []
    for lbl in raw_labels:
        key = str(lbl or "").strip().lower()
        mapped = _COMPACT_LABEL_MAP.get(key)
        if mapped and mapped in _VALID_DIM_SET and mapped not in clean_labels:
            clean_labels.append(mapped)

    raw_news = parsed.get("is_news_or_bot") if "is_news_or_bot" in parsed else parsed.get("n", False)
    if isinstance(raw_news, str):
        is_news = raw_news.strip().lower() in ("1", "true", "yes")
    else:
        is_news = bool(raw_news)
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
    raw_kind = str(parsed.get("kind") or "").strip().lower()
    if raw_kind in ("news_or_bot", "news", "bot", "off_topic_analogy", "off_topic", "analogy"):
        is_off_topic = True
    is_excluded = is_news or is_off_topic
    if is_excluded:
        clean_labels = []
    return {
        "is_news_or_bot": is_excluded,
        "labels": clean_labels[:2],
    }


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
                    continue
                neural_scored_flags[idx] = True
                is_news = bool(item.get("is_news_or_bot", False))
                raw_lbls = item.get("labels") if isinstance(item.get("labels"), list) else []
                qwen_dims = [
                    d for d in HYBRID_DIMENSIONS
                    if d in {str(x).strip().lower() for x in raw_lbls}
                ][:2]
                if "need_question" in qwen_dims and is_pure_emotional_indecision(text_list[idx]):
                    qwen_dims = [d for d in qwen_dims if d != "need_question"]
                lex_dims = lexical_labels[idx]
                lex_set = set(lex_dims)
                qwen_set = set(qwen_dims)

                if is_news:
                    is_news_flags[idx] = True
                    if lex_dims:
                        lexical_vetoed_count += 1
                    final_labels[idx] = []
                    provenances[idx] = "neutral"
                    if exclude_news_bots:
                        excluded_news_indices.append(idx)
                    continue

                # Authoritative pragmatic judgment: Qwen2.5 promotes nuanced human stance and vetoes
                # misleading lexical false positives, while preserving high-precision lexical
                # `positive_support` on verified genuine human posts when not contradicted by critique.
                merged_dims = list(qwen_dims)
                if (
                    "positive_support" in lex_set
                    and "positive_support" not in qwen_set
                    and "concern_critique" not in qwen_set
                ):
                    if len(merged_dims) >= 2:
                        merged_dims = [merged_dims[0], "positive_support"]
                    else:
                        merged_dims.append("positive_support")
                merged_set = set(merged_dims)

                final_labels[idx] = merged_dims
                if lex_set - merged_set:
                    lexical_vetoed_count += 1

                if not merged_dims:
                    provenances[idx] = "neutral"
                elif lex_set & merged_set:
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
        "excluded_news_indices": excluded_news_indices,
        "is_news_flags": is_news_flags,
        "hissiyat_profile": profile,
    }
