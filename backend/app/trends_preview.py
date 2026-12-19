"""Owner-operated, one-query entry point for a local Trends preview."""

import argparse
from collections import OrderedDict
from copy import deepcopy
from datetime import UTC, datetime
import getpass
from http.client import HTTPConnection
import json
import logging
from pathlib import Path
import sys
from threading import BoundedSemaphore, Lock
from time import monotonic, sleep
from urllib.parse import urlsplit
import warnings

from app.core.config import Settings
from app.core.research import ResearchError, upstream_error
from app.core.trends_capabilities import PlannedScope, build_operation, normalize_trends_term
from app.core.trends_research import (
    TERM, DocumentedFields, GraphError, adapt_graph, graph_line, parse_v1beta_graph, summarize_graph,
)
from app.core.trends_related import project_top_queries

HOST = "trends.googleapis.com"
DISCOVERY = f"https://{HOST}/$discovery/rest?version=v1beta"
MAX_BYTES = 1024 * 1024
CACHE_TTL_SECONDS = 900
CACHE_MAX_ENTRIES = 64
TRENDS_MAX_CONCURRENT_REQUESTS = 3
TRENDS_RETRY_BACKOFFS: tuple[float, ...] = (0.6, 1.5)
_TRENDS_TRANSIENT_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
_TRENDS_TRANSIENT_REASONS = frozenset({"request_network_or_transport_failed", "discovery_failed"})
_TRENDS_CONCURRENCY_SEM = BoundedSemaphore(TRENDS_MAX_CONCURRENT_REQUESTS)
_CACHE_LOCK = Lock()
_TRENDS_CACHE: OrderedDict[tuple, tuple[float, dict]] = OrderedDict()


def clear_trends_cache() -> None:
    """Clear the in-memory Trends response cache."""
    with _CACHE_LOCK:
        _TRENDS_CACHE.clear()


def _cache_key(method: str, parameters: dict) -> tuple:
    items = []
    for key, value in sorted(parameters.items()):
        normalized = tuple(value) if isinstance(value, list) else value
        items.append((key, normalized))
    return (method, tuple(items))


def _cache_get(key: tuple) -> dict | None:
    now = monotonic()
    with _CACHE_LOCK:
        entry = _TRENDS_CACHE.get(key)
        if entry is None:
            return None
        expires_at, data = entry
        if expires_at <= now:
            _TRENDS_CACHE.pop(key, None)
            return None
        _TRENDS_CACHE.move_to_end(key)
        return deepcopy(data)


def _cache_put(key: tuple, data: dict) -> None:
    with _CACHE_LOCK:
        _TRENDS_CACHE[key] = (monotonic() + CACHE_TTL_SECONDS, deepcopy(data))
        _TRENDS_CACHE.move_to_end(key)
        while len(_TRENDS_CACHE) > CACHE_MAX_ENTRIES:
            _TRENDS_CACHE.popitem(last=False)
SHAPE_FIELDS = frozenset({"lines", "term", "points", "date", "time", "timestamp", "startDate", "startTime",
                          "geo", "region", "regionCode", "geography", "granularity", "aggregation", "value",
                          "status", "valueStatus", "isMissing", "isSuppressed", "hasData", "metadata", "scale", "unit"})
METADATA_FIELDS = frozenset({"geo", "region", "regionCode", "geography", "granularity", "aggregation",
                             "status", "valueStatus", "isMissing", "isSuppressed", "hasData", "metadata", "scale", "unit"})


def _discard_transport_log(_record):
    # These libraries may include a credential-bearing URL or untrusted response text.
    return False


for _logger_name in ("googleapiclient.discovery", "googleapiclient.http", "urllib3.connectionpool", "urllib3.util.retry"):
    _lg = logging.getLogger(_logger_name)
    if _discard_transport_log not in _lg.filters:
        _lg.addFilter(_discard_transport_log)


class SingleSend:
    """Retain the bounded transport that successfully completed discovery."""

    def __init__(self, session):
        self.session = session
        self.sent = False
        self.rejected = False
        self.status = None

    def request(self, uri, method="GET", body=None, headers=None):
        from httplib2 import Response

        url = urlsplit(uri)
        if self.sent or url.scheme != "https" or url.netloc != HOST or url.fragment:
            self.rejected = True
            raise GraphError("transport_rejected")
        self.sent = True
        with send(self.session, uri, method, body, headers) as reply:
            self.status = reply.status_code
            content = read_body(reply) if 200 <= reply.status_code < 300 else b""
            return Response({"status": str(reply.status_code), "content-type": reply.headers.get("Content-Type", "")}), content


def send(session, uri, method, body, headers):
    return session.request(method, uri, data=body, headers=headers, timeout=(4, 10),
                           allow_redirects=False, stream=True)


