"""Synthetic PostgreSQL tests: all DDL and rows roll back in hissiyat_test only."""

from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
import json
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.util import CommandError
import pytest
from sqlalchemy import inspect, insert, select, text, update
from sqlalchemy.exc import IntegrityError

from app.core.database import Database
from app.core.migrations import (
    BACKEND_ROOT, LATEST_REVISION, MigrationSafetyError, inspect_migration_state, migration_settings,
    validate_connection_target,
)
from app.core.schema import collection_events, data_sources, metadata, source_policies, source_records, text_versions
from app.core.workspace_history import HistoryError, history, owner_hash, table, update_history_meta

pytestmark = pytest.mark.integration


def migration_config(connection, operation="upgrade"):
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.attributes.update(connection=connection, target="test", operation=operation)
    return config


@pytest.fixture(scope="module")
def migrated_connection():
    # A module-owned transaction rolls back even the initial DDL; never downgrade/reset.
    settings = migration_settings("test")
    database = Database(settings)
    try:
        with database.connection() as connection:
            transaction = connection.begin()
            try:
                inspect_migration_state(connection, "hissiyat_test")
                command.upgrade(migration_config(connection), "head")
                yield connection
            finally:
                if transaction.is_active:
                    transaction.rollback()
    finally:
        database.close()


@pytest.fixture
def connection(migrated_connection):
    savepoint = migrated_connection.begin_nested()
    try:
        yield migrated_connection
    finally:
        if savepoint.is_active:
            savepoint.rollback()


def add_source(connection):
    return connection.execute(insert(data_sources).values(
        source_key=f"synthetic-{uuid4()}", reference="urn:synthetic:source",
    ).returning(data_sources.c.id)).scalar_one()


def add_graph(connection, source_id=None, record_identifier="synthetic-record-001"):
    source_id = source_id or add_source(connection)
    policy_id = connection.execute(insert(source_policies).values(
        source_id=source_id, policy_reference=f"urn:synthetic:policy:{uuid4()}", usage_status="unverified",
        retention_constraints="Synthetic fixture only; transaction rollback after each test.",
    ).returning(source_policies.c.id)).scalar_one()
    event_id = connection.execute(insert(collection_events).values(
        source_id=source_id, policy_id=policy_id, method="file_import", status="completed",
        occurred_at=datetime(2026, 1, 3, tzinfo=timezone.utc), source_reference="urn:synthetic:export",
    ).returning(collection_events.c.id)).scalar_one()
    record_id = connection.execute(insert(source_records).values(
        source_id=source_id, source_record_id=record_identifier, first_collection_event_id=event_id,
    ).returning(source_records.c.id)).scalar_one()
    fixtures = json.loads((Path(__file__).parents[1] / "fixtures/synthetic_contracts.json").read_text(encoding="utf-8"))
    content = fixtures["text_records"][1]["text"]
    retrieved_at = datetime(2026, 1, 2, 15, tzinfo=timezone(timedelta(hours=3)))
    version_id = connection.execute(insert(text_versions).values(
        source_id=source_id, source_record_id=record_id, collection_event_id=event_id,
        version_key="synthetic-v1", text_content=content, retrieved_at=retrieved_at,
    ).returning(text_versions.c.id)).scalar_one()
    return dict(source_id=source_id, policy_id=policy_id, event_id=event_id, record_id=record_id,
                version_id=version_id, content=content, retrieved_at=retrieved_at)


@pytest.fixture
def graph(connection):
    return add_graph(connection)


def expect_integrity(connection, statement, sqlstate):
    with pytest.raises(IntegrityError) as error:
        with connection.begin_nested():
            connection.execute(statement)
    assert error.value.orig.sqlstate == sqlstate


def test_initial_migration_revision_idempotence_and_metadata(connection):
    assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == LATEST_REVISION
    command.upgrade(migration_config(connection), "head")
    command.check(migration_config(connection, "check"))
    assert inspect_migration_state(connection, "hissiyat_test") == LATEST_REVISION


def test_saved_history_is_owned_idempotent_bounded_and_removable(connection, monkeypatch):
    class TestConnection:
        begin = staticmethod(connection.begin_nested)
        execute = staticmethod(connection.execute)

    class IsolatedStore:
        @contextmanager
        def connection(self):
            # Preserve the module transaction through a test-only savepoint.
            yield TestConnection()

    original, other = owner_hash("b" * 64), owner_hash("c" * 64)
    identifier = "d" * 32
    run = {"source": "wiki_explore", "status": "completed", "id": identifier,
           "result": {"kind": "wiki_explore", "data": {}}, "created_at": "2025-10-01T00:00:00+00:00",
           "raw_csv": "fictional", "series_interpretation": "fictional"}
    first = history(IsolatedStore(), original, "save", identifier, run)
    assert "raw_csv" not in first and "series_interpretation" not in first
    assert history(IsolatedStore(), original, "save", identifier, run) == first
    assert history(IsolatedStore(), original, "read", identifier) == first
    assert history(IsolatedStore(), other, "list") == []
    assert not history(IsolatedStore(), other, "delete", identifier)
    with pytest.raises(HistoryError, match="history_ineligible"):
        history(IsolatedStore(), original, "save", identifier, run | {"source": "trends"})
    monkeypatch.setattr("app.core.workspace_history.KEEP_RUNS", 1)
    with pytest.raises(HistoryError, match="history_limit"):
        history(IsolatedStore(), original, "save", "e" * 32, run | {"id": "e" * 32})
    expired = datetime.now(timezone.utc) - timedelta(days=1)
    connection.execute(update(table).where(table.c.owner_hash == original).values(
        saved_at=expired - timedelta(days=30), expires_at=expired))
    assert history(IsolatedStore(), original, "read", identifier) is None
    assert history(IsolatedStore(), original, "delete", identifier) is False
    assert history(IsolatedStore(), original, "save", identifier, run)["saved_at"] != first["saved_at"]
    assert history(IsolatedStore(), original, "delete", identifier)
    assert history(IsolatedStore(), original, "list") == []


