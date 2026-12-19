"""Comprehensive M2 unit & adversarial tests for Contextual AI Event Analyst,
anomaly/divergence/lag detection, dated open-source evidence retrieval,
Deterministic Claim Verification Gate, and Gemini REST provider.
"""

from datetime import date, timedelta
from io import BytesIO
import json
from time import monotonic, sleep
from unittest.mock import MagicMock, Mock
from urllib.error import HTTPError

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest

from app import local_workspace
from app.core import event_analyst, event_context, series_interpretation
from app.core.claim_verifier import verify_event_analysis
from app.core.config import Settings
from app.core.cross_study import compare_sources, compare_wiki_trends
from app.core.event_analyst import AnalystError, GeminiEventAnalystProvider, explain_run_date, generate_run_brief
from app.core.event_context import (
    _fetch_bytes,
    collect_dated_evidence,
    fetch_google_news_rss,
    fetch_wikipedia_spike_revisions,
    parse_google_news_rss,
)
from app.core.series_analysis import analyze_series, detect_anomalies, detect_divergence_and_lag
from app.main import create_app

ROOT = "/api/v1/local/workspace"
HEADER = "X-Hissiyat-Workspace-Session"
LOCAL = {"X-Hissiyat-Local-Research": "1"}


@pytest.fixture(autouse=True)
def _clear_gemini_cache():
    event_analyst.clear_gemini_model_cache()
    event_context.clear_evidence_cache()
    yield
    event_analyst.clear_gemini_model_cache()
    event_context.clear_evidence_cache()


def _make_points(start: date, values: list[float | None]) -> list[dict]:
    pts = []
    for i, val in enumerate(values):
        pts.append({
            "date": (start + timedelta(days=i)).isoformat(),
            "value": val,
            "status": "observed" if val is not None else "missing",
        })
    return pts


def _workspace_client(*, gemini_key: str | None = None, trends_key: str | None = "test-trends-key"):
    settings = Settings(
        _env_file=None,
        environment="development",
        local_research="1",
        local_interpretation="1",
        workspace_persistence=False,
        google_trends_api_key=trends_key,
        gemini_api_key=gemini_key,
    )
    app = create_app(settings)
    return app, TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))


def _create_draft(client: TestClient, scope: dict):
    created = client.post(ROOT + "/drafts", json={"source": scope["source"]}, headers=LOCAL)
    assert created.status_code == 201
    token = created.headers[HEADER]
    owner = {**LOCAL, HEADER: token}
    draft_body = created.json()
    updated = client.patch(
        f"{ROOT}/drafts/{draft_body['id']}",
        json={"version": draft_body["version"], "scope": scope},
        headers=owner,
    )
    assert updated.status_code == 200
    return updated.json(), owner


def _wait_run(client: TestClient, run: dict, headers: dict):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        current = client.get(f"{ROOT}/runs/{run['id']}", headers=headers).json()
        if current["status"] != "running":
            return current
        sleep(0.01)
    pytest.fail("Workspace run did not finish in time")


# ---------------------------------------------------------------------------
# 1. Anomaly, Divergence & Peak-Lag Detection
# ---------------------------------------------------------------------------


def test_detect_anomalies_finds_spikes_and_drops_via_rolling_median_mad():
    start = date(2026, 9, 1)
    # Stable baseline around 100, clear spike on day 12 (900), clear drop on day 22 (10)
    vals = [100, 102, 98, 101, 99, 100, 103, 97, 101, 100, 99, 102, 900, 101, 98, 100, 102, 99, 101, 98, 100, 101, 10, 100, 99, 101]
    points = _make_points(start, vals)

    anomalies = detect_anomalies(points, "pageviews", series_label="Kimi Antonelli")
    assert len(anomalies) >= 2
    dates_kinds = {(a["date"], a["kind"]) for a in anomalies}
    assert ("2026-09-13", "peak") in dates_kinds
    assert ("2026-09-23", "drop") in dates_kinds

    top = anomalies[0]
    assert top["date"] == "2026-09-13"
    assert top["series_label"] == "Kimi Antonelli"
    assert top["value"] == 900.0
    assert top["ratio"] is not None and top["ratio"] >= 8.0
    assert top["z_score"] >= 3.0


def test_detect_divergence_and_peak_lag_two_series_and_cross_source():
    start = date(2026, 10, 1)
    # Series A ("Google Trends: ai") spikes 1 day BEFORE Series B ("Wikipedia: Artificial intelligence")
    # Also on day 18, Series A spikes sharply while Series B stays completely flat (divergence)
    trends_vals = [20, 21, 19, 20, 22, 20, 19, 21, 20, 95, 30, 22, 20, 21, 20, 19, 20, 21, 88, 22, 20, 21, 20, 19, 20]
    wiki_vals = [1000, 1020, 980, 1010, 990, 1000, 1030, 970, 1000, 1050, 9500, 1800, 1010, 990, 1000, 1020, 980, 1000, 1010, 1005, 995, 1000, 1010, 990, 1000]
    trends_pts = _make_points(start, trends_vals)
    wiki_pts = _make_points(start, wiki_vals)

    divergences, lag = detect_divergence_and_lag(
        wiki_pts, "pageviews", "Wikipedia: Artificial intelligence",
        trends_pts, "trends_api_index", "Google Trends: ai",
    )
    assert lag is not None
    assert lag["first_peak_date"] == "2026-10-11"
    assert lag["second_peak_date"] == "2026-10-10"
    assert lag["abs_lag_days"] == 1
    assert lag["lead_series"] == "Google Trends: ai"

    div_dates = {item["date"] for item in divergences}
    assert "2026-10-19" in div_dates or "2026-10-10" in div_dates

    # Verify analyze_series attaches anomalies, divergences, peak_lag
    analyzed = analyze_series([wiki_pts, trends_pts], "pageviews", "daily", labels=["Series A", "Series B"])
    assert "anomalies" in analyzed and len(analyzed["anomalies"]) >= 2
    assert "divergences" in analyzed
    assert analyzed["peak_lag"] is not None

    # Verify compare_wiki_trends & compare_sources carry anomalies, divergences, peak_lag
    wiki_obj = {
        "title": "Artificial intelligence",
        "edition": "en",
        "points": wiki_pts,
        "summary": {"peak_views": 9500, "peak_day": "2026-10-11"},
    }
    trends_obj = {
        "source": "google_trends_research",
        "measurement": "consistently_scaled_search_interest",
        "requested_geography": "US",
        "geography_label_basis": "requested_parameter",
        "cadence": "daily",
        "series": [{"term": "ai", "points": trends_pts, "summary": {"peak_period": "2026-10-10", "peak_value": 95}}],
    }
    wt = compare_wiki_trends(wiki_obj, trends_obj)
    assert wt["peak_lag"]["abs_lag_days"] == 1
    assert wt["peak_lag"]["lead_series"] == "Google Trends: ai"
    assert len(wt["anomalies"]) >= 2

    we = compare_sources(wiki_obj, trends_pts)
    assert we["peak_lag"]["abs_lag_days"] == 1
    assert len(we["anomalies"]) >= 2


# ---------------------------------------------------------------------------
# 2. Zero-Bureaucracy Dated Evidence Retrieval
# ---------------------------------------------------------------------------


def test_event_context_host_allowlist_blocks_untrusted_hosts():
    with pytest.raises(ValueError, match="host_not_allowed"):
        _fetch_bytes("http://en.wikipedia.org/w/api.php")
    with pytest.raises(ValueError, match="host_not_allowed"):
        _fetch_bytes("https://evil.example/rss")


def test_fetch_wikipedia_spike_revisions_extracts_summaries_and_new_citation_delta():
    baseline_payload = {
        "query": {
            "pages": [{
                "revisions": [{
                    "revid": 1001,
                    "timestamp": "2026-09-10T12:00:00Z",
                    "slots": {"main": {"content": "Old ref {{cite web|url=https://bbc.com/old-article|title=Old Bio}}"}},
                }]
            }]
        }
    }
    spike_payload = {
        "query": {
            "pages": [{
                "revisions": [
                    {
                        "revid": 1002,
                        "timestamp": "2026-09-14T16:10:00Z",
                        "comment": "typo",  # trivial -> skipped
                        "slots": {"main": {"content": "Old ref https://bbc.com/old-article"}},
                    },
                    {
                        "revid": 1003,
                        "timestamp": "2026-09-14T18:30:00Z",
                        "comment": "/* Career */ Updated after Italian GP podium finish and contract extension",
                        "slots": {"main": {"content": (
                            "Old ref https://bbc.com/old-article "
                            "New ref {{cite news|url=https://www.reuters.com/sports/antonelli-podium-2026|title=Antonelli claims breakthrough F1 podium at Monza}} "
                            "Archive https://web.archive.org/web/20260914/https://example.com"
                        )}},
                    },
                ]
            }]
        }
    }

    calls = []

    def fake_fetcher(url: str, *, accept: str = "application/json") -> bytes:
        calls.append(url)
        if "rvlimit=15" in url:
            return json.dumps(spike_payload).encode("utf-8")
        return json.dumps(baseline_payload).encode("utf-8")

    items = fetch_wikipedia_spike_revisions("en", "Kimi Antonelli", "2026-09-14", fetcher=fake_fetcher)
    assert len(calls) == 2
    rev_items = [i for i in items if i["source_type"] == "wikipedia_revision"]
    ref_items = [i for i in items if i["source_type"] == "wikipedia_reference"]

    assert len(rev_items) == 1
    assert "Italian GP podium finish" in rev_items[0]["title"]
    assert "oldid=1003" in rev_items[0]["url"]

    # Must include the newly added Reuters citation and exclude both the old BBC ref & web.archive.org
    assert len(ref_items) == 1
    assert ref_items[0]["url"] == "https://www.reuters.com/sports/antonelli-podium-2026"
    assert ref_items[0]["publisher"] == "reuters.com"
    assert "Monza" in ref_items[0]["title"]


