"""Owner-scoped loopback endpoints for the research workspace."""

import asyncio
from hashlib import sha256
import re
from time import time
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, RootModel, ValidationError
from sqlalchemy.exc import SQLAlchemyError
run_in_threadpool = asyncio.to_thread
from starlette.requests import ClientDisconnect

from app.api.v1.local_interpretation import InterpretationInput
from app.api.v1.local_research import is_local_research_request, reply
from app.core.cross_study import compare_sources, compare_wiki_trends, cross_csv
from app.core.event_analyst import (
    AnalystError, GeminiEventAnalystProvider, explain_run_date, generate_run_brief, get_cached_gemini_model,
)
from app.core.global_attention import build_global_attention_map, extract_geo_map_params_from_run
from app.core.hybrid_nlp import get_nlp_capabilities
from app.core.live_compare import LiveCompareScope, generate_compare_brief, run_live_compare_study
from app.core.live_discourse import (
    collect_live_discourse,
    enrich_discourse_with_semantic_curation,
    generate_discourse_brief,
)
from app.core.monthly_pulse import (
    REGION_CONFIG as PULSE_REGION_CONFIG,
    PulseAnnualBriefInput,
    PulseExplainInput,
    PulseStreamInput,
    TranslateExcerptsInput,
    build_monthly_pulse,
    explain_pulse_topic,
    generate_annual_pulse_brief,
    stream_pulse_discourse,
    translate_excerpts_batch,
)
from app.core.local_interpretation import InterpretationError, MODEL_ALIAS, PROMPT_VERSION, generate_interpretation, require_v2_plan
from app.core.research import ResearchError, run_research
from app.core.research_evidence import EvidencePackage, build_evidence
from app.core.research_insights import analyze_export, prioritize_insights
from app.core.research_robustness import analyze_robustness, model_result, synthesize
from app.core.research_workspace import (
    MAX_DRAFTS, MAX_RESULT_BYTES, MAX_RUNS, WORKSPACE_PROTOCOL, AiBriefInput, CivilPilotClaim, CompareBriefInput,
    CrossScope, DiscourseBriefInput, DiscourseScope, ExplainDateInput, ExploreScope, GeoMapInput, HistoryMetaPatch,
    OfficialScope, PreviewText, SimulationScope, StartDraft, StartRun, TextBriefInput, Unified360Scope, UpdateDraft,
    WikiPreview, WikiTrendsScope, retire_run, timestamp,
)
from app.core.text_lab import TextLabError, TextLabInput, analyze_text_lab, generate_text_lab_brief
from app.core.text_study import CIVIL_PILOT_REFERENCE, MAX_UPLOAD_BODY, TextScope, TextStudyError, analyze_text_study, decode_upload, prepare_text
from app.core.trends_study import TrendsSimulationScope, simulate_trends_study
from app.core.trends_related import RelatedScope
from app.core.unified_study import run_unified_360
from app.core.wiki_pageviews import WikiPageviewScope, resolve_wiki_choices, run_wiki_pageviews, select_wiki_choices
from app.core.series_analysis import analyze_series
from app.core.run_signals import ensure_series_signals
from app.core.series_interpretation import MODEL_REVIEWED, choose_interpretation
from app.core.workspace_history import (
    HISTORY_HEADER, HistoryError, extract_run_language, filter_and_sort_history, history, normalize_meta, owner_hash,
    summarize_run_for_compare, update_history_meta,
)
from app.trends_preview import run_live_trends_graph, run_workspace_top_queries, run_workspace_trends, valid_key

router = APIRouter(prefix="/local/workspace", include_in_schema=False)
IDENTIFIER = re.compile(r"[a-f0-9]{32}")
SESSION_HEADER = "X-Hissiyat-Workspace-Session"
TEXT_OPERATION_SECONDS = 15


def problem(status, code):
    return reply(status, {"code": code})


def access(request, *, create=False, allow_query=False):
    if not is_local_research_request(request) or (not allow_query and request.url.query):
        raise HTTPException(404)
    workspace = request.app.state.research_workspace
    token = request.headers.get(SESSION_HEADER, "")
    session = workspace.lookup(token) if not token or IDENTIFIER.fullmatch(token) else None
    if session is None and create:
        return workspace.create()
    return token, session


async def read_input(request, model, limit=4096):
    if (request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json"
            or request.headers.get("content-encoding") is not None):
        raise ValueError("invalid_input")
    try:
        data = bytearray()
        async with asyncio.timeout(8):
            async for chunk in request.stream():
                if len(data) + len(chunk) > limit:
                    raise ValueError("too_large")
                data.extend(chunk)
        return model.model_validate_json(data)
    except (ValidationError, ClientDisconnect, TimeoutError):
        raise ValueError("invalid_input") from None


def invalid(error):
    code = str(error)
    return problem(413 if code == "too_large" else 400, code if code in {"too_large", "permission_required"} else "invalid_input")


class SaveRun(RootModel[dict[Literal["permission"], Literal[True]]]):
    pass


def history_owner(request):
    return owner_hash(request.headers.get(HISTORY_HEADER, ""))


async def stored(request, operation, run_id=None, run=None):
    state = request.app.state
    owner = history_owner(request)
    if not state.settings.workspace_persistence:
        raise HistoryError("history_disabled")
    if owner is None:
        raise HistoryError("history_owner_required")
    try:
        return await run_in_threadpool(history, getattr(state, "database", None), owner, operation, run_id, run)
    except (SQLAlchemyError, OSError):
        raise HistoryError("history_unavailable") from None


def history_problem(error):
    code = str(error)
    status = (400 if code == "invalid_meta" else 422 if code in {"history_ineligible", "history_size"}
              else 409 if code == "history_limit" else 503)
    return problem(status, code)


def configured_trends_key(request):
    key = request.app.state.settings.google_trends_api_key
    return key if key is not None and valid_key(key.get_secret_value()) else None


def configured_gemini_key(request):
    key = request.app.state.settings.gemini_api_key
    return key if key is not None and valid_key(key.get_secret_value()) else None


def event_analyst_provider(request):
    override = getattr(request.app.state, "event_analyst_provider", None)
    if override is not None:
        return override, None
    key = configured_gemini_key(request)
    if key is None:
        return None, None
    try:
        return GeminiEventAnalystProvider(key, request.app.state.settings.gemini_model), None
    except AnalystError as error:
        return None, error


def official_access(request, scope=None):
    workspace = request.app.state.research_workspace
    if workspace.fixture_transport is not None:
        return "ready"
    if configured_trends_key(request) is None:
        return "trends_not_configured"
    return "ready"


def related_access(request, scope):
    workspace = request.app.state.research_workspace
    approval = workspace.related_approval
    if approval is not None and approval.fixture_transport is not None:
        return "ready"
    if configured_trends_key(request) is None:
        return "trends_not_configured"
    return "ready"


def draft_view(request, draft):
    scope = draft["scope"]
    workspace = request.app.state.research_workspace
    if draft["source"] in {"trends", "wiki_trends"}:
        gate, fixture = official_access(request, scope), workspace.fixture_transport is not None
    elif draft["source"] == "trends_related":
        approval = workspace.related_approval
        gate, fixture = related_access(request, scope), approval is not None and approval.fixture_transport is not None
    else:
        gate, fixture = "ready", False
    fictional = (draft["source"] in {"simulation", "trends_simulation"} or fixture
                 or isinstance(scope, TextScope) and scope.policy == "fictional")
    return {**{key: draft[key] for key in ("id", "source", "version", "expires_at")},
            "scope": scope.model_dump() if scope else None, "access": gate, "fictional": fictional}


class TrendsReview(RootModel[Annotated[OfficialScope | RelatedScope, Field(discriminator="source")]]):
    pass


@router.post("/trends-review")
async def trends_review(request: Request):
    access(request)
    try:
        scope = (await read_input(request, TrendsReview)).root
    except ValueError as error:
        return invalid(error)
    workspace = request.app.state.research_workspace
    configured = configured_trends_key(request) is not None
    if isinstance(scope, RelatedScope):
        approval = workspace.related_approval
        fictional = approval is not None and approval.fixture_transport is not None
        return reply(200, {"access": related_access(request, scope), "credential_configured": configured,
                           "fictional": fictional,
                           "scope_approved": configured or fictional,
                           "summary_reviewed": True})
    fictional = workspace.fixture_transport is not None
    return reply(200, {"access": official_access(request, scope),
                       "fictional": fictional,
                       "credential_configured": configured,
                       "scope_approved": configured or fictional,
                       "summary_reviewed": True})