def test_saved_history_persists_live_trends_and_wiki_trends_without_raw_dumps(connection):
    class TestConnection:
        begin = staticmethod(connection.begin_nested)
        execute = staticmethod(connection.execute)

    class IsolatedStore:
        @contextmanager
        def connection(self):
            yield TestConnection()

    owner = owner_hash("a" * 64)
    trends_id = "1" * 32
    wiki_trends_id = "2" * 32
    trends_run = {
        "source": "trends", "status": "completed", "id": trends_id, "fictional": False,
        "scope": {"source": "trends", "term": "yapay zeka", "start": "2026-09", "end": "2026-10", "geography": "TR"},
        "result": {"kind": "trends", "profile": "live-v1beta-graph", "data": {
            "source": "google_trends_research", "term": "yapay zeka", "cadence": "daily",
            "series": [{"term": "yapay zeka", "points": [{"date": "2026-09-01", "value": 42, "status": "observed"}], "summary": {"nonzero": 1}}],
        }},
        "created_at": "2026-11-22T12:00:00+00:00",
        "raw_provider_payload": "must-not-be-stored",
    }
    wiki_trends_run = {
        "source": "wiki_trends", "status": "completed", "id": wiki_trends_id, "fictional": False,
        "scope": {"source": "wiki_trends", "term": "yapay zeka", "geography": "TR"},
        "result": {"kind": "wiki_trends", "data": {"paired_days": 14, "direction": "same"}},
        "created_at": "2026-11-22T12:05:00+00:00",
    }
    saved_trends = history(IsolatedStore(), owner, "save", trends_id, trends_run)
    assert saved_trends["id"] == trends_id and "raw_provider_payload" not in saved_trends
    assert history(IsolatedStore(), owner, "read", trends_id) == saved_trends
    saved_cross = history(IsolatedStore(), owner, "save", wiki_trends_id, wiki_trends_run)
    assert saved_cross["id"] == wiki_trends_id
    assert {item["id"] for item in history(IsolatedStore(), owner, "list")} == {trends_id, wiki_trends_id}
    with pytest.raises(HistoryError, match="history_ineligible"):
        history(IsolatedStore(), owner, "save", "3" * 32, trends_run | {"id": "3" * 32, "fictional": True})
    assert history(IsolatedStore(), owner, "delete", trends_id)
    assert history(IsolatedStore(), owner, "delete", wiki_trends_id)


def test_saved_history_persists_discourse_aggregates_and_strips_raw_excerpts(connection):
    class TestConnection:
        begin = staticmethod(connection.begin_nested)
        execute = staticmethod(connection.execute)

    class IsolatedStore:
        @contextmanager
        def connection(self):
            yield TestConnection()

    owner = owner_hash("f" * 64)
    run_id = "9" * 32
    discourse_run = {
        "source": "discourse",
        "status": "completed",
        "id": run_id,
        "scope": {"source": "discourse", "query": "yapay zeka", "language": "tr", "sources": ["bluesky", "wikimedia_talk"]},
        "result": {"kind": "discourse", "data": {
            "query": "yapay zeka",
            "language": "tr",
            "sample_size": 5,
            "sources_requested": ["bluesky", "wikimedia_talk"],
            "sources_active": ["bluesky"],
            "source_counts": {"bluesky": 5, "wikimedia_talk": 0},
            "hissiyat_profile": {"total_analyzed": 5, "multi_label": True, "unclassified_count": 1, "dimensions": []},
            "themes": [{"id": "theme-1", "label": "gizlilik · eğitim", "size": 5, "share_percent": 100.0, "keywords": ["gizlilik"]}],
            "top_keywords": [{"term": "gizlilik", "doc_count": 3}],
            "excerpts": [{"id": "P1", "source": "bluesky", "published_at": "2026-11-02T10:00:00+00:00",
                          "dimensions": ["experience"], "excerpt": "SECRET_THIRD_PARTY_TEXT_MUST_NEVER_BE_STORED"}],
            "excerpts_stripped_on_save": False,
            "caveat": "N=5 anonymized sample.",
            "collected_at": "2026-11-02T12:00:00+00:00",
        }},
        "created_at": "2026-11-26T12:00:00+00:00",
    }
    saved = history(IsolatedStore(), owner, "save", run_id, discourse_run)
    reopened = history(IsolatedStore(), owner, "read", run_id)
    assert reopened == saved
    assert reopened["result"]["data"]["sample_size"] == 5
    assert reopened["result"]["data"]["excerpts"] == []
    assert reopened["result"]["data"]["excerpts_stripped_on_save"] is True
    raw_row = connection.execute(select(table.c.snapshot).where(table.c.run_id == run_id)).scalar_one()
    assert "SECRET_THIRD_PARTY_TEXT_MUST_NEVER_BE_STORED" not in json.dumps(raw_row)
    assert history(IsolatedStore(), owner, "delete", run_id)


