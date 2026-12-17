"""Pluggable Contextual AI Event Analyst with server-side Gemini REST provider."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import hashlib
import json
import re
import ssl
import threading
import time
from typing import Protocol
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
GEMINI_MAX_OUTPUT_TOKENS = 1600
LIST_MODELS_TTL_SECONDS = 30 * 60
MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{2,64}$")
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_FLASH_FALLBACK_CASCADE = (
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
)
RATE_LIMIT_COOLDOWN_SECONDS = 60.0
RATE_LIMIT_BACKOFF_SECONDS = 0.35
MAX_DETAIL_CHARS = 320
MAX_CASCADE_MODELS = 5
EXCLUDED_MODEL_SUBSTRINGS = (
    "omni", "audio", "tts", "image", "live", "video", "robotics",
    "computer-use", "embedding", "aqa", "imagen", "veo", "learnlm", "exp",
)
_VERSION_RE = re.compile(r"gemini-(\d+)(?:\.(\d+))?", re.IGNORECASE)
_DATED_SUFFIX_RE = re.compile(r"(?:-\d{3}|-\d{2}-\d{4}|-\d{4})$")
_KEYLIKE_RE = re.compile(r"AIza[0-9A-Za-z_\-]{10,}|(?i:key)\s*[=:]\s*\S+|x-goog-api-key\S*", re.IGNORECASE)

_CACHE_LOCK = threading.Lock()
# Session-level cache mapping (key_fingerprint, requested_model) -> first working Gemini text model.
_WORKING_MODEL_CACHE: dict[tuple[str, str], str] = {}
# Fast healthy model per API key fingerprint so warm calls skip dead/slow default models immediately.
_LAST_HEALTHY_MODEL_BY_KEY: dict[str, str] = {}
# 30-minute TTL cache mapping key_fingerprint -> (expires_at, ranked_model_names).
_LIST_MODELS_CACHE: dict[str, tuple[float, list[str]]] = {}
# Short 60s per-model cooldown after HTTP 429 so rapid follow-up clicks skip exhausted models immediately.
_MODEL_RATE_LIMIT_UNTIL: dict[tuple[str, str], float] = {}


def _key_fingerprint(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:16]


def clear_gemini_model_cache() -> None:
    with _CACHE_LOCK:
        _WORKING_MODEL_CACHE.clear()
        _LAST_HEALTHY_MODEL_BY_KEY.clear()
        _LIST_MODELS_CACHE.clear()
        _MODEL_RATE_LIMIT_UNTIL.clear()


def get_cached_gemini_model(api_key: SecretStr | None, requested_model: str = DEFAULT_GEMINI_MODEL) -> str | None:
    if api_key is None:
        return None
    fp = _key_fingerprint(api_key.get_secret_value())
    with _CACHE_LOCK:
        return _WORKING_MODEL_CACHE.get((fp, requested_model)) or _LAST_HEALTHY_MODEL_BY_KEY.get(fp)


def filter_and_rank_gemini_models(models_payload: list[dict]) -> list[str]:
    """Filter ListModels entries to standard text generateContent models and rank newest stable Flash before Flash-Lite."""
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
        is_preview = 1 if any(tag in lower for tag in ("preview", "beta", "alpha")) else 0
        is_flash = "flash" in lower
        is_lite = "flash-lite" in lower or "lite" in lower
        family_tier = 0 if is_flash else (1 if "pro" in lower else 2)
        match = _VERSION_RE.search(lower)
        major = int(match.group(1)) if match else 0
        minor = int(match.group(2)) if (match and match.group(2) is not None) else 0
        # Prefer standard non-lite Flash first within the same generation for sharper editorial quality,
        # cascading cleanly to Flash-Lite on rate/quota errors.
        lite_pref = 1 if is_lite else 0
        is_dated = 1 if _DATED_SUFFIX_RE.search(lower) else 0
        return (is_preview, family_tier, -major, -minor, lite_pref, is_dated, lower)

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
    ):
        super().__init__(code)
        self.code = code
        self.status = status
        self.http_status = http_status
        self.detail = detail
        self.tried_models = list(tried_models) if tried_models else []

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
    """True for gemini-2.5+ and gemini-3+ Flash / Flash-Lite models that default to thinking."""
    lower = model.lower()
    if "flash" not in lower:
        return False
    match = _VERSION_RE.search(lower)
    if not match:
        return "latest" in lower
    major = int(match.group(1))
    minor = int(match.group(2)) if match.group(2) is not None else 0
    return major >= 3 or (major == 2 and minor >= 5)


def _is_cascade_error(error: AnalystError) -> bool:
    if error.code in ("gemini_model_not_found", "gemini_rate_limited", "gemini_timeout", "gemini_bad_request"):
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
                raise AnalystError("gemini_rate_limited", 429, http_status=status, detail=detail) from None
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

    def _body(self, system_prompt: str, user_payload: dict, *, thinking: bool) -> dict:
        generation = {
            "responseMimeType": "application/json",
            "temperature": 0.2,
            "maxOutputTokens": GEMINI_MAX_OUTPUT_TOKENS,
        }
        if thinking and _supports_zero_thinking(self.model):
            # Gemini 2.5+/3+ Flash & Flash-Lite models think by default, adding several seconds
            # of hidden latency and consuming output tokens. Setting thinkingBudget=0 keeps calls snappy.
            generation["thinkingConfig"] = {"thinkingBudget": 0}
        sys_text = (system_prompt or "").strip() or "Return valid JSON."
        user_text = json.dumps(user_payload, ensure_ascii=False, allow_nan=False)
        return {
            "systemInstruction": {"parts": [{"text": sys_text}]},
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "generationConfig": generation,
        }

    def _generate(self, system_prompt: str, user_payload: dict, *, thinking: bool) -> bytes:
        endpoint = f"https://{GEMINI_HOST}/v1beta/models/{quote(self.model, safe='')}:generateContent"
        request = Request(
            endpoint,
            data=json.dumps(self._body(system_prompt, user_payload, thinking=thinking), ensure_ascii=False).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        return self._open(request, GEMINI_TIMEOUT_SECONDS)

    def _discover_text_models(self) -> list[str]:
        """Query ListModels (cached 30 min per key fingerprint) and return ranked standard text models."""
        fp = _key_fingerprint(self._secret())
        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _LIST_MODELS_CACHE.get(fp)
            if cached is not None and now < cached[0]:
                return list(cached[1])
        request = Request(f"https://{GEMINI_HOST}/v1beta/models?pageSize=200", headers=self._headers(), method="GET")
        try:
            payload = json.loads(self._open(request, GEMINI_LIST_TIMEOUT_SECONDS).decode("utf-8"))
        except (AnalystError, ValueError, UnicodeError):
            return []
        models = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(models, list):
            return []
        ranked = filter_and_rank_gemini_models(models)
        if ranked:
            with _CACHE_LOCK:
                _LIST_MODELS_CACHE[fp] = (time.monotonic() + LIST_MODELS_TTL_SECONDS, list(ranked))
        return ranked

    def _try_model(self, model_name: str, system_prompt: str, user_payload: dict) -> dict:
        self.model = model_name
        used_thinking = _supports_zero_thinking(model_name)
        try:
            raw = self._generate(system_prompt, user_payload, thinking=used_thinking)
        except AnalystError as error:
            # Unconditionally retry once without thinkingConfig on ANY HTTP 400 when thinkingConfig was sent.
            if error.code == "gemini_bad_request" and used_thinking:
                raw = self._generate(system_prompt, user_payload, thinking=False)
            else:
                raise
        return self._parse(raw)

    def analyze(self, system_prompt: str, user_payload: dict) -> dict:
        fp = _key_fingerprint(self._secret())
        cache_key = (fp, self.requested_model)
        now = time.monotonic()
        with _CACHE_LOCK:
            cached_model = _WORKING_MODEL_CACHE.get(cache_key)
            if not cached_model and self.requested_model in (DEFAULT_GEMINI_MODEL, "auto"):
                cached_model = _LAST_HEALTHY_MODEL_BY_KEY.get(fp)
            cooled_models = {
                m for (kfp, m), until in _MODEL_RATE_LIMIT_UNTIL.items()
                if kfp == fp and now < until
            }

        candidates: list[str] = []
        if cached_model:
            candidates.append(cached_model)
        if self.requested_model.lower() != "auto" and self.requested_model not in candidates:
            candidates.append(self.requested_model)

        discovered = False
        if not candidates or all(m in cooled_models for m in candidates):
            discovered = True
            discovered_list = self._discover_text_models()
            for m in discovered_list[:MAX_CASCADE_MODELS]:
                if m not in candidates:
                    candidates.append(m)
            if not discovered_list:
                for m in DEFAULT_FLASH_FALLBACK_CASCADE:
                    if m not in candidates:
                        candidates.append(m)
            if not candidates:
                candidates.append(DEFAULT_GEMINI_MODEL)

        # Try non-rate-limited models ahead of recently-429'd models.
        if cooled_models and len(candidates) > 1:
            candidates = [m for m in candidates if m not in cooled_models] + [m for m in candidates if m in cooled_models]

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
            attempted.add(candidate)
            try:
                parsed = self._try_model(candidate, system_prompt, user_payload)
                with _CACHE_LOCK:
                    _WORKING_MODEL_CACHE[cache_key] = candidate
                    _LAST_HEALTHY_MODEL_BY_KEY[fp] = candidate
                    _MODEL_RATE_LIMIT_UNTIL.pop((fp, candidate), None)
                return parsed
            except AnalystError as error:
                status_tag = str(error.http_status) if error.http_status is not None else error.code
                tried_models.append(f"{candidate}:{status_tag}")
                last_error = error
                # Evict stale cached model if it hits 503/429/404/timeout/etc.
                with _CACHE_LOCK:
                    if _WORKING_MODEL_CACHE.get(cache_key) == candidate:
                        _WORKING_MODEL_CACHE.pop(cache_key, None)
                    if _LAST_HEALTHY_MODEL_BY_KEY.get(fp) == candidate:
                        _LAST_HEALTHY_MODEL_BY_KEY.pop(fp, None)
                    if error.code == "gemini_rate_limited":
                        _MODEL_RATE_LIMIT_UNTIL[(fp, candidate)] = time.monotonic() + RATE_LIMIT_COOLDOWN_SECONDS
                if _is_cascade_error(error):
                    if not discovered:
                        discovered = True
                        discovered_list = self._discover_text_models()
                        for discovered_name in discovered_list:
                            if discovered_name not in attempted and discovered_name not in candidates:
                                candidates.append(discovered_name)
                        if not discovered_list:
                            for fb_model in DEFAULT_FLASH_FALLBACK_CASCADE:
                                if fb_model not in attempted and fb_model not in candidates:
                                    candidates.append(fb_model)
                    if (
                        error.code == "gemini_rate_limited"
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
        raw_output = provider.analyze(_system_prompt(lang, mode), llm_input)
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
    return {
        **base_payload,
        "ai_status": "abstained" if verified["abstained"] else "verified",
        "provider": provider.name,
        "model": provider.model,
        "model_used": provider.model,
        "ai_error": None,
        "analysis": verified,
        "verification_stats": verified["verification_stats"],
        "timing_ms": _timing_block(started_at, retrieval_ms, llm_ms, verification_ms),
    }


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