@router.post("/drafts")
async def new_draft(request: Request):
    # Validate first so malformed requests never allocate session capacity.
    access(request)
    try:
        value = await read_input(request, StartDraft)
    except ValueError as error:
        return invalid(error)
    token, session = access(request, create=True)
    if not session or len(session.drafts) >= MAX_DRAFTS:
        return problem(429, "draft_limit")
    draft_id = uuid4().hex
    draft = {"id": draft_id, "source": value.source, "version": 1, "scope": None, "expires_at": timestamp(session.expires_at)}
    session.drafts[draft_id] = draft
    response = reply(201, draft_view(request, draft))
    response.headers[SESSION_HEADER] = token
    return response


@router.get("/drafts/{draft_id}")
async def read_draft(request: Request, draft_id: str):
    _, session = access(request)
    draft = session.drafts.get(draft_id) if session else None
    return reply(200, draft_view(request, draft)) if draft else problem(404, "not_found")


@router.patch("/drafts/{draft_id}")
async def update_draft(request: Request, draft_id: str):
    token, session = access(request)
    try:
        data = await read_input(request, UpdateDraft)
        if isinstance(data.scope, SimulationScope):
            data.scope.term = data.scope.provider_scope().query
        if isinstance(data.scope, (CrossScope, WikiTrendsScope)) and not data.scope.compatible():
            return problem(422, "cross_scope_mismatch")
    except ValueError as error:
        return invalid(error)
    draft = session.drafts.get(draft_id) if session and access(request)[1] is session else None
    if not draft:
        return problem(404, "not_found")
    if data.version != draft["version"] or data.scope.source != draft["source"]:
        return problem(409, "draft_changed")
    if isinstance(data.scope, TextScope) and data.scope.policy == "civil_pilot":
        pilot = request.app.state.research_workspace.civil_for(token)
        if pilot is None or data.scope.sha256 != pilot.provenance["sample_sha256"]:
            return problem(404, "not_found")
    if draft["scope"] != data.scope:
        draft.update(version=draft["version"] + 1, scope=data.scope)
        draft.pop("text_preview_version", None)
        draft.pop("wiki_preview", None)
        draft.pop("wiki_choices", None)
        draft.pop("wiki_selection", None)
    return reply(200, draft_view(request, draft))


@router.post("/drafts/{draft_id}/wiki-preview")
async def preview_wiki(request: Request, draft_id: str):
    _, session = access(request)
    draft = session.drafts.get(draft_id) if session else None
    if not draft or draft["source"] not in {"wiki_pageviews", "wiki_explore", "wiki_trends"}:
        return problem(404, "not_found")
    try:
        value = await read_input(request, WikiPreview, 256)
    except ValueError as error:
        return invalid(error)
    scope = draft["scope"]
    wiki = scope.wiki if isinstance(scope, (CrossScope, WikiTrendsScope)) else scope
    if not isinstance(wiki, WikiPageviewScope) or value.version != draft["version"]:
        return problem(409, "draft_changed")
    choices = draft.get("wiki_choices")
    if value.selection is not None and choices is None:
        return problem(409, "wiki_preview_required")
    if value.selection is None and choices is not None:
        return reply(200, choices)
    if value.selection is not None and any(run["draft_id"] == draft_id and run["version"] == value.version
                                           for run in session.runs.values()):
        if draft.get("wiki_selection") == value.selection:
            return reply(200, draft["wiki_preview"])
        return problem(409, "draft_changed")
    try:
        if value.selection is not None:
            resolved = select_wiki_choices(choices, value.selection)
        elif request.app.state.settings.workspace_wiki_exact_only:
            resolved = await asyncio.to_thread(resolve_wiki_choices, wiki, search_missing=False)
        else:
            resolved = await asyncio.to_thread(resolve_wiki_choices, wiki)
    except ResearchError as error:
        return problem(error.status, "wiki_provider_unavailable" if error.code == "provider_unavailable" else error.code)
    if access(request)[1] is not session or session.drafts.get(draft_id) is not draft or value.version != draft["version"]:
        return problem(409, "draft_changed")
    if value.selection is None:
        draft["wiki_choices"] = resolved
    if resolved["articles"]:
        draft["wiki_preview"] = {"articles": resolved["articles"], "resolved_at": resolved["resolved_at"]}
        draft["wiki_selection"] = value.selection
    else:
        draft.pop("wiki_preview", None)
        draft.pop("wiki_selection", None)
    return reply(200, resolved)


def civil_descriptor(pilot):
    return {"reference": CIVIL_PILOT_REFERENCE, "review": "B4B-CIVIL-01", "provenance": pilot.provenance}


@router.get("/civil-pilot")
async def read_civil_pilot(request: Request):
    token, session = access(request)
    pilot = request.app.state.research_workspace.civil_for(token) if session else None
    return reply(200, civil_descriptor(pilot)) if pilot else problem(404, "not_found")


@router.post("/civil-pilot")
async def claim_civil_pilot(request: Request):
    token, session = access(request)
    if session is None:
        return problem(404, "not_found")
    try:
        input = await read_input(request, CivilPilotClaim, 256)
    except ValueError as error:
        return invalid(error)
    if access(request)[1] is not session:
        return problem(404, "not_found")
    pilot = request.app.state.research_workspace.claim_civil(token, input.code)
    return reply(200, civil_descriptor(pilot)) if pilot else problem(404, "not_found")


def text_input(scope, encoded, pilot):
    if scope.policy == "civil_pilot":
        if encoded is not None or pilot is None or scope.sha256 != pilot.provenance["sample_sha256"]:
            raise TextStudyError("civil_pilot_unavailable")
        return pilot.data
    if encoded is None:
        raise TextStudyError("file_required")
    return decode_upload(encoded)


@router.post("/drafts/{draft_id}/text-preview")
async def preview_text(request: Request, draft_id: str):
    token, session = access(request)
    draft = session.drafts.get(draft_id) if session else None
    if draft is None or draft["source"] != "text":
        return problem(404, "not_found")
    try:
        value = await read_input(request, PreviewText, MAX_UPLOAD_BODY)
    except ValueError as error:
        return invalid(error)
    scope = draft["scope"]
    if not isinstance(scope, TextScope) or value.version != draft["version"]:
        return problem(409, "draft_changed")
    state = request.app.state
    if getattr(state, "text_analysis_busy", False):
        return problem(429, "busy")
    state.text_analysis_busy = True
    pilot = state.research_workspace.civil_for(token) if scope.policy == "civil_pilot" else None
    try:
        metadata = await bounded_text(state, lambda: prepare_text(scope, text_input(scope, value.text_base64, pilot))[0])
    except TextStudyError as error:
        return problem(422, str(error))
    if (access(request)[1] is not session or session.drafts.get(draft_id) is not draft
            or value.version != draft["version"]):
        return problem(409, "draft_changed")
    draft["text_preview_version"] = value.version
    return reply(200, {"scope": scope.model_dump(), "metadata": metadata,
                       **({"civil": pilot.provenance} if pilot else {})})


async def bounded_text(state, work):
    """Keep the CPU slot while timed-out or cancelled native work unwinds."""
    task = asyncio.create_task(asyncio.to_thread(work))

    def release(worker):
        state.text_analysis_busy = False
        if not worker.cancelled():
            worker.exception()

    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=TEXT_OPERATION_SECONDS)
    except TimeoutError:
        raise TextStudyError("text_timeout") from None
    finally:
        if task.done():
            release(task)
        else:
            task.add_done_callback(release)