def test_parse_and_fetch_google_news_rss_strict_date_window_and_dedupe():
    rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Kimi Antonelli celebrates maiden F1 podium - BBC Sport</title>
        <link>https://news.google.com/rss/articles/item-in-window-1</link>
        <pubDate>Mon, 14 Sep 2026 17:00:00 GMT</pubDate>
        <source url="https://www.bbc.com">BBC Sport</source>
      </item>
      <item>
        <title>Kimi Antonelli celebrates maiden F1 podium! - Reuters</title>
        <link>https://news.google.com/rss/articles/item-dup</link>
        <pubDate>Mon, 14 Sep 2026 18:00:00 GMT</pubDate>
        <source url="https://www.reuters.com">Reuters</source>
      </item>
      <item>
        <title>Old article outside spike window - ESPN</title>
        <link>https://news.google.com/rss/articles/item-out-of-window</link>
        <pubDate>Tue, 01 Sep 2026 12:00:00 GMT</pubDate>
        <source url="https://www.espn.com">ESPN</source>
      </item>
      <item>
        <title>Future article outside window - Motorsport</title>
        <link>https://news.google.com/rss/articles/item-too-late</link>
        <pubDate>Tue, 22 Sep 2026 12:00:00 GMT</pubDate>
        <source url="https://www.motorsport.com">Motorsport</source>
      </item>
    </channel></rss>"""

    captured_urls = []

    def fake_fetcher(url: str, *, accept: str = "") -> bytes:
        captured_urls.append(url)
        return rss_xml

    items = fetch_google_news_rss("Kimi Antonelli", "2026-09-14", language="en", fetcher=fake_fetcher)
    assert len(captured_urls) == 1
    assert "after%3A2026-09-12" in captured_urls[0]
    assert "before%3A2026-09-17" in captured_urls[0]
    assert "hl=en-US" in captured_urls[0]

    # Out-of-window articles and near-duplicate headline are filtered out
    assert len(items) == 1
    assert items[0]["title"] == "Kimi Antonelli celebrates maiden F1 podium"
    assert items[0]["publisher"] == "BBC Sport"
    assert items[0]["published_date"] == "2026-09-14"
    assert items[0]["url"] == "https://news.google.com/rss/articles/item-in-window-1"

    # Malformed XML degrades gracefully to []
    assert parse_google_news_rss(b"<broken", start=date(2026, 9, 12), end=date(2026, 9, 16)) == []


def test_collect_dated_evidence_degrades_gracefully_on_partial_failure():
    run = {
        "source": "wiki_pageviews",
        "scope": {"source": "wiki_pageviews", "edition": "tr", "title": "Yapay zeka"},
        "result": {"kind": "wiki_pageviews", "data": {"title": "Yapay zeka"}},
    }

    def failing_wiki(*args, **kwargs):
        raise TimeoutError("simulated wiki timeout")

    def working_news(query, target_date, **kwargs):
        return [{
            "source_type": "google_news",
            "title": "Yeni yapay zeka düzenlemesi açıklandı",
            "publisher": "Anadolu Ajansı",
            "published_date": target_date,
            "url": "https://news.google.com/rss/articles/tr-ai-news",
            "snippet": f"Anadolu Ajansı ({target_date}): Yeni yapay zeka düzenlemesi açıklandı",
            "relevance_note": "Published in spike window",
        }]

    out = collect_dated_evidence(
        run, "2026-10-15", "tr",
        wiki_fetcher=failing_wiki,
        news_fetcher=working_news,
    )
    assert len(out["source_warnings"]) == 1
    assert out["source_warnings"][0].startswith("wikipedia:tr:")
    assert len(out["evidence"]) == 1
    assert out["evidence"][0]["id"] == "E1"
    assert out["evidence"][0]["publisher"] == "Anadolu Ajansı"


# ---------------------------------------------------------------------------
# 3. Adversarial Hallucination Tests for Deterministic Claim Verification Gate
# ---------------------------------------------------------------------------


SAMPLE_EVIDENCE = [
    {
        "id": "E1",
        "source_type": "google_news",
        "title": "Antonelli scores first Formula 1 podium at Monza",
        "publisher": "Reuters",
        "published_date": "2026-09-14",
        "url": "https://www.reuters.com/sports/antonelli-monza-2026",
        "snippet": "Reuters (2026-09-14): Kimi Antonelli finished 3rd at the Italian Grand Prix in Monza.",
    },
    {
        "id": "E2",
        "source_type": "wikipedia_revision",
        "title": "Kimi Antonelli: Added Monza podium result",
        "publisher": "Wikipedia (EN) Revisions",
        "published_date": "2026-09-14",
        "url": "https://en.wikipedia.org/w/index.php?title=Kimi_Antonelli&oldid=991234",
        "snippet": "Wikipedia (EN) edit summary on 2026-09-14: Added Monza podium result after race.",
    },
]

SAMPLE_FACTS = {
    "source": "wiki_pageviews",
    "unit": "pageviews",
    "cadence": "daily",
    "study_start": "2026-09-01",
    "study_end": "2026-09-30",
    "target_date": "2026-09-14",
    "window_start": "2026-09-12",
    "window_end": "2026-09-16",
    "date_metrics": [{
        "series_label": "Kimi Antonelli",
        "unit": "pageviews",
        "date": "2026-09-14",
        "value": 145452,
        "baseline": 18200,
        "ratio": 7.99,
        "z_score": 14.2,
    }],
}


def test_claim_verifier_blocks_fabricated_urls_bad_ids_wrong_dates_and_invented_numbers():
    adversarial_llm_output = {
        "headline": "Antonelli reached 999,999 views after secret deal https://evil-fake.invalid/scoop",
        "summary": "Pageviews spiked on 2026-09-14 (145,452 pageviews, 7.99x baseline) coinciding with Monza podium news.",
        "hypotheses": [
            # 1. Adversarial fabricated URL -> MUST be dropped and counted
            {
                "claim": "See exclusive leak at https://fake-f1-insider.invalid/secret-contract confirming transfer.",
                "evidence_ids": ["E1"],
                "relationship": "possible_catalyst",
            },
            # 2. Adversarial nonexistent evidence_id -> MUST be dropped
            {
                "claim": "FIA announced a new rule on 2026-09-14.",
                "evidence_ids": ["E99"],
                "relationship": "concurrent_coverage",
            },
            # 3. Adversarial ungrounded date / foreign year -> MUST be dropped
            {
                "claim": "A similar podium occurred on 2024-03-19 in 2021.",
                "evidence_ids": ["E1"],
                "relationship": "contextual_background",
            },
            # 4. Adversarial fabricated number (84% / 987,654 / 999x) -> MUST be dropped
            {
                "claim": "Search traffic jumped 84% with 987,654 unique fans tuning in, a 999x surge.",
                "evidence_ids": ["E1"],
                "relationship": "possible_catalyst",
            },
            # 5. Legitimate grounded claim -> MUST survive with server-side source pills
            {
                "claim": "On 2026-09-14, Kimi Antonelli reached 145,452 Wikipedia pageviews (7.99× baseline) on the same day Reuters reported his 3rd-place podium at Monza and Wikipedia editors updated his article.",
                "evidence_ids": ["E1", "E2"],
                "relationship": "possible_catalyst",
            },
        ],
        "uncertainty_note": "Pageviews do not equal unique readers.",
        "follow_up_questions": [
            {"label": "Compare with George Russell", "rationale": "Checks whether the spike was team-wide."},
            {"label": "Visit https://hallucinated.example/link", "rationale": "Should be stripped."},
        ],
        "abstained": False,
    }

    verified = verify_event_analysis(adversarial_llm_output, SAMPLE_EVIDENCE, SAMPLE_FACTS, language="en")

    assert verified["abstained"] is False
    stats = verified["verification_stats"]
    assert stats["sources_scanned"] == 2
    assert stats["claims_verified"] == 1
    assert stats["claims_dropped"] == 4
    assert stats["fabricated_urls_blocked"] >= 3  # headline + hyp1 + followup2
    assert set(stats["drop_reasons"]) == {
        "fabricated_url",
        "ungrounded_evidence_id",
        "ungrounded_date",
        "ungrounded_number",
    }

    # Headline with invented 999,999 & fabricated URL was scrubbed and replaced by verified claim fallback
    assert "999,999" not in verified["headline"]
    assert "evil-fake.invalid" not in verified["headline"]

    # Follow-up with fabricated URL was rejected while legitimate follow-up survived
    assert len(verified["follow_up_questions"]) == 1
    assert verified["follow_up_questions"][0]["label"] == "Compare with George Russell"

    # Surviving hypothesis has clickable sources attached strictly from server E1 & E2
    hyp = verified["hypotheses"][0]
    assert hyp["evidence_ids"] == ["E1", "E2"]
    assert [s["url"] for s in hyp["sources"]] == [
        "https://www.reuters.com/sports/antonelli-monza-2026",
        "https://en.wikipedia.org/w/index.php?title=Kimi_Antonelli&oldid=991234",
    ]
    assert "Temporal overlap is not proven causation" in verified["non_causation_notice"]


def test_claim_verifier_forces_honest_abstention_when_all_claims_unverified_or_no_evidence():
    # Case A: All claims dropped -> forced abstention in Turkish
    bad_output = {
        "headline": "Fake event",
        "summary": "Invented summary.",
        "hypotheses": [
            {"claim": "Ticket prices rose by 450 dollars.", "evidence_ids": ["E1"], "relationship": "possible_catalyst"},
        ],
        "abstained": False,
    }
    res_tr = verify_event_analysis(bad_output, SAMPLE_EVIDENCE, SAMPLE_FACTS, language="tr")
    assert res_tr["abstained"] is True
    assert res_tr["hypotheses"] == []
    assert res_tr["verification_stats"]["claims_dropped"] == 1
    assert "doğrulanabilir açık kaynak olayı bulunamadı" in res_tr["headline"]
    assert "nedensellik değildir" in res_tr["non_causation_notice"]

    # Case B: Zero evidence -> forced abstention even if LLM tries to return claims
    res_empty = verify_event_analysis(
        {"hypotheses": [{"claim": "Something happened.", "evidence_ids": ["E1"]}], "abstained": False},
        [],
        SAMPLE_FACTS,
        language="en",
    )
    assert res_empty["abstained"] is True
    assert res_empty["hypotheses"] == []
    assert res_empty["verification_stats"]["sources_scanned"] == 0


# ---------------------------------------------------------------------------
# 4. Server-Side Gemini REST Provider, Secret Isolation & Workspace Endpoints
# ---------------------------------------------------------------------------


def test_gemini_provider_sends_key_in_header_only_and_parses_structured_json(monkeypatch):
    captured = {}

    class FakeResp:
        status = 200

        def __init__(self, body: bytes):
            self._body = body

        def read(self, n=-1):
            return self._body[:n] if n >= 0 else self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_build_opener(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            captured["url"] = req.full_url
            captured["headers"] = dict(req.header_items())
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            inner_json = json.dumps({"headline": "Verified headline", "summary": "OK", "hypotheses": [], "abstained": True})
            wrapper = {"candidates": [{"content": {"parts": [{"text": f"```json\n{inner_json}\n```"}]}}]}
            return FakeResp(json.dumps(wrapper).encode("utf-8"))

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_build_opener)

    secret = SecretStr("fake-gemini-secret-xyz")
    provider = GeminiEventAnalystProvider(secret, model="gemini-2.5-flash")
    parsed = provider.analyze("System rules", {"target_date": "2026-09-14"})

    assert captured["url"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    assert "fake-gemini-secret-xyz" not in captured["url"]
    assert captured["headers"]["X-goog-api-key"] == "fake-gemini-secret-xyz"
    assert captured["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert parsed["headline"] == "Verified headline"


def test_gemini_provider_maps_auth_and_rate_limit_errors(monkeypatch):
    def make_opener_raising(code: int):
        def fake_build_opener(*handlers):
            opener = MagicMock()
            opener.open.side_effect = HTTPError(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
                code, "err", {}, BytesIO(b"{}"),
            )
            return opener
        return fake_build_opener

    provider = GeminiEventAnalystProvider(SecretStr("bad-key"), model="gemini-2.5-flash")

    monkeypatch.setattr(event_analyst, "build_opener", make_opener_raising(401))
    with pytest.raises(AnalystError) as exc_auth:
        provider.analyze("sys", {})
    assert exc_auth.value.code == "gemini_auth_failed"

    monkeypatch.setattr(event_analyst, "build_opener", make_opener_raising(429))
    with pytest.raises(AnalystError) as exc_rate:
        provider.analyze("sys", {})
    assert exc_rate.value.code == "gemini_rate_limited"
    assert exc_rate.value.status == 429


def test_local_workspace_loads_gemini_secret_isolated_and_model_reviewed_unlocked(tmp_path, monkeypatch):
    assert series_interpretation.MODEL_REVIEWED is True

    fake_env = tmp_path / ".env"
    fake_env.write_text(
        "HISSIYAT_GOOGLE_TRENDS_API_KEY=trends-secret-demo\n"
        "HISSIYAT_GEMINI_API_KEY=gemini-secret-demo\n"
        "HISSIYAT_GEMINI_MODEL=gemini-2.5-pro\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("HISSIYAT_GOOGLE_TRENDS_API_KEY", raising=False)
    monkeypatch.delenv("HISSIYAT_GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("HISSIYAT_GEMINI_MODEL", raising=False)

    trends_key, gemini_key, gemini_model = local_workspace.load_local_api_config(env_file=fake_env)
    assert isinstance(trends_key, SecretStr)
    assert trends_key.get_secret_value() == "trends-secret-demo"
    assert isinstance(gemini_key, SecretStr)
    assert gemini_key.get_secret_value() == "gemini-secret-demo"
    assert "gemini-secret-demo" not in repr(gemini_key)
    assert gemini_model == "gemini-2.5-pro"


def test_workspace_explain_date_and_ai_brief_endpoints_with_and_without_gemini_key(monkeypatch):
    # Create a completed live Trends 2-series comparison run ("ai" vs "chat gpt")
    start = date(2026, 9, 1)
    ai_vals = [30, 31, 29, 30, 32, 30, 29, 31, 30, 92, 35, 30, 31, 30, 29, 30, 31, 30, 32, 30, 29, 31, 30, 30, 31]
    gpt_vals = [40, 41, 39, 40, 42, 40, 39, 41, 40, 41, 40, 39, 41, 40, 40, 39, 41, 40, 42, 40, 39, 41, 40, 40, 41]

    fake_trends_result = {
        "source": "google_trends_research",
        "measurement": "consistently_scaled_search_interest",
        "requested_geography": "TR",
        "geography_label_basis": "requested_parameter",
        "start_month": "2026-09",
        "end_month": "2026-09",
        "cadence": "daily",
        "cached": False,
        "series": [
            {
                "term": "ai",
                "points": _make_points(start, ai_vals),
                "summary": {
                    "geography": "TR", "cadence": "daily", "first_period": "2026-09-01",
                    "last_period": "2026-09-25", "peak_period": "2026-09-10", "peak_value": 92,
                    "direction": "unchanged", "nonzero": 25, "ambiguous_zero": 0, "missing": 0, "suppressed": 0,
                },
            },
            {
                "term": "chat gpt",
                "points": _make_points(start, gpt_vals),
                "summary": {
                    "geography": "TR", "cadence": "daily", "first_period": "2026-09-01",
                    "last_period": "2026-09-25", "peak_period": "2026-09-05", "peak_value": 42,
                    "direction": "unchanged", "nonzero": 25, "ambiguous_zero": 0, "missing": 0, "suppressed": 0,
                },
            },
        ],
    }

    from app.api.v1 import research_workspace as rw_api
    monkeypatch.setattr(rw_api, "run_live_trends_graph", lambda *args, **kwargs: fake_trends_result)

    # Stub open-source evidence retrieval so tests remain 100% offline & deterministic
    def fake_collector(run, target_date, language="en", *, window_days=2, series_label=None, **kwargs):
        return {
            "target_date": target_date,
            "window_start": "2026-09-08",
            "window_end": "2026-09-12",
            "sources_attempted": ["google_news:ai", "google_news:chat gpt"],
            "source_warnings": [],
            "evidence": [{
                "id": "E1",
                "source_type": "google_news",
                "title": "Major AI summit launches new open benchmarks",
                "publisher": "Reuters",
                "published_date": "2026-09-10",
                "url": "https://news.google.com/rss/articles/ai-summit-2026",
                "snippet": "Reuters (2026-09-10): Major AI summit launches new open benchmarks in Europe.",
                "relevance_note": "Published 2026-09-10 in spike window",
            }],
        }

    monkeypatch.setattr(event_analyst, "collect_dated_evidence", fake_collector)
    monkeypatch.setattr(
        event_analyst,
        "explain_run_date",
        lambda run, target_date, language, *, series_label=None, provider=None: explain_run_date(
            run, target_date, language, series_label=series_label, provider=provider, evidence_collector=fake_collector,
        ),
    )
    monkeypatch.setattr(
        event_analyst,
        "generate_run_brief",
        lambda run, language, *, provider=None: generate_run_brief(
            run, language, provider=provider, evidence_collector=fake_collector,
        ),
    )
    monkeypatch.setattr(rw_api, "explain_run_date", event_analyst.explain_run_date)
    monkeypatch.setattr(rw_api, "generate_run_brief", event_analyst.generate_run_brief)

    app, client = _workspace_client(gemini_key=None)

    # 1. Capabilities endpoint reflects gemini_api_configured=False without leaking any secret
    caps = client.get(ROOT + "/capabilities", headers=LOCAL)
    assert caps.status_code == 200
    assert caps.json()["gemini_api_configured"] is False
    assert caps.json()["gemini_model"] == event_analyst.DEFAULT_GEMINI_MODEL

    # 2. Run a live 2-term Trends comparison
    draft, owner = _create_draft(client, {
        "source": "trends",
        "term": "ai",
        "second_term": "chat gpt",
        "start": "2026-09",
        "end": "2026-09",
        "geography": "TR",
    })
    started = client.post(
        ROOT + "/runs",
        json={"draft_id": draft["id"], "version": draft["version"], "permission": True},
        headers=owner,
    )
    assert started.status_code == 202
    finished = _wait_run(client, started.json(), owner)
    assert finished["status"] == "completed"
    assert len(finished["analysis"]["anomalies"]) >= 1
    assert len(finished["analysis"]["divergences"]) >= 1

    # 3. Call /explain-date WITHOUT Gemini key -> returns key_missing + dated evidence + anomalies!
    no_key = client.post(
        f"{ROOT}/runs/{finished['id']}/explain-date",
        json={"date": "2026-09-10", "language": "en", "series_label": "ai"},
        headers=owner,
    )
    assert no_key.status_code == 200
    no_key_body = no_key.json()
    assert no_key_body["ai_status"] == "key_missing"
    assert no_key_body["analysis"] is None
    assert len(no_key_body["evidence"]) == 1
    assert no_key_body["evidence"][0]["id"] == "E1"
    assert len(no_key_body["anomalies"]) >= 1

    # 4. Inject a mocked EventAnalystProvider -> verified synthesis + session cache hit on repeat call
    mock_provider = Mock()
    mock_provider.name = "gemini"
    mock_provider.model = "gemini-2.5-flash"
    mock_provider.analyze.return_value = {
        "headline": "Search interest for ai spiked on 2026-09-10 alongside summit coverage",
        "summary": "On 2026-09-10, search interest for ai reached 92 while chat gpt stayed at 41, coinciding with Reuters coverage of the AI summit.",
        "hypotheses": [{
            "claim": "On 2026-09-10, Reuters reported a major AI summit launching new open benchmarks, coinciding with the ai search index reaching 92.",
            "evidence_ids": ["E1"],
            "relationship": "possible_catalyst",
        }],
        "divergence_or_lag_insight": "On 2026-09-10, ai jumped to 92 while chat gpt remained flat at 41.",
        "uncertainty_note": "Relative search interest does not show absolute search counts.",
        "follow_up_questions": [{"label": "Check Wikipedia pageviews for AI", "rationale": "Cross-checks reading interest."}],
        "abstained": False,
    }
    app.state.event_analyst_provider = mock_provider

    first_ai = client.post(
        f"{ROOT}/runs/{finished['id']}/explain-date",
        json={"date": "2026-09-10", "language": "en", "series_label": "ai"},
        headers=owner,
    )
    assert first_ai.status_code == 200
    body1 = first_ai.json()
    assert body1["ai_status"] == "verified"
    assert body1["cached"] is False
    assert body1["verification_stats"]["claims_verified"] == 1
    assert body1["analysis"]["hypotheses"][0]["sources"][0]["url"] == "https://news.google.com/rss/articles/ai-summit-2026"
    assert mock_provider.analyze.call_count == 1

    # Second identical call is served from session cache without calling Gemini again
    second_ai = client.post(
        f"{ROOT}/runs/{finished['id']}/explain-date",
        json={"date": "2026-09-10", "language": "en", "series_label": "ai"},
        headers=owner,
    )
    assert second_ai.status_code == 200
    assert second_ai.json()["cached"] is True
    assert mock_provider.analyze.call_count == 1

    # 5. Call /ai-brief -> synthesizes overall study brief with divergence insight
    brief = client.post(
        f"{ROOT}/runs/{finished['id']}/ai-brief",
        json={"language": "en"},
        headers=owner,
    )
    assert brief.status_code == 200
    brief_body = brief.json()
    assert brief_body["mode"] == "ai_brief"
    assert brief_body["ai_status"] == "verified"
    assert brief_body["analysis"]["divergence_or_lag_insight"] is not None
    assert mock_provider.analyze.call_count == 2


# ---------------------------------------------------------------------------
# 5. M2 Bug-Fix Regressions: Flat-Baseline Spikes, Saved Run Backfill,
#    HTTP 200 Evidence Fallback on Gemini Errors, and os.environ Precedence
# ---------------------------------------------------------------------------


def test_detect_anomalies_handles_flat_baseline_massive_spike_and_trends_zeros():
    # (a) Kimi Antonelli style flat baseline (~43 views, MAD == 0 across many days) + 2,894 spike on 2026-11-02
    start = date(2026, 10, 20)
    antonelli_vals = [43] * 13 + [2894] + [43] * 12
    wiki_pts = _make_points(start, antonelli_vals)
    wiki_anoms = detect_anomalies(wiki_pts, "pageviews", series_label="Wikipedia: Kimi Antonelli")
    assert len(wiki_anoms) >= 1
    assert wiki_anoms[0]["date"] == "2026-11-02"
    assert wiki_anoms[0]["value"] == 2894
    assert wiki_anoms[0]["kind"] == "peak"
    assert wiki_anoms[0]["ratio"] >= 60.0

    # (b) 2-term Trends ("ai" vs "chat gpt"): 50 -> 100 spike on 2026-09-21 + gradual peak
    t_start = date(2026, 9, 1)
    ai_vals = [50, 52, 49, 51, 50, 53, 48, 50, 52, 51, 50, 49, 51, 50, 52, 50, 51, 49, 50, 52, 100, 54, 51, 50, 49]
    gpt_vals = [40, 41, 39, 40, 42, 40, 39, 41, 40, 40, 41, 39, 40, 41, 40, 39, 41, 40, 40, 41, 42, 40, 39, 41, 40]
    analyzed = analyze_series(
        [_make_points(t_start, ai_vals), _make_points(t_start, gpt_vals)],
        "trends_api_index",
        "daily",
        labels=["ai", "chat gpt"],
    )
    assert any(a["date"] == "2026-09-21" and a["series_label"] == "ai" and a["value"] == 100 for a in analyzed["anomalies"])
    assert any(d["date"] == "2026-09-21" and d["leader"] == "ai" for d in analyzed["divergences"])

    # (c) Low-volume Trends term with mostly 0s jumping to 100 -> still detected!
    zero_heavy = [0] * 10 + [100] + [0] * 9
    zero_anoms = detect_anomalies(_make_points(t_start, zero_heavy), "trends_api_index", series_label="niche term")
    assert len(zero_anoms) == 1
    assert zero_anoms[0]["date"] == "2026-09-11"
    assert zero_anoms[0]["value"] == 100


def test_local_workspace_os_environ_overrides_dotenv_and_survives_blank_db_password(tmp_path, monkeypatch):
    # Blank HISSIYAT_DATABASE_PASSWORD previously triggered Settings ValidationError and wiped all keys!
    fake_env = tmp_path / ".env"
    fake_env.write_text(
        "HISSIYAT_DATABASE_PASSWORD=\n"
        "HISSIYAT_GOOGLE_TRENDS_API_KEY=from-dotenv-trends\n"
        "HISSIYAT_GEMINI_API_KEY=from-dotenv-gemini\n"
        "HISSIYAT_GEMINI_MODEL=gemini-2.5-flash\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HISSIYAT_GEMINI_API_KEY", "from-powershell-env-gemini")
    monkeypatch.setenv("HISSIYAT_GEMINI_MODEL", "gemini-2.5-pro")
    monkeypatch.delenv("HISSIYAT_GOOGLE_TRENDS_API_KEY", raising=False)

    trends_key, gemini_key, gemini_model = local_workspace.load_local_api_config(env_file=fake_env)
    assert trends_key is not None and trends_key.get_secret_value() == "from-dotenv-trends"
    assert gemini_key is not None and gemini_key.get_secret_value() == "from-powershell-env-gemini"
    assert gemini_model == "gemini-2.5-pro"


def test_gemini_provider_handles_thought_parts_and_thinking_config_retry(monkeypatch):
    calls = []

    class FakeResp:
        status = 200

        def __init__(self, body: bytes):
            self._body = body

        def read(self, n=-1):
            return self._body[:n] if n >= 0 else self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_build_opener(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            payload = json.loads(req.data.decode("utf-8"))
            calls.append((payload, timeout))
            if len(calls) == 1:
                err_body = json.dumps({"error": {"status": "INVALID_ARGUMENT", "message": "Unknown field thinkingConfig"}}).encode("utf-8")
                raise HTTPError(req.full_url, 400, "Bad Request", {}, BytesIO(err_body))
            resp_json = {
                "candidates": [{
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"thought": True, "text": "Internal reasoning that is not JSON"},
                            {"text": json.dumps({"headline": "Clean JSON", "summary": "OK", "hypotheses": [], "abstained": True})},
                        ]
                    },
                }]
            }
            return FakeResp(json.dumps(resp_json).encode("utf-8"))

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_build_opener)
    provider = GeminiEventAnalystProvider(SecretStr("test-key-123"), model="gemini-2.5-flash")
    out = provider.analyze("sys", {"a": 1})
    assert out["headline"] == "Clean JSON"
    assert len(calls) == 2
    assert calls[0][1] == 15
    assert calls[0][0]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}
    assert "thinkingConfig" not in calls[1][0]["generationConfig"]


@pytest.mark.parametrize("error_kind,expected_code,expected_http", [
    ("403", "gemini_auth_failed", 403),
    ("404", "gemini_model_not_found", 404),
    ("429", "gemini_rate_limited", 429),
    ("timeout", "gemini_timeout", None),
])
def test_explain_date_returns_http_200_with_evidence_and_sanitized_ai_error_on_gemini_failure(
    monkeypatch, error_kind, expected_code, expected_http,
):
    secret_key = "AIzaSyFAKEKEYSHOULDNEVERLEAK12345"

    def fake_build_opener(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            if error_kind == "timeout":
                raise TimeoutError("timed out")
            status = int(error_kind)
            # Deliberately echo secret key in simulated Google error to verify redaction!
            err_body = json.dumps({
                "error": {
                    "status": "PERMISSION_DENIED" if status == 403 else "NOT_FOUND" if status == 404 else "RESOURCE_EXHAUSTED",
                    "message": f"Rejected request for key={secret_key} on model",
                }
            }).encode("utf-8")
            raise HTTPError(req.full_url, status, "err", {}, BytesIO(err_body))

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_build_opener)

    def fake_collector(run, target_date, language="en", *, window_days=2, series_label=None, **kwargs):
        return {
            "target_date": target_date,
            "window_start": "2026-10-31",
            "window_end": "2026-11-04",
            "sources_attempted": ["wikipedia:en:Kimi Antonelli", "google_news:Kimi Antonelli"],
            "source_warnings": [],
            "evidence": [
                {
                    "id": "E1",
                    "source_type": "wikipedia_revision",
                    "title": "Kimi Antonelli: Added race result",
                    "publisher": "Wikipedia (EN) Revisions",
                    "published_date": "2026-11-02",
                    "url": "https://en.wikipedia.org/w/index.php?title=Kimi_Antonelli&oldid=5555",
                    "snippet": "Added race result on 2026-11-02.",
                },
                {
                    "id": "E2",
                    "source_type": "google_news",
                    "title": "Kimi Antonelli headlines Formula 1 weekend",
                    "publisher": "BBC Sport",
                    "published_date": "2026-11-02",
                    "url": "https://news.google.com/rss/articles/antonelli-f1",
                    "snippet": "BBC Sport (2026-11-02): Kimi Antonelli headlines Formula 1 weekend.",
                },
            ],
        }

    from app.api.v1 import research_workspace as rw_api
    monkeypatch.setattr(
        rw_api,
        "explain_run_date",
        lambda run, target_date, language, *, series_label=None, provider=None, provider_error=None: explain_run_date(
            run, target_date, language,
            series_label=series_label, provider=provider, provider_error=provider_error, evidence_collector=fake_collector,
        ),
    )

    app, client = _workspace_client(gemini_key=secret_key)
    caps = client.get(ROOT + "/capabilities", headers=LOCAL)
    assert caps.status_code == 200
    assert caps.json()["gemini_api_configured"] is True
    assert caps.json()["workspace_protocol"] == "research-workspace-v17"

    # Seed an older M1-style completed wiki_trends run WITHOUT anomalies in session to verify backfill + fallback!
    created = client.post(ROOT + "/drafts", json={"source": "trends"}, headers=LOCAL)
    assert created.status_code == 201
    token = created.headers[HEADER]
    session = app.state.research_workspace.sessions[token]
    run_id = "a" * 32
    start = date(2026, 10, 20)
    wiki_pts = _make_points(start, [43] * 13 + [2894] + [43] * 10)
    trends_pts = _make_points(start, [20] * 13 + [100] + [20] * 10)
    session.runs[run_id] = {
        "id": run_id,
        "draft_id": "b" * 32,
        "version": 1,
        "source": "wiki_trends",
        "scope": {
            "source": "wiki_trends",
            "wiki": {"source": "wiki_pageviews", "title": "Kimi Antonelli", "edition": "en", "start": "2026-10-20", "end": "2026-11-12"},
            "term": "Formula 1",
            "geography": "TR",
        },
        "status": "completed",
        "created_at": "2026-11-20T10:00:00+00:00",
        "expires_at": "2026-12-20T10:00:00+00:00",
        "result": {
            "kind": "wiki_trends",
            "data": {
                "wiki": {"title": "Kimi Antonelli", "edition": "en", "points": wiki_pts, "summary": {"peak_views": 2894, "peak_day": "2026-11-02"}},
                "trends": {"term": "Formula 1", "cadence": "daily", "requested_geography": "TR", "points": trends_pts, "summary": {"peak_period": "2026-11-02", "peak_value": 100}},
                "paired_days": 24,
                "directions": [],
                "direction": None,
                "summaries": [],
                "trends_ambiguous_zero": 0,
                # Intentionally OMITTING anomalies / divergences / peak_lag to simulate an M1 run!
            },
        },
    }
    owner = {**LOCAL, HEADER: token}

    # 1. GET /runs/{id} backfills anomalies live
    loaded = client.get(f"{ROOT}/runs/{run_id}", headers=owner)
    assert loaded.status_code == 200
    loaded_anoms = loaded.json()["result"]["data"]["anomalies"]
    assert any(a["date"] == "2026-11-02" and a["value"] == 2894 for a in loaded_anoms)

    # 2. POST /runs/{id}/explain-date STILL returns HTTP 200 with E1..E2 + sanitized ai_error
    resp = client.post(
        f"{ROOT}/runs/{run_id}/explain-date",
        json={"date": "2026-11-02", "language": "tr"},
        headers=owner,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_status"] == "provider_error"
    assert body["analysis"] is None
    assert len(body["evidence"]) == 2
    assert [e["id"] for e in body["evidence"]] == ["E1", "E2"]
    assert len(body["anomalies"]) >= 1
    assert body["ai_error"]["code"] == expected_code
    assert body["ai_error"]["http_status"] == expected_http
    assert secret_key not in json.dumps(body)
    assert len(body["ai_error"]["detail"]) <= 320
    # Failed provider responses must NOT be cached
    assert session.event_analyses.get(run_id, {}) == {}


def test_filter_and_rank_gemini_models_excludes_specialized_and_prefers_stable_flash_before_flash_lite():
    models = [
        {"name": "models/gemini-omni-1.2-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-tts", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-native-audio", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-live-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-video-1.0", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-robotics-er-1.5", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-computer-use-preview", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-embedding-001", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/aqa", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/imagen-3.0-generate-002", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/veo-2.0-generate-001", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/learnlm-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-exp", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-only-embed", "supportedGenerationMethods": ["embedContent"]},
        {"name": "models/gemini-3-flash-preview", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.0-flash-lite", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
    ]
    ranked = event_analyst.filter_and_rank_gemini_models(models)
    assert ranked == [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-2.5-pro",
        "gemini-3-flash-preview",
    ]


def test_gemini_provider_cascades_across_404_and_429_and_caches_working_model(monkeypatch):
    urls_called = []

    class FakeResp:
        status = 200

        def __init__(self, body: bytes):
            self._body = body

        def read(self, n=-1):
            return self._body[:n] if n >= 0 else self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_build_opener(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            urls_called.append(req.full_url)
            if "/v1beta/models?pageSize=" in req.full_url:
                return FakeResp(json.dumps({
                    "models": [
                        {"name": "models/gemini-omni-1.2-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.5-flash-tts", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.0-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
                    ]
                }).encode("utf-8"))
            if "gemini-2.5-flash:generateContent" in req.full_url:
                err = json.dumps({"error": {"status": "NOT_FOUND", "message": "Model not found"}}).encode("utf-8")
                raise HTTPError(req.full_url, 404, "Not Found", {}, BytesIO(err))
            if "gemini-2.5-flash-lite:generateContent" in req.full_url:
                err = json.dumps({"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}}).encode("utf-8")
                raise HTTPError(req.full_url, 429, "Too Many Requests", {}, BytesIO(err))
            if "gemini-2.0-flash:generateContent" in req.full_url:
                body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"headline": "Worked", "summary": "OK", "hypotheses": [], "abstained": True})}]}}]}
                return FakeResp(json.dumps(body).encode("utf-8"))
            raise AssertionError(f"Unexpected model called: {req.full_url}")

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_build_opener)
    secret = SecretStr("test-cascade-key-999")

    # First call: 2.5-flash (404) -> ListModels -> 2.5-flash-lite (429) -> 2.0-flash (200)
    provider1 = GeminiEventAnalystProvider(secret, model="gemini-2.5-flash")
    result1 = provider1.analyze("sys", {"k": "v"})
    assert result1["headline"] == "Worked"
    assert provider1.model == "gemini-2.0-flash"
    assert not any("omni" in u or "tts" in u for u in urls_called)

    # Second fresh provider instance for same key hits cached gemini-2.0-flash directly (only 1 HTTP call!)
    urls_called.clear()
    provider2 = GeminiEventAnalystProvider(secret, model="gemini-2.5-flash")
    result2 = provider2.analyze("sys", {"k": "v2"})
    assert result2["headline"] == "Worked"
    assert provider2.model == "gemini-2.0-flash"
    assert urls_called == ["https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"]
    assert event_analyst.get_cached_gemini_model(secret, "gemini-2.5-flash") == "gemini-2.0-flash"


def test_gemini_provider_cascade_caps_at_five_and_reports_tried_models_summary(monkeypatch):
    class FakeResp:
        status = 200

        def __init__(self, body: bytes):
            self._body = body

        def read(self, n=-1):
            return self._body[:n] if n >= 0 else self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_build_opener(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            if "/v1beta/models?pageSize=" in req.full_url:
                return FakeResp(json.dumps({
                    "models": [
                        {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.0-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-1.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-1.5-flash", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
                    ]
                }).encode("utf-8"))
            if "gemini-2.5-flash:generateContent" in req.full_url:
                err = json.dumps({"error": {"status": "NOT_FOUND", "message": "not found"}}).encode("utf-8")
                raise HTTPError(req.full_url, 404, "Not Found", {}, BytesIO(err))
            err = json.dumps({"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota exhausted"}}).encode("utf-8")
            raise HTTPError(req.full_url, 429, "Too Many Requests", {}, BytesIO(err))

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_build_opener)
    provider = GeminiEventAnalystProvider(SecretStr("test-exhaust-key"), model="gemini-2.5-flash")
    with pytest.raises(AnalystError) as exc_info:
        provider.analyze("sys", {})
    err = exc_info.value
    assert err.code == "gemini_rate_limited"
    assert len(err.tried_models) == event_analyst.MAX_CASCADE_MODELS
    assert err.tried_models[0] == "gemini-2.5-flash:404"
    assert "gemini-2.5-flash-lite:429" in err.tried_models
    assert "tried=[gemini-2.5-flash:404" in err.detail
    assert "test-exhaust-key" not in err.detail


def test_gemini_provider_cascades_on_503_and_evicts_cached_model(monkeypatch):
    urls_called = []
    phase = {"step": 1}

    class FakeResp:
        status = 200

        def __init__(self, body: bytes):
            self._body = body

        def read(self, n=-1):
            return self._body[:n] if n >= 0 else self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_build_opener(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            urls_called.append(req.full_url)
            if "/v1beta/models?pageSize=" in req.full_url:
                return FakeResp(json.dumps({
                    "models": [
                        {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.0-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                    ]
                }).encode("utf-8"))

            if phase["step"] == 1:
                # Phase 1: primary 2.5-flash succeeds and gets cached
                if "gemini-2.5-flash:generateContent" in req.full_url:
                    body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"headline": "Primary OK", "summary": "OK", "hypotheses": [], "abstained": True})}]}}]}
                    return FakeResp(json.dumps(body).encode("utf-8"))
            else:
                # Phase 2: cached 2.5-flash hits 503 UNAVAILABLE, 2.5-flash-lite hits 503, 2.0-flash-lite returns 200
                if "gemini-2.5-flash:generateContent" in req.full_url or "gemini-2.5-flash-lite:generateContent" in req.full_url:
                    err = json.dumps({"error": {"status": "UNAVAILABLE", "message": "This model is currently experiencing high demand"}}).encode("utf-8")
                    raise HTTPError(req.full_url, 503, "Service Unavailable", {}, BytesIO(err))
                if "gemini-2.0-flash-lite:generateContent" in req.full_url:
                    body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"headline": "Fallback OK", "summary": "OK", "hypotheses": [], "abstained": True})}]}}]}
                    return FakeResp(json.dumps(body).encode("utf-8"))

            raise AssertionError(f"Unexpected request: {req.full_url}")

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_build_opener)
    secret = SecretStr("test-503-cascade-key")

    # 1. Primary succeeds and is cached
    p1 = GeminiEventAnalystProvider(secret, model="gemini-2.5-flash")
    assert p1.analyze("sys", {})["headline"] == "Primary OK"
    assert event_analyst.get_cached_gemini_model(secret, "gemini-2.5-flash") == "gemini-2.5-flash"

    # 2. Cached model hits 503 -> evicted from cache -> cascades through 2.5-flash-lite (503) to 2.0-flash-lite (200)
    phase["step"] = 2
    urls_called.clear()
    p2 = GeminiEventAnalystProvider(secret, model="gemini-2.5-flash")
    res = p2.analyze("sys", {})
    assert res["headline"] == "Fallback OK"
    assert p2.model == "gemini-2.0-flash-lite"
    assert event_analyst.get_cached_gemini_model(secret, "gemini-2.5-flash") == "gemini-2.0-flash-lite"
    assert any("gemini-2.0-flash-lite:generateContent" in u for u in urls_called)


def test_evidence_ttl_cache_reuses_wikipedia_and_news_and_uses_4_5s_timeout():
    assert event_context.HTTP_TIMEOUT_SECONDS == 4.5

    wiki_calls = []
    spike_payload = {
        "query": {"pages": [{"revisions": [{
            "revid": 2001,
            "timestamp": "2026-11-02T14:00:00Z",
            "comment": "Updated after Mexico City GP weekend results",
            "slots": {"main": {"content": "Ref https://www.bbc.com/sport/f1-mexico-2026"}},
        }]}]}
    }
    base_payload = {"query": {"pages": [{"revisions": [{"revid": 2000, "timestamp": "2026-10-30T10:00:00Z", "slots": {"main": {"content": ""}}}]}]}}

    def wiki_fetch(url: str, *, accept: str = "application/json") -> bytes:
        wiki_calls.append(url)
        return json.dumps(spike_payload if "rvlimit=15" in url else base_payload).encode("utf-8")

    first_wiki = fetch_wikipedia_spike_revisions("en", "Kimi Antonelli", "2026-11-02", fetcher=wiki_fetch)
    second_wiki = fetch_wikipedia_spike_revisions("en", "Kimi Antonelli", "2026-11-02", fetcher=wiki_fetch)
    assert len(wiki_calls) == 2  # Only fetched on first call
    assert first_wiki == second_wiki and len(first_wiki) >= 1

    news_calls = []
    rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
      <item>
        <title>Formula 1 Mexico GP thriller - NTV Haber</title>
        <link>https://news.google.com/rss/articles/f1-mexico</link>
        <pubDate>Sun, 01 Nov 2026 20:00:00 GMT</pubDate>
        <source url="https://www.ntv.com.tr">NTV Haber</source>
      </item>
    </channel></rss>"""

    def news_fetch(url: str, *, accept: str = "") -> bytes:
        news_calls.append(url)
        return rss_xml

    first_news = fetch_google_news_rss("Formula 1", "2026-11-02", language="tr", fetcher=news_fetch)
    second_news = fetch_google_news_rss("Formula 1", "2026-11-02", language="tr", fetcher=news_fetch)
    assert len(news_calls) == 1  # Second call served from 15-minute TTL cache
    assert first_news == second_news and len(first_news) == 1