def test_saved_history_m4_unified_360_privacy_meta_filter_and_delete(connection, monkeypatch):
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.main import create_app

    class TestConnection:
        begin = staticmethod(connection.begin_nested)
        execute = staticmethod(connection.execute)

    class IsolatedStore:
        @contextmanager
        def connection(self):
            yield TestConnection()

    owner_raw = "e" * 64
    owner = owner_hash(owner_raw)
    u360_id = "1" * 32
    trends_id = "2" * 32

    u360_run = {
        "source": "unified_360",
        "status": "completed",
        "id": u360_id,
        "scope": {
            "source": "unified_360", "topic": "İstanbul", "language": "tr", "geo": "TR",
            "window": "30d", "start": "2026-10-25", "end": "2026-11-23",
            "discourse_sources": ["bluesky", "mastodon"],
        },
        "result": {"kind": "unified_360", "data": {
            "topic": "İstanbul", "language": "tr", "geo": "TR", "window": "30d",
            "start": "2026-10-25", "end": "2026-11-23",
            "wiki": {
                "title": "İstanbul", "edition": "tr", "start": "2026-10-25", "end": "2026-11-23",
                "points": [{"date": "2026-11-01", "value": 4500, "status": "observed"}],
                "summary": {"total": 4500, "observed_days": 1, "missing_days": 0, "peak_views": 4500, "peak_day": "2026-11-01", "peak_ties": 1},
                "edit_activity": {"total_edits": 14, "active_days": 4, "peak_day": "2026-11-01", "peak_edits": 6, "mean_daily_edits": 0.5, "peak_ratio": 12.0, "truncated": False, "daily": []},
            },
            "trends": None,
            "anomalies": [{"date": "2026-11-01", "value": 4500, "baseline": 1000, "ratio": 4.5, "z_score": 5.2, "series_label": "Wikipedia: İstanbul", "kind": "peak"}],
            "divergences": [],
            "peak_lag": None,
            "discourse": {
                "query": "İstanbul", "language": "tr", "sample_size": 15,
                "sources_requested": ["bluesky", "mastodon"], "sources_active": ["bluesky"],
                "hissiyat_profile": {
                    "total_analyzed": 15, "multi_label": True, "unclassified_count": 5,
                    "neutral_informational_count": 5, "neutral_informational_percent": 33.3,
                    "dimensions": [{"id": "concern_critique", "count": 6, "share_percent": 40.0}],
                },
                "themes": [{"id": "theme-1", "label": "ulaşım · trafik", "size": 9, "share_percent": 60.0, "keywords": ["ulaşım", "trafik"]}],
                "excerpts": [{"id": "P1", "source": "bluesky", "published_at": "2026-11-01T10:00:00+00:00",
                              "dimensions": ["concern_critique"], "excerpt": "TOP_SECRET_U360_EXCERPT_NEVER_PERSIST"}],
                "editorial_excerpts": [{"id": "E1", "source": "wikimedia_talk", "published_at": "2026-11-01T11:00:00+00:00",
                                        "dimensions": [], "excerpt": "TOP_SECRET_U360_TALK_NEVER_PERSIST"}],
                "excerpts_stripped_on_save": False,
            },
        }},
        "created_at": "2026-11-26T10:00:00+00:00",
    }
    trends_run = {
        "source": "trends",
        "status": "completed",
        "id": trends_id,
        "scope": {"source": "trends", "term": "Formula 1", "geography": "US", "start": "2026-10", "end": "2026-11"},
        "result": {"kind": "trends", "data": {
            "source": "google_trends_research", "requested_geography": "US", "cadence": "daily",
            "series": [{"term": "Formula 1", "points": [{"date": "2026-11-02", "value": 88, "status": "observed"}], "summary": {}}],
        }},
        "created_at": "2026-11-27T10:00:00+00:00",
    }

    store = IsolatedStore()
    history(store, owner, "save", u360_id, u360_run)
    history(store, owner, "save", trends_id, trends_run)

    # Confirm ZERO raw excerpts stored in PostgreSQL JSONB
    raw_snap = connection.execute(select(table.c.snapshot).where(table.c.run_id == u360_id)).scalar_one()
    raw_json = json.dumps(raw_snap)
    assert "TOP_SECRET_U360_EXCERPT_NEVER_PERSIST" not in raw_json
    assert "TOP_SECRET_U360_TALK_NEVER_PERSIST" not in raw_json
    assert raw_snap["run"]["result"]["data"]["discourse"]["excerpts"] == []
    assert raw_snap["run"]["result"]["data"]["discourse"]["excerpts_stripped_on_save"] is True

    # Test HTTP PATCH /history/{id}, GET /history filters & pinned-first sorting, DELETE /history/{id}
    app = create_app(Settings(local_research="1", environment="development", workspace_persistence=True))
    headers = {"X-Hissiyat-Local-Research": "1", "X-Hissiyat-History-Owner": owner_raw}

    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        app.state.database = store
        patch_res = client.patch(
            f"/api/v1/local/workspace/history/{u360_id}",
            headers=headers,
            json={"custom_title": "İstanbul 360 Tez Vakası", "note": "Önemli trafik analizi", "tags": ["tez", "istanbul"], "pinned": True},
        )
        assert patch_res.status_code == 200
        patched = patch_res.json()
        assert patched["meta"]["pinned"] is True
        assert patched["meta"]["custom_title"] == "İstanbul 360 Tez Vakası"
        assert patched["meta"]["tags"] == ["tez", "istanbul"]
        assert patched["compare_summary"]["discourse_sample"] == 15

        # Pinned older run sorts BEFORE newer unpinned run
        list_all = client.get("/api/v1/local/workspace/history", headers=headers)
        assert list_all.status_code == 200
        assert [item["id"] for item in list_all.json()["runs"]] == [u360_id, trends_id]

        # Filter by q, kind, language, pinned_only
        by_q = client.get("/api/v1/local/workspace/history?q=trafik", headers=headers)
        assert [item["id"] for item in by_q.json()["runs"]] == [u360_id]

        by_kind = client.get("/api/v1/local/workspace/history?kind=trends", headers=headers)
        assert [item["id"] for item in by_kind.json()["runs"]] == [trends_id]

        by_lang = client.get("/api/v1/local/workspace/history?language=tr", headers=headers)
        assert [item["id"] for item in by_lang.json()["runs"]] == [u360_id]

        by_pin = client.get("/api/v1/local/workspace/history?pinned_only=1", headers=headers)
        assert [item["id"] for item in by_pin.json()["runs"]] == [u360_id]

        # Reopened PostgreSQL-saved 360° run (with ZERO RAM session) serves POST /runs/{id}/geo-map cleanly!
        from app.core import global_attention

        global_attention.clear_geo_map_cache()

        def _fake_ist_wiki_fetcher(url: str) -> dict:
            if "prop=langlinks" in url:
                return {
                    "query": {
                        "pages": [{
                            "title": "İstanbul",
                            "langlinks": [
                                {"lang": "en", "title": "Istanbul"},
                                {"lang": "de", "title": "Istanbul"},
                            ],
                        }]
                    }
                }
            if "/tr.wikipedia/" in url:
                return {"items": [{"timestamp": "2026110100", "views": 9500}]}
            if "/en.wikipedia/" in url:
                return {"items": [{"timestamp": "2026110100", "views": 18000}]}
            if "/de.wikipedia/" in url:
                return {"items": [{"timestamp": "2026110100", "views": 4200}]}
            return {"items": []}

        monkeypatch.setattr(global_attention, "_fetch_json", _fake_ist_wiki_fetcher)
        assert len(app.state.research_workspace.sessions) == 0  # prove zero RAM session!
        geo_pg = client.post(f"/api/v1/local/workspace/runs/{u360_id}/geo-map", headers=headers)
        assert geo_pg.status_code == 200
        geo_payload = geo_pg.json()
        assert geo_payload["topic"] == "İstanbul"
        assert geo_payload["wikipedia"]["status"] == "ok"
        assert geo_payload["wikipedia"]["editions_active"] == 3
        assert geo_payload["wikipedia"]["total_views"] == 31700
        global_attention.clear_geo_map_cache()

        # DELETE /history/{id} permanently deletes from PostgreSQL
        del_res = client.delete(f"/api/v1/local/workspace/history/{u360_id}", headers=headers)
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True

        after_del = client.get("/api/v1/local/workspace/history", headers=headers)
        assert [item["id"] for item in after_del.json()["runs"]] == [trends_id]
        assert client.delete(f"/api/v1/local/workspace/history/{trends_id}", headers=headers).status_code == 200