async def complete(request, session, run, scope, csv, key, text, pilot, related, wiki_preview):
    workspace = request.app.state.research_workspace
    result = None
    analysis = None
    try:
        if isinstance(scope, ExploreScope):
            def _explore_work():
                res, ev = csv.result_for(scope)
                d = res["data"]
                lbls = [f"{scope.term} ({item['region']})" if len(d["series"]) > 1 else scope.term for item in d["series"]]
                return res, ev, analyze_series([item["points"] for item in d["series"]], "explore_index_points", d["interval"], labels=lbls)

            result, evidence, analysis = await run_in_threadpool(_explore_work)
        elif isinstance(scope, CrossScope):
            def _cross_work():
                pts, ev = cross_csv(scope, csv)
                wk = run_wiki_pageviews(scope.wiki, wiki_preview, include_edits=True)
                return ev, compare_sources(wk, pts)

            evidence, combined = await run_in_threadpool(_cross_work)
            result = {"kind": "wiki_explore", "data": {**combined, "resolved_at": wiki_preview["resolved_at"],
                      "collected_at": timestamp(time())}}
        elif isinstance(scope, WikiTrendsScope):
            def _wiki_trends_work():
                wk = run_wiki_pageviews(scope.wiki, wiki_preview, include_edits=True)
                tr = run_live_trends_graph(
                    [scope.term], scope.geography,
                    scope.wiki.start[:7], scope.wiki.end[:7], key,
                    graph=workspace.fixture_transport, fictional=workspace.fixture_transport is not None,
                )
                return compare_wiki_trends(wk, tr)

            combined = await run_in_threadpool(_wiki_trends_work)
            result = {"kind": "wiki_trends", "data": {**combined, "resolved_at": wiki_preview["resolved_at"],
                      "collected_at": timestamp(time())}}
            evidence = []
        elif isinstance(scope, DiscourseScope):
            nlp_cfg = request.app.state.settings.nlp_engine
            nlp_off = nlp_cfg == "lexical"
            ai_provider, _ = event_analyst_provider(request)
            discourse_data = await run_in_threadpool(
                lambda: enrich_discourse_with_semantic_curation(
                    collect_live_discourse(
                        scope.query,
                        scope.language,
                        list(scope.sources),
                        wiki_title=scope.wiki_title,
                        nlp_engine=scope.nlp_engine,
                        configured_nlp_mode=nlp_cfg,
                        without_model_mode=nlp_off,
                    ),
                    ui_locale=scope.ui_locale or scope.language,
                    provider=ai_provider,
                    max_curated=10,
                    preserve_full_excerpts_when_no_provider=True,
                )
            )
            result = {"kind": "discourse", "data": discourse_data}
            evidence = []
        elif isinstance(scope, Unified360Scope):
            nlp_cfg = request.app.state.settings.nlp_engine
            nlp_off = nlp_cfg == "lexical"
            ai_provider, _ = event_analyst_provider(request)
            unified_data = await run_in_threadpool(
                lambda: run_unified_360(
                    scope,
                    trends_key=key,
                    fixture_transport=workspace.fixture_transport,
                    configured_nlp_mode=nlp_cfg,
                    without_model_mode=nlp_off,
                    provider=ai_provider,
                )
            )
            result = {"kind": "unified_360", "data": unified_data}
            evidence = []
        elif isinstance(scope, TextScope):
            response = await bounded_text(request.app.state, lambda: analyze_text_study(scope, text))
            if pilot is not None:
                response["civil"] = pilot.provenance
                response["fictional"] = pilot.provenance.get("fixture") is True
            result = {"kind": "text", "data": response}
            evidence = []
        elif isinstance(scope, SimulationScope):
            provider_scope = scope.provider_scope()
            def _sim_work():
                resp = run_research(provider_scope, model_directory=request.app.state.settings.local_analysis_model_dir)
                return resp, [build_evidence(provider_scope, resp).model_dump()]

            response, evidence = await run_in_threadpool(_sim_work)
            result = {"kind": "simulation", "data": response}
        elif isinstance(scope, TrendsSimulationScope):
            sim_data = await run_in_threadpool(simulate_trends_study, scope)
            result = {"kind": "trends_simulation", "data": sim_data}
            evidence = []
        elif isinstance(scope, WikiPageviewScope):
            def _wiki_pv_work():
                resp = run_wiki_pageviews(scope, wiki_preview, include_edits=True)
                lns = resp["articles"] if scope.second_title else [resp]
                lbls = [item.get("title", "") for item in lns]
                return resp, analyze_series([item["points"] for item in lns], "pageviews", "daily", labels=lbls)

            response, analysis = await run_in_threadpool(_wiki_pv_work)
            result = {"kind": "wiki_comparison" if scope.second_title else "wiki_pageviews", "data": response}
            evidence = []
        elif isinstance(scope, RelatedScope):
            response = await run_in_threadpool(run_workspace_top_queries, scope, key, related)
            result = {"kind": "trends_related", "data": response}
            evidence = []
        else:
            def _trends_work():
                d = run_live_trends_graph(
                    scope.terms_list(), scope.geography, scope.start, scope.end, key,
                    property=scope.property, category=scope.category,
                    graph=workspace.fixture_transport, fictional=workspace.fixture_transport is not None,
                )
                lbls = [item["term"] for item in d["series"]]
                return d, analyze_series([item["points"] for item in d["series"]], "trends_api_index", d["cadence"], labels=lbls)

            data, analysis = await run_in_threadpool(_trends_work)
            result = {"kind": "trends", "data": data,
                      "profile": "fictional-v1beta-graph" if workspace.fixture_transport is not None else "live-v1beta-graph"}
            evidence = []
        sufficient = (True if isinstance(scope, (TrendsSimulationScope, WikiPageviewScope, CrossScope, WikiTrendsScope, DiscourseScope, Unified360Scope))
                      else any(summary.observed >= 2 for summary in csv.summaries) if isinstance(scope, ExploreScope)
                      else response["status"] == "completed" if isinstance(scope, TextScope)
                      else bool(response["matches"]) if isinstance(scope, RelatedScope)
                      else any(item["summary"]["nonzero"] >= 1 for item in result["data"]["series"]) if isinstance(scope, OfficialScope)
                      else any(item["status"] == "exploratory" for item in evidence))
        outcome = {"status": "completed" if sufficient else "insufficient", "result": result, "evidence": evidence}
        if analysis is not None:
            outcome["analysis"] = {**analysis, "ai_reviewed": MODEL_REVIEWED,
                                   "ai_available": MODEL_REVIEWED and not request.app.state.settings.local_interpretation_model_disabled}
    except TextStudyError as error:
        outcome = {"status": "failed", "code": str(error)}
    except ResearchError as error:
        code = ("wiki_provider_unavailable" if error.code == "provider_unavailable"
                and isinstance(scope, (WikiPageviewScope, CrossScope)) else error.code)
        outcome = {"status": "failed", "code": code}
    except ValueError:
        outcome = {"status": "failed", "code": "csv_scope_mismatch" if isinstance(scope, (ExploreScope, CrossScope)) else "invalid_response"}
    except Exception:
        outcome = {"status": "failed", "code": "provider_unavailable"
                   if result is None and isinstance(scope, (OfficialScope, RelatedScope, WikiTrendsScope)) else "invalid_response"}
    finally:
        if isinstance(scope, SimulationScope):
            request.app.state.text_analysis_busy = False
    if session.runs.get(run["id"]) is run and run["status"] == "running":
        final = {**run, **outcome}
        session.runs[run["id"]] = final
        if session.completed_bytes() > MAX_RESULT_BYTES:
            session.runs[run["id"]] = {**run, "status": "failed", "code": "result_limit"}


@router.post("/runs")
async def start_run(request: Request):
    token, session = access(request)
    if session is None:
        return problem(404, "not_found")
    try:
        value = await read_input(request, StartRun, MAX_UPLOAD_BODY)
    except ValueError as error:
        return invalid(error)
    if access(request)[1] is not session:
        return problem(404, "not_found")
    draft = session.drafts.get(value.draft_id)
    if not draft:
        return problem(404, "not_found")
    if draft["version"] != value.version or draft["scope"] is None:
        return problem(409, "draft_changed")
    scope = draft["scope"]
    wiki_preview = draft.get("wiki_preview")
    if isinstance(scope, (CrossScope, WikiTrendsScope)) and (not wiki_preview or value.mapping_confirmed is not True):
        return problem(409, "cross_mapping_required")
    if not isinstance(scope, (CrossScope, WikiTrendsScope)) and value.mapping_confirmed is not None:
        return problem(400, "invalid_input")
    if isinstance(scope, WikiPageviewScope) and not wiki_preview:
        return problem(409, "wiki_preview_required")
    text = None
    pilot = None
    if isinstance(scope, TextScope):
        if scope.policy != "civil_pilot" and value.text_base64 is None:
            return problem(400, "file_required")
        if draft.get("text_preview_version") != value.version:
            return problem(409, "text_preview_required")
        try:
            if scope.policy == "civil_pilot":
                pilot = request.app.state.research_workspace.civil_for(token)
            text = text_input(scope, value.text_base64, pilot)
        except TextStudyError as error:
            return problem(422, str(error))
        if sha256(text).hexdigest() != scope.sha256:
            return problem(422, "text_file_changed")
    elif value.text_base64 is not None:
        return problem(400, "invalid_input")
    if isinstance(scope, (ExploreScope, CrossScope)):
        csv_scope = scope.explore if isinstance(scope, CrossScope) else scope
        if value.csv is None:
            return problem(400, "file_required")
        if any(summary.sha256 != csv_scope.sha256 for summary in value.csv.summaries):
            return problem(422, "csv_file_changed")
        if ([line.region for line in value.csv.series] != csv_scope.regions or
                any(summary.url != csv_scope.url for summary in value.csv.summaries)):
            return problem(422, "csv_scope_mismatch")
        if isinstance(scope, CrossScope):
            try:
                cross_csv(scope, value.csv)
            except ResearchError as error:
                return problem(error.status, error.code)
            except ValueError:
                return problem(422, "csv_scope_mismatch")
    elif value.csv is not None:
        return problem(400, "invalid_input")
    # A draft revision is a single execution intent. Nothing yields between
    # deduplication, permit consumption and recording the new run.
    existing = next((item for item in session.runs.values()
                     if item["draft_id"] == draft["id"] and item["version"] == value.version), None)
    if existing:
        return reply(200, existing)
    if len(session.runs) >= MAX_RUNS:
        return problem(429, "result_limit")
    if session.tasks:
        return problem(429, "busy")
    if isinstance(scope, (SimulationScope, TextScope)) and getattr(request.app.state, "text_analysis_busy", False):
        return problem(429, "busy")
    key = None
    related = None
    expires_at = session.expires_at
    workspace = request.app.state.research_workspace
    if isinstance(scope, (OfficialScope, WikiTrendsScope)):
        gate = official_access(request, scope if isinstance(scope, OfficialScope) else None)
        if gate != "ready":
            return problem(403, gate)
        from pydantic import SecretStr
        key = configured_trends_key(request) or SecretStr("fixture-key")
    elif isinstance(scope, RelatedScope):
        gate = related_access(request, scope)
        if gate != "ready":
            return problem(403, gate)
        from pydantic import SecretStr
        key = configured_trends_key(request) or SecretStr("fixture-key")
        related = workspace.related_approval
    elif isinstance(scope, Unified360Scope):
        key = configured_trends_key(request)
    run_id = uuid4().hex
    run = {"id": run_id, "draft_id": draft["id"], "version": value.version,
           "source": draft["source"], "scope": scope.model_dump(),
           "permission": "fictional_local" if isinstance(scope, TrendsSimulationScope) else "owner_confirmed", "status": "running",
           "created_at": timestamp(time()), "expires_at": timestamp(expires_at)}
    if isinstance(scope, (OfficialScope, RelatedScope, TrendsSimulationScope, WikiTrendsScope, Unified360Scope)):
        run["fictional"] = (isinstance(scope, TrendsSimulationScope) or
                            isinstance(scope, (OfficialScope, WikiTrendsScope, Unified360Scope)) and workspace.fixture_transport is not None or
                            related is not None and related.fixture_transport is not None)
    session.runs[run_id] = run
    if expires_at < session.expires_at:
        asyncio.get_running_loop().call_later(max(0, expires_at - time()), workspace.expire_run, token, run_id)
    if isinstance(scope, (SimulationScope, TextScope)):
        request.app.state.text_analysis_busy = True
    workspace.launch(session, complete(request, session, run, scope, value.csv, key, text, pilot, related, wiki_preview))
    return reply(202, run)


