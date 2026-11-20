"""Loopback model generation using only verified evidence-bound V2 clauses."""

from http.client import HTTPConnection
import json
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler

from app.core.interpretation_answer import answer_clauses
from app.core.research_evidence import EvidencePackage

MODEL_ALIAS = "hissiyat-qwen3-1.7b"
PROMPT_VERSION = "research_interpretation_v2"
MAX_RESPONSE_BYTES = 65_536
MODEL_TIMEOUT = 150
EXPRESSION_LABELS = {
    "worry": ("endişe ifadesi", "worry wording"), "excitement": ("heyecan ifadesi", "excitement wording"),
    "frustration": ("hayal kırıklığı ifadesi", "frustration wording"), "confidence": ("kendine güven ifadesi", "confidence wording"),
    "curiosity": ("merak ifadesi", "curiosity wording"), "information": ("bilgi ihtiyacı ifadesi", "information need wording"),
    "guidance": ("rehberlik ihtiyacı ifadesi", "guidance need wording"), "support": ("destek ihtiyacı ifadesi", "support need wording"),
    "reported": ("geçmiş eylem anlatımı", "reported past-action wording"), "problem": ("açık sorun ifadesi", "explicit problem wording"),
    "reason": ("belirtilen gerekçe", "stated reason wording"),
}


class InterpretationError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_model(messages, schema, port):
    request = {
        "model": MODEL_ALIAS,
        "messages": messages,
        "response_format": {"type": "json_schema", "json_schema": {"name": "research_interpretation", "schema": schema}},
        "chat_template_kwargs": {"enable_thinking": False},
        "temperature": 0.3, "top_p": 0.8, "top_k": 20, "min_p": 0, "presence_penalty": 0.0,
        "max_tokens": 1000, "seed": 42, "stream": False, "cache_prompt": False,
    }
    transport = build_opener(ProxyHandler({}), NoRedirect())
    started = monotonic()
    try:
        with transport.open(Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                   data=json.dumps(request).encode("utf-8"),
                                   headers={"Content-Type": "application/json"}), timeout=MODEL_TIMEOUT) as response:
            if response.status != 200:
                raise InterpretationError("model_unavailable")
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise InterpretationError("invalid_model_output")
        if monotonic() - started > MODEL_TIMEOUT:
            raise InterpretationError("model_timeout")
        raw = json.loads(body)
        choice = raw["choices"][0]
        if len(raw["choices"]) != 1 or choice["finish_reason"] != "stop" or raw["model"] != MODEL_ALIAS:
            raise InterpretationError("invalid_model_output")
        content = choice["message"]["content"]
        if not isinstance(content, str) or choice["message"].get("tool_calls"):
            raise InterpretationError("invalid_model_output")
        return json.loads(content)
    except InterpretationError:
        raise
    except HTTPError as error:
        with error:
            raise InterpretationError("model_unavailable") from None
    except (TimeoutError, URLError) as error:
        if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
            raise InterpretationError("model_timeout") from None
        raise InterpretationError("model_unavailable") from None
    except OSError:
        raise InterpretationError("model_unavailable") from None
    except (ValueError, KeyError, TypeError, IndexError):
        raise InterpretationError("invalid_model_output") from None


def _generate_answer(package, language, port, clauses):
    # Constrain complete sentences, then verify the actual model output again.
    # Neither user text nor source text is included in this prompt.
    choices = {key: list(clause.choices) for key, clause in clauses.items()}
    schema = {"type": "object", "additionalProperties": False, "required": list(choices),
              "properties": {key: {"type": "string", "enum": options} for key, options in choices.items()}}
    instruction = ("Bir araştırma yanıtı oluştur. Birbirini en doğal biçimde tamamlayan cümleleri seç. "
                   "Her alana yalnızca o alan için sunulan seçeneklerden birini aynen yaz. /no_think" if language == "tr" else
                   "Compose a research paragraph by choosing sentences that read naturally together. "
                   "For each field reproduce exactly one of its supplied options. /no_think")
    selected = request_model([{"role": "system", "content": instruction},
        {"role": "user", "content": json.dumps(choices, ensure_ascii=False)},
        {"role": "assistant", "content": "<think>\n\n</think>\n\n"}], schema, port)
    if not isinstance(selected, dict) or selected.keys() != clauses.keys() or any(
            not isinstance(value, str) for value in selected.values()):
        raise InterpretationError("invalid_model_output")
    if any(selected[key] not in clause.choices for key, clause in clauses.items()):
        raise InterpretationError("unsupported_claim")
    answer = [{"evidence_id": clause.fact.id, "text": selected[key]} for key, clause in clauses.items()]
    findings = {}
    for key, clause in clauses.items():
        if key not in ("answer", "limit"):
            findings.setdefault(clause.fact.id, {"evidence_id": clause.fact.id, "kind": clause.fact.kind,
                                                 "interpretation": selected[key]})
    return {"package_id": package.package_id, "model": MODEL_ALIAS, "prompt_version": PROMPT_VERSION,
        "verification": "evidence_bound_clause_allowlist", "result": {"language": language, "scope": package.scope.model_dump(),
            "status": package.status, "answer": answer, "overview": answer[0], "findings": list(findings.values()),
            "uncertainties": [answer[-1]], "questions": []}}


def has_matching_evidence(package: EvidencePackage) -> bool:
    return package.scope.family != "discussion" or any(
        fact.metric == "sample" and type(fact.values.get("selected")) is int and fact.values["selected"] > 0
        for fact in package.facts)


def require_v2_plan(package: EvidencePackage, language: str):
    if not has_matching_evidence(package):
        raise InterpretationError("no_matching_evidence")
    try:
        clauses = answer_clauses(package, language, EXPRESSION_LABELS)
    except (KeyError, TypeError, ValueError):
        raise InterpretationError("interpretation_not_supported") from None
    if not clauses:
        raise InterpretationError("interpretation_not_supported")
    return clauses


def generate_interpretation(package: EvidencePackage, language: str, port: int):
    if language not in ("en", "tr"):
        raise InterpretationError("invalid_input")
    clauses = require_v2_plan(package, language)
    if HTTPConnection.debuglevel or type(port) is not int or not 1024 <= port <= 65535:
        raise InterpretationError("model_unavailable")
    return _generate_answer(package, language, port, clauses)
