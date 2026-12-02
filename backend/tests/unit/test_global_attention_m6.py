"""Unit tests for Milestone 6 (Phase A2): 2-Layer Global Attention Map Engine."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest

from app.core import global_attention
from app.core.config import Settings
from app.core.global_attention import (
    TRENDS_COUNTRY_PANEL,
    WIKI_EDITIONS,
    build_global_attention_map,
    clear_geo_map_cache,
    compute_spread_index,
    discover_multilingual_editions,
    extract_geo_map_params_from_run,
)
from app.core.research import ResearchError
from app.main import create_app

ROOT = "/api/v1/local/workspace"
LOCAL = {"X-Hissiyat-Local-Research": "1"}
HEADER = "X-Hissiyat-Workspace-Session"


@pytest.fixture(autouse=True)
def _reset_geo_cache():
    clear_geo_map_cache()
    yield
    clear_geo_map_cache()


def _fake_wiki_fetcher(url: str) -> dict:
    if "prop=langlinks" in url:
        return {
            "query": {
                "pages": [
                    {
                        "title": "Arda Güler",
                        "langlinks": [
                            {"lang": "en", "title": "Arda Güler"},
                            {"lang": "es", "title": "Arda Güler"},
                            {"lang": "de", "title": "Arda Güler"},
                            {"lang": "fr", "title": "Arda Güler"},
                            {"lang": "it", "title": "Arda Güler"},
                            {"lang": "xx", "title": "Unsupported Edition"},
                        ],
                    }
                ]
            }
        }
    if "/tr.wikipedia/" in url:
        return {"items": [{"timestamp": "2026111000", "views": 8000}, {"timestamp": "2026111100", "views": 12000}]}
    if "/en.wikipedia/" in url:
        return {"items": [{"timestamp": "2026111000", "views": 14000}, {"timestamp": "2026111100", "views": 16000}]}
    if "/es.wikipedia/" in url:
        return {"items": [{"timestamp": "2026111000", "views": 6000}, {"timestamp": "2026111100", "views": 9000}]}
    if "/de.wikipedia/" in url:
        return {"items": [{"timestamp": "2026111000", "views": 2500}, {"timestamp": "2026111100", "views": 2500}]}
    if "/fr.wikipedia/" in url:
        raise ResearchError("wiki_no_data", 502, 404)
    if "/it.wikipedia/" in url:
        return {"items": [{"timestamp": "2026111000", "views": 2000}, {"timestamp": "2026111100", "views": 3000}]}
    raise ResearchError("wiki_no_data", 502, 404)


def _fake_trends_fetcher(topic: str, cc: str, start_month: str, end_month: str) -> dict:
    scores = {
        "TR": [65.0, 95.0],
        "ES": [45.0, 75.0],
        "DE": [20.0, 30.0],
        "GB": [15.0, 25.0],
        "US": [10.0, 20.0],
        "IT": [12.0, 18.0],
        "FR": [10.0, 14.0],
    }
    if cc == "JP":
        raise RuntimeError("transient_timeout")
    if cc not in scores:
        return {"series": [{"points": []}]}
    vals = scores[cc]
    return {
        "cadence": "daily",
        "series": [
            {
                "points": [
                    {"date": "2026-11-10", "status": "observed", "value": vals[0]},
                    {"date": "2026-11-11", "status": "observed", "value": vals[1]},
                ]
            }
        ],
    }


def test_discover_multilingual_editions_filters_to_known_16_editions():
    found = discover_multilingual_editions("tr", "Arda Güler", fetcher=_fake_wiki_fetcher)
    assert set(found.keys()) == {"tr", "en", "es", "de", "fr", "it"}
    assert "xx" not in found
    assert len(WIKI_EDITIONS) == 16
    assert len(TRENDS_COUNTRY_PANEL) == 14


def test_compute_spread_index_distinguishes_hyper_local_regional_and_global():
    assert compute_spread_index([]) == {"index": 0.0, "label": "unavailable", "top3_share_percent": 0.0}
    local = compute_spread_index([96.0, 2.0, 1.0, 1.0])
    assert local["label"] == "hyper_local" and local["index"] < 35.0
    assert local["top3_share_percent"] == 99.0

    global_even = compute_spread_index([12.5] * 8)
    assert global_even["label"] == "global" and global_even["index"] == 100.0
    assert global_even["top3_share_percent"] == 37.5

    single = compute_spread_index([100.0])
    assert single["label"] == "hyper_local" and single["index"] == 0.0


def test_build_global_attention_map_combines_both_layers_and_cross_layer_contrast():
    result = build_global_attention_map(
        "Arda Güler",
        wiki_article="Arda Güler",
        base_edition="tr",
        start="2026-11-10",
        end="2026-11-11",
        trends_key=SecretStr("dummy-test-key"),
        wiki_fetcher=_fake_wiki_fetcher,
        trends_fetcher=_fake_trends_fetcher,
    )
    assert result["default_layer"] == "trends"
    assert result["wikipedia"]["status"] == "ok"
    assert result["wikipedia"]["editions_discovered"] == 6
    assert result["wikipedia"]["editions_active"] == 5  # fr failed gracefully
    assert result["wikipedia"]["total_views"] == 75000
    assert result["wikipedia"]["items"][0]["edition"] == "en"
    assert result["wikipedia"]["items"][0]["multicountry"] is True
    assert result["wikipedia"]["items"][1]["edition"] == "tr"
    assert result["wikipedia"]["country_map"]["TR"]["value"] == 20000

    assert result["trends"]["status"] == "ok"
    assert result["trends"]["countries_queried"] == 14
    assert result["trends"]["countries_active"] == 7  # partial degradation on JP & empty countries
    assert result["trends"]["items"][0]["country"] == "TR"
    assert result["trends"]["items"][0]["mean_score"] == 80.0
    assert result["trends"]["items"][0]["peak_day"] == "2026-11-11"

    contrast = result["insights"]["cross_layer_contrast"]
    assert contrast is not None
    assert contrast["overlap_countries"] >= 5
    # Search share in TR (~34.6%) > Wiki share in TR (26.7%), whereas US has high en.wiki share vs smaller US search share
    assert contrast["search_led"]["country"] in {"TR", "ES"}
    assert contrast["wiki_led"]["country"] == "US"
    assert result["insights"]["top_region"]["country"] == "TR"


def test_build_global_attention_map_degrades_cleanly_without_trends_key():
    result = build_global_attention_map(
        "Arda Güler",
        wiki_article="Arda Güler",
        base_edition="tr",
        start="2026-11-10",
        end="2026-11-11",
        trends_key=None,
        wiki_fetcher=_fake_wiki_fetcher,
    )
    assert result["trends"]["status"] == "not_configured"
    assert result["trends"]["countries_active"] == 0
    assert result["wikipedia"]["status"] == "ok"
    assert result["default_layer"] == "wikipedia"
    assert result["insights"]["top_region"]["layer"] == "wikipedia"
    assert result["insights"]["cross_layer_contrast"] is None


def test_build_global_attention_map_uses_15min_ttl_cache(monkeypatch):
    calls = {"count": 0}

    def counted_fetcher(url: str) -> dict:
        calls["count"] += 1
        return _fake_wiki_fetcher(url)

    monkeypatch.setattr(global_attention, "_fetch_json", counted_fetcher)
    first = build_global_attention_map(
        "Arda Güler",
        wiki_article="Arda Güler",
        base_edition="tr",
        start="2026-11-10",
        end="2026-11-11",
        trends_key=None,
    )
    first_calls = calls["count"]
    assert first["cached"] is False
    assert first_calls >= 6

    second = build_global_attention_map(
        "Arda Güler",
        wiki_article="Arda Güler",
        base_edition="tr",
        start="2026-11-10",
        end="2026-11-11",
        trends_key=None,
    )
    assert second["cached"] is True
    assert calls["count"] == first_calls  # zero extra HTTP requests


def test_extract_geo_map_params_from_unified_360_and_wiki_trends():
    u360_run = {
        "source": "unified_360",
        "scope": {"topic": "Kimi Antonelli", "language": "en", "window": "30d"},
        "result": {
            "kind": "unified_360",
            "data": {
                "topic": "Kimi Antonelli",
                "start": "2026-10-15",
                "end": "2026-11-14",
                "wiki": {"title": "Kimi Antonelli"},
            },
        },
    }
    params = extract_geo_map_params_from_run(u360_run)
    assert params["topic"] == "Kimi Antonelli"
    assert params["wiki_article"] == "Kimi Antonelli"
    assert params["base_edition"] == "en"
    assert params["start"] == "2026-10-15"
    assert params["end"] == "2026-11-14"


def test_geo_map_fastapi_endpoints_standalone_and_run_attached(monkeypatch):
    monkeypatch.setattr(global_attention, "_fetch_json", _fake_wiki_fetcher)
    settings = Settings(
        _env_file=None,
        environment="development",
        local_research="1",
        local_interpretation="1",
        database_user=None,
        database_password=None,
    )
    app = create_app(settings)

    with TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000)) as local:
        # 1. Capabilities advertises protocol v12
        caps = local.get(ROOT + "/capabilities", headers=LOCAL)
        assert caps.status_code == 200
        assert caps.json()["workspace_protocol"] == "research-workspace-v12"

        # 2. Standalone POST /geo-map
        res = local.post(
            ROOT + "/geo-map",
            json={"topic": "Arda Güler", "wiki_article": "Arda Güler", "language": "tr", "window": "30d"},
            headers=LOCAL,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["wikipedia"]["status"] == "ok"
        assert body["wikipedia"]["editions_active"] == 5
        assert body["trends"]["status"] == "not_configured"
        assert body["default_layer"] == "wikipedia"

        # 3. Run-attached POST /runs/{run_id}/geo-map with session cache hit on second call
        created = local.post(ROOT + "/drafts", json={"source": "unified_360"}, headers=LOCAL)
        assert created.status_code == 201
        session_token = created.headers[HEADER]
        session = app.state.research_workspace.sessions[session_token]
        expires = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        run_id = "a" * 32
        session.runs[run_id] = {
            "id": run_id,
            "source": "unified_360",
            "status": "completed",
            "expires_at": expires,
            "scope": {"topic": "Arda Güler", "language": "tr", "window": "30d"},
            "result": {
                "kind": "unified_360",
                "data": {
                    "topic": "Arda Güler",
                    "start": "2026-11-10",
                    "end": "2026-11-11",
                    "wiki": {"title": "Arda Güler"},
                },
            },
        }
        headers = {**LOCAL, HEADER: session_token}
        r1 = local.post(f"{ROOT}/runs/{run_id}/geo-map", headers=headers)
        assert r1.status_code == 200
        assert r1.json()["wikipedia"]["editions_active"] == 5

        r2 = local.post(f"{ROOT}/runs/{run_id}/geo-map", headers=headers)
        assert r2.status_code == 200
        assert r2.json()["cached"] is True

        # 4. Unsupported source returns 422 cleanly
        bad_id = "b" * 32
        session.runs[bad_id] = {
            "id": bad_id,
            "source": "text",
            "status": "completed",
            "expires_at": expires,
            "scope": {},
            "result": {"kind": "text", "data": {}},
        }
        r_bad = local.post(f"{ROOT}/runs/{bad_id}/geo-map", headers=headers)
        assert r_bad.status_code == 422


def test_scrub_pii_cop31_horizontal_divider_redos_completes_instantly():
    """Regression for COP31 Mastodon horizontal-rule GIL freeze in _TRAILING_DASH_RE / _URL_SLUG_RE."""
    import time
    from app.core.pii_scrub import scrub_pii

    adversarial_1 = "COP31 climate summit update " + ("-" * 85) + " details inside!"
    adversarial_2 = "COP31 thread " + (" - " * 60) + "important!"
    adversarial_3 = "Slug test " + "-".join(["abcd"] * 30) + "!"

    t0 = time.monotonic()
    out1 = scrub_pii(adversarial_1)
    out2 = scrub_pii(adversarial_2)
    out3 = scrub_pii(adversarial_3)
    elapsed = time.monotonic() - t0

    assert elapsed < 0.05, f"scrub_pii took {elapsed:.3f}s — catastrophic backtracking!"
    assert "COP31 climate summit update" in out1
    assert "COP31 thread" in out2
    assert "Slug test" in out3


def test_hung_60s_subcollector_returns_gracefully_within_deadline_and_never_blocks_capabilities(monkeypatch):
    """Verify a 60s hung sub-collector in BOTH run_unified_360 and build_global_attention_map:
    1. Returns HTTP 200/201 gracefully within the short wall-clock deadline via shutdown(wait=False).
    2. Never blocks concurrent GET /capabilities on uvicorn's asyncio event loop.
    """
    import asyncio
    import time
    import httpx
    from app.core import unified_study
    from app.core.unified_study import run_unified_360 as real_run_unified_360
    from app.core.global_attention import build_global_attention_map as real_build_geo_map
    import app.api.v1.research_workspace as ws_api

    def hung_60s_discourse(_scope):
        time.sleep(60.0)
        return {"status": "ok", "data": {"sample_size": 1}, "error": None}

    def fast_wiki(scope):
        return {
            "status": "ok",
            "auto_resolved": True,
            "resolved_at": "2026-11-30T10:00:00Z",
            "data": {
                "source": "wikimedia_analytics",
                "measurement": "article_pageviews",
                "edition": scope.language,
                "title": "COP31",
                "requested_title": "COP31",
                "page_id": 12345,
                "article_url": "https://en.wikipedia.org/wiki/COP31",
                "start": scope.start,
                "end": scope.end,
                "points": [
                    {"date": scope.start, "value": 1200, "status": "observed"},
                    {"date": scope.end, "value": 2400, "status": "observed"},
                ],
                "summary": {
                    "total": 3600,
                    "observed_days": 2,
                    "missing_days": 0,
                    "peak_views": 2400,
                    "peak_day": scope.end,
                    "peak_ties": 1,
                },
            },
        }

    def hung_60s_trends_country(topic: str, cc: str, start_month: str, end_month: str) -> dict:
        if cc == "JP":
            time.sleep(60.0)
        return _fake_trends_fetcher(topic, cc, start_month, end_month)

    def bounded_u360(scope, **kwargs):
        return real_run_unified_360(
            scope,
            wiki_runner=fast_wiki,
            trends_runner=lambda _s: {"status": "not_configured", "data": None, "error": "trends_not_configured"},
            discourse_runner=hung_60s_discourse,
            deadline_seconds=0.35,
        )

    def bounded_geo(topic, **kwargs):
        return real_build_geo_map(
            topic,
            wiki_article=kwargs.get("wiki_article"),
            base_edition=kwargs.get("base_edition", "en"),
            start="2026-11-10",
            end="2026-11-11",
            trends_key=SecretStr("dummy-key"),
            wiki_fetcher=_fake_wiki_fetcher,
            trends_fetcher=hung_60s_trends_country,
            use_cache=False,
            deadline_seconds=0.35,
        )

    monkeypatch.setattr(ws_api, "run_unified_360", bounded_u360)
    monkeypatch.setattr(ws_api, "build_global_attention_map", bounded_geo)
    assert unified_study.DEFAULT_UNIFIED_DEADLINE_SECONDS <= 25.0

    settings = Settings(
        _env_file=None,
        environment="development",
        local_research="1",
        local_interpretation="1",
        database_user=None,
        database_password=None,
    )
    app = create_app(settings)

    async def _exercise():
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8066") as client:
            async def _probe_capabilities_during_work():
                await asyncio.sleep(0.08)
                c_t0 = time.monotonic()
                cap_res = await client.get(ROOT + "/capabilities", headers=LOCAL)
                return cap_res.status_code, time.monotonic() - c_t0

            # 1. Test POST /runs/unified-360 with 60s hung discourse sub-collector + concurrent GET /capabilities
            t0 = time.monotonic()
            u360_res, (cap_status_1, cap_latency_1) = await asyncio.gather(
                client.post(
                    ROOT + "/runs/unified-360",
                    json={"source": "unified_360", "topic": "COP31", "language": "en", "geo": "US", "window": "30d"},
                    headers=LOCAL,
                ),
                _probe_capabilities_during_work(),
            )
            u360_elapsed = time.monotonic() - t0
            assert cap_status_1 == 200
            assert cap_latency_1 < 0.25, f"GET /capabilities blocked for {cap_latency_1:.3f}s!"
            assert u360_res.status_code == 201
            assert u360_elapsed < 1.5, f"POST /runs/unified-360 hung for {u360_elapsed:.3f}s instead of honoring deadline!"
            u360_data = u360_res.json()["result"]["data"]
            assert u360_data["sub_status"]["wiki"]["status"] == "ok"
            assert u360_data["sub_status"]["discourse"]["status"] == "unavailable"
            assert u360_data["sub_status"]["discourse"]["error"] == "subcollector_timeout"

            # 2. Test POST /geo-map with 60s hung country thread + concurrent GET /capabilities
            t1 = time.monotonic()
            geo_res, (cap_status_2, cap_latency_2) = await asyncio.gather(
                client.post(
                    ROOT + "/geo-map",
                    json={"topic": "Arda Güler", "wiki_article": "Arda Güler", "language": "tr", "window": "30d"},
                    headers=LOCAL,
                ),
                _probe_capabilities_during_work(),
            )
            geo_elapsed = time.monotonic() - t1
            assert cap_status_2 == 200
            assert cap_latency_2 < 0.25, f"GET /capabilities blocked during geo-map for {cap_latency_2:.3f}s!"
            assert geo_res.status_code == 200
            assert geo_elapsed < 1.5, f"POST /geo-map hung for {geo_elapsed:.3f}s instead of honoring deadline!"
            geo_body = geo_res.json()
            assert geo_body["wikipedia"]["status"] == "ok"
            assert geo_body["trends"]["status"] == "ok"
            assert geo_body["trends"]["countries_active"] == 7  # 7 healthy countries preserved; 8th (JP, sleeping 60s) skipped!

    asyncio.run(_exercise())


def test_standalone_and_run_geo_map_share_ttl_cache_and_deadline_parity(monkeypatch):
    """Confirm POST /geo-map (wiki_article=None) and POST /runs/{id}/geo-map (resolved wiki_article)
    share the exact same <=20s deadline and 15-minute TTL cache with zero duplicate upstream HTTP calls.
    """
    assert global_attention.DEFAULT_GEO_DEADLINE_SECONDS <= 20.0
    http_calls = {"n": 0}

    def _counting_wiki_fetcher(url: str) -> dict:
        http_calls["n"] += 1
        if "list=search" in url:
            return {"query": {"search": [{"title": "Arda Güler"}]}}
        return _fake_wiki_fetcher(url)

    monkeypatch.setattr(global_attention, "_fetch_json", _counting_wiki_fetcher)
    settings = Settings(
        _env_file=None,
        environment="development",
        local_research="1",
        local_interpretation="1",
        database_user=None,
        database_password=None,
    )
    app = create_app(settings)

    with TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000)) as local:
        # 1. Run standalone POST /geo-map with wiki_article omitted (auto-resolved to "Arda Güler")
        s_res = local.post(
            ROOT + "/geo-map",
            json={"topic": "Arda Güler", "language": "tr", "window": "custom", "start": "2026-11-10", "end": "2026-11-11"},
            headers=LOCAL,
        )
        assert s_res.status_code == 200
        assert s_res.json()["cached"] is False
        calls_after_standalone = http_calls["n"]
        assert calls_after_standalone >= 6

        # 2. Now create an active in-memory 360° run with resolved wiki.title="Arda Güler" and call POST /runs/{id}/geo-map
        created = local.post(ROOT + "/drafts", json={"source": "unified_360"}, headers=LOCAL)
        session_token = created.headers[HEADER]
        session = app.state.research_workspace.sessions[session_token]
        run_id = "c" * 32
        session.runs[run_id] = {
            "id": run_id,
            "source": "unified_360",
            "status": "completed",
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "scope": {"topic": "Arda Güler", "language": "tr", "window": "30d"},
            "result": {
                "kind": "unified_360",
                "data": {
                    "topic": "Arda Güler",
                    "start": "2026-11-10",
                    "end": "2026-11-11",
                    "wiki": {"title": "Arda Güler"},
                },
            },
        }
        r_res = local.post(f"{ROOT}/runs/{run_id}/geo-map", headers={**LOCAL, HEADER: session_token})
        assert r_res.status_code == 200
        assert r_res.json()["cached"] is True
        assert http_calls["n"] == calls_after_standalone  # ZERO duplicate upstream calls!