@router.post("/runs/unified-360")
async def start_unified_360_run(request: Request):
    """Single-call flagship Unified 360° Topic Study endpoint with strict wall-clock deadline."""
    access(request)
    try:
        scope = await read_input(request, Unified360Scope, 4096)
    except ValueError as error:
        return invalid(error)
    token, session = access(request, create=True)
    if session is None or len(session.runs) >= MAX_RUNS:
        return problem(429, "result_limit")
    workspace = request.app.state.research_workspace
    key = configured_trends_key(request)
    try:
        nlp_cfg = request.app.state.settings.nlp_engine
        nlp_off = nlp_cfg == "lexical"
        ai_provider, _ = event_analyst_provider(request)
        data = await asyncio.wait_for(
            run_in_threadpool(
                lambda: run_unified_360(
                    scope,
                    trends_key=key,
                    fixture_transport=workspace.fixture_transport,
                    configured_nlp_mode=nlp_cfg,
                    without_model_mode=nlp_off,
                    provider=ai_provider,
                )
            ),
            timeout=50.0,
        )
    except TimeoutError:
        return problem(504, "upstream_timeout")
    if workspace.lookup(token) is not session:
        return problem(409, "session_expired")
    run_id = uuid4().hex
    run = {
        "id": run_id,
        "draft_id": uuid4().hex,
        "version": 1,
        "source": "unified_360",
        "scope": scope.model_dump(),
        "permission": "owner_confirmed",
        "status": "completed",
        "created_at": timestamp(time()),
        "expires_at": timestamp(session.expires_at),
        "result": {"kind": "unified_360", "data": data},
        "evidence": [],
    }
    if workspace.fixture_transport is not None:
        run["fictional"] = True
    enriched = await run_in_threadpool(ensure_series_signals, run)
    session.runs[run_id] = enriched
    total_bytes = await run_in_threadpool(session.completed_bytes)
    if total_bytes > MAX_RESULT_BYTES:
        session.runs.pop(run_id, None)
        return problem(429, "result_limit")
    response = reply(201, enriched)
    response.headers[SESSION_HEADER] = token
    return response


TEXT_LAB_MAX_BODY = 7_300_000


@router.post("/runs/text-lab")
async def start_text_lab_run(request: Request):
    """Single-call Text & Article Pattern Lab endpoint (<= 5 MB upload / 150k chars, off event loop)."""
    access(request)
    try:
        payload = await read_input(request, TextLabInput, TEXT_LAB_MAX_BODY)
    except ValueError as error:
        return invalid(error)
    token, session = access(request, create=True)
    if session is None or len(session.runs) >= MAX_RUNS:
        return problem(429, "result_limit")
    workspace = request.app.state.research_workspace
    nlp_cfg = request.app.state.settings.nlp_engine
    nlp_off = nlp_cfg == "lexical"
    try:
        data = await asyncio.wait_for(
            run_in_threadpool(
                lambda: analyze_text_lab(
                    payload,
                    configured_nlp_mode=nlp_cfg,
                    without_model_mode=nlp_off,
                )
            ),
            timeout=50.0,
        )
    except TimeoutError:
        return problem(504, "upstream_timeout")
    except TextLabError as error:
        return problem(error.status, error.code)
    if workspace.lookup(token) is not session:
        return problem(409, "session_expired")
    run_id = uuid4().hex
    # Strictly privacy-safe scope: NEVER retain raw text or uploaded file bytes!
    safe_scope = {
        "source": "text_lab",
        "title": data["title"],
        "language": data["language"],
        "segmentation": data["segmentation"],
        "input_mode": data["input_mode"],
        "csv_column": data["csv_column"],
        "nlp_engine": data["nlp_engine"],
    }
    run = {
        "id": run_id,
        "draft_id": uuid4().hex,
        "version": 1,
        "source": "text_lab",
        "scope": safe_scope,
        "permission": "owner_confirmed",
        "status": "completed",
        "created_at": timestamp(time()),
        "expires_at": timestamp(session.expires_at),
        "result": {"kind": "text_lab", "data": data},
        "evidence": [],
    }
    session.runs[run_id] = run
    total_bytes = await run_in_threadpool(session.completed_bytes)
    if total_bytes > MAX_RESULT_BYTES:
        session.runs.pop(run_id, None)
        return problem(429, "result_limit")
    response = reply(201, run)
    response.headers[SESSION_HEADER] = token
    return response


