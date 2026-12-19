"""Unit tests for Gemini cascade priority, 404 blacklisting, RPD/RPM cooldowns, task tiers, and RAM caches."""

from io import BytesIO
import json
from unittest.mock import MagicMock
from urllib.error import HTTPError

from pydantic import SecretStr

import app.core.event_analyst as ea
from app.core.event_analyst import GeminiEventAnalystProvider, explain_run_date, generate_run_brief
from app.core.live_compare import clear_compare_brief_cache, generate_compare_brief
from app.core.live_discourse import build_collective_discourse_curation, clear_discourse_cache
from app.core.monthly_pulse import TranslateExcerptsInput, clear_pulse_caches, translate_excerpts_batch


class _FakeResp:
    status = 200

    def __init__(self, body: bytes):
        self._body = body

    def read(self, n: int = -1) -> bytes:
        return self._body[:n] if n >= 0 else self._body

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _ok_body(payload: dict) -> _FakeResp:
    body = {
        "candidates": [
            {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(payload)}]}}
        ]
    }
    return _FakeResp(json.dumps(body).encode("utf-8"))


def test_filter_and_rank_excludes_media_and_supports_helium_and_lightweight_tier():
    models = [
        {"name": "models/gemini-live-3.0", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-decisions-1.0", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-transcribe-1.0", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-lyria-music", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-nano-banana-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-helium", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
    ]
    synth = ea.filter_and_rank_gemini_models(models, tier="synthesis")
    assert synth == [
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-helium",
        "gemini-3.5-flash-lite",
    ]
    light = ea.filter_and_rank_gemini_models(models, tier="lightweight")
    assert light == [
        "gemini-3.5-flash-lite",
        "gemini-helium",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
    ]


def test_cascade_falls_past_five_exhausted_models_to_flash_lite_and_blacklists_404(monkeypatch):
    ea.clear_gemini_model_cache()
    monkeypatch.setattr(ea, "RATE_LIMIT_BACKOFF_SECONDS", 0.0)
    urls: list[str] = []

    def _opener(*_h):
        opener = MagicMock()

        def _open(req, timeout=None):
            urls.append(req.full_url)
            if "/v1beta/models?pageSize=" in req.full_url:
                return _FakeResp(json.dumps({
                    "models": [
                        {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-3.7-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-3.5-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-helium", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                    ]
                }).encode("utf-8"))
            if "gemini-2.5-flash:generateContent" in req.full_url or "gemini-helium:generateContent" in req.full_url:
                err = json.dumps({"error": {"status": "NOT_FOUND", "message": "Model not found"}}).encode("utf-8")
                raise HTTPError(req.full_url, 404, "Not Found", {}, BytesIO(err))
            if "gemini-3.5-flash-lite:generateContent" in req.full_url:
                return _ok_body({"headline": "Flash Lite OK"})
            # 3.8, 3.7, 3.6, 3.5 all daily-quota exhausted (429)
            err = json.dumps({
                "error": {
                    "status": "RESOURCE_EXHAUSTED",
                    "message": "Quota exceeded for quota metric GenerateRequestsPerDayPerProjectPerModel",
                }
            }).encode("utf-8")
            raise HTTPError(req.full_url, 429, "Too Many Requests", {}, BytesIO(err))

        opener.open.side_effect = _open
        return opener

    monkeypatch.setattr(ea, "build_opener", _opener)
    secret = SecretStr("test-deep-cascade-key")

    # Even with a legacy defunct primary model in env, cascade traverses all 6 models and lands on 3.5-flash-lite!
    p1 = GeminiEventAnalystProvider(secret, model="gemini-2.5-flash")
    res = p1.analyze("sys", {"k": 1}, tier="synthesis")
    assert res["headline"] == "Flash Lite OK"
    assert p1.model == "gemini-3.5-flash-lite"
    assert "gemini-2.5-flash" in ea._UNAVAILABLE_MODELS
    assert "gemini-helium" in ea._UNAVAILABLE_MODELS

    # Subsequent fresh provider instance NEVER retries 404-blacklisted gemini-2.5-flash or gemini-helium!
    urls.clear()
    p2 = GeminiEventAnalystProvider(secret, model="gemini-2.5-flash")
    res2 = p2.analyze("sys", {"k": 2}, tier="synthesis")
    assert res2["headline"] == "Flash Lite OK"
    assert not any("gemini-2.5-flash" in u or "gemini-helium" in u for u in urls)


def test_daily_rpd_429_sets_6h_cooldown_and_skips_backoff_immediately(monkeypatch):
    ea.clear_gemini_model_cache()
    sleep_calls: list[float] = []
    monkeypatch.setattr(ea.time, "sleep", lambda sec: sleep_calls.append(sec))
    monkeypatch.setattr(ea, "RATE_LIMIT_BACKOFF_SECONDS", 0.35)

    def _opener(*_h):
        opener = MagicMock()

        def _open(req, timeout=None):
            if "/v1beta/models?pageSize=" in req.full_url:
                return _FakeResp(json.dumps({
                    "models": [
                        {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                    ]
                }).encode("utf-8"))
            if "gemini-3.8-flash:generateContent" in req.full_url:
                err = json.dumps({
                    "error": {
                        "status": "RESOURCE_EXHAUSTED",
                        "message": "You exceeded your current quota: GenerateRequestsPerDayPerProjectPerModel (PerDay limit 20).",
                    }
                }).encode("utf-8")
                raise HTTPError(req.full_url, 429, "Too Many Requests", {}, BytesIO(err))
            if "gemini-3.6-flash:generateContent" in req.full_url:
                err = json.dumps({
                    "error": {
                        "status": "RESOURCE_EXHAUSTED",
                        "message": "Per-minute request rate limit exceeded (RPM).",
                    }
                }).encode("utf-8")
                raise HTTPError(req.full_url, 429, "Too Many Requests", {}, BytesIO(err))
            return _ok_body({"headline": "Survived RPD and RPM"})

        opener.open.side_effect = _open
        return opener

    monkeypatch.setattr(ea, "build_opener", _opener)
    secret = SecretStr("test-rpd-vs-rpm-key")
    fp = ea._key_fingerprint(secret.get_secret_value())
    p = GeminiEventAnalystProvider(secret, model="gemini-3.8-flash")
    out = p.analyze("sys", {"k": 1}, tier="synthesis")
    assert out["headline"] == "Survived RPD and RPM"
    assert p.model == "gemini-3.5-flash-lite"

    # 3.8-flash hit PerDay -> 6h daily cooldown AND zero sleep on its switch!
    until_38, is_daily_38 = ea._MODEL_RATE_LIMIT_UNTIL[(fp, "gemini-3.8-flash")]
    assert is_daily_38 is True
    assert until_38 - ea.time.monotonic() > 20_000

    # 3.6-flash hit RPM -> ~65s short cooldown AND triggered the single 0.35s backoff!
    until_36, is_daily_36 = ea._MODEL_RATE_LIMIT_UNTIL[(fp, "gemini-3.6-flash")]
    assert is_daily_36 is False
    assert 30 < (until_36 - ea.time.monotonic()) <= 70
    assert sleep_calls == [0.35]


def test_lightweight_tier_prefers_flash_lite_first_for_translation_and_discourse(monkeypatch):
    ea.clear_gemini_model_cache()
    clear_pulse_caches()
    clear_discourse_cache()
    called_models: list[str] = []

    def _opener(*_h):
        opener = MagicMock()

        def _open(req, timeout=None):
            if ":generateContent" in req.full_url:
                model_part = req.full_url.split("/models/")[1].split(":generateContent")[0]
                called_models.append(model_part)
            if "gemini-3.5-flash-lite:generateContent" in req.full_url:
                body = json.loads(req.data.decode("utf-8"))
                user_json = json.loads(body["contents"][0]["parts"][0]["text"])
                if "items" in user_json:
                    return _ok_body({"translations": ["Harika bir film."]})
                return _ok_body({
                    "headline": "Olumlu tepkiler önde",
                    "summary": "İzleyiciler filmi beğendi.",
                    "key_tensions": ["Övgü: Görsel anlatım öne çıkıyor."],
                    "caveat": "Sınırlı örneklem.",
                    "curated_voices": [{"index": 0, "dimension": "positive_support"}],
                })
            raise AssertionError(f"Lightweight tier must start on gemini-3.5-flash-lite, not {req.full_url}")

        opener.open.side_effect = _open
        return opener

    monkeypatch.setattr(ea, "build_opener", _opener)
    # Even when primary configured model is flagship 3.8-flash, lightweight tasks start on 3.5-flash-lite!
    provider = GeminiEventAnalystProvider(SecretStr("test-lightweight-tier-key"), model="gemini-3.8-flash")

    tr_res = translate_excerpts_batch(
        TranslateExcerptsInput(texts=["Great film."], target_locale="tr"),
        provider=provider,
    )
    assert tr_res["ai_status"] == "verified"
    assert tr_res["model_used"] == "gemini-3.5-flash-lite"

    summary_obj, curated, err = build_collective_discourse_curation(
        "Avengers: Doomsday",
        "tr",
        1,
        None,
        [],
        [{"id": "P1", "source": "bluesky", "excerpt": "Really loved Avengers Doomsday last night."}],
        provider=provider,
    )
    assert err is None
    assert summary_obj["ai_status"] == "verified"
    assert summary_obj["model_used"] == "gemini-3.5-flash-lite"
    assert curated == [(0, "positive_support")]
    assert called_models == ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]


def test_event_detective_and_compare_brief_ram_caches_prevent_duplicate_gemini_calls():
    ea.clear_gemini_model_cache()
    clear_compare_brief_cache()

    run = {
        "source": "wiki_pageviews",
        "scope": {"source": "wiki_pageviews", "article": "COP31", "language": "tr", "start": "2026-11-01", "end": "2026-11-15"},
        "result": {
            "kind": "wiki_pageviews",
            "data": {
                "title": "COP31",
                "language": "tr",
                "points": [
                    {"date": f"2026-11-{d:02d}", "value": 1000 if d != 8 else 9500, "status": "observed"}
                    for d in range(1, 16)
                ],
                "summary": {"total": 23500, "peak_day": "2026-11-08", "peak_views": 9500},
            },
        },
    }
    fake_ev = {
        "target_date": "2026-11-08",
        "window_start": "2026-11-06",
        "window_end": "2026-11-10",
        "sources_attempted": ["google_news:COP31"],
        "source_warnings": [],
        "evidence": [{
            "id": "E1",
            "source_type": "google_news",
            "title": "COP31 zirvesi Antalya'da başladı",
            "publisher": "AA",
            "published_date": "2026-11-08",
            "url": "https://example.com/cop31",
            "snippet": "COP31 iklim zirvesi açıldı.",
            "relevance_note": "Spike day",
        }],
    }
    spy = MagicMock()
    spy.name = "gemini"
    spy.model = "gemini-3.8-flash"
    spy.analyze.return_value = {
        "headline": "COP31 zirvesi 8 Kasım 2026 tarihinde okumaları artırdı",
        "summary": "8 Kasım 2026 tarihinde 9.500 görüntülenme ile zirve oluştu.",
        "hypotheses": [{"claim": "Zirve açılışı ilgiyi artırdı.", "evidence_ids": ["E1"], "relationship": "possible_catalyst"}],
        "divergence_or_lag_insight": "",
        "uncertainty_note": "Zaman örtüşmesi nedensellik kanıtlamaz.",
        "follow_up_questions": [],
        "abstained": False,
    }

    r1 = explain_run_date(run, "2026-11-08", "tr", provider=spy, evidence_collector=lambda *_a, **_kw: fake_ev)
    r2 = explain_run_date(run, "2026-11-08", "tr", provider=spy, evidence_collector=lambda *_a, **_kw: fake_ev)
    assert r1["ai_status"] == "verified" and r1["cached"] is False
    assert r2["ai_status"] == "verified" and r2["cached"] is True
    assert spy.analyze.call_count == 1

    b1 = generate_run_brief(run, "tr", provider=spy, evidence_collector=lambda *_a, **_kw: fake_ev)
    b2 = generate_run_brief(run, "tr", provider=spy, evidence_collector=lambda *_a, **_kw: fake_ev)
    assert b1["ai_status"] == "verified" and b1["cached"] is False
    assert b2["ai_status"] == "verified" and b2["cached"] is True
    assert spy.analyze.call_count == 2

    # Live Comparison brief RAM cache
    cmp_spy = MagicMock()
    cmp_spy.name = "gemini"
    cmp_spy.model = "gemini-3.8-flash"
    cmp_spy.analyze.return_value = {
        "headline": "ChatGPT ölçekte, Gemini ivmede önde",
        "summary": "ChatGPT yüksek okuma hacmini korurken Gemini son haftada hızlı ivmelendi.",
        "contrast_bullets": ["Ölçek: ChatGPT daha geniş tabana ulaştı."],
        "caveat": "Temsili anket değildir.",
    }
    cmp_run = {
        "result": {
            "kind": "compare_live",
            "data": {
                "topics": ["ChatGPT", "Gemini"],
                "topic_a": "ChatGPT",
                "topic_b": "Gemini",
                "start": "2026-11-01",
                "end": "2026-11-30",
                "geo": "worldwide",
                "language": "en",
                "kpi_matrix": {"a": {"discourse_sample": 10}, "b": {"discourse_sample": 8}},
                "hissiyat_diff": [],
                "theme_diff": {},
                "sides": [],
            },
        }
    }
    c1 = generate_compare_brief(cmp_run, "tr", provider=cmp_spy)
    c2 = generate_compare_brief(cmp_run, "tr", provider=cmp_spy)
    assert c1["ai_status"] == "verified" and c1["cached"] is False
    assert c2["ai_status"] == "verified" and c2["cached"] is True
    assert cmp_spy.analyze.call_count == 1


def test_helium_max_tokens_empty_output_cascades_to_flash_lite_and_strips_400_thinking(monkeypatch):
    ea.clear_gemini_model_cache()
    seen_requests: list[tuple[str, dict]] = []

    def _opener(*_h):
        opener = MagicMock()

        def _open(req, timeout=None):
            if "/v1beta/models?pageSize=" in req.full_url:
                return _FakeResp(json.dumps({
                    "models": [
                        {"name": "models/gemini-4-helium", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                    ]
                }).encode("utf-8"))
            model_part = req.full_url.split("/models/")[1].split(":generateContent")[0]
            body = json.loads(req.data.decode("utf-8"))
            seen_requests.append((model_part, body))
            if model_part == "gemini-4-helium":
                if "thinkingConfig" in body.get("generationConfig", {}):
                    err = json.dumps({"error": {"status": "INVALID_ARGUMENT", "message": "thinkingConfig unsupported"}}).encode("utf-8")
                    raise HTTPError(req.full_url, 400, "Bad Request", {}, BytesIO(err))
                # Even without thinkingConfig, Helium exhausts output budget and returns empty parts
                return _FakeResp(json.dumps({
                    "candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]
                }).encode("utf-8"))
            return _ok_body({"headline": "Flash Lite Recovered From Helium MAX_TOKENS"})

        opener.open.side_effect = _open
        return opener

    monkeypatch.setattr(ea, "build_opener", _opener)
    provider = GeminiEventAnalystProvider(SecretStr("test-helium-max-tokens-key"), model="gemini-4-helium")
    out = provider.analyze("sys", {"k": 1}, tier="synthesis")
    assert out["headline"] == "Flash Lite Recovered From Helium MAX_TOKENS"
    assert provider.model == "gemini-3.5-flash-lite"

    # 1st attempt on Helium had thinkingConfig + 4096, 2nd stripped thinkingConfig on 400, 3rd fell back to flash-lite!
    assert len(seen_requests) == 3
    assert seen_requests[0][0] == "gemini-4-helium"
    assert seen_requests[0][1]["generationConfig"]["maxOutputTokens"] == 4096
    assert seen_requests[0][1]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}
    assert seen_requests[1][0] == "gemini-4-helium"
    assert "thinkingConfig" not in seen_requests[1][1]["generationConfig"]
    assert seen_requests[1][1]["generationConfig"]["maxOutputTokens"] == 4096
    assert seen_requests[2][0] == "gemini-3.5-flash-lite"
    assert seen_requests[2][1]["generationConfig"]["maxOutputTokens"] == 4096

    # Lightweight tier uses 2048 maxOutputTokens
    seen_requests.clear()
    out_light = provider.analyze("sys", {"k": 2}, tier="lightweight")
    assert out_light["headline"] == "Flash Lite Recovered From Helium MAX_TOKENS"
    assert seen_requests[0][1]["generationConfig"]["maxOutputTokens"] == 2048


def test_discourse_query_normalization_transient_retry_and_no_negative_caching(monkeypatch):
    import app.core.live_discourse as ld
    import app.core.monthly_pulse as mp
    from app.core.research import ResearchError

    ld.clear_discourse_cache()
    mp.clear_pulse_caches()
    monkeypatch.setattr(ld, "SOCIAL_RETRY_BASE_SECONDS", 0.0)

    assert ld.normalize_discourse_search_query("Avengers: Doomsday") == "Avengers Doomsday"
    assert ld.normalize_discourse_search_query("The Odyssey (2026 film)") == "The Odyssey"
    assert ld.normalize_discourse_search_query("Ramayana: Part 1") == "Ramayana Part 1"

    # 1) Transient timeout on attempt 1 recovers on attempt 2 for Bluesky and shares normalized cache key!
    attempts = 0
    seen_params: list[dict] = []

    def flaky_fetch_json(endpoint: str, params: dict, **_kw):
        nonlocal attempts
        attempts += 1
        seen_params.append(dict(params))
        if attempts == 1:
            raise ResearchError("provider_timeout", 504, 504)
        return {
            "posts": [
                {
                    "uri": "at://did:plc:aaaaaaaaaaaaaaaaaaaaaaaa/app.bsky.feed.post/3lb4567890abc",
                    "author": {"handle": "movie_fan.bsky.social", "displayName": "Movie Fan"},
                    "record": {
                        "$type": "app.bsky.feed.post",
                        "text": "Just saw Avengers Doomsday and honestly loved the pacing and visuals!",
                        "createdAt": "2026-12-10T18:00:00Z",
                        "langs": ["en"],
                    },
                }
            ]
        }

    monkeypatch.setattr(ld, "fetch_json", flaky_fetch_json)
    res1 = ld.collect_live_discourse(
        "Avengers: Doomsday",
        "en",
        ["bluesky"],
        nlp_engine="lexical",
        without_model_mode=True,
    )
    assert attempts >= 2
    assert res1["query"] == "Avengers: Doomsday"
    assert res1["sample_size"] == 1
    assert all(p.get("q") == "Avengers Doomsday" for p in seen_params)

    # Direct verification: _fetch_social_json_with_retry retries once on transient error and succeeds on attempt 2
    retry_count = 0

    def _flaky_once(_ep, _params):
        nonlocal retry_count
        retry_count += 1
        if retry_count == 1:
            raise ResearchError("provider_timeout", 504, 504)
        return {"ok": True}

    assert ld._fetch_social_json_with_retry("https://example.test", {"q": "x"}, fetcher=_flaky_once) == {"ok": True}
    assert retry_count == 2

    # Normalized cache key matches "Avengers Doomsday" immediately with zero extra network calls!
    monkeypatch.setattr(
        ld,
        "fetch_json",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("should hit normalized RAM cache")),
    )
    res2 = ld.collect_live_discourse(
        "Avengers Doomsday",
        "en",
        ["bluesky"],
        nlp_engine="lexical",
        without_model_mode=True,
    )
    assert res2["query"] == "Avengers Doomsday"
    assert res2["sample_size"] == 1
    assert res2["cached"] is True

    # 2) Complete upstream failure MUST NOT be cached (next retry hits the network again!)
    ld.clear_discourse_cache()
    fail_calls = 0

    def always_timeout(endpoint: str, params: dict, **_kw):
        nonlocal fail_calls
        fail_calls += 1
        raise ResearchError("provider_timeout", 504, 504)

    monkeypatch.setattr(ld, "fetch_json", always_timeout)
    empty_fail = ld.collect_live_discourse(
        "Failing Topic",
        "en",
        ["bluesky"],
        nlp_engine="lexical",
        without_model_mode=True,
    )
    assert empty_fail["sample_size"] == 0
    assert fail_calls >= 2
    assert len(ld._DISCOURSE_CACHE) == 0

    prev_fail_calls = fail_calls
    ld.collect_live_discourse(
        "Failing Topic",
        "en",
        ["bluesky"],
        nlp_engine="lexical",
        without_model_mode=True,
    )
    assert fail_calls > prev_fail_calls

    # 3) stream_pulse_discourse MUST NOT negatively cache empty discourse results
    pulse_res = mp.stream_pulse_discourse(
        mp.PulseStreamInput(topic="Failing Topic", language="en", locale="tr"),
        discourse_collector=lambda *_a, **_kw: {
            "query": "Failing Topic",
            "sample_size": 0,
            "sources_active": [],
            "hissiyat_profile": None,
            "themes": [],
            "excerpts": [],
            "source_status": {"bluesky": {"status": "error"}},
            "filtering_funnel": {},
        },
    )
    assert pulse_res["sample_size"] == 0
    assert len(mp._PULSE_STREAM_CACHE) == 0


def test_trends_transient_retry_and_no_negative_caching_in_preview_and_global_map(monkeypatch):
    import app.trends_preview as tp
    import app.core.global_attention as ga
    from app.core.research import ResearchError

    monkeypatch.setattr(tp, "TRENDS_RETRY_BACKOFFS", (0.0, 0.0))
    tp.clear_trends_cache()
    ga.clear_geo_map_cache()

    # 1) Transient HTTP 429 on attempt 1 recovers on attempt 2 in run_live_trends_graph
    calls = 0

    def fake_graph(_key, **_params):
        nonlocal calls
        calls += 1
        if calls == 1:
            return None, {"reason": "request_http_error", "http_status": 429}
        return (
            {
                "lines": [
                    {
                        "term": "COP31",
                        "points": [
                            {"date": "2026-11-01", "value": 42},
                            {"date": "2026-11-02", "value": 85},
                        ],
                    }
                ]
            },
            {"discovery_attempted": True, "query_attempted": True, "http_status": 200},
        )

    out = tp.run_live_trends_graph(
        ["COP31"],
        "TR",
        "2026-11",
        "2026-11",
        SecretStr("test-trends-key"),
        graph=fake_graph,
    )
    assert calls == 2
    assert len(out["series"][0]["points"]) == 2
    assert out["cached"] is False

    # 2) Persistent HTTP 503 raises ResearchError and MUST NOT populate Trends RAM cache
    tp.clear_trends_cache()
    fail_calls = 0

    def always_503(_key, **_params):
        nonlocal fail_calls
        fail_calls += 1
        return None, {"reason": "request_http_error", "http_status": 503}

    try:
        tp.run_live_trends_graph(
            ["COP31"],
            "TR",
            "2026-11",
            "2026-11",
            SecretStr("test-trends-key"),
            graph=always_503,
        )
        raise AssertionError("Expected ResearchError")
    except ResearchError as exc:
        assert exc.code == "provider_unavailable"
    assert fail_calls == 3  # initial + 2 retries
    assert len(tp._TRENDS_CACHE) == 0

    # 3) Global Attention Map MUST NOT cache when configured Trends fails transiently while Wiki succeeds
    monkeypatch.setattr(ga, "_collect_wiki_layer", lambda *_a, **_kw: {
        "status": "ok",
        "editions_discovered": 1,
        "editions_active": 1,
        "total_views": 12000,
        "items": [{
            "edition": "en",
            "country": "US",
            "title": "COP31",
            "label_tr": "İngilizce (en.wiki)",
            "label_en": "English (en.wiki)",
            "total_views": 12000,
            "share_percent": 100.0,
            "intensity": 100.0,
            "peak_day": "2026-11-08",
            "rank": 1,
        }],
        "country_map": {"US": {"country": "US", "value": 12000, "share_percent": 100.0, "intensity": 100.0, "rank": 1}},
        "note_tr": "ok",
        "note_en": "ok",
    })
    monkeypatch.setattr(ga, "_collect_trends_layer", lambda *_a, **_kw: {
        "status": "unavailable",
        "countries_queried": 14,
        "countries_active": 0,
        "items": [],
        "country_map": {},
        "note_tr": "Geçici hata",
        "note_en": "Unavailable",
    })
    gmap = ga.build_global_attention_map(
        "COP31",
        start="2026-11-01",
        end="2026-11-15",
        trends_key=SecretStr("test-trends-key"),
    )
    assert gmap["wikipedia"]["status"] == "ok"
    assert gmap["trends"]["status"] == "unavailable"
    assert len(ga._GEO_CACHE) == 0