def test_generate_run_brief_fetches_anomaly_windows_in_parallel_and_reports_timing_ms():
    import threading

    start = date(2026, 10, 10)
    # Two separated spikes: Oct 19 (idx 9) and Nov 2 (idx 23)
    vals = [40] * 30
    vals[9] = 1800
    vals[23] = 2894
    run = {
        "source": "wiki_pageviews",
        "scope": {"source": "wiki_pageviews", "edition": "tr", "title": "Kimi Antonelli"},
        "status": "completed",
        "result": {
            "kind": "wiki_pageviews",
            "data": {"title": "Kimi Antonelli", "points": _make_points(start, vals)},
        },
    }

    barrier = threading.Barrier(2, timeout=2.0)

    def parallel_collector(run_obj, target_date, language="tr", *, series_label=None, **kwargs):
        # Both focus-date threads MUST arrive concurrently; sequential execution would fail with BrokenBarrierError!
        barrier.wait()
        return {
            "target_date": target_date,
            "window_start": target_date,
            "window_end": target_date,
            "sources_attempted": [f"google_news:{target_date}"],
            "source_warnings": [],
            "evidence": [{
                "id": "E1",
                "source_type": "google_news",
                "title": f"Yarış özeti ({target_date})",
                "publisher": "NTV Haber",
                "published_date": target_date,
                "url": f"https://news.google.com/rss/articles/{target_date}",
                "snippet": f"NTV Haber ({target_date}): Yarış özeti",
            }],
        }

    mock_provider = Mock()
    mock_provider.name = "gemini"
    mock_provider.model = "gemini-2.5-flash-lite"
    mock_provider.analyze.return_value = {
        "headline": "19 Ekim 2026 ve 2 Kasım 2026 tarihlerinde yarış odaklı zirveler görüldü",
        "summary": "2 Kasım 2026 tarihinde 2.894 görüntülenme ile en yüksek zirve kaydedildi.",
        "hypotheses": [{
            "claim": "2 Kasım 2026 tarihinde NTV Haber yarış özeti ile eşzamanlı olarak 2.894 görüntülenme kaydedildi.",
            "evidence_ids": ["E1"],
            "relationship": "concurrent_coverage",
        }],
        "divergence_or_lag_insight": "",
        "uncertainty_note": "Görüntülenme sayısı tekil kişi değildir.",
        "follow_up_questions": [],
        "abstained": False,
    }

    brief = generate_run_brief(run, "tr", provider=mock_provider, evidence_collector=parallel_collector)
    assert brief["ai_status"] == "verified"
    assert brief["model_used"] == "gemini-2.5-flash-lite"
    assert len(brief["focus_dates"]) == 2
    timing = brief["timing_ms"]
    for key in ("retrieval_ms", "llm_ms", "verification_ms", "total_ms"):
        assert isinstance(timing[key], int) and timing[key] >= 0