def read_body(reply):
    content = bytearray()
    deadline = monotonic() + 12.0
    for chunk in reply.iter_content(chunk_size=16384):
        if monotonic() >= deadline:
            raise TimeoutError("trends_stream_timeout")
        if len(content) + len(chunk) > MAX_BYTES:
            raise GraphError("response_too_large")
        content.extend(chunk)
    return bytes(content)


def allowed_query(uri):
    try:
        url = urlsplit(uri)
        return (
            url.scheme == "https" and url.hostname in (HOST, "www.googleapis.com")
            and url.port in (None, 443) and url.username is None and url.password is None and not url.fragment
        )
    except (TypeError, ValueError):
        return False


def single_graph(key, **parameters):
    return _single_operation(key, "getGraph", parameters or {"terms": TERM})


def _single_operation(key, api_method, parameters):
    if HTTPConnection.debuglevel:
        return None, {"stage": "client", "reason": "wire_logging_enabled", "query_attempted": False}
    from googleapiclient.discovery import build
    from requests import Session
    from requests.adapters import HTTPAdapter

    with Session() as session:
        session.trust_env = False
        session.mount("https://", HTTPAdapter(max_retries=0))
        discovery = SingleSend(session)
        details = {"stage": "discovery", "query_attempted": False, "http_status": None}
        try:
            service = build("trends", "v1beta", developerKey=key, discoveryServiceUrl=DISCOVERY,
                            cache_discovery=False, num_retries=0, http=discovery)
        except Exception:
            return None, {**details, "reason": "transport_rejected" if discovery.rejected else "discovery_failed",
                          "discovery_attempted": discovery.sent, "http_status": discovery.status}
        details.update(stage="request", discovery_attempted=discovery.sent)
        try:
            operation = build_operation(service, api_method, parameters)
            uri, method = operation.uri, operation.method
            body, headers = operation.body, operation.headers
        except AttributeError:
            return None, {**details, "reason": "operation_unavailable"}
        except Exception:
            return None, {**details, "reason": "request_construction_failed"}
        if not isinstance(uri, str) or method not in ("GET", "POST") or not allowed_query(uri):
            return None, {**details, "reason": "request_target_rejected"}

        # Send the official SDK's generated method, URI and parameters once. The
        # SDK's default httplib2 transport can resend after a malformed status line.
        details["query_attempted"] = True
        try:
            with send(session, uri, method, body, headers) as reply:
                details["http_status"] = reply.status_code
                if not 200 <= reply.status_code < 300:
                    return None, {**details, "reason": "request_http_error"}
                content = read_body(reply)
        except GraphError:
            return None, {**details, "reason": "response_too_large"}
        except Exception:
            return None, {**details, "reason": "request_network_or_transport_failed"}
        try:
            payload = json.loads(content)
        except (ValueError, UnicodeError):
            return None, {**details, "reason": "invalid_response_json"}
        return payload, {"discovery_attempted": discovery.sent, "query_attempted": True, "http_status": details["http_status"]}


def shape_summary(payload):
    def recognized(obj):
        return {name: type(obj[name]).__name__ for name in sorted(SHAPE_FIELDS & obj.keys())} if isinstance(obj, dict) else {}

    lines = payload.get("lines") if isinstance(payload, dict) else None
    line = lines[0] if isinstance(lines, list) and len(lines) == 1 else None
    points = line.get("points") if isinstance(line, dict) else None
    return {"root": recognized(payload), "line": recognized(line), "first_point": recognized(points[0]) if isinstance(points, list) and points else {},
            "point_count": len(points) if isinstance(points, list) else None}


def _remap_graph_display_terms(parsed: dict, original_terms: list[str], query_terms: list[str]) -> dict:
    """Map normalized Google Trends query series cleanly back to the caller's original display topics."""
    by_q = {s["term"].casefold(): s for s in parsed.get("series") or [] if isinstance(s, dict) and s.get("term")}
    remapped_series = []
    for orig, qterm in zip(original_terms, query_terms):
        matched = by_q.get(qterm.casefold())
        if matched is None:
            continue
        remapped_series.append({
            **matched,
            "term": orig,
        })
    if not remapped_series:
        return parsed
    return {
        **parsed,
        "terms": [s["term"] for s in remapped_series],
        "term": remapped_series[0]["term"],
        "series": remapped_series,
        "summary": remapped_series[0]["summary"],
    }


def _is_transient_trends_failure(report: dict | None) -> bool:
    if not isinstance(report, dict):
        return False
    status = report.get("http_status")
    if isinstance(status, int) and status in _TRENDS_TRANSIENT_HTTP_STATUSES:
        return True
    return str(report.get("reason") or "") in _TRENDS_TRANSIENT_REASONS


