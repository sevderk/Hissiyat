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