@router.post("/runs/compare-live")
async def start_compare_live_run(request: Request):
    """Single-call Live Multi-Topic Comparison (2 to 4 topics) with child 360° registration."""
    access(request)
    try:
        scope = await read_input(request, LiveCompareScope, 8192)
    except ValueError as error:
        return invalid(error)
    token, session = access(request, create=True)
    if session is None or len(session.runs) >= MAX_RUNS:
        return problem(429, "result_limit")
    workspace = request.app.state.research_workspace
    trends_key = configured_trends_key(request)
    nlp_cfg = request.app.state.settings.nlp_engine
    nlp_off = nlp_cfg == "lexical"
    gpu_active = (not nlp_off) and scope.nlp_engine != "lexical" and (nlp_cfg in ("hybrid_gpu", "auto") or scope.nlp_engine == "hybrid_gpu")
    outer_timeout = 115.0 if gpu_active else 50.0
    ai_provider, _ = event_analyst_provider(request)
    try:
        data = await asyncio.wait_for(
            run_in_threadpool(
                lambda: run_live_compare_study(
                    scope,
                    trends_key=trends_key,
                    fixture_transport=workspace.fixture_transport,
                    configured_nlp_mode=nlp_cfg,
                    without_model_mode=nlp_off,
                    provider=ai_provider,
                )
            ),
            timeout=outer_timeout,
        )
    except TimeoutError:
        return problem(504, "upstream_timeout")
    if workspace.lookup(token) is not session:
        return problem(409, "session_expired")

    now_iso = timestamp(time())
    exp_iso = timestamp(session.expires_at)

    # Register all 2–4 child 360° runs in the session so users can open any topic's full 360° view in 1 click!
    child_studies = data.pop("_child_studies", None)
    if not isinstance(child_studies, list) or len(child_studies) < 2:
        child_studies = [data.get("side_a"), data.get("side_b")]
    child_scopes = scope.child_scopes()
    sides = data.get("sides") if isinstance(data.get("sides"), list) else []
    child_ids: list[str] = []
    child_run_ids_map: dict[str, str | None] = {}

    for idx, child_scope in enumerate(child_scopes):
        slot = sides[idx]["slot"] if idx < len(sides) and isinstance(sides[idx], dict) else ("A", "B", "C", "D")[idx]
        study_data = child_studies[idx] if idx < len(child_studies) and isinstance(child_studies[idx], dict) else None
        if study_data is None or len(session.runs) + 1 >= MAX_RUNS:
            child_ids.append("")
            child_run_ids_map[slot] = None
            if idx < len(sides) and isinstance(sides[idx], dict):
                sides[idx]["child_run_id"] = None
            continue
        cid = uuid4().hex
        child_run = {
            "id": cid,
            "draft_id": uuid4().hex,
            "version": 1,
            "source": "unified_360",
            "scope": child_scope.model_dump(),
            "permission": "owner_confirmed",
            "status": "completed",
            "created_at": now_iso,
            "expires_at": exp_iso,
            "result": {"kind": "unified_360", "data": study_data},
            "evidence": [],
        }
        if workspace.fixture_transport is not None:
            child_run["fictional"] = True
        session.runs[cid] = await run_in_threadpool(ensure_series_signals, child_run)
        child_ids.append(cid)
        child_run_ids_map[slot] = cid
        if idx < len(sides) and isinstance(sides[idx], dict):
            sides[idx]["child_run_id"] = cid

    data["child_run_ids"] = child_run_ids_map
    data["run_id_a"] = child_ids[0] if len(child_ids) > 0 and child_ids[0] else None
    data["run_id_b"] = child_ids[1] if len(child_ids) > 1 and child_ids[1] else None

    run_id = uuid4().hex
    run = {
        "id": run_id,
        "draft_id": uuid4().hex,
        "version": 1,
        "source": "compare_live",
        "scope": scope.model_dump(),
        "permission": "owner_confirmed",
        "status": "completed",
        "created_at": now_iso,
        "expires_at": exp_iso,
        "result": {"kind": "compare_live", "data": data},
        "evidence": [],
    }
    if workspace.fixture_transport is not None:
        run["fictional"] = True
    session.runs[run_id] = run
    total_bytes = await run_in_threadpool(session.completed_bytes)
    if total_bytes > MAX_RESULT_BYTES:
        # Try freeing child runs first before rejecting on session byte cap.
        for cid in child_ids:
            if cid:
                session.runs.pop(cid, None)
        for side in sides:
            if isinstance(side, dict):
                side["child_run_id"] = None
        data["child_run_ids"] = {slot: None for slot in child_run_ids_map}
        data["run_id_a"] = None
        data["run_id_b"] = None
        if await run_in_threadpool(session.completed_bytes) > MAX_RESULT_BYTES:
            session.runs.pop(run_id, None)
            return problem(429, "result_limit")
    response = reply(201, run)
    response.headers[SESSION_HEADER] = token
    return response


def run_title(run):
    scope = run["scope"]
    if run["source"] == "compare_live":
        if scope.get("question"):
            return scope["question"]
        topics = scope.get("topics")
        if isinstance(topics, list) and len(topics) >= 2:
            return " vs. ".join(str(t) for t in topics)
        return f"{scope['topic_a']} vs. {scope['topic_b']}"
    if run["source"] == "unified_360":
        return scope.get("question") or scope["topic"]
    if run["source"] == "text_lab":
        result_data = (run.get("result") or {}).get("data") or {}
        return scope.get("title") or result_data.get("title") or "Text Lab"
    if run["source"] == "trends_simulation":
        return scope["terms"][0] if scope["terms"] else scope["day"]
    if scope.get("question"):
        return scope["question"]
    result = (run.get("result") or {}).get("data", {})
    if run["source"] == "wiki_explore":
        return f"{result.get('wiki', {}).get('title', scope['wiki']['title'])} / {scope['explore']['term']}"
    if run["source"] == "wiki_trends":
        return f"{result.get('wiki', {}).get('title', scope['wiki']['title'])} / {scope['term']}"
    if run["source"] == "trends":
        if scope.get("second_term"):
            return f"{scope['term']} / {scope['second_term']}"
        return scope["term"]
    if run["source"] == "wiki_pageviews":
        if scope.get("second_title"):
            titles = [article["title"] for article in result.get("articles", ())]
            return " / ".join(titles or [scope["title"], scope["second_title"]])
        return result.get("title", scope["title"])
    if run["source"] == "discourse":
        return scope["query"]
    return scope.get("term", scope.get("title"))


def _history_item(run: dict) -> dict:
    item = {key: run[key] for key in ("id", "source", "status", "created_at", "expires_at")}
    if "saved_at" in run:
        item["saved_at"] = run["saved_at"]
    if "fictional" in run:
        item["fictional"] = run["fictional"]
    item["term"] = run_title(run)
    item["meta"] = normalize_meta(run.get("meta"))
    item["language"] = extract_run_language(run)
    if run.get("status") == "completed" and run.get("result"):
        item["compare_summary"] = summarize_run_for_compare(run)
    return item


@router.get("/history")
async def list_history_runs(request: Request):
    access(request, allow_query=True)
    allowed_params = {"q", "kind", "language", "pinned_only"}
    params = request.query_params
    if any(key not in allowed_params for key in params.keys()):
        return problem(400, "invalid_input")
    q = params.get("q")
    kind = params.get("kind")
    language = params.get("language")
    pinned_raw = (params.get("pinned_only") or "").strip().lower()
    if q is not None and len(q) > 120:
        return problem(400, "invalid_input")
    if kind is not None and len(kind) > 32:
        return problem(400, "invalid_input")
    if language not in (None, "", "all", "tr", "en"):
        return problem(400, "invalid_input")
    if pinned_raw not in ("", "0", "1", "true", "false"):
        return problem(400, "invalid_input")
    pinned_only = pinned_raw in ("1", "true")
    persistence_enabled = bool(request.app.state.settings.workspace_persistence)
    if not persistence_enabled or history_owner(request) is None:
        return reply(200, {"runs": [], "total": 0, "durable_history_configured": persistence_enabled})
    try:
        durable = await stored(request, "list")
    except HistoryError as error:
        return history_problem(error)
    filtered = filter_and_sort_history(
        durable,
        q=q,
        kind=None if kind in (None, "", "all") else kind,
        language=None if language in (None, "", "all") else language,
        pinned_only=pinned_only,
    )
    return reply(200, {
        "runs": [_history_item(run) for run in filtered],
        "total": len(durable),
        "durable_history_configured": True,
    })


@router.patch("/history/{run_id}")
async def patch_history_run(request: Request, run_id: str):
    access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    try:
        payload = await read_input(request, HistoryMetaPatch, 4096)
    except ValueError as error:
        return invalid(error)
    patch = {key: getattr(payload, key) for key in payload.model_fields_set}
    if not patch:
        return problem(400, "invalid_input")
    state = request.app.state
    owner = history_owner(request)
    if not state.settings.workspace_persistence:
        return history_problem(HistoryError("history_disabled"))
    if owner is None:
        return history_problem(HistoryError("history_owner_required"))
    try:
        updated = await run_in_threadpool(update_history_meta, getattr(state, "database", None), owner, run_id, patch)
    except HistoryError as error:
        return history_problem(error)
    except (SQLAlchemyError, OSError):
        return history_problem(HistoryError("history_unavailable"))
    if updated is None:
        return problem(404, "not_found")
    return reply(200, _history_item(updated))


@router.delete("/history/{run_id}")
async def delete_history_run(request: Request, run_id: str):
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    run = session.runs.get(run_id) if session else None
    if run and run["status"] == "running":
        return problem(409, "busy")
    try:
        removed = await stored(request, "delete", run_id)
    except HistoryError as error:
        return history_problem(error)
    if not removed:
        return problem(404, "not_found")
    if run and run_id in session.runs:
        retire_run(session, run_id)
    return reply(200, {"deleted": True, "id": run_id})


@router.get("/runs")
async def list_runs(request: Request):
    _, session = access(request)
    records = list(reversed(session.runs.values())) if session else []
    history_error = None
    if history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            durable = await stored(request, "list")
            by_id = {run["id"]: run for run in records}
            by_id.update((run["id"], run) for run in durable)
            records = sorted(by_id.values(), key=lambda run: run["created_at"], reverse=True)
        except HistoryError as error:
            history_error = str(error)
    return reply(200, {**({"history_error": history_error} if history_error else {}), "runs": [{key: run[key] for key in (
        "id", "source", "status", "created_at", "expires_at") } |
        ({"saved_at": run["saved_at"]} if "saved_at" in run else {}) |
        ({"fictional": run["fictional"]} if "fictional" in run else {}) |
        ({"meta": normalize_meta(run["meta"])} if "meta" in run else {}) |
        {"term": run_title(run)} for run in records]})


@router.get("/runs/{run_id}")
async def read_run(request: Request, run_id: str):
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    run = session.runs.get(run_id) if session else None
    if history_owner(request) and request.app.state.settings.workspace_persistence and (run is None or run["status"] == "completed"):
        try:
            saved = await stored(request, "read", run_id)
            if saved:
                return reply(200, await run_in_threadpool(ensure_series_signals, saved))
        except HistoryError as error:
            if run:
                enriched = await run_in_threadpool(ensure_series_signals, run)
                return reply(200, {**enriched, "history_error": str(error)})
            return history_problem(error)
    return reply(200, await run_in_threadpool(ensure_series_signals, run)) if run else problem(404, "not_found")