def test_real_driver_destination_uses_published_endpoint_not_container_port(connection):
    settings = migration_settings("test")
    validate_connection_target(connection, settings)
    info = connection.connection.driver_connection.info
    assert (info.host, info.hostaddr, info.port, info.dbname) == (
        "127.0.0.1", "127.0.0.1", 55432, "hissiyat_test",
    )
    assert connection.execute(text("SELECT current_database()")).scalar_one() == "hissiyat_test"
    # The server's internal listening port is not the client's Docker-published endpoint.
    assert connection.execute(text("SELECT current_setting('port')")).scalar_one() == "5432"


def test_expected_tables_constraints_and_indexes(connection):
    inspector = inspect(connection)
    assert set(inspector.get_table_names(schema="public")) == set(metadata.tables) | {"alembic_version"}
    for table in metadata.tables.values():
        assert inspector.get_pk_constraint(table.name)["name"] == table.primary_key.name
        expected_checks = {item.name for item in table.constraints if item.__class__.__name__ == "CheckConstraint"}
        assert {item["name"] for item in inspector.get_check_constraints(table.name)} == expected_checks
        expected_unique = {item.name for item in table.constraints if item.__class__.__name__ == "UniqueConstraint"}
        assert {item["name"] for item in inspector.get_unique_constraints(table.name)} == expected_unique
        assert {item["name"] for item in inspector.get_foreign_keys(table.name)} == {item.name for item in table.foreign_key_constraints}
        indexes = {item["name"] for item in inspector.get_indexes(table.name)}
        assert {item.name for item in table.indexes} <= indexes


def test_valid_synthetic_rows_preserve_provenance_unicode_and_unknown_retention(connection, graph):
    row = connection.execute(select(
        text_versions.c.text_content, text_versions.c.retention_until,
        source_policies.c.usage_status, collection_events.c.status, data_sources.c.source_key,
    ).select_from(text_versions.join(source_records,
        text_versions.c.source_record_id == source_records.c.id).join(collection_events,
        text_versions.c.collection_event_id == collection_events.c.id).join(source_policies,
        collection_events.c.policy_id == source_policies.c.id).join(data_sources,
        source_records.c.source_id == data_sources.c.id))).one()
    assert row.text_content == graph["content"]
    assert row.retention_until is None
    assert row.usage_status == "unverified"
    assert row.status == "completed" and row.source_key.startswith("synthetic-")


