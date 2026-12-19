"""Pluggable Contextual AI Event Analyst with server-side Gemini REST provider."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import hashlib
import json
import re
import ssl
import threading
import time
from typing import Literal, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import SecretStr

from app.core.claim_verifier import NON_CAUSATION_NOTICE, verify_event_analysis
from app.core.event_context import collect_dated_evidence, extract_run_targets
from app.core.research import NoRedirect
from app.core.run_signals import ensure_series_signals
from app.core.series_analysis import analyze_cross_study, analyze_series

GEMINI_HOST = "generativelanguage.googleapis.com"
GEMINI_TIMEOUT_SECONDS = 15
GEMINI_LIST_TIMEOUT_SECONDS = 5
CASCADE_BUDGET_SECONDS = 34.0
GEMINI_MAX_RESPONSE_BYTES = 512 * 1024
GEMINI_SYNTHESIS_MAX_OUTPUT_TOKENS = 4096
GEMINI_LIGHTWEIGHT_MAX_OUTPUT_TOKENS = 2048
GEMINI_MAX_OUTPUT_TOKENS = GEMINI_SYNTHESIS_MAX_OUTPUT_TOKENS
LIST_MODELS_TTL_SECONDS = 30 * 60
MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{2,64}$")
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
# Best quality -> highest quota active text-out Flash / Helium / Flash-Lite cascade (no defunct 404 models).
DEFAULT_FLASH_FALLBACK_CASCADE = (
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-helium",
    "gemini-3.5-flash-lite",
)
# Quota-conserving cascade for lightweight tasks (1-click translation, discourse curation):
# starts on 500-RPD / 15-RPM flash-lite to protect 20-RPD flagship models.
DEFAULT_LIGHTWEIGHT_FALLBACK_CASCADE = (
    "gemini-3.5-flash-lite",
    "gemini-helium",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
)
GeminiTaskTier = Literal["synthesis", "lightweight"]
RPM_QUOTA_COOLDOWN_SECONDS = 65.0
DAILY_QUOTA_COOLDOWN_SECONDS = 6 * 60 * 60  # 6 hours (21600s) for PerDay / RPD exhaustion
REPEAT_RPM_ESCALATION_WINDOW_SECONDS = 5 * 60.0
RATE_LIMIT_COOLDOWN_SECONDS = RPM_QUOTA_COOLDOWN_SECONDS
RATE_LIMIT_BACKOFF_SECONDS = 0.35
EVENT_BRIEF_CACHE_TTL_SECONDS = 30 * 60
EVENT_BRIEF_CACHE_MAX_ENTRIES = 128
MAX_DETAIL_CHARS = 320
MAX_CASCADE_MODELS = 10
EXCLUDED_MODEL_SUBSTRINGS = (
    "omni", "audio", "tts", "image", "live", "video", "robotics",
    "computer-use", "embedding", "aqa", "imagen", "veo", "learnlm", "exp",
    "decisions", "transcribe", "lyria", "music", "nano-banana", "banana",
)
_DAILY_QUOTA_RE = re.compile(
    r"(?:perday|per_day|requestsperday|generaterequestsperday|tokenspermodelperday|"
    r"daily\s+(?:quota|limit)|quota\s+per\s+day|\brpd\b)",
    re.IGNORECASE,
)
_VERSION_RE = re.compile(r"gemini-(\d+)(?:\.(\d+))?", re.IGNORECASE)
_DATED_SUFFIX_RE = re.compile(r"(?:-\d{3}|-\d{2}-\d{4}|-\d{4})$")
_KEYLIKE_RE = re.compile(r"AIza[0-9A-Za-z_\-]{10,}|(?i:key)\s*[=:]\s*\S+|x-goog-api-key\S*", re.IGNORECASE)

_CACHE_LOCK = threading.Lock()
# Session-level cache mapping (key_fingerprint, requested_model, tier) -> first working Gemini text model.
_WORKING_MODEL_CACHE: dict[tuple[str, str, str], str] = {}
# Fast healthy model per (API key fingerprint, tier) so warm calls skip dead/exhausted models immediately.
_LAST_HEALTHY_MODEL_BY_KEY: dict[tuple[str, str], str] = {}
# 30-minute TTL cache mapping key_fingerprint -> (expires_at, ranked_model_names).
_LIST_MODELS_CACHE: dict[str, tuple[float, list[str]]] = {}
# Per-model rate-limit cooldown mapping (key_fingerprint, model) -> (expires_at, is_daily).
_MODEL_RATE_LIMIT_UNTIL: dict[tuple[str, str], tuple[float, bool]] = {}
# Tracks when a model last hit an RPM 429 so immediate repeat 429s escalate to a 6-hour daily cooldown.
_MODEL_PRIOR_RPM_429_AT: dict[tuple[str, str], float] = {}
# Process-lifetime set of models that returned HTTP 404 (never retried for remainder of process).
_UNAVAILABLE_MODELS: set[str] = set()
# 30-minute RAM-only TTL cache for verified AI Event Detective responses (explain_date & ai_brief).
_EVENT_BRIEF_CACHE: dict[tuple, tuple[float, dict]] = {}


def _key_fingerprint(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:16]


def clear_gemini_model_cache() -> None:
    with _CACHE_LOCK:
        _WORKING_MODEL_CACHE.clear()
        _LAST_HEALTHY_MODEL_BY_KEY.clear()
        _LIST_MODELS_CACHE.clear()
        _MODEL_RATE_LIMIT_UNTIL.clear()
        _MODEL_PRIOR_RPM_429_AT.clear()
        _UNAVAILABLE_MODELS.clear()
        _EVENT_BRIEF_CACHE.clear()


def get_cached_gemini_model(
    api_key: SecretStr | None,
    requested_model: str = DEFAULT_GEMINI_MODEL,
    *,
    tier: GeminiTaskTier = "synthesis",
) -> str | None:
    if api_key is None:
        return None
    fp = _key_fingerprint(api_key.get_secret_value())
    with _CACHE_LOCK:
        return _WORKING_MODEL_CACHE.get((fp, requested_model, tier)) or _LAST_HEALTHY_MODEL_BY_KEY.get((fp, tier))


def _is_helium_model(name: str) -> bool:
    return "helium" in name.lower()


def _is_flash_lite_model(name: str) -> bool:
    lower = name.lower()
    return "flash-lite" in lower or ("lite" in lower and "flash" in lower) or lower.endswith("-lite")


def filter_and_rank_gemini_models(
    models_payload: list[dict],
    *,
    tier: GeminiTaskTier = "synthesis",
) -> list[str]:
    """Filter ListModels entries to active text-out generateContent models and rank by task tier.

    - `synthesis` (default): newest stable Flash -> Helium -> Flash-Lite -> Pro -> Preview.
    - `lightweight`: newest stable Flash-Lite (high RPD) -> Helium -> Flash -> Pro -> Preview.
    """
    eligible: list[str] = []
    seen: set[str] = set()
    for item in models_payload:
        if not isinstance(item, dict):
            continue
        methods = item.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        name = str(item.get("name", "")).removeprefix("models/").strip()
        lower = name.lower()
        if not name or name in seen or not MODEL_NAME_RE.fullmatch(name) or not lower.startswith("gemini-"):
            continue
        if any(bad in lower for bad in EXCLUDED_MODEL_SUBSTRINGS):
            continue
        seen.add(name)
        eligible.append(name)

    def sort_key(name: str):
        lower = name.lower()
        is_helium = _is_helium_model(lower)
        # Keep Helium eligible ahead of generic previews even if Google exposes it as gemini-helium-preview.
        is_preview = 0 if is_helium else (1 if any(tag in lower for tag in ("preview", "beta", "alpha")) else 0)
        is_flash = "flash" in lower
        is_lite = _is_flash_lite_model(lower)
        match = _VERSION_RE.search(lower)
        major = int(match.group(1)) if match else 0
        minor = int(match.group(2)) if (match and match.group(2) is not None) else 0
        is_dated = 1 if _DATED_SUFFIX_RE.search(lower) else 0
        if tier == "lightweight":
            # Highest-quota text models first: Flash-Lite (500 RPD) -> Helium -> standard Flash -> Pro -> other
            if is_lite:
                family_tier = 0
            elif is_helium:
                family_tier = 1
            elif is_flash:
                family_tier = 2
            elif "pro" in lower:
                family_tier = 3
            else:
                family_tier = 4
            return (is_preview, family_tier, -major, -minor, is_dated, lower)
        # `synthesis`: standard Flash & Flash-Lite (newest generation first, non-lite before lite within generation),
        # with Helium ranked cleanly alongside Flash (right after top flagship Flash) and Pro below Flash.
        if is_flash:
            family_tier = 0
        elif is_helium:
            family_tier = 0
        elif "pro" in lower:
            family_tier = 1
        else:
            family_tier = 2
        # Give unversioned `gemini-helium` an effective generation of (3, 5) between 3.6-flash and 3.5-flash-lite.
        eff_major = 3 if (is_helium and major == 0) else major
        eff_minor = 5 if (is_helium and major == 0) else minor
        # Within same (major, minor): standard Flash (0) -> Helium (1) -> Flash-Lite (2)
        sub_pref = 2 if is_lite else (1 if is_helium else 0)
        return (is_preview, family_tier, -eff_major, -eff_minor, sub_pref, is_dated, lower)

    eligible.sort(key=sort_key)
    return eligible


class AnalystError(RuntimeError):
    def __init__(
        self,
        code: str,
        status: int = 502,
        *,
        http_status: int | None = None,
        detail: str = "",
        tried_models: list[str] | None = None,
        is_daily_quota: bool = False,
    ):
        super().__init__(code)
        self.code = code
        self.status = status
        self.http_status = http_status
        self.detail = detail
        self.tried_models = list(tried_models) if tried_models else []
        self.is_daily_quota = bool(is_daily_quota)

    def public(self, model: str | None = None) -> dict:
        out = {"code": self.code, "http_status": self.http_status, "detail": self.detail, "model": model}
        if self.tried_models:
            out["tried_models"] = list(self.tried_models)
        return out


def sanitize_detail(text: object, secret: str | None = None) -> str:
    """Return a short, non-secret diagnostic string (never contains keys, headers, or URLs with keys)."""
    if not isinstance(text, str):
        return ""
    cleaned = text
    if secret:
        cleaned = cleaned.replace(secret, "[redacted]")
    cleaned = _KEYLIKE_RE.sub("[redacted]", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:MAX_DETAIL_CHARS]


class EventAnalystProvider(Protocol):
    name: str
    model: str

    def analyze(self, system_prompt: str, user_payload: dict) -> dict:
        ...


def call_provider_analyze(
    provider: EventAnalystProvider,
    system_prompt: str,
    user_payload: dict,
    *,
    tier: GeminiTaskTier = "synthesis",
) -> dict:
    """Invoke provider.analyze with task-tier routing while remaining compatible with 2-arg test stubs."""
    try:
        return provider.analyze(system_prompt, user_payload, tier=tier)  # type: ignore[call-arg]
    except TypeError as exc:
        if "tier" not in str(exc):
            raise
        return provider.analyze(system_prompt, user_payload)


def _is_daily_quota_error(body: bytes, reason: str, message: str, headers: object = None) -> bool:
    """Detect whether an HTTP 429 error reflects daily (RPD) exhaustion rather than per-minute (RPM) throttling."""
    raw_text = body.decode("utf-8", "replace") if body else ""
    combined = f"{reason} {message} {raw_text}"
    if _DAILY_QUOTA_RE.search(combined):
        return True
    try:
        retry_after = headers.get("Retry-After") if headers is not None and hasattr(headers, "get") else None
        if retry_after is not None and str(retry_after).strip().isdigit() and int(str(retry_after).strip()) >= 600:
            return True
    except Exception:
        pass
    return False


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _parse_json_object(text: str) -> dict:
    cleaned = _strip_json_fences(text)
    try:
        parsed = json.loads(cleaned)
    except ValueError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise
        parsed = json.loads(cleaned[start:end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("not_object")
    return parsed


def _google_error(body: bytes) -> tuple[str, str]:
    """Extract (status/reason, message) from a Google API JSON error body."""
    try:
        payload = json.loads(body.decode("utf-8", "replace"))
        error = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(error, list) and error:
            error = error[0].get("error") if isinstance(error[0], dict) else None
        if not isinstance(error, dict):
            return "", ""
        reasons = [d.get("reason") for d in error.get("details") or [] if isinstance(d, dict) and d.get("reason")]
        status = reasons[0] if reasons else str(error.get("status") or "")
        return status, str(error.get("message") or "")
    except (ValueError, AttributeError):
        return "", ""


def _supports_zero_thinking(model: str) -> bool:
    """True for thinking-capable Gemini 2.5+/3+/4+ Flash, Flash-Lite, and Helium models."""
    lower = model.lower()
    if "helium" in lower:
        return True
    if "flash" not in lower:
        return False
    match = _VERSION_RE.search(lower)
    if not match:
        return "latest" in lower
    major = int(match.group(1))
    minor = int(match.group(2)) if match.group(2) is not None else 0
    return major >= 3 or (major == 2 and minor >= 5)


def _is_cascade_error(error: AnalystError) -> bool:
    if error.code in (
        "gemini_model_not_found",
        "gemini_rate_limited",
        "gemini_timeout",
        "gemini_bad_request",
        "gemini_invalid_output",
    ):
        return True
    if error.code == "gemini_unavailable" and error.http_status in (500, 502, 503, 504):
        return True
    return False


class GeminiEventAnalystProvider:
    """Direct HTTPS REST client for Google Gemini generateContent with structured JSON output."""

    name = "gemini"

    def __init__(self, api_key: SecretStr, model: str = DEFAULT_GEMINI_MODEL):
        if not MODEL_NAME_RE.fullmatch(model):
            raise AnalystError("gemini_invalid_model_name", 400, detail="HISSIYAT_GEMINI_MODEL has an invalid format.")
        self._api_key = api_key
        self.model = model
        self.requested_model = model

    def _secret(self) -> str:
        return self._api_key.get_secret_value()

    def _open(self, request: Request, timeout: int) -> bytes:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        try:
            with opener.open(request, timeout=timeout) as response:
                if response.status != 200:
                    raise AnalystError("gemini_unavailable", 502, http_status=response.status,
                                       detail=f"Unexpected HTTP {response.status} from Gemini API.")
                raw = response.read(GEMINI_MAX_RESPONSE_BYTES + 1)
                if len(raw) > GEMINI_MAX_RESPONSE_BYTES:
                    raise AnalystError("gemini_invalid_output", 502, http_status=200, detail="Gemini response exceeded size limit.")
                return raw
        except AnalystError:
            raise
        except HTTPError as exc:
            status = exc.code
            try:
                body = exc.read(16 * 1024)
            except OSError:
                body = b""
            finally:
                exc.close()
            reason, message = _google_error(body)
            detail = sanitize_detail(f"{reason}: {message}" if reason else message or f"HTTP {status}", self._secret())
            upper = (reason + " " + message).upper()
            if status == 400 and ("API_KEY" in upper or "API KEY" in upper):
                raise AnalystError("gemini_auth_failed", 502, http_status=status, detail=detail) from None
            if status in (401, 403):
                raise AnalystError("gemini_auth_failed", 502, http_status=status, detail=detail) from None
            if status == 404:
                raise AnalystError("gemini_model_not_found", 502, http_status=status, detail=detail) from None
            if status == 429:
                daily = _is_daily_quota_error(body, reason, message, getattr(exc, "headers", None))
                raise AnalystError("gemini_rate_limited", 429, http_status=status, detail=detail, is_daily_quota=daily) from None
            if status == 400:
                raise AnalystError("gemini_bad_request", 502, http_status=status, detail=detail) from None
            raise AnalystError("gemini_unavailable", 502, http_status=status, detail=detail) from None
        except TimeoutError:
            raise AnalystError("gemini_timeout", 504, detail=f"No response from Gemini API within {timeout}s.") from None
        except URLError as exc:
            reason = exc.reason
            if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
                raise AnalystError("gemini_timeout", 504, detail=f"No response from Gemini API within {timeout}s.") from None
            if isinstance(reason, ssl.SSLError):
                raise AnalystError("gemini_ssl_error", 502, detail=sanitize_detail(f"TLS error: {reason}")) from None
            raise AnalystError("gemini_network_error", 502,
                               detail=sanitize_detail(f"Network error reaching {GEMINI_HOST}: {reason}")) from None
        except OSError as exc:
            raise AnalystError("gemini_network_error", 502, detail=sanitize_detail(f"{type(exc).__name__}: {exc}")) from None

    def _headers(self) -> dict:
        return {"Content-Type": "application/json", "Accept": "application/json", "x-goog-api-key": self._secret()}

    def _body(
        self,
        system_prompt: str,
        user_payload: dict,
        *,
        thinking: bool,
        tier: GeminiTaskTier = "synthesis",
    ) -> dict:
        max_tokens = (
            GEMINI_LIGHTWEIGHT_MAX_OUTPUT_TOKENS
            if tier == "lightweight"
            else GEMINI_SYNTHESIS_MAX_OUTPUT_TOKENS
        )
        generation = {
            "responseMimeType": "application/json",
            "temperature": 0.2,
            "maxOutputTokens": max_tokens,
        }
        if thinking and _supports_zero_thinking(self.model):
            # Cap reasoning overhead so thinking-capable models (Flash 2.5+/3+/4+, Helium)
            # do not exhaust maxOutputTokens on hidden thought tokens and return empty JSON text.
            generation["thinkingConfig"] = {"thinkingBudget": 0}
        sys_text = (system_prompt or "").strip() or "Return valid JSON."
        user_text = json.dumps(user_payload, ensure_ascii=False, allow_nan=False)
        return {
            "systemInstruction": {"parts": [{"text": sys_text}]},
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "generationConfig": generation,
        }

    def _generate(
        self,
        system_prompt: str,
        user_payload: dict,
        *,
        thinking: bool,
        tier: GeminiTaskTier = "synthesis",
    ) -> bytes:
        endpoint = f"https://{GEMINI_HOST}/v1beta/models/{quote(self.model, safe='')}:generateContent"
        request = Request(
            endpoint,
            data=json.dumps(self._body(system_prompt, user_payload, thinking=thinking, tier=tier), ensure_ascii=False).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        return self._open(request, GEMINI_TIMEOUT_SECONDS)

    def _discover_text_models(self, *, tier: GeminiTaskTier = "synthesis") -> list[str]:
        """Query ListModels (cached 30 min per key fingerprint) and return ranked active text-out models for `tier`."""
        fp = _key_fingerprint(self._secret())
        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _LIST_MODELS_CACHE.get(fp)
            if cached is not None and now < cached[0]:
                raw_models = list(cached[1])
                return filter_and_rank_gemini_models(raw_models, tier=tier)
        request = Request(f"https://{GEMINI_HOST}/v1beta/models?pageSize=200", headers=self._headers(), method="GET")
        try:
            payload = json.loads(self._open(request, GEMINI_LIST_TIMEOUT_SECONDS).decode("utf-8"))
        except (AnalystError, ValueError, UnicodeError):
            return []
        models = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(models, list):
            return []
        ranked = filter_and_rank_gemini_models(models, tier=tier)
        if ranked:
            with _CACHE_LOCK:
                _LIST_MODELS_CACHE[fp] = (time.monotonic() + LIST_MODELS_TTL_SECONDS, list(models))
        return ranked

    def _try_model(
        self,
        model_name: str,
        system_prompt: str,
        user_payload: dict,
        *,
        tier: GeminiTaskTier = "synthesis",
    ) -> dict:
        self.model = model_name
        used_thinking = _supports_zero_thinking(model_name)
        try:
            raw = self._generate(system_prompt, user_payload, thinking=used_thinking, tier=tier)
        except AnalystError as error:
            # Unconditionally retry once without thinkingConfig on ANY HTTP 400 when thinkingConfig was sent.
            if error.code == "gemini_bad_request" and used_thinking:
                raw = self._generate(system_prompt, user_payload, thinking=False, tier=tier)
            else:
                raise
        return self._parse(raw)

    def analyze(self, system_prompt: str, user_payload: dict, *, tier: GeminiTaskTier = "synthesis") -> dict:
        fp = _key_fingerprint(self._secret())
        task_tier: GeminiTaskTier = "lightweight" if tier == "lightweight" else "synthesis"
        fallback_cascade = (
            DEFAULT_LIGHTWEIGHT_FALLBACK_CASCADE
            if task_tier == "lightweight"
            else DEFAULT_FLASH_FALLBACK_CASCADE
        )
        cache_key = (fp, self.requested_model, task_tier)
        now = time.monotonic()
        with _CACHE_LOCK:
            cached_model = _WORKING_MODEL_CACHE.get(cache_key)
            if not cached_model and (self.requested_model in (DEFAULT_GEMINI_MODEL, "auto") or task_tier == "lightweight"):
                cached_model = _LAST_HEALTHY_MODEL_BY_KEY.get((fp, task_tier))
            unavailable = set(_UNAVAILABLE_MODELS)
            rpm_cooled: set[str] = set()
            daily_cooled: set[str] = set()
            for (kfp, m), (until, is_daily) in _MODEL_RATE_LIMIT_UNTIL.items():
                if kfp == fp and now < until:
                    if is_daily:
                        daily_cooled.add(m)
                    else:
                        rpm_cooled.add(m)
        cooled_models = rpm_cooled | daily_cooled

        candidates: list[str] = []

        def _append_candidate(name: str | None) -> None:
            if name and name not in unavailable and name not in candidates:
                candidates.append(name)

        if task_tier == "lightweight":
            # Protect 20-RPD flagship models: prefer cached healthy lightweight model or high-quota flash-lite FIRST!
            _append_candidate(cached_model)
            for m in fallback_cascade:
                _append_candidate(m)
            if self.requested_model.lower() != "auto":
                _append_candidate(self.requested_model)
        else:
            _append_candidate(cached_model)
            if self.requested_model.lower() != "auto":
                _append_candidate(self.requested_model)

        discovered = False
        if not candidates or all(m in cooled_models for m in candidates):
            discovered = True
            discovered_list = self._discover_text_models(tier=task_tier)
            for m in discovered_list:
                _append_candidate(m)
            for m in fallback_cascade:
                _append_candidate(m)
            if not candidates:
                _append_candidate(DEFAULT_GEMINI_MODEL)

        # Order candidates: healthy models first -> short RPM-cooled models -> daily RPD-cooled models last.
        # Never retry daily-exhausted models while healthy alternatives exist.
        if cooled_models and len(candidates) > 1:
            healthy_cands = [m for m in candidates if m not in cooled_models]
            rpm_cands = [m for m in candidates if m in rpm_cooled and m not in daily_cooled]
            daily_cands = [m for m in candidates if m in daily_cooled]
            candidates = healthy_cands + rpm_cands + daily_cands

        tried_models: list[str] = []
        attempted: set[str] = set()
        last_error: AnalystError | None = None
        idx = 0
        retried_sole_primary = False
        cascade_started = time.monotonic()

        while idx < len(candidates) and len(attempted) < MAX_CASCADE_MODELS:
            if attempted and (time.monotonic() - cascade_started) >= CASCADE_BUDGET_SECONDS:
                break
            candidate = candidates[idx]
            idx += 1
            if candidate in attempted:
                continue
            with _CACHE_LOCK:
                if candidate in _UNAVAILABLE_MODELS:
                    continue
            attempted.add(candidate)
            try:
                parsed = self._try_model(candidate, system_prompt, user_payload, tier=task_tier)
                with _CACHE_LOCK:
                    _WORKING_MODEL_CACHE[cache_key] = candidate
                    _LAST_HEALTHY_MODEL_BY_KEY[(fp, task_tier)] = candidate
                    _MODEL_RATE_LIMIT_UNTIL.pop((fp, candidate), None)
                    _MODEL_PRIOR_RPM_429_AT.pop((fp, candidate), None)
                return parsed
            except AnalystError as error:
                status_tag = str(error.http_status) if error.http_status is not None else error.code
                tried_models.append(f"{candidate}:{status_tag}")
                last_error = error
                hit_ts = time.monotonic()
                is_daily_429 = bool(error.is_daily_quota)
                # Evict stale cached model if it hits 503/429/404/timeout/etc.
                with _CACHE_LOCK:
                    if _WORKING_MODEL_CACHE.get(cache_key) == candidate:
                        _WORKING_MODEL_CACHE.pop(cache_key, None)
                    if _LAST_HEALTHY_MODEL_BY_KEY.get((fp, task_tier)) == candidate:
                        _LAST_HEALTHY_MODEL_BY_KEY.pop((fp, task_tier), None)
                    if error.code == "gemini_model_not_found":
                        _UNAVAILABLE_MODELS.add(candidate)
                    elif error.code == "gemini_rate_limited":
                        prior_rpm = _MODEL_PRIOR_RPM_429_AT.get((fp, candidate))
                        # If a model hits 429 again right after a 65s RPM cooldown expired, treat it as daily RPD exhaustion!
                        if not is_daily_429 and prior_rpm is not None and (hit_ts - prior_rpm) <= REPEAT_RPM_ESCALATION_WINDOW_SECONDS:
                            is_daily_429 = True
                        if is_daily_429:
                            _MODEL_RATE_LIMIT_UNTIL[(fp, candidate)] = (hit_ts + DAILY_QUOTA_COOLDOWN_SECONDS, True)
                            _MODEL_PRIOR_RPM_429_AT.pop((fp, candidate), None)
                        else:
                            _MODEL_RATE_LIMIT_UNTIL[(fp, candidate)] = (hit_ts + RPM_QUOTA_COOLDOWN_SECONDS, False)
                            _MODEL_PRIOR_RPM_429_AT[(fp, candidate)] = hit_ts
                if _is_cascade_error(error):
                    if not discovered:
                        discovered = True
                        discovered_list = self._discover_text_models(tier=task_tier)
                        with _CACHE_LOCK:
                            unavail_now = set(_UNAVAILABLE_MODELS)
                            now_inner = time.monotonic()
                            cooled_now = {
                                m for (kfp, m), (until, _is_d) in _MODEL_RATE_LIMIT_UNTIL.items()
                                if kfp == fp and now_inner < until
                            }
                        fresh_additions: list[str] = []
                        for discovered_name in discovered_list:
                            if discovered_name not in attempted and discovered_name not in candidates and discovered_name not in unavail_now:
                                fresh_additions.append(discovered_name)
                        for fb_model in fallback_cascade:
                            if fb_model not in attempted and fb_model not in candidates and fb_model not in fresh_additions and fb_model not in unavail_now:
                                fresh_additions.append(fb_model)
                        # Put healthy discovered/fallback models before cooled ones!
                        fresh_additions = [m for m in fresh_additions if m not in cooled_now] + [m for m in fresh_additions if m in cooled_now]
                        candidates.extend(fresh_additions)
                    # On daily (PerDay) quota limit, switch immediately with ZERO sleep/backoff!
                    if (
                        error.code == "gemini_rate_limited"
                        and not is_daily_429
                        and idx < len(candidates)
                        and len(attempted) < MAX_CASCADE_MODELS
                        and RATE_LIMIT_BACKOFF_SECONDS > 0
                    ):
                        remaining = CASCADE_BUDGET_SECONDS - (time.monotonic() - cascade_started)
                        if remaining > RATE_LIMIT_BACKOFF_SECONDS + 1.0:
                            time.sleep(RATE_LIMIT_BACKOFF_SECONDS)
                    if (
                        idx >= len(candidates)
                        and not retried_sole_primary
                        and len(attempted) == 1
                        and not is_daily_429
                        and (
                            (error.code == "gemini_unavailable" and error.http_status in (500, 502, 503, 504))
                            or error.code == "gemini_rate_limited"
                        )
                    ):
                        retried_sole_primary = True
                        time.sleep(min(1.0, max(0.0, RATE_LIMIT_BACKOFF_SECONDS)))
                        attempted.discard(candidate)
                        idx -= 1
                    continue
                raise

        assert last_error is not None
        summary = ", ".join(tried_models)
        combined_detail = sanitize_detail(
            f"tried=[{summary}] | {last_error.detail}" if summary else last_error.detail,
            self._secret(),
        )
        raise AnalystError(
            last_error.code,
            last_error.status,
            http_status=last_error.http_status,
            detail=combined_detail,
            tried_models=tried_models,
        ) from None

    def _parse(self, raw: bytes) -> dict:
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError):
            raise AnalystError("gemini_invalid_output", 502, http_status=200, detail="Gemini returned non-JSON HTTP body.") from None
        block = (payload.get("promptFeedback") or {}).get("blockReason") if isinstance(payload, dict) else None
        if block:
            raise AnalystError("gemini_blocked", 502, http_status=200, detail=sanitize_detail(f"Prompt blocked: {block}"))
        candidates = payload.get("candidates") if isinstance(payload, dict) else None
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
            raise AnalystError("gemini_invalid_output", 502, http_status=200, detail="Gemini response had no candidates.")
        candidate = candidates[0]
        finish = str(candidate.get("finishReason") or "")
        parts = ((candidate.get("content") or {}).get("parts")) or []
        # Skip thought-summary parts; keep only answer text parts.
        text = "".join(
            part.get("text", "") for part in parts
            if isinstance(part, dict) and not part.get("thought") and isinstance(part.get("text"), str)
        )
        if not text.strip():
            code = "gemini_blocked" if finish in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT") else "gemini_invalid_output"
            raise AnalystError(code, 502, http_status=200, detail=sanitize_detail(f"Empty answer text (finishReason={finish or 'unknown'})."))
        try:
            return _parse_json_object(text)
        except ValueError:
            raise AnalystError("gemini_invalid_output", 502, http_status=200,
                               detail=sanitize_detail(f"Answer was not a JSON object (finishReason={finish or 'unknown'}).")) from None


def _run_series_snapshot(run: dict) -> dict:
    """Extract normalized series lines, unit, labels, anomalies, divergences, and peak_lag from any run."""
    run = ensure_series_signals(run) or run
    source = run.get("source")
    scope = run.get("scope") or {}
    result = run.get("result") or {}
    kind = result.get("kind")
    data = result.get("data") or {}
    analysis = run.get("analysis")

    series_entries: list[dict] = []
    unit = "pageviews"
    cadence = "daily"
    anomalies: list[dict] = []
    divergences: list[dict] = []
    peak_lag = None

    if kind == "wiki_pageviews":
        title = data.get("title") or scope.get("title") or "Wikipedia"
        series_entries = [{"label": title, "unit": "pageviews", "points": data.get("points") or []}]
        unit = "pageviews"
    elif kind == "wiki_comparison":
        articles = data.get("articles") or []
        series_entries = [{"label": a.get("title", f"Article {i+1}"), "unit": "pageviews", "points": a.get("points") or []}
                          for i, a in enumerate(articles)]
        unit = "pageviews"
    elif kind == "trends":
        cadence = data.get("cadence") or "daily"
        unit = "trends_api_index"
        for item in data.get("series") or []:
            series_entries.append({"label": item.get("term", ""), "unit": unit, "points": item.get("points") or []})
    elif kind == "explore":
        cadence = data.get("interval") or "daily"
        unit = "explore_index_points"
        term = scope.get("term") or data.get("term") or "Search term"
        for item in data.get("series") or []:
            label = f"{term} ({item.get('region', '')})" if len(data.get("series") or []) > 1 else term
            series_entries.append({"label": label, "unit": unit, "points": item.get("points") or []})
    elif kind == "wiki_explore":
        wiki = data.get("wiki") or {}
        wiki_label = wiki.get("title") or "Wikipedia"
        explore_label = "Google Trends Explore"
        series_entries = [
            {"label": wiki_label, "unit": "pageviews", "points": wiki.get("points") or []},
            {"label": explore_label, "unit": "explore_index_points", "points": data.get("explore") or []},
        ]
        unit = "mixed"
        if "anomalies" in data:
            anomalies = data.get("anomalies") or []
            divergences = data.get("divergences") or []
            peak_lag = data.get("peak_lag")
        else:
            cross = analyze_cross_study(series_entries[0]["points"], wiki_label,
                                        series_entries[1]["points"], "explore_index_points", explore_label)
            anomalies, divergences, peak_lag = cross["anomalies"], cross["divergences"], cross["peak_lag"]
    elif kind == "wiki_trends":
        wiki = data.get("wiki") or {}
        trends = data.get("trends") or {}
        wiki_label = f"Wikipedia: {wiki.get('title', 'Article')}"
        trends_label = f"Google Trends: {trends.get('term', scope.get('term', 'Search'))}"
        series_entries = [
            {"label": wiki_label, "unit": "pageviews", "points": wiki.get("points") or []},
            {"label": trends_label, "unit": "trends_api_index", "points": trends.get("points") or []},
        ]
        unit = "mixed"
        if "anomalies" in data:
            anomalies = data.get("anomalies") or []
            divergences = data.get("divergences") or []
            peak_lag = data.get("peak_lag")
        else:
            cross = analyze_cross_study(series_entries[0]["points"], wiki_label,
                                        series_entries[1]["points"], "trends_api_index", trends_label)
            anomalies, divergences, peak_lag = cross["anomalies"], cross["divergences"], cross["peak_lag"]
    elif kind == "unified_360":
        wiki = data.get("wiki") if isinstance(data.get("wiki"), dict) else None
        trends = data.get("trends") if isinstance(data.get("trends"), dict) else None
        if wiki is not None:
            wiki_label = f"Wikipedia: {wiki.get('title', 'Article')}"
            series_entries.append({"label": wiki_label, "unit": "pageviews", "points": wiki.get("points") or []})
        if trends is not None:
            trends_label = f"Google Trends: {trends.get('term', scope.get('topic', 'Search'))}"
            series_entries.append({"label": trends_label, "unit": "trends_api_index", "points": trends.get("points") or []})
            cadence = trends.get("cadence") or "daily"
        unit = "mixed" if (wiki and trends) else ("pageviews" if wiki else "trends_api_index")
        if "anomalies" in data:
            anomalies = data.get("anomalies") or []
            divergences = data.get("divergences") or []
            peak_lag = data.get("peak_lag")
        elif wiki and trends:
            cross = analyze_cross_study(series_entries[0]["points"], series_entries[0]["label"],
                                        series_entries[1]["points"], "trends_api_index", series_entries[1]["label"])
            anomalies, divergences, peak_lag = cross["anomalies"], cross["divergences"], cross["peak_lag"]
        elif series_entries:
            recomputed = analyze_series([series_entries[0]["points"]], unit, cadence, labels=[series_entries[0]["label"]])
            anomalies, divergences, peak_lag = recomputed["anomalies"], recomputed["divergences"], recomputed["peak_lag"]

    if kind not in ("wiki_explore", "wiki_trends", "unified_360") and series_entries:
        if isinstance(analysis, dict) and "anomalies" in analysis:
            anomalies = analysis.get("anomalies") or []
            divergences = analysis.get("divergences") or []
            peak_lag = analysis.get("peak_lag")
        else:
            recomputed = analyze_series(
                [item["points"] for item in series_entries],
                unit,
                cadence,
                labels=[item["label"] for item in series_entries],
            )
            anomalies = recomputed["anomalies"]
            divergences = recomputed["divergences"]
            peak_lag = recomputed["peak_lag"]

    edit_activities: list[dict] = []
    if kind == "wiki_pageviews" and isinstance(data.get("edit_activity"), dict):
        edit_activities.append({"label": data.get("title") or "Wikipedia", **data["edit_activity"]})
    elif kind == "wiki_comparison":
        for a in data.get("articles") or []:
            if isinstance(a.get("edit_activity"), dict):
                edit_activities.append({"label": a.get("title") or "Wikipedia", **a["edit_activity"]})
    elif kind in ("wiki_explore", "wiki_trends", "unified_360"):
        w = data.get("wiki") or {}
        if isinstance(w, dict) and isinstance(w.get("edit_activity"), dict):
            edit_activities.append({"label": w.get("title") or "Wikipedia", **w["edit_activity"]})

    all_dates = [p["date"] for entry in series_entries for p in entry["points"] if isinstance(p.get("date"), str)]
    return {
        "source": source,
        "kind": kind,
        "unit": unit,
        "cadence": cadence,
        "start_date": min(all_dates)[:10] if all_dates else None,
        "end_date": max(all_dates)[:10] if all_dates else None,
        "series": series_entries,
        "anomalies": anomalies,
        "divergences": divergences,
        "peak_lag": peak_lag,
        "edit_activities": edit_activities,
        "targets": extract_run_targets(run),
    }


def _wiki_edit_context(snapshot: dict, target_date: str | None = None) -> dict | None:
    """Summarize Wikipedia revision activity and detect sustained boxcar plateaus without concurrent edits."""
    activities = snapshot.get("edit_activities") or []
    matching_anomaly = None
    if target_date:
        matching_anomaly = next(
            (a for a in snapshot.get("anomalies") or [] if str(a.get("date", "")).startswith(target_date)),
            None,
        )
    else:
        matching_anomaly = next(
            (a for a in snapshot.get("anomalies") or [] if a.get("is_sustained_plateau")),
            None,
        )
    is_plateau = bool(matching_anomaly and matching_anomaly.get("is_sustained_plateau"))
    if not activities and not is_plateau:
        return None

    window_days: set[str] = set()
    ref_date = target_date or (str(matching_anomaly["date"])[:10] if matching_anomaly else None)
    if ref_date:
        try:
            center = date.fromisoformat(ref_date[:10])
            window_days = {(center + timedelta(days=d)).isoformat() for d in range(-2, 3)}
        except ValueError:
            window_days = set()

    total_edits = 0
    window_edits = 0
    peak_edit_day = None
    peak_edits = 0
    for act in activities:
        total_edits += int(act.get("total_edits") or 0)
        if (act.get("peak_edits") or 0) > peak_edits:
            peak_edits = int(act["peak_edits"])
            peak_edit_day = act.get("peak_day")
        for row in act.get("daily") or []:
            if row.get("date") in window_days:
                window_edits += int(row.get("edits") or 0)

    has_edit_data = bool(activities)
    low_concurrent_edits = has_edit_data and window_edits <= 2
    return {
        "has_edit_data": has_edit_data,
        "total_study_edits": total_edits if has_edit_data else None,
        "peak_edit_day": peak_edit_day,
        "peak_edits": peak_edits if has_edit_data else None,
        "concurrent_window_edits": window_edits if (has_edit_data and window_days) else None,
        "is_sustained_plateau": is_plateau,
        "sustained_plateau_low_edits": bool(is_plateau and (low_concurrent_edits or not has_edit_data)),
    }


def _date_metrics_for(snapshot: dict, target_date: str) -> list[dict]:
    metrics = []
    for entry in snapshot["series"]:
        points = entry["points"]
        anomaly = next(
            (a for a in snapshot["anomalies"]
             if str(a.get("date", "")).startswith(target_date)
             and (not a.get("series_label") or a["series_label"] == entry["label"])),
            None,
        )
        same_day = [p for p in points if str(p.get("date", "")).startswith(target_date)]
        if anomaly is not None:
            point = next((p for p in same_day if p.get("date") == anomaly.get("date")), None)
        else:
            point = None
        if point is None and same_day:
            observed = [p for p in same_day if p.get("value") is not None]
            point = max(observed, key=lambda p: p["value"]) if observed else same_day[0]
        metrics.append({
            "series_label": entry["label"],
            "unit": entry["unit"],
            "date": target_date,
            "value": point["value"] if point else None,
            "status": point["status"] if point else "missing",
            "baseline": anomaly["baseline"] if anomaly else None,
            "ratio": anomaly["ratio"] if anomaly else None,
            "z_score": anomaly["z_score"] if anomaly else None,
            "anomaly_kind": anomaly["kind"] if anomaly else None,
            "is_sustained_plateau": bool(anomaly.get("is_sustained_plateau")) if anomaly else False,
        })
    return metrics


def _system_prompt(language: str, mode: str) -> str:
    lang_name = "Turkish (Türkçe)" if language == "tr" else "English"
    date_rule = (
        "Write dates in natural Turkish prose (e.g. '1 Kasım 2026', '2 Kasım 2026'), NEVER raw ISO format like '2026-11-01'."
        if language == "tr"
        else "Write dates in natural English prose (e.g. 'November 1, 2026', 'November 2, 2026'), NEVER raw ISO format like '2026-11-01'."
    )
    task = (
        "Explain what dated real-world events or Wikipedia editorial updates occurred around the selected spike date."
        if mode == "explain_date"
        else "Synthesize an overall contextual research brief covering the primary spikes, divergence/lag patterns, and dated events."
    )
    return (
        f"You are Hissiyat's Evidence-Grounded Contextual Event Analyst. Write ALL prose fields strictly in {lang_name}. "
        f"{task}\n"
        "STRICT SCIENTIFIC & ANTI-HALLUCINATION RULES (enforced by an automated Claim Verification Gate):\n"
        "1. NEVER invent events, dates, numbers, statistics, or URLs. Do NOT write any URLs (http/https/www) in your text.\n"
        "2. Every item in `hypotheses` MUST cite one or more valid `evidence_ids` from the supplied `evidence` list (e.g. [\"E1\"]).\n"
        "3. Every number and date you mention MUST come directly from `series_facts` or the exact `evidence` item(s) you cite.\n"
        f"4. {date_rule}\n"
        "5. Maintain strict measurement honesty: Wikipedia pageviews are NOT unique people; Google Trends values are relative search interest, NOT absolute search counts; temporal overlap is NOT proven causation.\n"
        "6. If the supplied `evidence` does not genuinely corroborate an event for this spike, set `abstained`: true and return an empty `hypotheses` list.\n"
        "7. SUSTAINED PLATEAU DISCIPLINE: Check `series_facts.wiki_edit_context`. When a Wikipedia spike has `is_sustained_plateau: true` (multi-day boxcar view surge) with minimal concurrent article edits (`sustained_plateau_low_edits: true`) and `evidence` lacks matching breaking news explaining the multi-day surge, explicitly state in `uncertainty_note` (and abstain if uncorroborated) that this sustained multi-day plateau with near-zero editorial activity resembles a non-news / platform referral / app-prefetch / automated traffic surge rather than a single breaking event.\n"
        "8. PLAINSPOKEN DATA-JOURNALISM STYLE: Write short, direct, active sentences (max ~18–22 words each) naming concrete events, people, dates, and observed metrics. NEVER use bloated abstract filler ('dengeli bir görünüm sergiledi', 'yoğun tartışma yürütmektedir', 'kitle hareketliliği', 'portre odaklı', 'kanıtladı', 'merak uyandırdı', 'balanced landscape', 'dynamic interplay', 'underscores the growing').\n"
        "Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "headline": "concise 1-sentence executive takeaway",\n'
        '  "summary": "2-3 sentence evidence-grounded synthesis",\n'
        '  "hypotheses": [\n'
        '    {"claim": "concise factual hypothesis grounded in cited evidence", "evidence_ids": ["E1"], "relationship": "possible_catalyst | concurrent_coverage | editorial_update | contextual_background"}\n'
        "  ],\n"
        '  "divergence_or_lag_insight": "optional 1-2 sentence explanation of divergence or lead/lag between series, or empty string",\n'
        '  "uncertainty_note": "1-2 sentences on measurement limits, coverage gaps, or alternative explanations",\n'
        '  "follow_up_questions": [{"label": "actionable next question", "rationale": "why it helps"}],\n'
        '  "abstained": false\n'
        "}"
    )


def _empty_verification_stats(sources_scanned: int) -> dict:
    return {
        "sources_scanned": sources_scanned,
        "claims_verified": 0,
        "claims_dropped": 0,
        "fabricated_urls_blocked": 0,
        "drop_reasons": [],
    }


def _ms_since(start: float) -> int:
    return max(0, int(round((time.perf_counter() - start) * 1000)))


def _timing_block(started_at: float, retrieval_ms: int, llm_ms: int = 0, verification_ms: int = 0) -> dict:
    return {
        "retrieval_ms": retrieval_ms,
        "llm_ms": llm_ms,
        "verification_ms": verification_ms,
        "total_ms": _ms_since(started_at),
    }


def _provider_cache_tag(provider: EventAnalystProvider) -> str:
    """Return a non-secret cache identity for a provider (API key fingerprint for Gemini, object id for test stubs)."""
    if isinstance(provider, GeminiEventAnalystProvider):
        return f"gemini:{_key_fingerprint(provider._secret())}"
    return f"stub:{id(provider)}:{getattr(provider, 'model', '')}"


def _event_brief_cache_key(
    mode: str,
    lang: str,
    run: dict,
    evidence: list[dict],
    series_facts: dict,
    provider: EventAnalystProvider,
) -> tuple:
    scope = run.get("scope") if isinstance(run.get("scope"), dict) else {}
    topic_key = str(
        scope.get("topic")
        or scope.get("term")
        or scope.get("article")
        or scope.get("query")
        or series_facts.get("source")
        or ""
    ).strip().casefold()[:120]
    focus_key = str(
        series_facts.get("target_date")
        or ",".join(series_facts.get("focus_dates") or [])
        or f"{series_facts.get('study_start', '')}:{series_facts.get('study_end', '')}"
    )
    ev_sig_raw = json.dumps(
        [
            (item.get("id"), item.get("published_date"), item.get("title"), item.get("url"))
            for item in evidence[:12]
        ],
        ensure_ascii=False,
    )
    ev_hash = hashlib.sha256(ev_sig_raw.encode("utf-8")).hexdigest()[:16]
    return (mode, lang, topic_key, focus_key, ev_hash, _provider_cache_tag(provider))


def _synthesize_with_fallback(
    mode: str,
    lang: str,
    run: dict,
    evidence: list[dict],
    series_facts: dict,
    base_payload: dict,
    provider: EventAnalystProvider | None,
    *,
    provider_error: AnalystError | None = None,
    started_at: float,
    retrieval_ms: int,
) -> dict:
    """Run LLM synthesis + verification gate, ALWAYS preserving retrieved evidence on error."""
    if provider_error is not None:
        model_name = getattr(provider, "model", None)
        return {
            **base_payload,
            "ai_status": "provider_error",
            "provider": "gemini",
            "model": model_name,
            "model_used": model_name,
            "ai_error": provider_error.public(model=model_name),
            "analysis": None,
            "verification_stats": _empty_verification_stats(len(evidence)),
            "timing_ms": _timing_block(started_at, retrieval_ms),
        }

    if provider is None:
        return {
            **base_payload,
            "ai_status": "key_missing",
            "provider": None,
            "model": None,
            "model_used": None,
            "ai_error": None,
            "analysis": None,
            "verification_stats": _empty_verification_stats(len(evidence)),
            "timing_ms": _timing_block(started_at, retrieval_ms),
        }

    if not evidence:
        v_start = time.perf_counter()
        verified = verify_event_analysis({"abstained": True, "hypotheses": []}, [], series_facts, lang)
        verification_ms = _ms_since(v_start)
        return {
            **base_payload,
            "ai_status": "abstained",
            "provider": provider.name,
            "model": provider.model,
            "model_used": provider.model,
            "ai_error": None,
            "analysis": verified,
            "verification_stats": verified["verification_stats"],
            "timing_ms": _timing_block(started_at, retrieval_ms, 0, verification_ms),
        }

    cache_key = _event_brief_cache_key(mode, lang, run, evidence, series_facts, provider)
    now = time.monotonic()
    with _CACHE_LOCK:
        cached_entry = _EVENT_BRIEF_CACHE.get(cache_key)
        if cached_entry is not None and now < cached_entry[0]:
            cached_payload = dict(cached_entry[1])
            cached_payload["cached"] = True
            cached_payload["timing_ms"] = _timing_block(started_at, retrieval_ms, 0, 0)
            return cached_payload

    llm_input = {
        "study_question": ((run.get("scope") or {}).get("question") or "")[:240] or None,
        "series_facts": series_facts,
        "evidence": [
            {
                "id": item["id"],
                "source_type": item["source_type"],
                "publisher": str(item.get("publisher") or "")[:80],
                "published_date": str(item.get("published_date") or "")[:10],
                "title": str(item.get("title") or "")[:180],
                "snippet": str(item.get("snippet") or "")[:320],
            }
            for item in evidence[:12]
        ],
    }
    llm_start = time.perf_counter()
    try:
        raw_output = call_provider_analyze(provider, _system_prompt(lang, mode), llm_input, tier="synthesis")
        llm_ms = _ms_since(llm_start)
    except AnalystError as error:
        llm_ms = _ms_since(llm_start)
        return {
            **base_payload,
            "ai_status": "provider_error",
            "provider": provider.name,
            "model": provider.model,
            "model_used": provider.model,
            "ai_error": error.public(model=provider.model),
            "analysis": None,
            "verification_stats": _empty_verification_stats(len(evidence)),
            "timing_ms": _timing_block(started_at, retrieval_ms, llm_ms),
        }
    except Exception as error:
        llm_ms = _ms_since(llm_start)
        secret = provider._secret() if hasattr(provider, "_secret") else None
        fallback = AnalystError(
            "gemini_unavailable", 502,
            detail=sanitize_detail(f"{type(error).__name__}: {error}", secret),
        )
        return {
            **base_payload,
            "ai_status": "provider_error",
            "provider": provider.name,
            "model": provider.model,
            "model_used": provider.model,
            "ai_error": fallback.public(model=provider.model),
            "analysis": None,
            "verification_stats": _empty_verification_stats(len(evidence)),
            "timing_ms": _timing_block(started_at, retrieval_ms, llm_ms),
        }

    v_start = time.perf_counter()
    verified = verify_event_analysis(raw_output, evidence, series_facts, lang)
    verification_ms = _ms_since(v_start)
    result = {
        **base_payload,
        "ai_status": "abstained" if verified["abstained"] else "verified",
        "provider": provider.name,
        "model": provider.model,
        "model_used": provider.model,
        "ai_error": None,
        "analysis": verified,
        "verification_stats": verified["verification_stats"],
        "cached": False,
        "timing_ms": _timing_block(started_at, retrieval_ms, llm_ms, verification_ms),
    }
    store_ts = time.monotonic()
    with _CACHE_LOCK:
        if len(_EVENT_BRIEF_CACHE) >= EVENT_BRIEF_CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in _EVENT_BRIEF_CACHE.items() if store_ts >= exp]
            for k in expired:
                _EVENT_BRIEF_CACHE.pop(k, None)
            if len(_EVENT_BRIEF_CACHE) >= EVENT_BRIEF_CACHE_MAX_ENTRIES:
                oldest = min(_EVENT_BRIEF_CACHE.items(), key=lambda pair: pair[1][0])[0]
                _EVENT_BRIEF_CACHE.pop(oldest, None)
        _EVENT_BRIEF_CACHE[cache_key] = (store_ts + EVENT_BRIEF_CACHE_TTL_SECONDS, dict(result))
    return result


def explain_run_date(
    run: dict,
    target_date: str,
    language: str,
    *,
    series_label: str | None = None,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
    evidence_collector=collect_dated_evidence,
) -> dict:
    """Investigate a clicked spike / selected date with dated retrieval + verified AI synthesis."""
    started_at = time.perf_counter()
    lang = "tr" if language == "tr" else "en"
    normalized_date = date.fromisoformat(target_date[:10]).isoformat()
    snapshot = _run_series_snapshot(run)
    date_metrics = _date_metrics_for(snapshot, normalized_date)
    r_start = time.perf_counter()
    retrieval = evidence_collector(run, normalized_date, lang, series_label=series_label)
    retrieval_ms = _ms_since(r_start)
    evidence = retrieval["evidence"]

    edit_ctx = _wiki_edit_context(snapshot, normalized_date)
    series_facts = {
        "source": snapshot["source"],
        "unit": snapshot["unit"],
        "cadence": snapshot["cadence"],
        "study_start": snapshot["start_date"],
        "study_end": snapshot["end_date"],
        "target_date": normalized_date,
        "window_start": retrieval["window_start"],
        "window_end": retrieval["window_end"],
        "date_metrics": date_metrics,
        "anomalies": snapshot["anomalies"][:5],
        "divergences": snapshot["divergences"][:3],
        "peak_lag": snapshot["peak_lag"],
        **({"wiki_edit_context": edit_ctx} if edit_ctx else {}),
    }

    base_payload = {
        "mode": "explain_date",
        "target_date": normalized_date,
        "window_start": retrieval["window_start"],
        "window_end": retrieval["window_end"],
        "language": lang,
        "date_metrics": date_metrics,
        "anomalies": snapshot["anomalies"],
        "divergences": snapshot["divergences"],
        "peak_lag": snapshot["peak_lag"],
        "evidence": evidence,
        "sources_attempted": retrieval["sources_attempted"],
        "source_warnings": retrieval["source_warnings"],
        "non_causation_notice": NON_CAUSATION_NOTICE[lang],
    }

    return _synthesize_with_fallback(
        "explain_date", lang, run, evidence, series_facts, base_payload, provider,
        provider_error=provider_error, started_at=started_at, retrieval_ms=retrieval_ms,
    )


def generate_run_brief(
    run: dict,
    language: str,
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
    evidence_collector=collect_dated_evidence,
) -> dict:
    """Generate an overall study brief covering top 1-2 anomalies, divergence/lag, and dated evidence."""
    started_at = time.perf_counter()
    lang = "tr" if language == "tr" else "en"
    snapshot = _run_series_snapshot(run)

    # Pick up to 2 distinct high-priority dates (top anomalies, or divergence date, or study peak/end).
    focus_dates: list[tuple[str, str | None]] = []
    for anomaly in snapshot["anomalies"]:
        day = str(anomaly["date"])[:10]
        if all(abs((date.fromisoformat(day) - date.fromisoformat(prev)).days) > 2 for prev, _ in focus_dates):
            focus_dates.append((day, anomaly.get("series_label")))
        if len(focus_dates) >= 2:
            break
    if not focus_dates and snapshot["end_date"]:
        focus_dates.append((snapshot["end_date"], None))

    combined_evidence: list[dict] = []
    seen_urls: set[str] = set()
    sources_attempted: list[str] = []
    source_warnings: list[str] = []
    date_metrics_by_focus = []

    for focus_day, _ in focus_dates:
        date_metrics_by_focus.extend(_date_metrics_for(snapshot, focus_day))

    r_start = time.perf_counter()
    if len(focus_dates) > 1:
        with ThreadPoolExecutor(max_workers=len(focus_dates)) as pool:
            futures = [
                pool.submit(evidence_collector, run, focus_day, lang, series_label=focus_label)
                for focus_day, focus_label in focus_dates
            ]
            retrievals = [future.result() for future in futures]
    else:
        retrievals = [
            evidence_collector(run, focus_day, lang, series_label=focus_label)
            for focus_day, focus_label in focus_dates
        ]
    retrieval_ms = _ms_since(r_start)

    for retrieval in retrievals:
        sources_attempted.extend(retrieval["sources_attempted"])
        source_warnings.extend(retrieval["source_warnings"])
        for item in retrieval["evidence"]:
            if item["url"] not in seen_urls and len(combined_evidence) < 12:
                seen_urls.add(item["url"])
                combined_evidence.append({**item, "id": f"E{len(combined_evidence) + 1}"})

    brief_edit_ctx = _wiki_edit_context(snapshot, None)
    series_facts = {
        "source": snapshot["source"],
        "unit": snapshot["unit"],
        "cadence": snapshot["cadence"],
        "study_start": snapshot["start_date"],
        "study_end": snapshot["end_date"],
        "focus_dates": [d for d, _ in focus_dates],
        "date_metrics": date_metrics_by_focus,
        "anomalies": snapshot["anomalies"][:5],
        "divergences": snapshot["divergences"][:3],
        "peak_lag": snapshot["peak_lag"],
        **({"wiki_edit_context": brief_edit_ctx} if brief_edit_ctx else {}),
    }

    base_payload = {
        "mode": "ai_brief",
        "focus_dates": [d for d, _ in focus_dates],
        "language": lang,
        "anomalies": snapshot["anomalies"],
        "divergences": snapshot["divergences"],
        "peak_lag": snapshot["peak_lag"],
        "evidence": combined_evidence,
        "sources_attempted": list(dict.fromkeys(sources_attempted)),
        "source_warnings": list(dict.fromkeys(source_warnings)),
        "non_causation_notice": NON_CAUSATION_NOTICE[lang],
    }

    return _synthesize_with_fallback(
        "ai_brief", lang, run, combined_evidence, series_facts, base_payload, provider,
        provider_error=provider_error, started_at=started_at, retrieval_ms=retrieval_ms,
    )