@router.post("/runs/{run_id}/save")
async def save_run(request: Request, run_id: str):
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    try:
        if (await read_input(request, SaveRun, 128)).root != {"permission": True}:
            return problem(400, "permission_required")
    except ValueError as error:
        return invalid(error)
    run = session.runs.get(run_id) if session and access(request)[1] is session else None
    try:
        saved = await stored(request, "save" if run else "read", run_id, run)
    except HistoryError as error:
        return history_problem(error)
    return reply(200, await run_in_threadpool(ensure_series_signals, saved)) if saved else problem(404, "not_found")


@router.post("/runs/{run_id}/cancel")
async def cancel_run(request: Request, run_id: str):
    _, session = access(request)
    run = session.runs.get(run_id) if session else None
    if run is None:
        return problem(404, "not_found")
    if run["status"] != "running":
        return problem(409, "run_finished")
    # A started remote request may finish. Its result is discarded and its
    # single-use authorization stays consumed.
    run["status"] = "cancelled"
    return reply(200, run)


@router.delete("/runs/{run_id}")
async def delete_run(request: Request, run_id: str):
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    run = session.runs.get(run_id) if session else None
    if run and run["status"] == "running":
        return problem(409, "busy")
    removed = False
    if history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            removed = await stored(request, "delete", run_id)
        except HistoryError as error:
            return history_problem(error)
    if not removed and not run:
        return problem(404, "not_found")
    if run and run_id in session.runs:
        retire_run(session, run_id)
    return reply(200, {"deleted": True})


@router.post("/runs/{run_id}/interpretation")
async def interpret_run(request: Request, run_id: str):
    _, session = access(request)
    settings = request.app.state.settings
    if settings.local_interpretation != "1":
        return problem(404, "not_found")
    try:
        selection = await read_input(request, InterpretationInput, 512)
    except ValueError as error:
        return invalid(error)
    run = session.runs.get(run_id) if session and access(request)[1] is session else None
    if not run:
        return problem(404, "not_found")
    if run["source"] not in {"explore", "simulation"}:
        return problem(422, "interpretation_not_supported")
    stored = next((item for item in run.get("evidence", ()) if item["package_id"] == selection.package_id), None)
    if stored is None:
        return problem(409, "evidence_expired")
    return await interpret_package(request, EvidencePackage.model_validate(stored), selection.language,
                                   lambda: access(request)[1] is session and session.runs.get(run_id) is run)


@router.post("/runs/{run_id}/series-interpretation")
async def interpret_series(request: Request, run_id: str):
    _, session = access(request)
    state = request.app.state
    if state.settings.local_interpretation != "1":
        return problem(404, "not_found")
    run = session.runs.get(run_id) if session else None
    if not run:
        return problem(404, "not_found")
    report = run.get("analysis")
    if not report:
        return problem(422, "interpretation_not_supported")
    if not MODEL_REVIEWED or state.settings.local_interpretation_model_disabled:
        return problem(503, "model_disabled")
    previous = run.get("series_interpretation")
    if previous:
        return reply(200, previous)
    if getattr(state, "text_analysis_busy", False):
        return problem(429, "busy")
    state.text_analysis_busy = True
    try:
        decision = await asyncio.to_thread(choose_interpretation, report, state.settings.local_interpretation_port)
        if access(request)[1] is not session or session.runs.get(run_id) is not run:
            return problem(409, "evidence_expired")
        result = {"run_id": run_id, "model": MODEL_ALIAS, **decision}
        run["series_interpretation"] = result
        if session.completed_bytes() > MAX_RESULT_BYTES:
            run.pop("series_interpretation")
            return problem(429, "result_limit")
        return reply(200, result)
    except InterpretationError as error:
        status = 422 if error.code in {"unsupported_claim", "invalid_model_output", "no_matching_evidence"} else 503
        return problem(504 if error.code == "model_timeout" else status, error.code)
    finally:
        state.text_analysis_busy = False


def insight_evidence(run, package_id, analyze=analyze_export):
    if run is None:
        return None, problem(404, "not_found")
    if run["source"] != "explore":
        return run, problem(422, "interpretation_not_supported")
    stored = next((item for item in run.get("evidence", ()) if item["package_id"] == package_id), None)
    if stored is None:
        return run, problem(409, "evidence_expired")
    try:
        return run, analyze(run, EvidencePackage.model_validate(stored))
    except InterpretationError as error:
        return run, problem(409, error.code)


async def read_series_diagnostics(request, run_id, package_id, analyze, cache_name, response_key):
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id) or not IDENTIFIER.fullmatch(package_id):
        return problem(404, "not_found")
    run = session.runs.get(run_id) if session else None
    if run is None and history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            run = await stored(request, "read", run_id)
        except HistoryError as error:
            return history_problem(error)
    _, report = await run_in_threadpool(insight_evidence, run, package_id, analyze)
    if not isinstance(report, dict):
        return report
    cached = getattr(session, cache_name).get(run_id, {}).get(package_id) if session else None
    return reply(200, {**report, response_key: cached})


@router.get("/runs/{run_id}/insights/{package_id}")
async def read_insights(request: Request, run_id: str, package_id: str):
    return await read_series_diagnostics(request, run_id, package_id, analyze_export, "insight_priorities", "priorities")


@router.post("/runs/{run_id}/insights/{package_id}/interpretation")
async def interpret_insights(request: Request, run_id: str, package_id: str):
    _, session = access(request)
    settings = request.app.state.settings
    if settings.local_interpretation != "1":
        return problem(404, "not_found")
    try:
        selection = await read_input(request, InterpretationInput, 512)
    except ValueError as error:
        return invalid(error)
    if selection.package_id != package_id or access(request)[1] is not session:
        return problem(409, "evidence_expired")
    run, report = insight_evidence(session.runs.get(run_id) if session else None, package_id)
    if not isinstance(report, dict):
        return report
    priorities = session.insight_priorities.get(run_id, {}).get(package_id)
    if priorities:
        return reply(200, {key: report[key] for key in ("version", "run_id", "package_id")}
                     | {"priorities": priorities, "model": MODEL_ALIAS, "language": selection.language})
    if len(report["candidates"]) < 2:
        return problem(422, "no_matching_evidence")
    if settings.local_interpretation_model_disabled:
        return problem(503, "model_disabled")
    if getattr(request.app.state, "text_analysis_busy", False):
        return problem(429, "busy")
    request.app.state.text_analysis_busy = True
    try:
        result = await asyncio.to_thread(prioritize_insights, report, selection.language, settings.local_interpretation_port)
        if access(request)[1] is not session or session.runs.get(run_id) is not run:
            return problem(409, "evidence_expired")
        saved = session.insight_priorities.setdefault(run_id, {})
        saved[package_id] = result["priorities"]
        if session.completed_bytes() > MAX_RESULT_BYTES:
            saved.pop(package_id)
            if not saved:
                session.insight_priorities.pop(run_id)
            return problem(429, "result_limit")
        return reply(200, result)
    except InterpretationError as error:
        status = 422 if error.code in {"unsupported_claim", "invalid_model_output"} else 503
        return problem(504 if error.code == "model_timeout" else status, error.code)
    finally:
        request.app.state.text_analysis_busy = False


@router.get("/runs/{run_id}/insights/{package_id}/robustness")
async def read_robustness(request: Request, run_id: str, package_id: str):
    return await read_series_diagnostics(request, run_id, package_id, analyze_robustness, "robustness_plans", "plan")


@router.post("/runs/{run_id}/insights/{package_id}/robustness/interpretation")
async def interpret_robustness(request: Request, run_id: str, package_id: str):
    _, session = access(request)
    settings = request.app.state.settings
    if settings.local_interpretation != "1":
        return problem(404, "not_found")
    try:
        selection = await read_input(request, InterpretationInput, 512)
    except ValueError as error:
        return invalid(error)
    if selection.package_id != package_id or access(request)[1] is not session:
        return problem(409, "evidence_expired")
    run, report = insight_evidence(session.runs.get(run_id) if session else None, package_id, analyze_robustness)
    if not isinstance(report, dict):
        return report
    previous = session.robustness_plans.get(run_id, {}).get(package_id)
    if previous:
        return reply(200, model_result(report, previous))
    if len(report["allowed"]) < 2 or report["status"] == "insufficient":
        return problem(422, "no_matching_evidence")
    if settings.local_interpretation_model_disabled:
        return problem(503, "model_disabled")
    if getattr(request.app.state, "text_analysis_busy", False):
        return problem(429, "busy")
    request.app.state.text_analysis_busy = True
    try:
        plan = await asyncio.to_thread(synthesize, report, settings.local_interpretation_port)
        if access(request)[1] is not session or session.runs.get(run_id) is not run:
            return problem(409, "evidence_expired")
        saved = session.robustness_plans.setdefault(run_id, {})
        saved[package_id] = plan
        if session.completed_bytes() > MAX_RESULT_BYTES:
            saved.pop(package_id)
            if not saved:
                session.robustness_plans.pop(run_id)
            return problem(429, "result_limit")
        return reply(200, model_result(report, plan))
    except InterpretationError as error:
        status = 422 if error.code in {"unsupported_claim", "invalid_model_output"} else 503
        return problem(504 if error.code == "model_timeout" else status, error.code)
    finally:
        request.app.state.text_analysis_busy = False


