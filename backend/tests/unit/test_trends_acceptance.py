import json
import sys
from unittest.mock import Mock

from app.trends_acceptance import PARAMETERS, diagnostic, main


def test_whole_shape_reports_types_without_dates_values_or_private_field_names():
    graph = Mock(return_value=({"lines": [{"term": "career", "points": [
        {"date": "2026-09-01", "value": 916, "private_field": "private-value"},
        {"date": "2026-10-01", "value": 326.3, "status": "fictional-status"},
        {"date": "2026-10-03", "value": None},
    ]}]}, {"http_status": 200, "query_attempted": True, "discovery_attempted": True}))
    result = diagnostic("fictional-key", graph)
    graph.assert_called_once_with("fictional-key", **PARAMETERS)
    assert result["https_attempts"] == 2 and result["provider_access"] == "validated"
    assert result["response_contract"] == "partial_basic_shape"
    assert result["measurement_contract"] == result["display_rights"] == "unverified"
    assert result["fields"]["points"]["recognized"] == {"date": {"str": 3},
        "value": {"int": 1, "float": 1, "NoneType": 1}, "status": {"str": 1}}
    assert result["fields"]["points"]["unrecognized_field_occurrences"] == 1
    assert result["structure"]["date_tokens_within_requested_month_labels"]
    assert all(item not in json.dumps(result) for item in
               ("2026-09-01", "2026-10-01", "916", "326.3", "private_field", "private-value", "fictional-key", "fictional-status"))


def test_403_and_successful_http_with_bad_response_are_distinct():
    denied = diagnostic("fictional-key", Mock(return_value=(None, {"http_status": 403, "query_attempted": True})))
    invalid = diagnostic("fictional-key", Mock(return_value=({"bad": "ignored"}, {"http_status": 200, "query_attempted": True})))
    assert denied["provider_access"] == "failed"
    assert invalid["provider_access"] == "validated" and invalid["response_contract"] == "unverified"
    assert invalid["status"] == "withheld"


def test_full_cli_reserves_before_secret_and_cannot_relaunch(monkeypatch, tmp_path, capsys):
    report = tmp_path / "report.json"
    t = Mock()
    t.isatty.return_value = True
    monkeypatch.setattr(sys, "stdin", t)
    monkeypatch.setattr(sys, "__stdin__", t)
    monkeypatch.setattr(sys, "argv", ["trends-acceptance", "--report", str(report)])
    graph = Mock(return_value=({"lines": [{"term": "career", "points": [{"date": "2026-09-01", "value": 1234}]}]},
                                    {"http_status": 200, "query_attempted": True, "discovery_attempted": True}))
    from logging import getLogger, disable
    level = getLogger().manager.disable
    try:
        assert main(graph=graph, key_prompt=lambda: "fictional-key") == 0
        assert main(graph=graph, key_prompt=Mock(side_effect=AssertionError)) == 2
    finally:
        disable(level)
    graph.assert_called_once()
    assert json.loads(report.read_text())["user_research"] == "withheld"
    assert "fictional-key" not in capsys.readouterr().out and "1234" not in report.read_text()