def test_missing_publication_timestamp_is_preserved(connection, graph):
    assert connection.execute(select(source_records.c.published_at)).scalar_one() is None


def test_timezone_aware_instants_are_preserved(connection, graph):
    retrieved = connection.execute(select(text_versions.c.retrieved_at)).scalar_one()
    assert retrieved.tzinfo is not None
    assert retrieved == graph["retrieved_at"]
    assert retrieved.astimezone(timezone.utc).hour == 12


def test_publication_and_retrieval_instants_remain_distinct(connection, graph):
    published = datetime(2026, 1, 1, 8, tzinfo=timezone.utc)
    connection.execute(update(source_records).values(published_at=published))
    stored = connection.execute(select(source_records.c.published_at)).scalar_one()
    retrieved = connection.execute(select(text_versions.c.retrieved_at)).scalar_one()
    assert stored.tzinfo is not None and stored == published
    assert retrieved - stored == timedelta(days=1, hours=4)


@pytest.mark.parametrize("table,id_key,column", [
    (source_policies, "policy_id", "source_id"),
    (collection_events, "event_id", "policy_id"),
    (source_records, "record_id", "first_collection_event_id"),
    (text_versions, "version_id", "source_record_id"),
    (text_versions, "version_id", "collection_event_id"),
])
def test_missing_foreign_keys_are_rejected(connection, graph, table, id_key, column):
    expect_integrity(connection, update(table).where(table.c.id == graph[id_key]).values(**{column: uuid4()}), "23503")


@pytest.mark.parametrize("relationship", ["event_policy", "record_event", "version_record", "version_event"])
def test_cross_source_relationships_are_rejected(connection, graph, relationship):
    other = add_graph(connection)
    if relationship == "event_policy":
        statement = insert(collection_events).values(source_id=other["source_id"], policy_id=graph["policy_id"],
            method="file_import", occurred_at=graph["retrieved_at"], source_reference="urn:synthetic:export")
    elif relationship == "record_event":
        statement = insert(source_records).values(source_id=other["source_id"], source_record_id="synthetic-other",
            first_collection_event_id=graph["event_id"])
    else:
        statement = insert(text_versions).values(
            source_id=other["source_id"] if relationship == "version_record" else graph["source_id"],
            source_record_id=graph["record_id"], collection_event_id=other["event_id"],
            version_key="synthetic-other", text_content="Entirely synthetic.", retrieved_at=graph["retrieved_at"],
        )
    expect_integrity(connection, statement, "23503")


def test_duplicate_source_record_identifier_is_rejected(connection, graph):
    expect_integrity(connection, insert(source_records).values(
        source_id=graph["source_id"], source_record_id="synthetic-record-001",
        first_collection_event_id=graph["event_id"],
    ), "23505")


def test_same_external_identifier_is_allowed_for_different_sources(connection, graph):
    other = add_graph(connection)
    assert other["record_id"] != graph["record_id"]
    assert len(connection.execute(select(source_records.c.id)).all()) == 2


def test_duplicate_version_key_within_record_is_rejected(connection, graph):
    expect_integrity(connection, insert(text_versions).values(
        source_id=graph["source_id"], source_record_id=graph["record_id"], collection_event_id=graph["event_id"],
        version_key="synthetic-v1", text_content="Entirely synthetic.", retrieved_at=graph["retrieved_at"],
    ), "23505")


def test_retrieval_versions_share_one_source_record(connection, graph):
    connection.execute(insert(text_versions).values(
        source_id=graph["source_id"], source_record_id=graph["record_id"], collection_event_id=graph["event_id"],
        version_key="synthetic-v2", content_reference="urn:synthetic:permitted-content",
        retrieved_at=graph["retrieved_at"] + timedelta(days=1),
    ))
    assert len(connection.execute(select(source_records.c.id)).all()) == 1
    assert len(connection.execute(select(text_versions.c.id)).all()) == 2


@pytest.mark.parametrize("status", ["unknown", "unverified", "denied"])
def test_policy_state_does_not_become_approved(connection, graph, status):
    connection.execute(update(source_policies).values(usage_status=status))
    assert connection.execute(select(source_policies.c.usage_status)).scalar_one() == status


def test_missing_policy_status_defaults_to_unknown(connection):
    source_id = add_source(connection)
    connection.execute(insert(source_policies).values(source_id=source_id, policy_reference="urn:synthetic:unknown-policy"))
    assert connection.execute(select(source_policies.c.usage_status)).scalar_one() == "unknown"


@pytest.mark.parametrize("status", ["planned", "in_progress", "completed", "partial", "failed"])
def test_collection_status_is_preserved(connection, graph, status):
    connection.execute(update(collection_events).values(status=status))
    assert connection.execute(select(collection_events.c.status)).scalar_one() == status


@pytest.mark.parametrize("table,values", [
    (source_policies, {"usage_status": "public_means_allowed"}),
    (source_policies, {"usage_status": "approved"}),
    (source_policies, {"policy_reference": " \t"}),
    (collection_events, {"method": "unapproved_method"}),
    (collection_events, {"status": "unapproved_status"}),
    (source_records, {"record_id_origin": "local"}),
    (source_records, {"record_id_origin": "other"}),
    (text_versions, {"text_content": None}),
    (text_versions, {"content_reference": "urn:synthetic:content"}),
    (text_versions, {"text_content": " \t\n"}),
    (text_versions, {"content_kind": "normalized"}),
    (text_versions, {"version_key": ""}),
])
def test_invalid_status_identifiers_and_content_are_rejected(connection, graph, table, values):
    expect_integrity(connection, update(table).values(**values), "23514")


