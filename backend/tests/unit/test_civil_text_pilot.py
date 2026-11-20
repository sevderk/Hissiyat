import asyncio
import base64
from hashlib import sha256
import json
from threading import Event
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from app.api.v1.research_workspace import bounded_text
from app.core import civil_comments as source
from app.core.civil_text_pilot import CivilTextPilot, near_duplicate, prepare_civil_text_pilot, sample_rows
from app.core.config import Settings
from app.core.text_study import MAX_FILE, MAX_ROWS, CIVIL_PILOT_REFERENCE, TextStudyError
from app.main import create_app
from tests.unit.test_research_workspace import LOCAL, ROOT, draft, start, wait
from tests.unit.test_text_study import FIXTURE, scope


def archive_row(number, text, **extra):
    return dict.fromkeys(source.ZERO_SCORES, "0") | {
        "id": str(number), "comment_text": text, "created_date": "2016-07-28 06:32:00+00",
        "article_id": str(number), "publication_id": "22", "rating": "approved", "toxicity": "0.05",
        "toxicity_annotator_count": "12", "insult": "0", "identity_attack": "0",
    } | extra


def test_screening_separates_source_risk_and_counts_without_serializing_records():
    data = [
        archive_row(1, "The library and the courses provide support."),
        archive_row(2, "The library and the courses provide support."),
        archive_row(3, "This is an example with a contact example@example.invalid"),
        archive_row(4, "The bus in the city and the transport schedule matter.", insult="0.05"),
        archive_row(5, "This is a distinct fictional comment and it is safe.", article_id=""),
        archive_row(6, "This is another fictional comment and it is useful.", identity_attack=""),
    ]
    pilot = sample_rows(data, expected=len(data))
    record = pilot.provenance
    assert record["examined"] == 6 and record["eligible"] == record["selected"] == 1
    assert record["excluded"] == {"invalid_scope": 1, "length": 0, "privacy_or_markup": 1, "language": 0,
                                  "moderation": 0, "safety_labels": 2, "exact_duplicate": 1}
    assert sha256(pilot.data).hexdigest() == record["sample_sha256"]
    assert b"article_id" not in pilot.data and b"publication_id" not in pilot.data
    assert "The library" not in json.dumps(record) and "example@example.invalid" not in json.dumps(record)
    assert sample_rows(data, expected=6) == pilot
    with pytest.raises(ValueError, match="civil_pilot_archive_mismatch"):
        prepare_civil_text_pilot(b"wrong archive")


def test_diversity_caps_and_near_duplicates_are_deterministic():
    sentences = (
        "This public library and the local courses offer substantial help.",
        "The workshop has good information and learning opportunities.",
        "This schedule and the maps help riders find transport.",
        "The new building has many forms and better resources.",
        "These classes and the technology lessons are useful with practice.",
        "The website and the notifications are accessible.",
    )
    rows = [archive_row(i, text, article_id="11") for i, text in enumerate(sentences, 1)]
    result = sample_rows(rows, expected=len(rows))
    assert result.provenance["selected"] == 2 and result.provenance["diversity_skips"] == 4
    assert result == sample_rows(list(reversed(rows)), expected=len(rows))
    words = tuple(f"word{i}" for i in range(60))
    assert near_duplicate(words, words[:-1] + ("different",))
    assert not near_duplicate(words, tuple(reversed(words)))


def application(pilot, code):
    return create_app(Settings(_env_file=None, environment="development", local_research="1",
                               local_interpretation="0", database_name=None),
                      workspace_civil_pilot=(pilot, code))


def test_civil_scope_is_one_use_owner_bound_and_uses_server_held_bytes():
    data = FIXTURE.read_bytes()
    proof = {"sample_sha256": sha256(data).hexdigest(), "version": "mock-test-only"}
    pilot = CivilTextPilot(data, proof)
    code = "a1" * 24
    app = application(pilot, code)
    with TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000)) as local:
        private_scope = scope(data, policy="civil_pilot", review="B4B-CIVIL-01", reference=CIVIL_PILOT_REFERENCE,
                              content="comment").model_dump()
        current, owner = draft(local, scope(data).model_dump())
        _, other = draft(local, scope(data).model_dump())
        endpoint = ROOT + "/civil-pilot"
        assert local.post(endpoint, headers=owner, json={"code": "0" * 48}).status_code == 404
        descriptor = local.post(endpoint, headers=owner, json={"code": code})
        assert descriptor.status_code == 200 and descriptor.json()["provenance"] == proof
        assert local.post(endpoint, headers=other, json={"code": code}).status_code == 404
        assert local.get(endpoint, headers=other).status_code == 404
        path = f"{ROOT}/drafts/{current['id']}"
        checked = local.patch(path, headers=owner, json={"version": current["version"], "scope": private_scope})
        assert checked.status_code == 200
        current = checked.json()
        preview = local.post(path + "/text-preview", headers=owner, json={"version": current["version"]})
        assert preview.status_code == 200 and preview.json()["civil"] == proof
        assert local.post(path + "/text-preview", headers=LOCAL, json={"version": current["version"]}).status_code == 404
        forbidden = start(local, current, owner, text_base64=base64.b64encode(data).decode())
        assert forbidden.json()["code"] == "civil_pilot_unavailable"
        result = wait(local, start(local, current, owner).json(), owner)
        assert result["result"]["data"]["civil"] == proof
        assert "comment_text" not in json.dumps(result) and code not in json.dumps(result)


def stress_csv():
    def row(i):
        prefix = ("The library and the courses offer education and access resources for classes "
                  if i % 2 else "This bus and transport service needs schedule notices and updates ")
        tail = " ".join(chr(97 + index) for index in (i // 26, i % 26))
        suffix = ("training practice " if i % 3 else "budget information ") + tail
        return ((prefix + suffix + " ") * 23)[:1800] + ",en,comment\n"

    return ("text,language,kind\n" + "".join(row(i) for i in range(MAX_ROWS))).encode()


def test_maximum_workload_through_owner_preview_and_run():
    data = stress_csv()
    assert len(data) <= MAX_FILE and len(data) > 192 * 1024
    encoded = base64.b64encode(data).decode()
    app = application(None, None)
    with TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000)) as local:
        current, owner = draft(local, scope(data, question="topics").model_dump())
        path = f"{ROOT}/drafts/{current['id']}/text-preview"
        checked = local.post(path, headers=owner, json={"version": current["version"], "text_base64": encoded})
        assert checked.status_code == 200 and checked.json()["metadata"]["counts"]["eligible"] == MAX_ROWS
        run = wait(local, start(local, current, owner, text_base64=encoded).json(), owner)
        assert run["status"] == "completed"
        assert run["result"]["data"]["findings"]["modeled"] == MAX_ROWS
        assert local.post(path, headers=owner, json={"version": current["version"], "text_base64": "a" * 990000}).status_code == 413


def test_timeout_holds_slot_until_native_work_exits(monkeypatch):
    monkeypatch.setattr("app.api.v1.research_workspace.TEXT_OPERATION_SECONDS", 0.02)
    done = Event()
    state = SimpleNamespace(text_analysis_busy=True)

    async def check():
        with pytest.raises(TextStudyError, match="text_timeout"):
            await bounded_text(state, lambda: done.wait(2))
        assert state.text_analysis_busy
        done.set()
        for _ in range(50):
            if not state.text_analysis_busy:
                break
            await asyncio.sleep(0.01)
        assert not state.text_analysis_busy

    asyncio.run(check())