TIME_SERIES_SOURCES = frozenset({"wiki_pageviews", "trends", "explore", "wiki_explore", "wiki_trends", "unified_360"})


async def load_run_for_analyst(request: Request, session, run_id: str):
    if not IDENTIFIER.fullmatch(run_id):
        return None, problem(404, "not_found")
    run = session.runs.get(run_id) if session else None
    if run is None and history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            run = await stored(request, "read", run_id)
        except HistoryError as error:
            return None, history_problem(error)
    if run is None:
        return None, problem(404, "not_found")
    if run.get("status") != "completed" or run.get("source") not in TIME_SERIES_SOURCES or not run.get("result"):
        return None, problem(422, "interpretation_not_supported")
    return await run_in_threadpool(ensure_series_signals, run), None


@router.post("/runs/{run_id}/explain-date")
async def explain_date(request: Request, run_id: str):
    _, session = access(request)
    try:
        payload = await read_input(request, ExplainDateInput, 1024)
    except ValueError as error:
        return invalid(error)
    run, err = await load_run_for_analyst(request, session, run_id)
    if err is not None:
        return err
    provider, provider_error = event_analyst_provider(request)
    cache_key = ("date", payload.date, payload.language, payload.series_label or "", provider.model if provider else "no_key")
    if session is not None and provider_error is None:
        cached = session.event_analyses.get(run_id, {}).get(cache_key)
        if cached is not None:
            return reply(200, {**cached, "cached": True})
    try:
        kwargs = {"series_label": payload.series_label, "provider": provider}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: explain_run_date(run, payload.date, payload.language, **kwargs)),
            timeout=44.0,
        )
    except TimeoutError:
        return problem(504, "gemini_timeout")
    except ValueError:
        return problem(400, "invalid_input")
    except AnalystError as error:
        return problem(error.status, error.code)
    if session is not None and result.get("ai_status") in ("verified", "abstained"):
        session.event_analyses.setdefault(run_id, {})[cache_key] = result
    return reply(200, {**result, "cached": False})


@router.post("/runs/{run_id}/ai-brief")
async def ai_brief(request: Request, run_id: str):
    _, session = access(request)
    try:
        payload = await read_input(request, AiBriefInput, 512)
    except ValueError as error:
        return invalid(error)
    run, err = await load_run_for_analyst(request, session, run_id)
    if err is not None:
        return err
    provider, provider_error = event_analyst_provider(request)
    cache_key = ("brief", payload.language, provider.model if provider else "no_key")
    if session is not None and provider_error is None:
        cached = session.event_analyses.get(run_id, {}).get(cache_key)
        if cached is not None:
            return reply(200, {**cached, "cached": True})
    try:
        kwargs = {"provider": provider}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: generate_run_brief(run, payload.language, **kwargs)),
            timeout=44.0,
        )
    except TimeoutError:
        return problem(504, "gemini_timeout")
    except AnalystError as error:
        return problem(error.status, error.code)
    if session is not None and result.get("ai_status") in ("verified", "abstained"):
        session.event_analyses.setdefault(run_id, {})[cache_key] = result
    return reply(200, {**result, "cached": False})


@router.post("/runs/{run_id}/discourse-brief")
async def discourse_brief(request: Request, run_id: str):
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    try:
        payload = await read_input(request, DiscourseBriefInput, 512)
    except ValueError as error:
        return invalid(error)
    run = session.runs.get(run_id) if session else None
    if run is None and history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            run = await stored(request, "read", run_id)
        except HistoryError as error:
            return history_problem(error)
    if run is None:
        return problem(404, "not_found")
    if run.get("status") != "completed" or run.get("source") not in {"discourse", "unified_360"} or not run.get("result"):
        return problem(422, "interpretation_not_supported")
    provider, provider_error = event_analyst_provider(request)
    cache_key = ("discourse_brief", payload.language, provider.model if provider else "no_key")
    if session is not None and provider_error is None:
        cached = session.event_analyses.get(run_id, {}).get(cache_key)
        if cached is not None:
            return reply(200, {**cached, "cached": True})
    try:
        kwargs = {"provider": provider}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: generate_discourse_brief(run, payload.language, **kwargs)),
            timeout=44.0,
        )
    except TimeoutError:
        return problem(504, "gemini_timeout")
    except AnalystError as error:
        return problem(error.status, error.code)
    if session is not None and result.get("ai_status") == "verified":
        session.event_analyses.setdefault(run_id, {})[cache_key] = result
    return reply(200, {**result, "cached": False})


@router.post("/runs/{run_id}/text-brief")
async def text_lab_brief(request: Request, run_id: str):
    """Generate journalistic Gemini synthesis over a completed Text & Article Lab run."""
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    try:
        payload = await read_input(request, TextBriefInput, 512)
    except ValueError as error:
        return invalid(error)
    run = session.runs.get(run_id) if session else None
    if run is None and history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            run = await stored(request, "read", run_id)
        except HistoryError as error:
            return history_problem(error)
    if run is None:
        return problem(404, "not_found")
    if run.get("status") != "completed" or run.get("source") != "text_lab" or not run.get("result"):
        return problem(422, "interpretation_not_supported")
    provider, provider_error = event_analyst_provider(request)
    cache_key = ("text_brief", payload.language, provider.model if provider else "no_key")
    if session is not None and provider_error is None:
        cached = session.event_analyses.get(run_id, {}).get(cache_key)
        if cached is not None:
            return reply(200, {**cached, "cached": True})
    try:
        kwargs = {"provider": provider}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: generate_text_lab_brief(run, payload.language, **kwargs)),
            timeout=44.0,
        )
    except TimeoutError:
        return problem(504, "gemini_timeout")
    except AnalystError as error:
        return problem(error.status, error.code)
    if session is not None and result.get("ai_status") == "verified":
        session.event_analyses.setdefault(run_id, {})[cache_key] = result
    return reply(200, {**result, "cached": False})


@router.post("/runs/{run_id}/compare-brief")
async def compare_live_brief(request: Request, run_id: str):
    """Generate journalistic Gemini comparative synthesis for a completed compare_live run."""
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    try:
        payload = await read_input(request, CompareBriefInput, 512)
    except ValueError as error:
        return invalid(error)
    run = session.runs.get(run_id) if session else None
    if run is None and history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            run = await stored(request, "read", run_id)
        except HistoryError as error:
            return history_problem(error)
    if run is None:
        return problem(404, "not_found")
    if run.get("status") != "completed" or run.get("source") != "compare_live" or not run.get("result"):
        return problem(422, "interpretation_not_supported")
    provider, provider_error = event_analyst_provider(request)
    cache_key = ("compare_brief", payload.language, provider.model if provider else "no_key")
    if session is not None and provider_error is None:
        cached = session.event_analyses.get(run_id, {}).get(cache_key)
        if cached is not None:
            return reply(200, {**cached, "cached": True})
    try:
        kwargs = {"provider": provider}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: generate_compare_brief(run, payload.language, **kwargs)),
            timeout=44.0,
        )
    except TimeoutError:
        return problem(504, "gemini_timeout")
    except AnalystError as error:
        return problem(error.status, error.code)
    if session is not None and result.get("ai_status") == "verified":
        session.event_analyses.setdefault(run_id, {})[cache_key] = result
    return reply(200, {**result, "cached": False})


GEO_MAP_SOURCES = frozenset({"unified_360", "wiki_trends", "wiki_pageviews", "trends", "discourse", "wiki_explore", "explore"})