def test_thinking_budget_zero_applies_to_25_and_3x_flash_models_and_list_models_is_cached(monkeypatch):
    assert event_analyst.GEMINI_MAX_OUTPUT_TOKENS == 4096
    assert event_analyst.GEMINI_SYNTHESIS_MAX_OUTPUT_TOKENS == 4096
    assert event_analyst.GEMINI_LIGHTWEIGHT_MAX_OUTPUT_TOKENS == 2048
    assert event_analyst._supports_zero_thinking("gemini-2.5-flash") is True
    assert event_analyst._supports_zero_thinking("gemini-2.5-flash-lite") is True
    assert event_analyst._supports_zero_thinking("gemini-3.8-flash") is True
    assert event_analyst._supports_zero_thinking("gemini-3-flash-preview") is True
    assert event_analyst._supports_zero_thinking("gemini-3.0-flash-lite") is True
    assert event_analyst._supports_zero_thinking("gemini-4-helium") is True
    assert event_analyst._supports_zero_thinking("gemini-2.0-flash") is False
    assert event_analyst._supports_zero_thinking("gemini-2.5-pro") is False

    seen_bodies = []
    list_calls = 0

    class FakeResp:
        status = 200

        def __init__(self, body: bytes):
            self._body = body

        def read(self, n=-1):
            return self._body[:n] if n >= 0 else self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_build_opener(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            nonlocal list_calls
            if "/v1beta/models?pageSize=" in req.full_url:
                list_calls += 1
                return FakeResp(json.dumps({
                    "models": [{"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}]
                }).encode("utf-8"))
            seen_bodies.append(json.loads(req.data.decode("utf-8")))
            resp = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"headline": "OK", "summary": "OK", "hypotheses": [], "abstained": True})}]}}]}
            return FakeResp(json.dumps(resp).encode("utf-8"))

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_build_opener)
    provider = GeminiEventAnalystProvider(SecretStr("test-38-key"), model="gemini-3.8-flash")
    provider.analyze("sys", {"q": 1})
    assert seen_bodies[0]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}
    assert seen_bodies[0]["generationConfig"]["maxOutputTokens"] == 4096

    # ListModels discovery is cached for 30 minutes per key fingerprint
    first_models = provider._discover_text_models()
    second_models = provider._discover_text_models()
    assert first_models == ["gemini-3.8-flash"]
    assert second_models == ["gemini-3.8-flash"]
    assert list_calls == 1


