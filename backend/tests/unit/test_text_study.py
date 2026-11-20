import base64
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.core.text_study import MAX_FILE, MAX_ROWS, TextScope, TextStudyError, analyze_text_study, decode_upload, prepare_text
from tests.unit.test_research_workspace import LOCAL, ROOT, client, draft, start, wait

FIXTURE = Path(__file__).resolve().parents[3] / "frontend/scripts/fixtures/fictional-local-text.csv"


def scope(data, **extra):
    return TextScope.model_validate({"source": "text", "policy": "fictional", "reference": "FIXTURE-001",
                                    "review": "REVIEW-001", "attested": True, "language": "en", "question": "terms",
                                    "content": "all", "sha256": sha256(data).hexdigest()} | extra)


def test_terms_cover_deduplication_privacy_denominators_and_reproducibility():
    data = FIXTURE.read_bytes()
    result = analyze_text_study(scope(data), data)
    assert result == analyze_text_study(scope(data), data)
    assert result["fictional"] and result["status"] == "completed"
    assert result["metadata"]["counts"] == {"records": 24, "excluded_scope": 4, "missing": 1, "sensitive": 2,
                                            "unusable": 1, "duplicates": 1, "eligible": 15}
    assert result["findings"]["denominator"] == 15
    assert result["findings"]["alternative_denominator"] == 14
    assert {"term": "library", "documents": 8, "alternative": 7} in result["findings"]["items"]
    assert result["metadata"]["eligible_first"] == "2025-01-01" and result["metadata"]["eligible_last"] == "2025-01-16"
    assert not any(value in json.dumps(result) for value in ("@example", "<script>", "Library access and learning"))


def test_turkish_and_scope_date_filters_do_not_invent_metadata():
    data = FIXTURE.read_bytes()
    result = analyze_text_study(scope(data, language="tr", content="document"), data)
    assert {"term": "kütüphane erişim", "documents": 3, "alternative": 3} in result["findings"]["items"]
    assert result["metadata"]["eligible_dated"] == 2
    limited = analyze_text_study(scope(data, language="tr", content="document", start="2025-01-18", end="2025-01-19"), data)
    assert limited["status"] == "insufficient" and limited["findings"]["denominator"] == 2


def test_actual_nmf_partition_and_preprocessing_sensitivity_are_reproducible():
    data = FIXTURE.read_bytes()
    result = analyze_text_study(scope(data, question="topics"), data)
    assert result == analyze_text_study(scope(data, question="topics"), data)
    findings = result["findings"]
    assert findings["status"] == "exploratory" and findings["modeled"] == 15 and findings["k"] == 2
    assert sum(group["documents"] for group in findings["groups"]) + findings["unassigned"] == findings["modeled"]
    assert any("bus" in group["terms"] for group in findings["groups"])
    assert any("library" in group["terms"] for group in findings["groups"])
    assert findings["agreement"]["common_assigned"] <= findings["modeled"]
    assert analyze_text_study(scope(data, question="topics", content="comment"), data)["findings"]["status"] == "too_few_documents"


@pytest.mark.parametrize("data,code", [
    (b"text,kind,language,author\nhello,document,en,someone\n", "invalid_text_columns"),
    (b"text,kind,language\nhello,document,fr\n", "invalid_text_rows"),
    (b"text,kind,language\nhello,document\n", "invalid_text_rows"),
    (b"text,kind,language,date\nhello,document,en,2025-02-30\n", "invalid_text_dates"),
    (b"text,kind,language\nbinary\x00,document,en\n", "invalid_text_file"),
    (b'text,kind,language\n"unfinished,document,en\n', "invalid_text_file"),
    (b"text,kind,language\n" + b"a,document,en\n" * (MAX_ROWS + 1), "invalid_text_rows"),
])
def test_rejects_invalid_file_without_leaking_content(data, code):
    with pytest.raises(TextStudyError, match=f"^{code}$"):
        prepare_text(scope(data), data)


@pytest.mark.parametrize("overrides", [
    {"policy": "public_on_the_internet"}, {"attested": False}, {"review": "person@example.invalid"},
    {"policy": "cc_by_4_reviewed", "reference": "https://example.org/release?token=secret"},
    {"policy": "cc0_reviewed", "reference": "https://user@example.org/release"},
    {"policy": "cc0_reviewed", "reference": "https://127.0.0.1/release"},
    {"language": "tr", "question": "topics"}, {"start": "2025-01-01"},
])
def test_requires_reviewed_policy_and_safe_provenance(overrides):
    with pytest.raises(ValidationError):
        scope(b"fictional test", **overrides)


def test_byte_limit_and_canonical_encoding():
    for value in ("", "bad#", base64.b64encode(b"a" * (MAX_FILE + 1)).decode()):
        with pytest.raises(TextStudyError, match="invalid_text_file"):
            decode_upload(value)


def test_workspace_preview_hash_permissions_history_and_no_model(monkeypatch):
    model, provider = Mock(), Mock()
    monkeypatch.setattr("app.api.v1.research_workspace.generate_interpretation", model)
    monkeypatch.setattr("app.api.v1.research_workspace.run_research", provider)
    source = FIXTURE.read_bytes()
    encoded = base64.b64encode(source).decode()
    with client() as local:
        current, owner = draft(local, scope(source).model_dump())
        preview = f"{ROOT}/drafts/{current['id']}/text-preview"
        request = {"version": current["version"], "text_base64": encoded}
        assert start(local, current, owner, text_base64=encoded).json()["code"] == "text_preview_required"
        assert local.post(preview, json=request, headers=LOCAL).status_code == 404
        checked = local.post(preview, json=request, headers=owner)
        assert checked.status_code == 200 and checked.json()["metadata"]["counts"]["eligible"] == 15
        changed = base64.b64encode(source + b"\n").decode()
        assert start(local, current, owner, text_base64=changed).json()["code"] == "text_file_changed"
        response = start(local, current, owner, text_base64=encoded)
        assert response.status_code == 202
        run = wait(local, response.json(), owner)
        route = f"{ROOT}/runs/{run['id']}"
        assert run["status"] == "completed" and run["result"]["kind"] == "text"
        assert local.get(route, headers=LOCAL).status_code == 404
        assert local.get(route, headers=owner).json() == run
        assert local.post(route + "/interpretation", headers=owner,
                          json={"package_id": "0" * 32, "language": "en"}).status_code == 422
        assert "Library access and learning" not in json.dumps(run)
        assert "text_base64" not in json.dumps(run)
        assert local.delete(route, headers=owner).status_code == 200
        assert local.get(route, headers=owner).status_code == 404
    model.assert_not_called()
    provider.assert_not_called()