def _call_trends_with_retry(call_fn, *, fictional: bool = False):
    """Execute a Google Trends API call with bounded concurrency (<=3) and transient retry (429/5xx/timeout)."""
    backoffs = () if fictional else TRENDS_RETRY_BACKOFFS
    max_attempts = 1 + len(backoffs)
    last_payload, last_report = None, {}
    for attempt in range(max_attempts):
        if fictional:
            payload, report = call_fn()
        else:
            with _TRENDS_CONCURRENCY_SEM:
                payload, report = call_fn()
        if payload is not None:
            return payload, report
        last_payload, last_report = payload, report
        if attempt + 1 < max_attempts and _is_transient_trends_failure(report):
            delay = backoffs[attempt]
            if delay > 0:
                sleep(delay)
            continue
        break
    return last_payload, last_report


def run_live_trends_graph(terms: list[str], geography: str, start_month: str, end_month: str, key, *,
                          property: str | None = None, category: str | None = None,
                          graph=None, use_cache: bool = True, fictional: bool = False):
    """Run Google Trends Research API v1beta getGraph and return normalized series + summary."""
    original_terms = list(terms)
    query_terms = [normalize_trends_term(t) for t in original_terms]
    # Deduplicate normalized query terms cleanly in case two display titles collapse to the same Trends query
    unique_query_terms: list[str] = []
    seen_q: set[str] = set()
    for qt in query_terms:
        qk = qt.casefold()
        if qk not in seen_q:
            seen_q.add(qk)
            unique_query_terms.append(qt)
    mode = "comparison" if len(unique_query_terms) > 1 else "series"
    plan = PlannedScope(mode=mode, terms=unique_query_terms, geography=geography,
                        start_month=start_month, end_month=end_month,
                        property=property, category=category)
    method, parameters = plan.sdk_request(datetime.now(UTC).date())
    cache_id = _cache_key(method, parameters)
    if use_cache and not fictional:
        cached = _cache_get(cache_id)
        if cached is not None:
            return {**_remap_graph_display_terms(cached, original_terms, query_terms), "cached": True}
    runner = graph or single_graph
    payload, report = _call_trends_with_retry(
        lambda: runner(key.get_secret_value(), **parameters),
        fictional=fictional,
    )
    if payload is None:
        raise trends_transport_error(report)
    try:
        parsed = parse_v1beta_graph(
            payload, terms=unique_query_terms, geography=geography,
            start_month=start_month, end_month=end_month, fictional=fictional,
        )
    except GraphError:
        raise ResearchError("invalid_response", 502, 200) from None
    if use_cache and not fictional:
        _cache_put(cache_id, parsed)
    return {**_remap_graph_display_terms(parsed, original_terms, query_terms), "cached": False}


def run_workspace_trends(scope, key, contract, *, graph=None):
    start_month, end_month = scope.start_date.isoformat()[:7], scope.end_date.isoformat()[:7]
    plan = PlannedScope(mode="series", terms=[scope.query], geography=scope.geography,
                        start_month=start_month, end_month=end_month)
    _, parameters = plan.sdk_request(datetime.now(UTC).date())
    payload, report = (graph or single_graph)(key.get_secret_value(), **parameters)
    if payload is None:
        raise trends_transport_error(report)
    try:
        graph_line(payload, scope.query)
        shape = shape_summary(payload)
        first = shape["first_point"]
        analysis = None
        if contract is not None:
            series = adapt_graph(payload, contract, term=scope.query)
            analysis = summarize_graph(series, geography=scope.geography, start_month=start_month, end_month=end_month)
    except GraphError:
        raise ResearchError("invalid_response", 502, 200) from None
    return {
        "source": "google_trends_research", "mode": scope.mode, "term": scope.query, "requested_geography": scope.geography,
        "start_month": start_month, "end_month": end_month, "point_count": shape["point_count"],
        "date_kind": "string" if first.get("date") == "str" else None,
        "value_kind": {"int": "integer", "float": "decimal"}.get(first.get("value")),
        "metadata_fields": sorted(METADATA_FIELDS.intersection(set(shape["root"]) | set(shape["line"]) | set(first))),
        "measurement": contract.measurement if analysis is not None else None, "summary": analysis,
    }


def trends_transport_error(report):
    status = report.get("http_status")
    if report.get("reason") in ("operation_unavailable", "request_construction_failed", "request_target_rejected"):
        return ResearchError("trends_contract_error", 502)
    if type(status) is int and 400 <= status <= 599:
        return upstream_error(status)
    return ResearchError("provider_unavailable", 502)