def test_claim_verifier_accepts_natural_turkish_and_english_dates_and_rejects_wrong_month():
    assert "1 Kasım 2026" in event_analyst._system_prompt("tr", "ai_brief")
    assert "November 1, 2026" in event_analyst._system_prompt("en", "ai_brief")

    evidence = [{
        "id": "E1",
        "source_type": "google_news",
        "title": "Meksika GP sonrası Kimi Antonelli gündemde",
        "publisher": "NTV Haber",
        "published_date": "2026-11-01",
        "url": "https://news.google.com/rss/articles/mexico-gp",
        "snippet": "NTV Haber (2026-11-01): 1 Kasım 2026 tarihinde Meksika GP sonuçları açıklandı.",
    }]
    facts = {
        "source": "wiki_trends",
        "unit": "mixed",
        "cadence": "daily",
        "study_start": "2026-10-01",
        "study_end": "2026-11-15",
        "target_date": "2026-11-02",
        "window_start": "2026-10-31",
        "window_end": "2026-11-04",
        "date_metrics": [{"series_label": "Wikipedia: Kimi Antonelli", "date": "2026-11-02", "value": 2894, "baseline": 141.5, "ratio": 20.45}],
    }

    tr_output = {
        "headline": "1 Kasım 2026 Meksika GP sonrası 2 Kasım 2026'da zirve oluştu",
        "summary": "1 Kasım 2026'daki yarışın ardından 2 Kasım 2026 tarihinde 2.894 görüntülenmeye ulaşıldı.",
        "hypotheses": [
            # Valid Turkish natural dates -> MUST pass!
            {
                "claim": "1 Kasım 2026'da yayımlanan NTV Haber Meksika GP haberi, 2 Kasım 2026 tarihinde görülen 2.894 görüntülenme (20,45×) zirvesiyle zamanlama açısından örtüşmektedir.",
                "evidence_ids": ["E1"],
                "relationship": "possible_catalyst",
            },
            # Wrong month in Turkish natural date (15 Mart 2026) -> MUST be dropped!
            {
                "claim": "15 Mart 2026 tarihinde yeni bir sözleşme imzalandı.",
                "evidence_ids": ["E1"],
                "relationship": "contextual_background",
            },
        ],
        "abstained": False,
    }
    verified_tr = verify_event_analysis(tr_output, evidence, facts, language="tr")
    assert verified_tr["abstained"] is False
    assert verified_tr["verification_stats"]["claims_verified"] == 1
    assert verified_tr["verification_stats"]["claims_dropped"] == 1
    assert verified_tr["verification_stats"]["drop_reasons"] == ["ungrounded_date"]
    assert "1 Kasım 2026" in verified_tr["headline"]

    en_output = {
        "headline": "November 2, 2026 spike followed November 1, 2026 Mexico GP coverage",
        "summary": "Pageviews reached 2,894 on November 2, 2026 after November 1, 2026 race reports.",
        "hypotheses": [
            {
                "claim": "On November 1, 2026, NTV Haber covered the Mexico GP, preceding the November 2, 2026 peak of 2,894 pageviews.",
                "evidence_ids": ["E1"],
                "relationship": "possible_catalyst",
            },
            {
                "claim": "A separate announcement occurred on March 15, 2026.",
                "evidence_ids": ["E1"],
                "relationship": "contextual_background",
            },
        ],
        "abstained": False,
    }
    verified_en = verify_event_analysis(en_output, evidence, facts, language="en")
    assert verified_en["abstained"] is False
    assert verified_en["verification_stats"]["claims_verified"] == 1
    assert verified_en["verification_stats"]["claims_dropped"] == 1
    assert verified_en["verification_stats"]["drop_reasons"] == ["ungrounded_date"]


