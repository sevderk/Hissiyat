"""Run the B2 browser acceptance backend using only fictional data."""

import json
from pathlib import Path
from time import sleep
import sys

import uvicorn

from app.core.config import Settings
from app.core.research_workspace import ParsedCsv, TrendsProfile
from app.core.trends_research import SummaryContract
from app.core.trends_related import RelatedApproval, RelatedScope, TopQueriesContract
from app.main import create_app


def guard(event, args):
    if event in {"socket.connect", "socket.sendto", "socket.getaddrinfo"}:
        address = args[0] if event == "socket.getaddrinfo" else args[1]
        host = address[0] if isinstance(address, tuple) else address
        if host not in {"127.0.0.1", "::1", "localhost", None}:
            raise RuntimeError("Non-loopback transport disabled for browser acceptance")


fixture = json.loads(Path(__file__).with_name("fictional_trends.json").read_text(encoding="utf-8"))
expected = {"terms": "career", "restrictions_geo": "TR", "restrictions_startDate": "2026-09", "restrictions_endDate": "2026-10"}
line = fixture["response"]["lines"][0]
line.update(fixture_region="TR", fixture_aggregation="daily")
for i, point in enumerate(line["points"], 1):
    point["fixture_start"] = f"2026-09-{i:02}"


def graph(key, **parameters):
    assert key == "fictional-browser-key" and parameters == expected
    return fixture["response"], {"http_status": 200}


def related_graph(key, method, parameters):
    assert key == "fictional-browser-key" and method == "getTopQueries" and parameters == {"term": "career"}
    scenario = sys.argv[2]
    if scenario in {"related_auth", "related_denied", "related_rate"}:
        return None, {"http_status": {"related_auth": 401, "related_denied": 403, "related_rate": 429}[scenario]}
    if scenario == "related_invalid":
        return {"fixture_seed": "unapproved context"}, {"http_status": 200}
    return {"fixture_seed": "career", "fixture_rows": [
        {"fixture_query": "fixture-private-related-string", "fixture_measurement": 98765},
        {"fixture_query": "job search"}, {"fixture_query": "career planning"},
    ]}, {"http_status": 200}


calculate_csv = ParsedCsv.result_for


def csv_with_cancellation_window(self, scope):
    if scope.term == "career planning":
        sleep(2.5)
    return calculate_csv(self, scope)


if __name__ == "__main__":
    sys.addaudithook(guard)
    ParsedCsv.result_for = csv_with_cancellation_window
    scenario = sys.argv[2] if len(sys.argv) > 2 else "valid"
    related = scenario in {"related", "related_auth", "related_denied", "related_rate", "related_invalid"}
    if scenario == "missing_metadata":
        del line["fixture_aggregation"]
    elif scenario == "wrong_geography":
        line["fixture_region"] = "GB"
    elif scenario == "invalid_date":
        line["points"][0]["fixture_start"] = "2026-09-99"
    elif scenario not in {"valid", "unverified_units"} and not related:
        raise SystemExit("Unknown fictional scenario")
    profile = None if scenario == "unverified_units" or related else TrendsProfile(SummaryContract.model_validate({
        **fixture["fields"], "measurement": "consistently_scaled_search_interest", "display": "local_summary",
    }), "fictional-browser-profile", summary_ttl_seconds=8)
    permit = {"source": "google_trends", "mode": "topic", "query": "career",
              "start_date": "2026-09-01", "end_date": "2026-10-01", "geography": "TR"}
    approval = RelatedApproval(RelatedScope(source="trends_related", term="career"),
                               TopQueriesContract(term_field="fixture_seed", rows_field="fixture_rows", query_field="fixture_query",
                                                  ordering="provider_ranked", display="local_catalog_matches"),
                               "fictional-related-profile", 90, fixture_transport=related_graph) if related else None
    settings = Settings(_env_file=None, environment="development", local_research="1", local_interpretation="1",
                        local_interpretation_port=18091, database_name=None, database_user=None, database_password=None,
                        google_trends_api_key="fictional-browser-key",
                        google_trends_approved_request=None if related else json.dumps(permit))
    uvicorn.run(create_app(settings, workspace_profile=profile, workspace_fixture_transport=None if related else graph,
                           workspace_related_approval=approval),
                host="127.0.0.1", port=int(sys.argv[1]), proxy_headers=False, access_log=False)