def test_documented_local_identifier_and_normalized_content_metadata(connection, graph):
    connection.execute(update(source_records).values(record_id_origin="local", local_id_method="Synthetic export ID plus row number."))
    connection.execute(update(text_versions).values(content_kind="normalized", transformation_reference="urn:synthetic:transformation"))
    assert connection.execute(select(source_records.c.record_id_origin)).scalar_one() == "local"
    assert connection.execute(select(text_versions.c.content_kind)).scalar_one() == "normalized"


def test_guard_rejects_unexpected_schema_objects_without_removing_them(connection):
    connection.execute(text("CREATE VIEW synthetic_unexpected_guard AS SELECT 1 AS value"))
    with pytest.raises(CommandError, match="Unexpected"):
        command.upgrade(migration_config(connection), "head")
    assert connection.execute(text("SELECT value FROM synthetic_unexpected_guard")).scalar_one() == 1


def test_guard_rejects_unknown_revision_without_stamping(connection):
    connection.execute(text("UPDATE alembic_version SET version_num='synthetic_unknown_revision'"))
    with pytest.raises(CommandError, match="Unexpected migration history"):
        command.upgrade(migration_config(connection), "head")


def test_guard_rejects_unrelated_user_schema(connection):
    connection.execute(text("CREATE SCHEMA pgsynthetic_unexpected"))
    with pytest.raises(CommandError, match="Unexpected schema objects"):
        command.upgrade(migration_config(connection), "head")


def test_live_database_identity_must_match_selected_target(connection):
    with pytest.raises(MigrationSafetyError, match="does not match"):
        inspect_migration_state(connection, "hissiyat_dev")


def test_reopening_legacy_m1_saved_runs_backfills_anomalies_on_load(connection):
    """Older M1 PostgreSQL snapshots lacking `anomalies` must backfill them cleanly on GET /runs/{id}."""
    from datetime import date as dt_date
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.core.workspace_history import HISTORY_HEADER
    from app.main import create_app

    class TestConnection:
        begin = staticmethod(connection.begin_nested)
        execute = staticmethod(connection.execute)

    class IsolatedStore:
        @contextmanager
        def connection(self):
            yield TestConnection()

    raw_owner = "9" * 64
    hashed = owner_hash(raw_owner)
    start = dt_date(2026, 10, 20)
    wiki_pts = [{"date": (start + timedelta(days=i)).isoformat(), "value": 2894 if i == 13 else 43, "status": "observed"} for i in range(24)]
    trends_pts = [{"date": (start + timedelta(days=i)).isoformat(), "value": 100 if i == 13 else 25, "status": "observed"} for i in range(24)]
    gpt_pts = [{"date": (start + timedelta(days=i)).isoformat(), "value": 40, "status": "observed"} for i in range(24)]

    wt_id = "c" * 32
    legacy_wiki_trends = {
        "id": wt_id, "draft_id": "1" * 32, "version": 1, "source": "wiki_trends", "status": "completed", "fictional": False,
        "scope": {"source": "wiki_trends", "wiki": {"source": "wiki_pageviews", "title": "Kimi Antonelli", "edition": "en", "start": "2026-10-20", "end": "2026-11-12"}, "term": "Formula 1", "geography": "TR"},
        "created_at": "2026-11-22T10:00:00+00:00",
        "result": {"kind": "wiki_trends", "data": {
            "wiki": {"title": "Kimi Antonelli", "edition": "en", "points": wiki_pts, "summary": {"peak_views": 2894, "peak_day": "2026-11-02"}},
            "trends": {"term": "Formula 1", "cadence": "daily", "requested_geography": "TR", "points": trends_pts, "summary": {"peak_period": "2026-11-02", "peak_value": 100}},
            "paired_days": 24, "directions": [], "direction": None, "summaries": [], "trends_ambiguous_zero": 0,
        }},
    }
    tr_id = "d" * 32
    legacy_two_term_trends = {
        "id": tr_id, "draft_id": "2" * 32, "version": 1, "source": "trends", "status": "completed", "fictional": False,
        "scope": {"source": "trends", "term": "ai", "second_term": "chat gpt", "start": "2026-10", "end": "2026-11", "geography": "TR"},
        "created_at": "2026-11-22T10:05:00+00:00",
        "result": {"kind": "trends", "profile": "live-v1beta-graph", "data": {
            "source": "google_trends_research", "cadence": "daily", "requested_geography": "TR",
            "series": [
                {"term": "ai", "points": trends_pts, "summary": {"peak_period": "2026-11-02", "peak_value": 100, "nonzero": 24}},
                {"term": "chat gpt", "points": gpt_pts, "summary": {"peak_period": "2026-10-20", "peak_value": 40, "nonzero": 24}},
            ],
        }},
        "analysis": {"version": "observed-daily-windows-v1", "unit": "trends_api_index", "cadence": "daily", "series": []},
    }

    store = IsolatedStore()
    history(store, hashed, "save", wt_id, legacy_wiki_trends)
    history(store, hashed, "save", tr_id, legacy_two_term_trends)

    settings = Settings(_env_file=None, environment="development", local_research="1", workspace_persistence=True)
    app = create_app(settings)
    app.state.database = store
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    headers = {"X-Hissiyat-Local-Research": "1", "X-Hissiyat-History-Owner": raw_owner}

    reopened_wt = client.get(f"/api/v1/local/workspace/runs/{wt_id}", headers=headers)
    assert reopened_wt.status_code == 200
    wt_anoms = reopened_wt.json()["result"]["data"]["anomalies"]
    assert any(a["date"] == "2026-11-02" and a["value"] == 2894 for a in wt_anoms)

    reopened_tr = client.get(f"/api/v1/local/workspace/runs/{tr_id}", headers=headers)
    assert reopened_tr.status_code == 200
    tr_analysis = reopened_tr.json()["analysis"]
    assert any(a["date"] == "2026-11-02" and a["series_label"] == "ai" and a["value"] == 100 for a in tr_analysis["anomalies"])
    assert any(d["date"] == "2026-11-02" and d["leader"] == "ai" for d in tr_analysis["divergences"])