# ---------------------------------------------------------------------------
# 6. Part 1 Hardening: Unconditional HTTP 400 Retry & Cascade, Trends Edge Cases,
#    and Full 6-Mode End-to-End Parameterized Test Matrix
# ---------------------------------------------------------------------------


def test_gemini_http_400_unconditionally_retries_without_thinking_and_cascades_on_persistent_400(monkeypatch):
    calls = []

    class FakeResp:
        status = 200

        def __init__(self, body: bytes):
            self._body = body

        def read(self, n=-1):
            return self._body[:n] if n >= 0 else self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    # Case A: Generic HTTP 400 (NO word "thinking" in Google's message) -> retries same model without thinkingConfig -> 200
    def fake_opener_retry(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            payload = json.loads(req.data.decode("utf-8"))
            calls.append((req.full_url, payload))
            if "thinkingConfig" in payload.get("generationConfig", {}):
                err = json.dumps({"error": {"status": "INVALID_ARGUMENT", "message": "Request contains an invalid argument."}}).encode("utf-8")
                raise HTTPError(req.full_url, 400, "Bad Request", {}, BytesIO(err))
            body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"headline": "Retry OK", "summary": "OK", "hypotheses": [], "abstained": True})}]}}]}
            return FakeResp(json.dumps(body).encode("utf-8"))

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_opener_retry)
    p = GeminiEventAnalystProvider(SecretStr("key-400-retry"), model="gemini-3.5-flash-lite")
    assert p.analyze("sys", {"k": 1})["headline"] == "Retry OK"
    assert len(calls) == 2
    assert "thinkingConfig" in calls[0][1]["generationConfig"]
    assert "thinkingConfig" not in calls[1][1]["generationConfig"]

    # Case B: Persistent HTTP 400 on cached gemini-3.5-flash-lite -> evicts from cache and cascades to gemini-2.5-flash -> 200
    event_analyst.clear_gemini_model_cache()
    cascade_urls = []
    secret_b = SecretStr("key-400-cascade")
    cache_key = (event_analyst._key_fingerprint("key-400-cascade"), "gemini-2.5-flash")
    event_analyst._WORKING_MODEL_CACHE[cache_key] = "gemini-3.5-flash-lite"

    def fake_opener_cascade(*handlers):
        opener = MagicMock()

        def fake_open(req, timeout=None):
            cascade_urls.append(req.full_url)
            if "/v1beta/models?pageSize=" in req.full_url:
                return FakeResp(json.dumps({
                    "models": [
                        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
                    ]
                }).encode("utf-8"))
            if "gemini-3.5-flash-lite:generateContent" in req.full_url:
                err = json.dumps({"error": {"status": "INVALID_ARGUMENT", "message": "Invalid argument"}}).encode("utf-8")
                raise HTTPError(req.full_url, 400, "Bad Request", {}, BytesIO(err))
            body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"headline": "Cascaded OK", "summary": "OK", "hypotheses": [], "abstained": True})}]}}]}
            return FakeResp(json.dumps(body).encode("utf-8"))

        opener.open.side_effect = fake_open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", fake_opener_cascade)
    p2 = GeminiEventAnalystProvider(secret_b, model="gemini-2.5-flash")
    assert p2.analyze("sys", {"k": 2})["headline"] == "Cascaded OK"
    assert p2.model == "gemini-2.5-flash"
    assert event_analyst.get_cached_gemini_model(secret_b, "gemini-2.5-flash") == "gemini-2.5-flash"
    assert any("gemini-2.5-flash:generateContent" in u for u in cascade_urls)