def run_workspace_top_queries(scope, key, approval=None, *, use_cache: bool = True):
    query_term = normalize_trends_term(scope.term)
    method, parameters = PlannedScope(mode="top_queries", terms=[query_term]).sdk_request(datetime.now(UTC).date())
    fictional = approval is not None and approval.fixture_transport is not None
    cache_id = _cache_key(method, parameters)
    if use_cache and not fictional:
        cached = _cache_get(cache_id)
        if cached is not None:
            return {**cached, "term": scope.term, "cached": True}
    transport = approval.fixture_transport if fictional else _single_operation
    payload, report = _call_trends_with_retry(
        lambda: transport(key.get_secret_value(), method, parameters),
        fictional=fictional,
    )
    status = report.get("http_status")
    if payload is None or type(status) is not int or not 200 <= status < 300:
        raise trends_transport_error(report)
    try:
        summary = project_top_queries(payload, query_term, approval.contract if approval is not None else None)
    except ValueError:
        raise ResearchError("invalid_response", 502, 200) from None
    result = {
        "source": "fictional_trends_research" if fictional else "google_trends_research",
        "method": "getTopQueries", "measurement": "provider_ranked_queries", "scope": "term_only",
        "profile": approval.reference if approval is not None else "live-v1beta-top-queries",
        **summary,
        "term": scope.term,
    }
    if use_cache and not fictional:
        _cache_put(cache_id, result)
    return {**result, "cached": False}


def read_key():
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass("Google Trends API key (hidden): ")


def valid_key(key):
    return 0 < len(key) <= 256 and key.isascii() and key.isprintable() and not any(c.isspace() for c in key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fields", type=Path, help="Private local mapping verified against authenticated documentation")
    parser.add_argument("--status-file", type=Path, help="Optional new file for the same sanitized terminal result")
    parser.add_argument("--workspace", action="store_true", help="Arm a local workspace run without sending a request")
    args = parser.parse_args()

    def finish(status, code, **details):
        report = json.dumps({"status": status, **details})
        print(report, flush=True)
        if args.status_file is not None:
            try:
                with args.status_file.open("x", encoding="utf-8") as stream:
                    stream.write(report + "\n")
            except OSError:
                print('{"status":"status_file_unavailable"}', flush=True)
        return code

    if not sys.stdin.isatty() or sys.stdin is not sys.__stdin__:
        return finish("interactive_console_required", 2, query_attempted=False)
    logging.disable(logging.CRITICAL)
    HTTPConnection.debuglevel = 0
    stage = "configuration"
    result = {"query_attempted": False}
    try:
        settings = Settings()
        if settings.environment != "development":
            return finish("development_required", 2, query_attempted=False)
        if args.workspace:
            from pydantic import SecretStr
            from app.api.v1.local_research import get_approved_request

            approval = settings.google_trends_approved_request
            if (args.fields is not None or settings.local_research != "1" or approval is None
                    or get_approved_request("google_trends", approval) is None
                    or any(value is not None for value in (settings.bluesky_approved_request,
                           settings.lemmy_approved_request, settings.wikimedia_approved_request,
                           settings.civil_approved_request))):
                return finish("workspace_scope_required", 2, query_attempted=False)
            stage = "key_input"
            key = read_key()
            if not valid_key(key):
                return finish("invalid_key_input", 2, query_attempted=False)
            settings = settings.model_copy(update={"google_trends_api_key": SecretStr(key)})
            del key
            from app.main import create_app
            import uvicorn

            stage = "workspace_server"
            finish("workspace_ready", 0, query_attempted=False)
            uvicorn.run(create_app(settings), host="127.0.0.1", port=8059,
                        access_log=False, proxy_headers=False, log_config=None)
            return 0
        fields = None
        if args.fields is not None:
            with args.fields.open("rb") as source:
                fields = DocumentedFields.model_validate_json(source.read(4097))
        stage = "key_input"
        key = read_key()
        if not valid_key(key):
            return finish("invalid_key_input", 2, query_attempted=False)
        stage = "client"
        payload, result = single_graph(key)
        del key
        if payload is None:
            return finish("stopped", 2, **result)
        stage = "response_validation"
        summary = shape_summary(payload)
        if fields is None:
            return finish("completed", 0, **result, structure=summary, display="withheld")
        try:
            series = adapt_graph(payload, fields)
            analysis = summarize_graph(series, geography=series["geography"],
                                       start_month=series["points"][0]["date"][:7],
                                       end_month=series["points"][-1]["date"][:7])
        except GraphError as failure:
            return finish("withheld", 2, **result, structure=summary, stage=stage, reason=str(failure))
        return finish("completed", 0, **result, structure=summary, display="withheld",
                      reviewed_observations=sum(analysis[key] for key in ("nonzero", "ambiguous_zero", "missing", "suppressed")))
    except (Exception, KeyboardInterrupt):
        return finish("stopped", 2, **{**result, "stage": stage})


if __name__ == "__main__":
    sys.exit(main())