def test_saved_history_m7_text_lab_privacy_filter_and_compare(connection):
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.main import create_app

    class TestConnection:
        begin = staticmethod(connection.begin_nested)
        execute = staticmethod(connection.execute)

    class IsolatedStore:
        @contextmanager
        def connection(self):
            yield TestConnection()

    raw_owner = "c" * 64
    store = IsolatedStore()
    settings = Settings(_env_file=None, environment="development", local_research="1", workspace_persistence=True)
    app = create_app(settings)
    app.state.database = store
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    headers = {"X-Hissiyat-Local-Research": "1", "X-Hissiyat-History-Owner": raw_owner}

    secret_phrase = "CONFIDENTIAL_PARAGRAPH_MUST_NEVER_BE_PERSISTED_TO_PG"
    article = "\n\n".join([
        f"{secret_phrase} I tried the new electric bus line yesterday with @private_rider and loved the quiet ride.",
        "Commuters strongly support clean transit investments because emissions drop across downtown corridors.",
        "However drivers are deeply worried about insufficient charging stations and costly rush-hour delays.",
        "How will municipal planners expand fast chargers to suburban districts before winter?",
        "We tested the updated battery thermal software and noticed far better range consistency.",
        "Still, maintenance budget constraints remain a serious critique among local engineering teams.",
    ])

    created = client.post(
        "/api/v1/local/workspace/runs/text-lab",
        headers=headers,
        json={"title": "Electric Transit Field Study", "text": article, "language": "en", "segmentation": "article"},
    )
    assert created.status_code == 201
    session_token = created.headers["X-Hissiyat-Workspace-Session"]
    run_id = created.json()["id"]
    assert len(created.json()["result"]["data"]["segments"]) == 6

    # Save to PostgreSQL via POST /runs/{id}/save
    saved = client.post(
        f"/api/v1/local/workspace/runs/{run_id}/save",
        headers={**headers, "X-Hissiyat-Workspace-Session": session_token},
        json={"permission": True},
    )
    assert saved.status_code == 200
    assert saved.json()["saved_at"]

    # Verify ZERO raw segments / secret phrases exist in PostgreSQL JSONB
    raw_snap = connection.execute(select(table.c.snapshot).where(table.c.run_id == run_id)).scalar_one()
    raw_json = json.dumps(raw_snap)
    assert secret_phrase not in raw_json
    assert "@private_rider" not in raw_json
    assert raw_snap["run"]["result"]["data"]["segments"] == []
    assert raw_snap["run"]["result"]["data"]["excerpts_stripped_on_save"] is True
    assert len(raw_snap["run"]["result"]["data"]["flow_bins"]) >= 2

    # Filter via GET /history?kind=text_lab and check compare_summary
    hist = client.get("/api/v1/local/workspace/history?kind=text_lab", headers=headers)
    assert hist.status_code == 200
    runs = hist.json()["runs"]
    assert [r["id"] for r in runs] == [run_id]
    cs = runs[0]["compare_summary"]
    assert cs["kind"] == "text_lab"
    assert cs["discourse_sample"] == 6
    assert cs["primary_peak"]["unit"] == "words"
    assert cs["hissiyat_profile"] is not None

    # Reopen from PostgreSQL with ZERO RAM session
    app.state.research_workspace.sessions.clear()
    reopened = client.get(f"/api/v1/local/workspace/runs/{run_id}", headers=headers)
    assert reopened.status_code == 200
    reopened_data = reopened.json()["result"]["data"]
    assert reopened_data["segments"] == []
    assert reopened_data["excerpts_stripped_on_save"] is True
    assert reopened_data["nlp_engine"] == "lexical_v1"

    # Clean delete from PostgreSQL
    deleted = client.delete(f"/api/v1/local/workspace/history/{run_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True




def test_saved_history_m9_compare_live_privacy_and_kind_filter(connection, monkeypatch):
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.core.live_compare import run_live_compare_study
    from app.main import create_app
    import app.api.v1.research_workspace as rw_mod

    class TestConnection:
        begin = staticmethod(connection.begin_nested)
        execute = staticmethod(connection.execute)

    class IsolatedStore:
        @contextmanager
        def connection(self):
            yield TestConnection()

    def _side(topic: str, secret_txt: str) -> dict:
        return {
            "topic": topic, "language": "en", "geo": "worldwide", "window": "30d",
            "start": "2026-11-01", "end": "2026-11-03", "wiki_auto_resolved": False,
            "sub_status": {"wiki": {"status": "ok", "error": None}, "trends": {"status": "ok", "error": None}, "discourse": {"status": "ok", "error": None}},
            "wiki": {"title": topic, "edition": "en", "start": "2026-11-01", "end": "2026-11-03",
                     "points": [{"date": "2026-11-02", "value": 9000, "status": "observed"}],
                     "summary": {"total": 9000, "observed_days": 1, "missing_days": 0, "peak_views": 9000, "peak_day": "2026-11-02", "peak_ties": 1},
                     "edit_activity": {"total_edits": 4, "active_days": 1, "peak_day": "2026-11-02", "peak_edits": 4, "mean_daily_edits": 4.0, "peak_ratio": 1.0, "truncated": False, "daily": []}},
            "trends": {"source": "google_trends_research", "term": topic, "cadence": "daily",
                       "points": [{"date": "2026-11-02", "value": 75, "status": "observed"}]},
            "paired_days": 1, "direction": None, "directions": [], "summaries": [], "trends_ambiguous_zero": 0,
            "anomalies": [], "divergences": [], "peak_lag": None,
            "discourse": {
                "query": topic, "language": "en", "sample_size": 10,
                "sources_requested": ["bluesky"], "sources_active": ["bluesky"],
                "hissiyat_profile": {"total_analyzed": 10, "multi_label": True, "unclassified_count": 2,
                                     "neutral_informational_count": 2, "neutral_informational_percent": 20.0,
                                     "dimensions": [{"id": "positive_support", "count": 6, "share_percent": 60.0}]},
                "themes": [{"id": "theme-1", "label": "coding", "size": 6, "share_percent": 60.0, "keywords": ["coding"]}],
                "top_keywords": [{"term": "coding", "doc_count": 6}],
                "excerpts": [{"id": "P1", "source": "bluesky", "published_at": "2026-11-02T10:00:00+00:00",
                              "dimensions": ["positive_support"], "excerpt": secret_txt}],
                "editorial_excerpts": [], "excerpts_stripped_on_save": False,
            },
            "kpis": {"peak_attention": {"wiki": {"value": 9000, "date": "2026-11-02", "title": topic, "total": 9000},
                                        "trends": {"value": 75, "date": "2026-11-02", "term": topic, "cadence": "daily"}},
                     "edit_bursts": {"total_edits": 4, "active_days": 1, "peak_day": "2026-11-02", "peak_edits": 4, "peak_ratio": 1.0},
                     "peak_lag": None, "anomaly_count": 0, "discourse_sample": 10, "dominant_hissiyat": None},
            "resolved_at": "2026-11-03T00:00:00+00:00", "collected_at": "2026-11-03T00:00:00+00:00",
        }

    secrets = {
        "ChatGPT": "SECRET_COMPARE_SIDE_A_NEVER_STORE_IN_PG",
        "Gemini": "SECRET_COMPARE_SIDE_B_NEVER_STORE_IN_PG",
        "Claude": "SECRET_COMPARE_SIDE_C_NEVER_STORE_IN_PG",
    }
    monkeypatch.setattr(
        rw_mod,
        "run_live_compare_study",
        lambda scope, **_kw: run_live_compare_study(
            scope,
            side_runner=lambda c: _side(c.topic, secrets[c.topic]),
            without_model_mode=True,
        ),
    )

    app = create_app(Settings(_env_file=None, environment="development", local_research="1", workspace_persistence=True, gemini_api_key=None, nlp_engine="lexical"))
    app.state.database = IsolatedStore()
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    raw_owner = "9" * 64
    headers = {"X-Hissiyat-Local-Research": "1", "X-Hissiyat-History-Owner": raw_owner}

    created = client.post(
        "/api/v1/local/workspace/runs/compare-live",
        headers=headers,
        json={"topics": ["ChatGPT", "Gemini", "Claude"], "language": "en", "geo": "worldwide", "window": "30d"},
    )
    assert created.status_code == 201
    token = created.headers["X-Hissiyat-Workspace-Session"]
    run_id = created.json()["id"]

    saved = client.post(
        f"/api/v1/local/workspace/runs/{run_id}/save",
        headers={**headers, "X-Hissiyat-Workspace-Session": token},
        json={"permission": True},
    )
    assert saved.status_code == 200
    assert saved.json()["saved_at"]

    # Verify ZERO raw excerpts from ANY of the 3 sides exist in PostgreSQL JSONB
    raw_snap = connection.execute(select(table.c.snapshot).where(table.c.run_id == run_id)).scalar_one()
    raw_json = json.dumps(raw_snap)
    for sec in secrets.values():
        assert sec not in raw_json
    stored_data = raw_snap["run"]["result"]["data"]
    assert stored_data["excerpts_stripped_on_save"] is True
    assert stored_data["side_a"]["discourse"]["excerpts"] == []
    assert stored_data["side_b"]["discourse"]["excerpts"] == []
    assert len(stored_data["sides"]) == 3
    assert all(s["excerpts"] == [] and s["excerpts_stripped_on_save"] is True for s in stored_data["sides"])

    # Verify GET /history?kind=compare_live filters cleanly
    hist = client.get("/api/v1/local/workspace/history?kind=compare_live", headers=headers)
    assert hist.status_code == 200
    runs = hist.json()["runs"]
    assert [r["id"] for r in runs] == [run_id]
    assert runs[0]["term"] == "ChatGPT vs. Gemini vs. Claude"
    assert runs[0]["compare_summary"]["kind"] == "compare_live"

    # Clean delete
    deleted = client.delete(f"/api/v1/local/workspace/history/{run_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
