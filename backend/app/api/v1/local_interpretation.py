"""Loopback-only model generation for the most recent server-held evidence."""

import asyncio
import json
from typing import Annotated, Literal
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.api.v1.local_research import LOOPBACK, reply
from app.core.local_interpretation import (MODEL_ALIAS, PROMPT_VERSION, InterpretationError, NoRedirect,
                                           generate_interpretation, require_v2_plan)
from app.core.imported_evidence import CsvSummary, HistoricalInput, PolisCaseInput, csv_evidence, historical_evidence, polis_case_evidence

router = APIRouter()
EvidenceInput = TypeAdapter(Annotated[CsvSummary | HistoricalInput | PolisCaseInput, Field(discriminator="source")])


def model_status(port: int) -> str:
    origin = f"http://127.0.0.1:{port}"
    transport = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with transport.open(f"{origin}/health", timeout=2) as health:
            if health.status != 200:
                return "model_unavailable"
        with transport.open(f"{origin}/v1/models", timeout=2) as response:
            models = json.loads(response.read(16385))
        return "ready" if any(item.get("id") == MODEL_ALIAS for item in models["data"]) else "model_mismatch"
    except (URLError, OSError, ValueError, KeyError, AttributeError, TypeError):
        return "model_unavailable"


@router.get("/local/interpretation/status", include_in_schema=False)
@router.head("/local/interpretation/status", include_in_schema=False)
async def interpretation_status(request: Request):
    headers = request.headers
    if (request.client is None or request.client.host != "127.0.0.1" or request.url.query
            or not LOOPBACK.fullmatch(headers.get("host", "")) or headers.get("x-hissiyat-local-research") != "1"
            or any(name in headers for name in ("origin", "sec-fetch-site", "forwarded", "x-forwarded-for", "x-real-ip"))):
        return reply(404, {"code": "not_found"})
    if request.method == "HEAD":
        return Response(headers={"Cache-Control": "no-store", "X-Hissiyat-Interpretation-Version": PROMPT_VERSION})
    settings = request.app.state.settings
    status = ("model_disabled" if settings.local_interpretation_model_disabled
              else await run_in_threadpool(model_status, settings.local_interpretation_port))
    return reply(200, {"status": status, "prompt_version": PROMPT_VERSION})


@router.post("/local/evidence", include_in_schema=False)
async def prepare_evidence(request: Request):
    headers = request.headers
    if (request.client is None or request.client.host != "127.0.0.1"
            or not LOOPBACK.fullmatch(headers.get("host", ""))
            or headers.get("x-hissiyat-local-research") != "1"
            or any(name in headers for name in ("origin", "sec-fetch-site", "forwarded", "x-forwarded-for", "x-real-ip"))):
        return reply(404, {"code": "not_found"})
    if request.url.query or headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json" or "content-encoding" in headers:
        return reply(400, {"code": "invalid_evidence"})
    try:
        body = bytearray()
        async with asyncio.timeout(5):
            async for chunk in request.stream():
                if len(body) + len(chunk) > 16384:
                    return reply(413, {"code": "too_large"})
                body.extend(chunk)
        submission = EvidenceInput.validate_json(body)
        if isinstance(submission, PolisCaseInput):
            package = await run_in_threadpool(polis_case_evidence)
        elif isinstance(submission, CsvSummary):
            package = await run_in_threadpool(csv_evidence, submission)
        else:
            package = await run_in_threadpool(historical_evidence, submission.question)
    except (ValueError, OSError, ClientDisconnect, TimeoutError):
        return reply(400, {"code": "invalid_evidence"})
    request.app.state.interpretation_evidence = package
    return reply(200, package.model_dump())


class InterpretationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    package_id: str = Field(pattern=r"[0-9a-f]{32}")
    language: Literal["tr", "en"]


@router.post("/local/interpretation", include_in_schema=False)
async def interpret(request: Request):
    headers = request.headers
    if (request.client is None or request.client.host != "127.0.0.1"
            or not LOOPBACK.fullmatch(headers.get("host", ""))
            or headers.get("x-hissiyat-local-research") != "1"
            or any(header in headers for header in ("origin", "sec-fetch-site", "forwarded", "x-forwarded-for", "x-real-ip"))):
        return reply(404, {"code": "not_found"})
    if (request.url.query or headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json"
            or "content-encoding" in headers):
        return reply(400, {"code": "invalid_input"})
    try:
        body = bytearray()
        async with asyncio.timeout(5):
            async for chunk in request.stream():
                if len(body) + len(chunk) > 512:
                    return reply(413, {"code": "too_large"})
                body.extend(chunk)
        submission = InterpretationInput.model_validate_json(body)
    except (ValidationError, ClientDisconnect, TimeoutError):
        return reply(400, {"code": "invalid_input"})
    retained = getattr(request.app.state, "interpretation_evidence", None)
    if retained is None:
        return reply(409, {"code": "evidence_expired"})
    package = retained
    if submission.package_id != package.package_id:
        return reply(409, {"code": "evidence_expired"})
    try:
        require_v2_plan(package, submission.language)
    except InterpretationError as error:
        return reply(422, {"code": error.code})
    if request.app.state.settings.local_interpretation_model_disabled:
        return reply(503, {"code": "model_disabled"})
    if getattr(request.app.state, "text_analysis_busy", False):
        return reply(429, {"code": "busy"})
    request.app.state.text_analysis_busy = True
    try:
        result = await run_in_threadpool(generate_interpretation, package, submission.language,
                                         request.app.state.settings.local_interpretation_port)
        if result.get("prompt_version") != PROMPT_VERSION or result.get("verification") != "evidence_bound_clause_allowlist":
            return reply(422, {"code": "invalid_model_output"})
        return reply(200, {**result, "evidence_package": package.model_dump()})
    except InterpretationError as error:
        status = 504 if error.code == "model_timeout" else 422 if error.code in (
            "unsupported_claim", "invalid_model_output", "interpretation_not_supported", "no_matching_evidence") else 503
        return reply(status, {"code": error.code})
    except Exception:
        return reply(503, {"code": "model_unavailable"})
    finally:
        request.app.state.text_analysis_busy = False