def test_parse_v1beta_graph_handles_turkish_term_folding_monthly_dates_worldwide_and_sparse_cadence():
    from app.core.trends_research import parse_v1beta_graph

    # Turkish capital İ requested ("İstanbul"), Google returns lowercase "istanbul" + monthly YYYY-MM dates + worldwide geo
    payload = {
        "lines": [{
            "term": "istanbul",
            "points": [
                {"date": "2025-01", "value": 45},
                {"date": "2025-02", "value": 52},
                {"date": "2025-03", "value": 98},
                {"date": "2025-04", "value": 60},
            ],
        }]
    }
    parsed = parse_v1beta_graph(payload, terms=["İstanbul"], geography="worldwide", start_month="2025-01", end_month="2025-04")
    assert parsed["cadence"] == "monthly"
    assert parsed["requested_geography"] == "worldwide"
    assert parsed["series"][0]["term"] == "İstanbul"
    assert parsed["series"][0]["points"][2] == {"date": "2025-03-01", "value": 98, "status": "observed"}

    # 2-term sparse cadence (Term A daily, Term B only observed weekly) aligns cleanly on daily cadence
    two_term = {
        "lines": [
            {"term": "ai", "points": [
                {"date": "2026-09-01", "value": 30}, {"date": "2026-09-02", "value": 31},
                {"date": "2026-09-03", "value": 90}, {"date": "2026-09-04", "value": 35},
                {"date": "2026-09-08", "value": 32}, {"date": "2026-09-15", "value": 33},
            ]},
            {"term": "chat gpt", "points": [
                {"date": "2026-09-01", "value": 40}, {"date": "2026-09-08", "value": 42},
                {"date": "2026-09-15", "value": 41},
            ]},
        ]
    }
    parsed_two = parse_v1beta_graph(two_term, terms=["ai", "chat gpt"], geography="TR", start_month="2026-09", end_month="2026-09")
    assert parsed_two["cadence"] == "daily"
    assert len(parsed_two["series"][0]["points"]) == len(parsed_two["series"][1]["points"])