@router.post("/runs/{run_id}/geo-map")
async def run_geo_map(request: Request, run_id: str):
    _, session = access(request)
    if not IDENTIFIER.fullmatch(run_id):
        return problem(404, "not_found")
    run = session.runs.get(run_id) if session else None
    if run is None and history_owner(request) and request.app.state.settings.workspace_persistence:
        try:
            run = await stored(request, "read", run_id)
        except HistoryError as error:
            return history_problem(error)
    if run is None:
        return problem(404, "not_found")
    if run.get("status") != "completed" or run.get("source") not in GEO_MAP_SOURCES or not run.get("result"):
        return problem(422, "interpretation_not_supported")
    params = extract_geo_map_params_from_run(run)
    if len(params["topic"]) < 2:
        return problem(422, "invalid_input")
    cache_key = ("geo_map", params["topic"].casefold(), params["start"], params["end"])
    if session is not None:
        cached = session.event_analyses.get(run_id, {}).get(cache_key)
        if cached is not None:
            return reply(200, {**cached, "cached": True})
    workspace = request.app.state.research_workspace
    trends_key = configured_trends_key(request)
    try:
        result = await asyncio.wait_for(
            run_in_threadpool(
                lambda: build_global_attention_map(
                    params["topic"],
                    wiki_article=params["wiki_article"],
                    base_edition=params["base_edition"],
                    start=params["start"],
                    end=params["end"],
                    trends_key=trends_key,
                    fixture_transport=workspace.fixture_transport,
                )
            ),
            timeout=21.0,
        )
    except TimeoutError:
        return problem(504, "upstream_timeout")
    if session is not None:
        session.event_analyses.setdefault(run_id, {})[cache_key] = result
    return reply(200, result)


@router.post("/geo-map")
async def standalone_geo_map(request: Request):
    access(request)
    try:
        payload = await read_input(request, GeoMapInput, 2048)
    except ValueError as error:
        return invalid(error)
    workspace = request.app.state.research_workspace
    trends_key = configured_trends_key(request)
    try:
        result = await asyncio.wait_for(
            run_in_threadpool(
                lambda: build_global_attention_map(
                    payload.topic,
                    wiki_article=payload.wiki_article,
                    base_edition=payload.language,
                    start=payload.start,
                    end=payload.end,
                    window=payload.window,
                    trends_key=trends_key,
                    fixture_transport=workspace.fixture_transport,
                )
            ),
            timeout=21.0,
        )
    except TimeoutError:
        return problem(504, "upstream_timeout")
    return reply(200, result)


@router.get("/pulse")
async def monthly_pulse_board(request: Request):
    """Fast, zero-GPU Monthly Pulse & Rewind board (Wikimedia Top API + sparklines + optional Trends delta)."""
    access(request, allow_query=True)
    allowed_params = {"region", "period", "locale"}
    params = request.query_params
    if any(key not in allowed_params for key in params.keys()):
        return problem(400, "invalid_input")
    region = (params.get("region") or "global").strip()
    period = (params.get("period") or "last30").strip()
    locale = (params.get("locale") or "tr").strip().lower()
    if region not in PULSE_REGION_CONFIG or locale not in ("tr", "en") or len(period) > 16:
        return problem(400, "invalid_input")
    trends_key = configured_trends_key(request)
    provider, _ = event_analyst_provider(request)
    try:
        result = await asyncio.wait_for(
            run_in_threadpool(
                lambda: build_monthly_pulse(
                    region=region,  # type: ignore[arg-type]
                    period=period,
                    locale=locale,  # type: ignore[arg-type]
                    trends_key=trends_key,
                    provider=provider,
                )
            ),
            timeout=34.0,
        )
    except ValueError:
        return problem(400, "invalid_input")
    except TimeoutError:
        return problem(504, "upstream_timeout")
    return reply(200, result)


@router.post("/pulse/annual-brief")
async def monthly_pulse_annual_brief(request: Request):
    """On-demand editorial Gemini synthesis for a Yearly Pulse board (15-min RAM TTL, never persisted)."""
    access(request)
    try:
        payload = await read_input(request, PulseAnnualBriefInput, 16384)
    except ValueError as error:
        return invalid(error)
    provider, provider_error = event_analyst_provider(request)
    trends_key = configured_trends_key(request)
    try:
        kwargs: dict = {"provider": provider, "trends_key": trends_key}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: generate_annual_pulse_brief(payload, **kwargs)),
            timeout=30.0,
        )
    except ValueError:
        return problem(400, "invalid_input")
    except TimeoutError:
        return problem(504, "upstream_timeout")
    return reply(200, result)


@router.post("/pulse/explain")
async def monthly_pulse_explain(request: Request):
    """On-demand evidence-gated 'Why did interest spike?' + verified Ripple concepts."""
    access(request)
    try:
        payload = await read_input(request, PulseExplainInput, 2048)
    except ValueError as error:
        return invalid(error)
    provider, provider_error = event_analyst_provider(request)
    try:
        kwargs = {"provider": provider}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: explain_pulse_topic(payload, **kwargs)),
            timeout=46.0,
        )
    except ValueError:
        return problem(400, "invalid_input")
    except TimeoutError:
        return problem(504, "upstream_timeout")
    return reply(200, result)


@router.post("/pulse/stream")
async def monthly_pulse_stream(request: Request):
    """On-demand RAM-only Human Commentary Stream for a Pulse topic (<= 12 GPU segments, top 3-5 clean voices, 15-min TTL)."""
    access(request)
    try:
        payload = await read_input(request, PulseStreamInput, 1024)
    except ValueError as error:
        return invalid(error)
    nlp_cfg = request.app.state.settings.nlp_engine
    nlp_off = nlp_cfg == "lexical"
    provider, provider_error = event_analyst_provider(request)
    try:
        kwargs: dict = {
            "configured_nlp_mode": nlp_cfg,
            "without_model_mode": nlp_off,
            "provider": provider,
        }
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: stream_pulse_discourse(payload, **kwargs)),
            timeout=58.0,
        )
    except TimeoutError:
        return problem(504, "upstream_timeout")
    return reply(200, result)


@router.post("/translate-excerpts")
async def translate_excerpts(request: Request):
    """RAM-only on-demand batch translation for up to 15 anonymized excerpts (15-min TTL, never persisted)."""
    access(request)
    try:
        payload = await read_input(request, TranslateExcerptsInput, 16384)
    except ValueError as error:
        return invalid(error)
    provider, provider_error = event_analyst_provider(request)
    try:
        kwargs: dict = {"provider": provider}
        if provider_error is not None:
            kwargs["provider_error"] = provider_error
        result = await asyncio.wait_for(
            run_in_threadpool(lambda: translate_excerpts_batch(payload, **kwargs)),
            timeout=28.0,
        )
    except TimeoutError:
        return problem(504, "upstream_timeout")
    return reply(200, result)


@router.get("/capabilities")
async def capabilities(request: Request):
    access(request)
    gemini_key = configured_gemini_key(request)
    configured_model = request.app.state.settings.gemini_model
    active_model = get_cached_gemini_model(gemini_key, configured_model) or configured_model
    nlp_cfg = request.app.state.settings.nlp_engine
    nlp_caps = await run_in_threadpool(
        lambda: get_nlp_capabilities(configured_mode=nlp_cfg, without_model_mode=(nlp_cfg == "lexical"))
    )
    return reply(200, {
        "minilm_configured": request.app.state.settings.local_analysis_model_dir is not None,
        "durable_history_configured": request.app.state.settings.workspace_persistence,
        "trends_api_configured": configured_trends_key(request) is not None,
        "gemini_api_configured": gemini_key is not None,
        "gemini_model": active_model,
        "nlp": nlp_caps,
        "workspace_protocol": WORKSPACE_PROTOCOL,
        "workspace_instance": request.app.state.workspace_instance,
    })


@router.get("/cases/polis")
async def polis_case(request: Request):
    access(request)
    case = await run_in_threadpool(request.app.state.research_workspace.polis_case)
    return reply(200, case.model_dump())


@router.post("/cases/polis/interpretation")
async def interpret_case(request: Request):
    access(request)
    if request.app.state.settings.local_interpretation != "1":
        return problem(404, "not_found")
    try:
        selection = await read_input(request, InterpretationInput, 512)
    except ValueError as error:
        return invalid(error)
    package = await run_in_threadpool(request.app.state.research_workspace.polis_case)
    if selection.package_id != package.package_id:
        return problem(409, "evidence_expired")
    return await interpret_package(request, package, selection.language)


async def interpret_package(request, package, language, still_current=None):
    settings = request.app.state.settings
    try:
        require_v2_plan(package, language)
    except InterpretationError as error:
        return problem(422, error.code)
    if settings.local_interpretation_model_disabled:
        return problem(503, "model_disabled")
    if getattr(request.app.state, "text_analysis_busy", False):
        return problem(429, "busy")
    request.app.state.text_analysis_busy = True
    try:
        result = await asyncio.to_thread(generate_interpretation, package, language, settings.local_interpretation_port)
        if (result.get("prompt_version") != PROMPT_VERSION or
                result.get("verification") != "evidence_bound_clause_allowlist"):
            return problem(422, "invalid_model_output")
        if still_current and not still_current():
            return problem(409, "evidence_expired")
        return reply(200, {**result, "evidence_package": package.model_dump()})
    except InterpretationError as error:
        status = 422 if error.code in {"interpretation_not_supported", "unsupported_claim", "invalid_model_output"} else 503
        return problem(504 if error.code == "model_timeout" else status, error.code)
    except Exception:
        return problem(503, "model_unavailable")
    finally:
        request.app.state.text_analysis_busy = False