@pytest.mark.parametrize("mode", [
    "wiki_single",
    "wiki_pair",
    "trends_single",
    "trends_pair_worldwide",
    "explore_daily",
    "explore_intraday",
    "wiki_explore",
    "wiki_trends",
])
def test_all_six_research_modes_end_to_end_anomalies_explain_date_and_ai_brief(monkeypatch, mode):
    """Parameterized matrix exercising all 6 research modes (8 variants) through load -> anomalies -> explain-date -> ai-brief."""
    from app.api.v1 import research_workspace as rw_api

    start = date(2026, 10, 1)
    spike_day = "2026-10-15"
    base_pts = _make_points(start, [100] * 14 + [1200] + [100] * 10)
    flat_pts = _make_points(start, [100] * 25)
    trends_pts = _make_points(start, [30] * 14 + [96] + [30] * 10)
    trends_flat = _make_points(start, [40] * 25)
    intraday_pts = [
        {"date": f"2026-10-{12 + (i // 6):02d}T{(i % 6) * 4:02d}:00:00Z", "value": 99 if i == 21 else 20, "status": "observed"}
        for i in range(36)
    ]

    if mode == "wiki_single":
        run = {
            "id": "1" * 32, "draft_id": "a" * 32, "version": 1, "source": "wiki_pageviews", "status": "completed",
            "scope": {"source": "wiki_pageviews", "edition": "tr", "title": "İstanbul", "start": "2026-10-01", "end": "2026-10-25"},
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "wiki_pageviews", "data": {"title": "İstanbul", "edition": "tr", "points": base_pts, "summary": {"peak_views": 1200, "peak_day": spike_day}}},
        }
    elif mode == "wiki_pair":
        run = {
            "id": "2" * 32, "draft_id": "b" * 32, "version": 1, "source": "wiki_pageviews", "status": "completed",
            "scope": {"source": "wiki_pageviews", "edition": "en", "title": "Kimi Antonelli", "second_title": "George Russell", "start": "2026-10-01", "end": "2026-10-25"},
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "wiki_comparison", "data": {"articles": [
                {"title": "Kimi Antonelli", "edition": "en", "points": base_pts, "summary": {"peak_views": 1200, "peak_day": spike_day}},
                {"title": "George Russell", "edition": "en", "points": flat_pts, "summary": {"peak_views": 100, "peak_day": "2026-10-01"}},
            ]}},
        }
    elif mode == "trends_single":
        run = {
            "id": "3" * 32, "draft_id": "c" * 32, "version": 1, "source": "trends", "status": "completed",
            "scope": {"source": "trends", "term": "İstanbul", "start": "2026-10", "end": "2026-10", "geography": "TR"},
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "trends", "profile": "live-v1beta-graph", "data": {
                "source": "google_trends_research", "cadence": "daily", "requested_geography": "TR",
                "series": [{"term": "İstanbul", "points": trends_pts, "summary": {"peak_period": spike_day, "peak_value": 96, "nonzero": 25}}],
            }},
        }
    elif mode == "trends_pair_worldwide":
        run = {
            "id": "4" * 32, "draft_id": "d" * 32, "version": 1, "source": "trends", "status": "completed",
            "scope": {"source": "trends", "term": "ai", "second_term": "chat gpt", "start": "2026-10", "end": "2026-10", "geography": "worldwide"},
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "trends", "profile": "live-v1beta-graph", "data": {
                "source": "google_trends_research", "cadence": "daily", "requested_geography": "worldwide",
                "series": [
                    {"term": "ai", "points": trends_pts, "summary": {"peak_period": spike_day, "peak_value": 96, "nonzero": 25}},
                    {"term": "chat gpt", "points": trends_flat, "summary": {"peak_period": "2026-10-01", "peak_value": 40, "nonzero": 25}},
                ],
            }},
        }
    elif mode == "explore_daily":
        run = {
            "id": "5" * 32, "draft_id": "e" * 32, "version": 1, "source": "explore", "status": "completed",
            "scope": {"source": "explore", "term": "yapay zeka", "start": "2026-10-01", "end": "2026-10-25", "regions": ["TR"], "sha256": "0" * 64},
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "explore", "data": {"term": "yapay zeka", "interval": "daily", "series": [{"region": "TR", "points": trends_pts}]}},
        }
    elif mode == "explore_intraday":
        run = {
            "id": "6" * 32, "draft_id": "f" * 32, "version": 1, "source": "explore", "status": "completed",
            "scope": {"source": "explore", "term": "yapay zeka", "start": "2026-10-12", "end": "2026-10-17", "regions": ["TR"], "sha256": "1" * 64},
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "explore", "data": {"term": "yapay zeka", "interval": "subdaily", "series": [{"region": "TR", "points": intraday_pts}]}},
        }
    elif mode == "wiki_explore":
        run = {
            "id": "7" * 32, "draft_id": "1" * 32, "version": 1, "source": "wiki_explore", "status": "completed",
            "scope": {
                "source": "wiki_explore",
                "wiki": {"source": "wiki_pageviews", "edition": "tr", "title": "İstanbul", "start": "2026-10-01", "end": "2026-10-25"},
                "explore": {"source": "explore", "term": "İstanbul", "start": "2026-10-01", "end": "2026-10-25", "regions": ["TR"], "sha256": "2" * 64},
            },
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "wiki_explore", "data": {
                "wiki": {"title": "İstanbul", "edition": "tr", "points": base_pts, "summary": {"peak_views": 1200, "peak_day": spike_day}},
                "explore": trends_pts, "paired_days": 25, "directions": [], "direction": None, "summaries": [], "explore_ambiguous_zero": 0,
            }},
        }
    else:  # wiki_trends
        run = {
            "id": "8" * 32, "draft_id": "2" * 32, "version": 1, "source": "wiki_trends", "status": "completed",
            "scope": {
                "source": "wiki_trends",
                "wiki": {"source": "wiki_pageviews", "edition": "en", "title": "Kimi Antonelli", "start": "2026-10-01", "end": "2026-10-25"},
                "term": "Formula 1", "geography": "TR",
            },
            "created_at": "2026-11-20T00:00:00+00:00", "expires_at": "2026-12-20T00:00:00+00:00",
            "result": {"kind": "wiki_trends", "data": {
                "wiki": {"title": "Kimi Antonelli", "edition": "en", "points": base_pts, "summary": {"peak_views": 1200, "peak_day": spike_day}},
                "trends": {"term": "Formula 1", "cadence": "daily", "requested_geography": "TR", "points": trends_pts, "summary": {"peak_period": spike_day, "peak_value": 96}},
                "paired_days": 25, "directions": [], "direction": None, "summaries": [], "trends_ambiguous_zero": 0,
            }},
        }

    def fake_collector(run_obj, target_date, language="tr", *, series_label=None, **kwargs):
        return {
            "target_date": target_date,
            "window_start": "2026-10-13",
            "window_end": "2026-10-17",
            "sources_attempted": [f"google_news:{mode}"],
            "source_warnings": [],
            "evidence": [{
                "id": "E1",
                "source_type": "google_news",
                "title": "15 Ekim 2026 tarihli gelişme",
                "publisher": "Anadolu Ajansı",
                "published_date": spike_day,
                "url": f"https://news.google.com/rss/articles/{mode}-spike",
                "snippet": "Anadolu Ajansı (2026-10-15): 15 Ekim 2026 tarihinde gündeme yansıyan önemli gelişme.",
            }],
        }

    monkeypatch.setattr(
        rw_api, "explain_run_date",
        lambda r, d, lang, *, series_label=None, provider=None, provider_error=None: explain_run_date(
            r, d, lang, series_label=series_label, provider=provider, provider_error=provider_error, evidence_collector=fake_collector,
        ),
    )
    monkeypatch.setattr(
        rw_api, "generate_run_brief",
        lambda r, lang, *, provider=None, provider_error=None: generate_run_brief(
            r, lang, provider=provider, provider_error=provider_error, evidence_collector=fake_collector,
        ),
    )

    mock_provider = Mock()
    mock_provider.name = "gemini"
    mock_provider.model = "gemini-2.5-flash-lite"
    mock_provider.analyze.return_value = {
        "headline": "15 Ekim 2026 tarihinde açık kaynak haberleriyle örtüşen zirve kaydedildi",
        "summary": "15 Ekim 2026 tarihli Anadolu Ajansı haberi ile zamanlama örtüşmesi gözlemlendi.",
        "hypotheses": [{
            "claim": "15 Ekim 2026 tarihinde Anadolu Ajansı tarafından bildirilen gelişme bu hareketlilikle zamanlama açısından örtüşmektedir.",
            "evidence_ids": ["E1"],
            "relationship": "concurrent_coverage",
        }],
        "divergence_or_lag_insight": "",
        "uncertainty_note": "Zaman örtüşmesi nedensellik kanıtı değildir.",
        "follow_up_questions": [],
        "abstained": False,
    }

    app, client = _workspace_client(gemini_key="fake-matrix-key")
    app.state.event_analyst_provider = mock_provider
    created = client.post(ROOT + "/drafts", json={"source": "trends"}, headers=LOCAL)
    token = created.headers[HEADER]
    owner = {**LOCAL, HEADER: token}
    app.state.research_workspace.sessions[token].runs[run["id"]] = run

    # 1. GET /runs/{id} backfills anomalies cleanly on all 6 modes
    loaded = client.get(f"{ROOT}/runs/{run['id']}", headers=owner)
    assert loaded.status_code == 200
    body = loaded.json()
    anoms = body["result"]["data"]["anomalies"] if mode in ("wiki_explore", "wiki_trends") else body["analysis"]["anomalies"]
    assert len(anoms) >= 1 and any(a["date"].startswith(spike_day) for a in anoms)

    # 2. POST /explain-date succeeds with verified claim + timing_ms (and picks exact intraday spike value 99!)
    exp = client.post(f"{ROOT}/runs/{run['id']}/explain-date", json={"date": spike_day, "language": "tr"}, headers=owner)
    assert exp.status_code == 200
    exp_body = exp.json()
    assert exp_body["ai_status"] == "verified"
    assert exp_body["timing_ms"]["total_ms"] >= 0
    if mode == "explore_intraday":
        assert exp_body["date_metrics"][0]["value"] == 99

    # 3. POST /ai-brief succeeds cleanly with verified claim + timing_ms
    brief = client.post(f"{ROOT}/runs/{run['id']}/ai-brief", json={"language": "tr"}, headers=owner)
    assert brief.status_code == 200
    assert brief.json()["ai_status"] == "verified"
    assert brief.json()["timing_ms"]["total_ms"] >= 0





