"""Unit & regression tests for Milestone 3: edit bursts, plateau peaks, live discourse, PII scrub, language gate, and Hissiyat NLP."""

from datetime import UTC, date, datetime, timedelta
import json
import time
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.event_analyst import GEMINI_TIMEOUT_SECONDS, AnalystError, explain_run_date
from app.core.expression_signals import classify_hissiyat_dimensions, hissiyat_profile
from app.core.live_discourse import (
    BSKY_PRIMARY_SEARCH_ENDPOINT,
    clear_discourse_cache,
    collect_bluesky_posts,
    collect_hackernews_posts,
    collect_lemmy_posts,
    collect_live_discourse,
    collect_mastodon_posts,
    detect_language,
    extract_bilingual_themes,
    generate_discourse_brief,
    is_spam_or_ad_post,
    matches_study_language,
)
from app.core.pii_scrub import redact_author, scrub_pii
from app.core.series_analysis import detect_anomalies
from app.core.wiki_pageviews import clear_edit_cache, fetch_wiki_edit_activity
from app.core.wikimedia_discussion import clean_talk_comment, fetch_article_talk, format_talk_title, is_editorial_boilerplate
from app.core.workspace_history import snapshot
from app.main import create_app

ROOT = "/api/v1/local/workspace"
HEADER = "X-Hissiyat-Workspace-Session"
LOCAL = {"X-Hissiyat-Local-Research": "1"}


def _wait_run(local: TestClient, run: dict, headers: dict) -> dict:
    deadline = time.monotonic() + 8.0
    current = run
    while current["status"] == "running" and time.monotonic() < deadline:
        time.sleep(0.03)
        current = local.get(f"{ROOT}/runs/{run['id']}", headers=headers).json()
    return current


# --- Regression (a): Multi-Day Plateau Peak + Real Local News Spike Balance (İstanbul 13 Kas + 15 Eki) ---
def test_multiday_plateau_and_sharp_local_news_spike_both_detected_and_explained():
    """İstanbul regression: 7-day 30,902 boxcar plateau (Nov 13) AND sharp Oct 15 flood spike (1,183 vs 960, 1.23x, z>=2.8) BOTH kept."""
    start = date(2026, 10, 10)
    daily_vals = [
        960, 958, 961, 959, 960,
        1183,  # 2026-10-15: 1.23x sharp single-day Istanbul flood spike (local_z ~ 2.90 >= 2.8)
        961, 962, 958, 960, 980, 990, 1010, 995, 1005,
        1020, 990, 1000, 1015, 1005, 1010, 995, 1000, 1025, 1010,
        1005, 1020, 1030, 1015, 1040, 1200,
        # 7-day massive boxcar plateau (Nov 10 .. Nov 16), peaking at 30,902 on 2026-11-13
        25400, 27100, 28600, 30902, 29200, 26800, 24900,
        1400, 1100, 1050,
    ]
    pts = [
        {"date": (start + timedelta(days=i)).isoformat(), "value": val, "status": "observed"}
        for i, val in enumerate(daily_vals)
    ]
    anomalies = detect_anomalies(pts, "pageviews", "İstanbul")
    dates = [a["date"] for a in anomalies]
    assert anomalies[0]["date"] == "2026-11-13"
    assert anomalies[0]["value"] == 30902
    assert anomalies[0]["is_sustained_plateau"] is True
    assert anomalies[0]["ratio"] is not None and anomalies[0]["ratio"] >= 25.0

    # Real single-day news spike on Oct 15 MUST also remain visible (never hidden by the Nov 13 plateau)!
    assert "2026-10-15" in dates
    oct15 = next(a for a in anomalies if a["date"] == "2026-10-15")
    assert oct15["value"] == 1183
    assert oct15["is_sustained_plateau"] is False

    # Verify explain_run_date passes wiki_edit_context & explains low-edit boxcar plateau as potential automated/app traffic
    assert GEMINI_TIMEOUT_SECONDS == 15
    wiki_run = {
        "source": "wiki_pageviews",
        "status": "completed",
        "scope": {"source": "wiki_pageviews", "edition": "tr", "title": "İstanbul", "start": "2026-10-10", "end": "2026-11-19"},
        "result": {
            "kind": "wiki_pageviews",
            "data": {
                "title": "İstanbul",
                "edition": "tr",
                "points": pts,
                "edit_activity": {
                    "total_edits": 8,
                    "active_days": 3,
                    "peak_day": "2026-10-15",
                    "peak_edits": 5,
                    "daily": [
                        {"date": p["date"], "edits": 5 if p["date"] == "2026-10-15" else 0}
                        for p in pts
                    ],
                },
            },
        },
    }
    fake_llm = MagicMock()
    fake_llm.name = "gemini"
    fake_llm.model = "gemini-2.5-flash"
    fake_llm.analyze.return_value = {"abstained": True, "hypotheses": []}

    explained = explain_run_date(
        wiki_run,
        "2026-11-13",
        "tr",
        provider=fake_llm,
        evidence_collector=lambda *_a, **_kw: {
            "window_start": "2026-11-11",
            "window_end": "2026-11-15",
            "evidence": [{"id": "E1", "source_type": "news", "publisher": "Test", "published_date": "2026-11-12",
                          "title": "İlgisiz kültür haberi", "snippet": "Rutin sergi duyurusu.", "url": "https://example.org/1"}],
            "sources_attempted": ["google_news_rss"],
            "source_warnings": [],
        },
    )
    sent_facts = fake_llm.analyze.call_args.args[1]["series_facts"]
    assert sent_facts["wiki_edit_context"]["is_sustained_plateau"] is True
    assert sent_facts["wiki_edit_context"]["sustained_plateau_low_edits"] is True
    assert sent_facts["wiki_edit_context"]["concurrent_window_edits"] == 0
    assert explained["ai_status"] == "abstained"
    assert "plato" in explained["analysis"]["headline"].lower() or "otomatik" in explained["analysis"]["summary"].lower()


# --- Regression (f): Substring False-Positives, Ad/Spam Filtering, URL Stripping & Monolingual Brief ---
def test_hissiyat_no_substring_false_positives_and_spam_url_filtering():
    # 1. "kazanı" (boiler) / "kazandı" (won) must NEVER trigger `kaza` (accident -> concern_critique)!
    boiler_ad = "Wenta 2500 Kg/h Buhar Kazanı Paket Ünite İstanbul"
    assert "concern_critique" not in classify_hissiyat_dimensions(boiler_ad)
    assert is_spam_or_ad_post(boiler_ad, scrub_pii(boiler_ad)) is True

    # 2. "soruşturması" (investigation) / "sorumlu" must NEVER trigger `soru` (question -> need_question)!
    investigation_news = "Kartal Belediyesi soruşturması: 10 kişi tutuklandı ve adliyeye sevk edildi."
    assert "need_question" not in classify_hissiyat_dimensions(investigation_news)
    assert classify_hissiyat_dimensions(investigation_news) == []  # pure factual news -> neutral

    # 3. Pure 3rd-person news & TV schedule previews must NEVER trigger `experience`!
    f1_schedule = "Qatar Grand Prix Qualifying, Nov. 28 at 18:00 Moscow Time: Preview"
    council_news = "İBB Meclisi'nde 4 üye AKP'ye katıldı ve komisyon dağılımı değişti."
    assert "experience" not in classify_hissiyat_dimensions(f1_schedule)
    assert classify_hissiyat_dimensions(f1_schedule) == []
    assert "experience" not in classify_hissiyat_dimensions(council_news)
    assert classify_hissiyat_dimensions(council_news) == []

    # 4. Ads, trend-bots, clickbait & bare tag-dumps are filtered; bare domains & 'https' never enter themes!
    for spam in (
        "#trends today for Istanbul: #haber #gundem",
        "Amazing deal in Istanbul! Click below to order now #ad",
        "Sunset #istanbul #travel #turkey #photo #instagood #sky",
    ):
        assert is_spam_or_ad_post(spam, scrub_pii(spam)) is True

    post_with_bare_domain = "İstanbul vapur seferlerini dün kullandım geliyor.com/turkiye/istanbul-hatti https harika olmuş!"
    scrubbed = scrub_pii(post_with_bare_domain)
    assert "geliyor.com" not in scrubbed
    assert "https" not in scrubbed.lower()
    themes = extract_bilingual_themes([scrubbed, scrubbed + " Deniz ulaşımı çok keyifli."], "tr", query="İstanbul")
    all_terms = {kw for t in themes["themes"] for kw in t["keywords"]} | {k["term"] for k in themes["top_keywords"]}
    assert "https" not in all_terms and "http" not in all_terms and "com" not in all_terms


def test_discourse_brief_forbids_stats_recitation_and_strips_english_labels_in_turkish():
    run = {
        "result": {"kind": "discourse", "data": {
            "query": "İstanbul",
            "language": "tr",
            "sample_size": 51,
            "sources_active": ["bluesky", "mastodon", "lemmy"],
            "source_counts": {"bluesky": 37, "mastodon": 11, "lemmy": 3},
            "hissiyat_profile": hissiyat_profile(["Vapur seferlerini kullandım harika olmuş.", "Trafik sorunu nasıl çözülür?"]),
            "themes": [{"id": "t1", "label": "ulaşım · vapur · trafik", "size": 20, "share_percent": 39.2, "keywords": ["ulaşım", "vapur"]}],
            "top_keywords": [{"term": "ulaşım", "doc_count": 12}],
            "excerpts": [
                {"id": f"P{i}", "source": "bluesky", "published_at": "2026-11-28T08:00:00Z",
                 "dimensions": ["experience"], "excerpt": f"Gözlem {i}: İstanbul'da sabah ulaşım ve vapur seferleri hakkında detaylı kullanıcı yorumu."}
                for i in range(1, 22)
            ],
            "caveat": "N=51 anonimleştirilmiş paylaşım; genel nüfusu temsil etmez.",
        }},
    }
    spy_provider = MagicMock()
    spy_provider.name = "gemini"
    spy_provider.model = "gemini-2.5-flash"
    # Simulate an LLM accidentally leaking English parenthetical labels into Turkish prose
    spy_provider.analyze.return_value = {
        "headline": "İstanbul gündeminde toplu ulaşım ve kış hazırlıkları öne çıkıyor",
        "summary": "Paylaşımlarda sabah saatlerindeki metro yoğunluğu ('Concern & Critique'), kar yağışı beklentisi ('Need & Question') ve vapur seferlerine yönelik memnuniyet ('Positive & Support') tartışılıyor.",
        "dominant_themes": ["Sabah metro ve trafik yoğunluğu", "Kar yağışı hazırlıkları", "Deniz ulaşımı memnuniyeti"],
        "caveat": "Bu özet N=51 kamuya açık paylaşıma dayanır ve genel nüfusu temsil etmez.",
    }
    res = generate_discourse_brief(run, "tr", provider=spy_provider)
    assert res["ai_status"] == "verified"
    sys_prompt, user_payload = spy_provider.analyze.call_args.args
    # Prompt must forbid percentage/count recitation and English labels, and pass up to 18 diverse posts (without raw bar stats)
    assert "İSTATİSTİK PAPAĞANLIĞI YASAK" in sys_prompt
    assert "Need & Question" in sys_prompt  # mentioned in negative rule
    assert "source_counts" not in user_payload
    assert "hissiyat_profile" not in user_payload
    assert len(user_payload["representative_posts"]) == 18
    # Output sanitizer must strip leaked English labels from Turkish summary!
    summary_out = res["brief"]["summary"]
    for leaked in ("Concern & Critique", "Need & Question", "Positive & Support"):
        assert leaked not in summary_out


# --- Regression (b): Turkish Unicode @handle & User Ping PII Scrubbing ---
def test_turkish_unicode_handle_and_user_pings_are_scrubbed():
    assert scrub_pii("Merhaba @Vikiyılmaz.") == "Merhaba."
    raw = (
        "Merhaba @Vikiyılmaz ve @Çağrı_Öztürk! İletişim için @kullanıcı@mastodon.social, "
        "u/istanbul_yolcusu, /u/test_user, Kullanıcı:Şahin123, User:John_Doe (UTC) "
        "veya alice.smith@example.org üzerinden https://t.co/xyz +90 532 123 45 67 yazın."
    )
    cleaned = redact_author(scrub_pii(raw), "Vikiyılmaz", "Şahin123")
    for forbidden in (
        "@Vikiyılmaz", "Vikiyılmaz", "@Çağrı", "@kullanıcı", "mastodon.social",
        "u/istanbul_yolcusu", "/u/test_user", "Kullanıcı:", "User:", "(UTC)",
        "alice.smith@example.org", "https://", "532",
    ):
        assert forbidden not in cleaned, f"Leaked identifier: {forbidden} in {cleaned!r}"


# --- Regression (c): Strict TR/EN Target-Language Filtering ---
def test_strict_language_filter_rejects_german_and_english_in_turkish_study():
    de_post = "Istanbuler Polizei nimmt heute mehrere Personen nach Protesten in der Innenstadt fest."
    en_post = "Zelensky in Istanbul today for diplomatic talks with international delegates."
    fr_post = "Les négociations à Istanbul sont prévues pour cette semaine avec les ministres."
    tr_post = "İstanbul metro hattında sabah saatlerinde yoğunluk yaşandı, seferler gecikmeli yapılıyor."

    assert detect_language(de_post) == "other"
    assert detect_language(en_post) == "en"
    assert detect_language(fr_post) == "other"
    assert detect_language(tr_post) == "tr"

    # Even if an upstream user mis-tags `langs: ["tr"]` on a German or English post, TR study MUST reject it!
    assert matches_study_language(de_post, "tr", "tr") is False
    assert matches_study_language(en_post, "tr", "tr") is False
    assert matches_study_language(fr_post, "tr", "tr") is False
    assert matches_study_language(tr_post, "tr", None) is True

    # Conversely, an English study MUST reject Turkish and German posts!
    assert matches_study_language(tr_post, "en", "en") is False
    assert matches_study_language(de_post, "en", "en") is False
    assert matches_study_language(en_post, "en", None) is True


# --- Regression (d): Wikipedia Editorial Meta-Boilerplate Filtering & Separation ---
def test_wikipedia_talk_filters_editorial_boilerplate_and_separates_from_public_themes():
    for meta in (
        "article · add picture · unlock",
        "Bu maddede il ve şehir ayrımı olsun mu, başlık taşıma yapılmalı.",
        "Lütfen kaynak belirt şablonu ve bilgi kutusu eklensin.",
        "Semi-protected edit request: please update the infobox image.",
    ):
        assert is_editorial_boilerplate(meta) is True
        assert clean_talk_comment(f"<p>{meta}</p>") is None

    recent_iso = (datetime.now(UTC) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_iso = "2022-04-10T12:00:00Z"

    def fake_talk_fetch(_endpoint, _params):
        return {
            "discussiontoolspageinfo": {
                "threaditemshtml": [{
                    "type": "heading",
                    "replies": [
                        {
                            "type": "comment",
                            "id": "c-meta",
                            "timestamp": recent_iso,
                            "author": "WikiMaintainer",
                            "html": "<p>article · add picture · unlock · semi-protected</p>",
                            "replies": [],
                        },
                        {
                            "type": "comment",
                            "id": "c-stale",
                            "timestamp": stale_iso,
                            "author": "OldEditor",
                            "html": "<p>İstanbul nüfusu hakkında eski tartışma kaydı burada duruyor.</p>",
                            "replies": [],
                        },
                        {
                            "type": "comment",
                            "id": "c-valid",
                            "timestamp": recent_iso,
                            "author": "Vikiyılmaz",
                            "html": "<p>Merhaba @Vikiyılmaz. İstanbul ulaşım ağındaki son metro hatları güncel verilerle anlatılmalı.</p>",
                            "replies": [],
                        },
                    ],
                }],
            },
        }

    talk = fetch_article_talk("İstanbul", edition="tr", fetcher=fake_talk_fetch)
    assert format_talk_title("İstanbul", "tr") == "Tartışma:İstanbul"
    assert len(talk["items"]) == 1
    assert "@Vikiyılmaz" not in talk["items"][0]["text"]
    assert "add picture" not in talk["items"][0]["text"]

    # When combined with public social posts, Wikipedia Talk MUST be separated from public themes!
    clear_discourse_cache()
    bsky_tr = {
        "posts": [
            {
                "uri": f"at://did:plc:{'a' * 24}/app.bsky.feed.post/tr1",
                "author": {"handle": "yolcu.bsky.social", "displayName": "Yolcu"},
                "record": {
                    "$type": "app.bsky.feed.post",
                    "createdAt": recent_iso,
                    "text": "Bugün İstanbul vapur seferlerini kullandım, manzara harika ve çok keyifliydi!",
                    "langs": ["tr"],
                },
            },
            {
                "uri": f"at://did:plc:{'b' * 24}/app.bsky.feed.post/de1",
                "author": {"handle": "de.bsky.social", "displayName": "GermanNews"},
                "record": {
                    "$type": "app.bsky.feed.post",
                    "createdAt": recent_iso,
                    "text": "Istanbuler Polizei nimmt heute mehrere Personen in der Stadt fest.",
                    "langs": ["tr"],  # mis-tagged foreign post must be filtered out!
                },
            },
        ]
    }
    combined = collect_live_discourse(
        "İstanbul",
        "tr",
        ["bluesky", "wikimedia_talk"],
        wiki_title="İstanbul",
        fetchers={"bluesky": lambda _ep, _prm: bsky_tr, "wikimedia_talk": fake_talk_fetch},
    )
    assert combined["sample_size"] == 1  # only the genuine TR Bluesky post enters public sample!
    assert combined["editorial_count"] == 1
    assert combined["editorial_separated"] is True
    assert len(combined["editorial_excerpts"]) == 1
    assert "Polizei" not in json.dumps(combined, ensure_ascii=False)


# --- Regression (e): Broadened 4-Dimension Hissiyat Coverage & Multi-Platform Collectors ---
def test_broadened_hissiyat_coverage_and_open_collectors():
    kimi_posts = [
        "Watched Kimi Antonelli's qualifying lap in Austin and his race pace was unbelievable!",
        "Is Antonelli ready for the pressure at Mercedes next season or is it too early?",
        "I saw his overtake in the wet stint live and it showed incredible talent, future champion for sure.",
        "Worried about rookie mistakes and tire management struggles on high-degradation tracks.",
        "How does his telemetry compare to Russell in slow corners?",
        "FIA confirmed the official starting grid for Sunday's Grand Prix.",  # neutral/factual
    ]
    prof = hissiyat_profile(kimi_posts)
    assert prof["total_analyzed"] == 6
    by_id = {d["id"]: d for d in prof["dimensions"]}
    assert by_id["experience"]["count"] >= 2
    assert by_id["positive_support"]["count"] >= 2
    assert by_id["concern_critique"]["count"] >= 2
    assert by_id["need_question"]["count"] >= 2
    # At least 5 of 6 posts classified; 1 purely factual post reported cleanly as neutral/informational
    assert prof["neutral_informational_count"] == 1
    assert prof["neutral_informational_percent"] == 16.7

    # Verify Bluesky collector hits `api.bsky.app` (fixing the `public.api.bsky.app` HTTP 403 error)
    called_endpoints = []

    def bsky_spy(ep, _prm):
        called_endpoints.append(ep)
        return {"posts": [{
            "uri": f"at://did:plc:{'c' * 24}/app.bsky.feed.post/p1",
            "author": {"handle": "f1fan.bsky.social", "displayName": "F1Fan"},
            "record": {
                "$type": "app.bsky.feed.post",
                "createdAt": "2026-11-02T15:00:00Z",
                "text": "Watching Kimi Antonelli on track today was awesome!",
                "langs": ["en"],
            },
        }]}

    bsky_res = collect_bluesky_posts("Kimi Antonelli", "en", fetcher=bsky_spy)
    assert called_endpoints[0] == BSKY_PRIMARY_SEARCH_ENDPOINT
    assert bsky_res["count"] == 1

    # Verify Mastodon collector parses public hashtag statuses and scrubs federated handles
    masto_res = collect_mastodon_posts("Formula 1", "en", fetcher=lambda _ep, _prm: [{
        "created_at": "2026-11-02T16:00:00Z",
        "visibility": "public",
        "sensitive": False,
        "reblog": None,
        "language": "en",
        "account": {"acct": "driverfan@mastodon.social", "username": "driverfan", "display_name": "DriverFan"},
        "content": "<p>Great podium battle in Formula 1 today, @other@mastodon.online what do you think?</p>",
    }])
    assert masto_res["count"] == 1
    assert "@other" not in masto_res["items"][0]["text"]
    assert "driverfan" not in masto_res["items"][0]["text"]

    # Verify Lemmy collector fetches BOTH Comments and Posts
    lemmy_types = []

    def lemmy_spy(_ep, prm):
        lemmy_types.append(prm["type_"])
        if prm["type_"] == "Comments":
            return {"type_": "Comments", "comments": [{
                "post": {"id": 10, "ap_id": "https://lemmy.world/post/10", "local": False, "nsfw": False, "removed": False, "deleted": False},
                "community": {"local": False, "nsfw": False, "removed": False, "deleted": False, "hidden": False, "visibility": "Public"},
                "comment": {"id": 99, "post_id": 10, "ap_id": "https://lemmy.world/comment/99",
                            "content": "I watched the sprint race and Antonelli looked super confident on mediums.",
                            "published": "2026-11-02T17:00:00Z", "local": False, "removed": False, "deleted": False, "nsfw": False},
                "creator": {"name": "LemmyCommenter"},
            }]}
        return {"type_": "Posts", "posts": []}

    lemmy_res = collect_lemmy_posts("Antonelli", "en", fetcher=lemmy_spy)
    assert "Comments" in lemmy_types and "Posts" in lemmy_types
    assert lemmy_res["count"] == 1

    # Verify Hacker News Algolia collector parses comments & stories cleanly
    hn_res = collect_hackernews_posts("artificial intelligence", "en", fetcher=lambda _ep, prm: {
        "hits": [{
            "author": "hn_builder",
            "created_at": "2026-11-02T18:00:00Z",
            "comment_text": "I tested this artificial intelligence workflow in production and latency improved a lot.",
        }] if prm.get("tags") == "comment" else [],
    })
    assert hn_res["count"] == 1
    assert "hn_builder" not in hn_res["items"][0]["text"]


def test_wiki_edit_activity_paginates_up_to_3_pages_and_degrades_gracefully():
    clear_edit_cache()
    calls = []

    def fake_fetcher(url: str) -> dict:
        calls.append(url)
        page = len(calls)
        if page < 3:
            return {
                "continue": {"rvcontinue": f"tok{page + 1}"},
                "query": {"pages": [{"revisions": [{"timestamp": "2026-11-02T10:00:00Z", "size": 5000}]}]},
            }
        return {
            "continue": {"rvcontinue": "tok4"},
            "query": {"pages": [{"revisions": [{"timestamp": "2026-11-02T14:00:00Z", "size": 5100}]}]},
        }

    result = fetch_wiki_edit_activity("en", "Kimi Antonelli", "2026-11-01", "2026-11-03", fetcher=fake_fetcher)
    assert result is not None and len(calls) == 3 and result["truncated"] is True
    assert result["peak_day"] == "2026-11-02" and result["total_edits"] == 3
    assert fetch_wiki_edit_activity("tr", "İstanbul", "2026-10-01", "2026-10-05", fetcher=lambda _u: (_ for _ in ()).throw(TimeoutError())) is None


def test_bilingual_theme_extraction_works_without_62_word_choke():
    tr_docs = [
        "Kimi Antonelli Meksika yarışında podyum mücadelesi verdi ve harika performans gösterdi.",
        "Meksika pistinde lastik aşınması nedeniyle strateji sorunu yaşandı, taraftarlar endişeli.",
        "Antonelli sıralama turlarında çok hızlıydı, Mercedes aracı harika dengeliydi.",
        "Mercedes pit stop stratejisi yarış sonucunu etkiledi, podyum şansı kaçtı.",
        "Meksika yarışı sonrası taraftarlar Antonelli performansını çok beğendi.",
        "Lastik aşınması ve pit stop stratejisi hakkında teknik analiz arıyorum, nasıl çözüldü?",
    ]
    res = extract_bilingual_themes(tr_docs, "tr", query="Kimi Antonelli")
    assert res["method"] == "tfidf_nmf"
    all_kw = {kw for t in res["themes"] for kw in t["keywords"]}
    assert any(term in all_kw for term in ("meksika", "mercedes", "podyum", "strateji", "lastik", "taraftarlar"))


def test_workspace_discourse_run_brief_and_history_snapshot_strips_all_excerpts(monkeypatch):
    sample_discourse = {
        "query": "yapay zeka",
        "language": "tr",
        "sources_requested": ["bluesky", "mastodon", "lemmy", "wikimedia_talk"],
        "sources_active": ["bluesky", "mastodon", "wikimedia_talk"],
        "sample_size": 4,
        "editorial_count": 1,
        "editorial_separated": True,
        "source_counts": {"bluesky": 2, "mastodon": 2, "lemmy": 0, "wikimedia_talk": 1},
        "source_status": {
            "bluesky": {"status": "ok", "count": 2},
            "mastodon": {"status": "ok", "count": 2},
            "lemmy": {"status": "empty", "count": 0},
            "wikimedia_talk": {"status": "ok", "count": 1},
        },
        "talk_page": None,
        "hissiyat_profile": hissiyat_profile([
            "Yeni yapay zeka modelini kullandım, hızı harika.",
            "Veri gizliliği konusunda endişeliyim, risk büyük.",
            "Eğitimde nasıl kullanılır öneri arıyorum?",
            "Açık kaynak modelleri test ettim ve çok başarılı buldum.",
        ]),
        "theme_method": "tfidf_keywords",
        "themes": [{"id": "theme-1", "label": "gizliliği · eğitimde · modelleri", "size": 4, "share_percent": 100.0,
                    "keywords": ["gizliliği", "eğitimde", "modelleri"]}],
        "top_keywords": [{"term": "gizliliği", "doc_count": 1}],
        "excerpts": [
            {"id": "P1", "source": "bluesky", "published_at": "2026-11-02T10:00:00+00:00",
             "dimensions": ["experience", "positive_support"], "excerpt": "UNIQUE_RAW_EXCERPT_DO_NOT_PERSIST"},
        ],
        "editorial_excerpts": [
            {"id": "E1", "source": "wikimedia_talk", "published_at": "2026-11-02T09:00:00+00:00",
             "dimensions": [], "excerpt": "UNIQUE_EDITORIAL_EXCERPT_DO_NOT_PERSIST"},
        ],
        "excerpts_stripped_on_save": False,
        "caveat": "N=4 anonimleştirilmiş paylaşım; genel nüfusu temsil etmez.",
        "collected_at": "2026-11-02T12:00:00+00:00",
        "cached": False,
    }
    monkeypatch.setattr("app.api.v1.research_workspace.collect_live_discourse", lambda *a, **kw: sample_discourse)

    fake_provider = MagicMock()
    fake_provider.name = "gemini"
    fake_provider.model = "gemini-2.5-flash"
    fake_provider.analyze.return_value = {
        "headline": "Yapay zeka söyleminde deneyim ve gizlilik dengesi öne çıkıyor.",
        "summary": "Bluesky ve Mastodon üzerinden incelenen N=4 anonim paylaşımda kullanım deneyimi ve gizlilik endişesi görülüyor.",
        "dominant_themes": ["Kullanım deneyimi", "Veri gizliliği endişesi"],
        "caveat": "N=4 paylaşım genel kamuoyunu temsil etmez.",
    }

    settings = Settings(_env_file=None, environment="development", local_research="1", local_interpretation="1",
                        database_user=None, database_password=None)
    app = create_app(settings)
    app.state.event_analyst_provider = fake_provider

    with TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000)) as local:
        created = local.post(ROOT + "/drafts", json={"source": "discourse"}, headers=LOCAL)
        assert created.status_code == 201
        headers = {**LOCAL, HEADER: created.headers[HEADER]}
        draft_data = created.json()
        patched = local.patch(
            f"{ROOT}/drafts/{draft_data['id']}",
            json={"version": draft_data["version"], "scope": {
                "source": "discourse", "query": "yapay zeka", "language": "tr",
                "sources": ["bluesky", "mastodon", "lemmy", "hackernews", "wikimedia_talk"],
            }},
            headers=headers,
        )
        assert patched.status_code == 200
        started = local.post(
            ROOT + "/runs",
            json={"draft_id": draft_data["id"], "version": patched.json()["version"], "permission": True},
            headers=headers,
        )
        assert started.status_code == 202
        completed = _wait_run(local, started.json(), headers)
        assert completed["status"] == "completed"

        brief1 = local.post(f"{ROOT}/runs/{completed['id']}/discourse-brief", json={"language": "tr"}, headers=headers)
        assert brief1.status_code == 200 and brief1.json()["ai_status"] == "verified"

        snap = snapshot(completed)
        snap_json = json.dumps(snap, ensure_ascii=False)
        assert "UNIQUE_RAW_EXCERPT_DO_NOT_PERSIST" not in snap_json
        assert "UNIQUE_EDITORIAL_EXCERPT_DO_NOT_PERSIST" not in snap_json
        assert snap["run"]["result"]["data"]["excerpts"] == []
        assert snap["run"]["result"]["data"]["editorial_excerpts"] == []
        assert snap["run"]["result"]["data"]["excerpts_stripped_on_save"] is True


def test_discourse_brief_returns_http_200_diagnostics_on_error_and_missing_key():
    run = {
        "result": {"kind": "discourse", "data": {
            "query": "test", "language": "en", "sample_size": 4, "sources_active": ["bluesky"],
            "source_counts": {"bluesky": 4}, "hissiyat_profile": hissiyat_profile(["great", "bad", "how?", "i tried"]),
            "themes": [], "top_keywords": [], "excerpts": [], "caveat": "small sample",
        }},
    }
    assert generate_discourse_brief(run, "en", provider=None)["ai_status"] == "key_missing"
    broken = MagicMock()
    broken.model = "gemini-2.5-flash"
    broken.analyze.side_effect = AnalystError("gemini_rate_limited", 429, http_status=429, detail="quota exceeded")
    failed = generate_discourse_brief(run, "en", provider=broken)
    assert failed["ai_status"] == "provider_error" and failed["ai_error"]["http_status"] == 429


def test_arda_guler_discourse_hygiene_regressions():
    """Regression suite for real-world Arda Güler Chrome findings:
    1. Mastodon/RSS truncated URL path slugs & link emojis stripped cleanly.
    2. RSS bot templates ('detaylar sitede', '#turkcehaber') and bare tactical lineups rejected.
    3. Press-conference reporting ('soruları yanıtladı') never falsely tagged as need_question.
    """
    from app.core.expression_signals import classify_hissiyat_dimensions
    from app.core.live_discourse import is_spam_or_ad_post
    from app.core.pii_scrub import scrub_pii

    # 1. Mastodon truncated URL path slugs, link emoji, and truncated trailing hashtags
    s1 = scrub_pii("Real Madrid açıklaması 🔗 - arda-guler-ve-vinicius-tercihine-dair-net-mesaj/ #arda…")
    assert "🔗" not in s1
    assert "arda-guler-ve-vinicius" not in s1
    assert "#arda" not in s1
    assert "Real Madrid açıklaması" in s1

    s2 = scrub_pii("Alex de Souza itirafı: x-de-souza-itirafi-idolum-hala-o/")
    assert "x-de-souza-itirafi" not in s2
    assert "Alex de Souza itirafı" in s2

    # 2. RSS news-wire spam & bare football tactical lineup dumps
    bot_post = "Arda Güler son dakika gelişmesi detaylar sitede #turkcehaber"
    assert is_spam_or_ad_post(bot_post, scrub_pii(bot_post)) is True

    lineup_dump = "Real Madrid 11: (4-2-3-1) 1-Courtois 2-Carvajal 3-Militao 4-Alaba 10-Arda Güler 9-Mbappe"
    assert is_spam_or_ad_post(lineup_dump, scrub_pii(lineup_dump)) is True

    genuine = "Arda Güler oyuna girdikten sonra orta sahadaki pas temposu ciddi biçimde hızlandı."
    assert is_spam_or_ad_post(genuine, scrub_pii(genuine)) is False

    # 3. Press-conference reporting must NOT trigger need_question
    press_tr = "Real Madrid teknik direktörü maç öncesi Arda Güler hakkındaki soruları yanıtladı."
    assert "need_question" not in classify_hissiyat_dimensions(press_tr)

    press_en = "The head coach answered questions from reporters about Arda Güler's role before kickoff."
    assert "need_question" not in classify_hissiyat_dimensions(press_en)

    # Genuine user question MUST still trigger need_question
    real_q = "Sizce Arda Güler bu hafta sonu ilk 11 başlar mı? Fikri olan var mı?"
    assert "need_question" in classify_hissiyat_dimensions(real_q)

    # Press clickbait & bot prompts must NOT trigger need_question or concern_critique
    for trap in (
        "Real Madrid'de Arda Güler krizi mi?",
        "Arda Güler'den eleştirilerine yanıt geldi.",
        "Arda Güler o soruya net yanıt verdi.",
        "Mourinho wanted Arda Güler on loan in January. Thoughts?",
    ):
        assert "need_question" not in classify_hissiyat_dimensions(trap)
        assert "concern_critique" not in classify_hissiyat_dimensions(trap)


def test_human_only_discourse_funnel_filters_news_bots_tickers_and_unrelated_posts():
    """Verify Layer 1 Human-Only Discourse Funnel across account heuristics, link cards,
    strict multi-word relevance, score tickers, Bluesky pagination, and privacy invariant.
    """
    from app.core.live_discourse import (
        _is_bluesky_link_card_news_drop,
        is_news_or_bot_account,
        is_news_or_ticker_post,
        matches_query_relevance,
    )
    from app.core.pii_scrub import scrub_pii

    # 1. Account-level news/bot detection (strictly transient in RAM!)
    for bad in (
        ("ntvspor.bsky.social", "NTV Spor"),
        ("haberglobal.bsky.social", "Haber Global"),
        ("rmcf_updates.bsky.social", "Real Madrid News Bot"),
        ("sofascore.bsky.social", "SofaScore Live"),
        ("anadoluajansi.bsky.social", "AA Spor"),
        ("stargazete.bsky.social", "Star Gazetesi"),
        ("sports_wire.bsky.social", "Transfer Feed"),
    ):
        assert is_news_or_bot_account(*bad) is True
    assert is_news_or_bot_account("plainuser.bsky.social", "Plain User", is_bot_flag=True) is True

    for human in (
        ("oliver.bsky.social", "Oliver"),
        ("roberto_madrid.bsky.social", "Roberto"),
        ("can_demir.bsky.social", "Can Demir"),
        ("deniz_k.bsky.social", "Deniz"),
        # Regular sports fans with spor/futbol/football/official in handle must NOT be dropped!
        ("can_spor.bsky.social", "Can Spor Sever"),
        ("futbol_tutkunu.bsky.social", "Futbol Tutkunu"),
        ("f1_official_fan.bsky.social", "F1 Fan"),
    ):
        assert is_news_or_bot_account(*human) is False

    # 2. Strict multi-word phrase relevance
    assert matches_query_relevance("Arda Güler", "Arda Güler'in bu sezonki performansı inanılmaz.") is True
    assert matches_query_relevance("Arda Güler", "Watching #ardaguler play today was pure joy!") is True
    assert matches_query_relevance("Arda Güler", "Güler Özince konuştu, Arda Umurhan da yayındaydı.") is False
    assert matches_query_relevance("Arda Güler", "Barcelona Villarreal 3-2 maç sonucu.") is False

    # 3. Score tickers, flag translation bots, press wires, and clickbait
    for noise in (
        "GOOOOOOOL! 71' Arda Güler (Real Madrid 2-0 Real Sociedad)",
        "🇹🇷 Arda Güler: Real Madrid ile çok mutluyum, daha çok çalışacağım.",
        "[RMCF] Real Madrid 3-1 Sociedad | 14' Bellingham, 71' Arda Güler",
        "Hapoel Beer-Sheva — Real Madrid maçında Arda Güler 8.2 SofaScore puanı aldı.",
        "Real Madrid'de Arda Güler krizi mi? Daha fazlası: #StarGazete",
        "Arda Güler'den eleştirilerine yanıt: Her maç elimden geleni yapıyorum. — AA",
        "Mourinho wanted Arda Güler on loan in January. Thoughts?",
        "Real Madrid midfielder Arda Güler could start against Sociedad, reports Marca. Read:",
    ):
        assert is_news_or_ticker_post(noise, scrub_pii(noise)) is True, f"Should filter: {noise}"

    # 4. Authentic human commentary (TR & EN) MUST survive Layer 1 untouched!
    for human_post in (
        "Bu ayrıcalığı henüz tam anlamıyla idrak edebildiğimizi düşünmüyorum, Arda Güler gerçekten özel bir oyuncu.",
        "canlı İspanya seçimlerini izliyorum bir yandan da Arda Güler bu hafta çok iyi top oynadı diye seviniyorum",
        "Naaaaahhhh Arda Guler is not of this earth!!",
        "Arda Guler just gets better and better every single match.",
        "Arda Güler ripped Anoeta open tonight, unreal composure.",
        "At one point, I thought Arda Güler could benefit from a loan. An exceptionally gifted midfielder.",
    ):
        assert is_news_or_ticker_post(human_post, scrub_pii(human_post)) is False, f"Must keep human: {human_post}"

    # 5. Bluesky external link-card news drops vs. first-person commentary sharing a link
    news_card_post = {
        "embed": {"$type": "app.bsky.embed.external#view", "external": {"uri": "https://www.espn.com/soccer/story/123"}},
    }
    raw_drop = "Real Madrid star Arda Güler starts on the bench against Valencia"
    assert _is_bluesky_link_card_news_drop(news_card_post, raw_drop, raw_drop) is True
    raw_personal = "I watched the highlights and I honestly think Arda Güler deserved to start this game!"
    assert _is_bluesky_link_card_news_drop(news_card_post, raw_personal, raw_personal) is False

    # 6. End-to-end Bluesky pagination + filtering_funnel + zero handle leakage!
    clear_discourse_cache()
    pages_seen = []

    def paginated_bsky(_ep, params):
        cur = params.get("cursor")
        pages_seen.append(cur)
        if cur is None:
            return {
                "cursor": "page2",
                "posts": [
                    {
                        "uri": f"at://did:plc:{'a' * 24}/app.bsky.feed.post/bot1",
                        "author": {"handle": "ntvspor.bsky.social", "displayName": "NTV Spor"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "createdAt": "2026-11-28T10:00:00Z",
                            "text": "Arda Güler için çarpıcı açıklama geldi!",
                            "langs": ["tr"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'2' * 24}/app.bsky.feed.post/off1",
                        "author": {"handle": "ali_k.bsky.social", "displayName": "Ali"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "createdAt": "2026-11-28T10:01:00Z",
                            "text": "Güler yüzlü çalışanları olan Arda kafede kahve içtim bugün.",
                            "langs": ["tr"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'3' * 24}/app.bsky.feed.post/tick1",
                        "author": {"handle": "can_m.bsky.social", "displayName": "Can"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "createdAt": "2026-11-28T10:02:00Z",
                            "text": "GOOOOOOOL! 71' Arda Güler (Real Madrid 2-0 Sociedad)",
                            "langs": ["tr"],
                        },
                    },
                ],
            }
        return {
            "posts": [
                {
                    "uri": f"at://did:plc:{'4' * 24}/app.bsky.feed.post/h1",
                    "author": {"handle": "zeynep_secret_handle.bsky.social", "displayName": "Zeynep"},
                    "record": {
                        "$type": "app.bsky.feed.post",
                        "createdAt": "2026-11-28T10:05:00Z",
                        "text": "Bu ayrıcalığı henüz tam anlamıyla idrak edebildiğimizi düşünmüyorum, Arda Güler bambaşka.",
                        "langs": ["tr"],
                    },
                },
                {
                    "uri": f"at://did:plc:{'5' * 24}/app.bsky.feed.post/h2",
                    "author": {"handle": "mert_secret_handle.bsky.social", "displayName": "Mert"},
                    "record": {
                        "$type": "app.bsky.feed.post",
                        "createdAt": "2026-11-28T10:06:00Z",
                        "text": "Arda Güler bu hafta çok iyi top oynadı, izlerken gerçekten çok keyif aldım.",
                        "langs": ["tr"],
                    },
                },
            ]
        }

    res = collect_live_discourse(
        "Arda Güler",
        "tr",
        ["bluesky"],
        fetchers={"bluesky": paginated_bsky},
        nlp_engine="lexical",
    )
    assert pages_seen[:2] == [None, "page2"]
    assert res["sample_size"] == 2
    funnel = res["filtering_funnel"]
    assert funnel["raw_fetched"] == 5
    assert funnel["excluded_news_bots"] == 2
    assert funnel["excluded_irrelevant"] == 1
    assert funnel["excluded_neural_news"] == 0
    assert funnel["human_sample_n"] == 2
    assert res["low_human_sample"] is True

    # Strict privacy invariant: ZERO author handles (neither blocked bots nor kept humans) in payload!
    dumped = json.dumps(res, ensure_ascii=False)
    assert "ntvspor.bsky.social" not in dumped
    assert "zeynep_secret_handle" not in dumped
    assert "mert_secret_handle" not in dumped


def test_residual_bot_leaks_and_turkish_lang_calibration():
    """Verify fixes for Kimi Antonelli & Arda Güler live Chrome findings:
    1. Relative URL paths + UTM query strings stripped in pii_scrub.
    2. dlvr.it / IFTTT / Zapier cross-posting bots excluded.
    3. Generalized regional-indicator flag stat bots (🇮🇹 In 2026...) & multi-publisher digests excluded.
    4. Lemmy visible-head relevance rejects buried off-topic megathreads.
    5. Turkish Bluesky search stays lang='tr' (including ASCII-folded variant) and keeps ASCII Turkish fan posts.
    """
    from app.core.live_discourse import (
        collect_bluesky_posts,
        collect_lemmy_posts,
        is_news_or_ticker_post,
        is_spam_or_ad_post,
        matches_study_language,
    )
    from app.core.pii_scrub import scrub_pii

    # 1 & 2. Relative URL path + UTM scrub & dlvr.it bot exclusion
    dlvr_raw = "Kimi Antonelli Qatar preview /other-sports/qatar-gp-2026-preview-1234?utm_source=dlvr.it&utm_medium=mastodon"
    dlvr_clean = scrub_pii(dlvr_raw)
    assert "/other-sports/" not in dlvr_clean
    assert "utm_source" not in dlvr_clean
    assert "dlvr.it" not in dlvr_clean
    assert is_spam_or_ad_post(dlvr_raw, dlvr_clean) is True

    # 3. Any regional-indicator flag stat bot (🇮🇹, 🇹🇷 with Turkish apostrophe suffix 'i/'ı) & multi-article digests
    ita_bot = "🇮🇹 In 2026, Kimi Antonelli became the only driver to finish in the top 5 in his opening three races."
    assert is_news_or_ticker_post(ita_bot, scrub_pii(ita_bot)) is True
    tr_flag_apostrophe_1 = "🇹🇷 Mourinho, Arda Güler ve Bellingham’ı şampiyonlar ligi maçında dinlendirecek"
    tr_flag_apostrophe_2 = "🇹🇷 Marca, Arda Güler’i Türk dehası olarak tanımladı"
    assert is_news_or_ticker_post(tr_flag_apostrophe_1, scrub_pii(tr_flag_apostrophe_1)) is True
    assert is_news_or_ticker_post(tr_flag_apostrophe_2, scrub_pii(tr_flag_apostrophe_2)) is True
    alert_flag_bot = "🚨 🇮🇹 In 2026, Kimi Antonelli became the youngest driver to lead consecutive laps."
    assert is_news_or_ticker_post(alert_flag_bot, scrub_pii(alert_flag_bot)) is True
    digest = "Daily Mail: Kimi Antonelli shines in practice - HuffPost UK: Mercedes updates floor package ahead of qualifying"
    assert is_news_or_ticker_post(digest, scrub_pii(digest)) is True

    # 4. Lemmy visible-head check rejects megathread where query is buried past char 360
    buried_body = ("General motorsport discussion about circuit weather, tires, and paddock logistics. " * 10) + "Kimi Antonelli mentioned at the very end."
    lemmy_res = collect_lemmy_posts(
        "Kimi Antonelli",
        "en",
        fetcher=lambda _ep, prm: {
            "type_": "Comments",
            "comments": [{
                "post": {"id": 10, "ap_id": "https://lemmy.world/post/10", "local": False, "nsfw": False, "removed": False, "deleted": False},
                "community": {"local": False, "nsfw": False, "removed": False, "deleted": False, "hidden": False, "visibility": "Public"},
                "comment": {
                    "id": 99, "post_id": 10, "ap_id": "https://lemmy.world/comment/99",
                    "content": buried_body, "published": "2026-11-28T17:00:00Z",
                    "local": False, "removed": False, "deleted": False, "nsfw": False,
                },
                "creator": {"name": "RaceFan"},
            }],
        } if prm["type_"] == "Comments" else {"type_": "Posts", "posts": []},
    )
    assert lemmy_res["count"] == 0
    assert lemmy_res["funnel"]["excluded_irrelevant"] == 1

    # 5. Turkish Bluesky search passes explicit lang="tr" + ASCII Turkish fan comments survive
    assert matches_study_language("Arda Guler sahada cok iyi oynuyor helal olsun", "tr", "tr") is True
    seen_params: list[dict] = []

    def tr_bsky_spy(_ep, prm):
        seen_params.append(dict(prm))
        if prm.get("q") == "arda guler":
            return {
                "posts": [{
                    "uri": f"at://did:plc:{'b' * 24}/app.bsky.feed.post/trfan1",
                    "author": {"handle": "can_spor.bsky.social", "displayName": "Can Spor"},
                    "record": {
                        "$type": "app.bsky.feed.post",
                        "createdAt": "2026-11-28T11:00:00Z",
                        "text": "Arda Guler sahada cok iyi oynuyor, gercekten helal olsun!",
                        "langs": ["tr"],
                    },
                }],
            }
        return {"posts": []}

    tr_res = collect_bluesky_posts("Arda Güler", "tr", fetcher=tr_bsky_spy)
    assert any(p.get("lang") == "tr" and p.get("q") == "Arda Güler" for p in seen_params)
    assert any(p.get("lang") == "tr" and p.get("q") == "arda guler" for p in seen_params)
    assert tr_res["count"] == 1

    # 6. English lang=en Bluesky enforcement, Vietnamese/Spanish rejection, W88 spam, youtu.be scrub & press-quote bots
    en_seen: list[dict] = []
    collect_bluesky_posts("Arda Güler", "en", fetcher=lambda _ep, prm: (en_seen.append(dict(prm)), {"posts": []})[1])
    assert any(p.get("lang") == "en" for p in en_seen)

    assert matches_study_language("Con Vinícius Júnior y Arda Güler en el campo, en ingles le decimos masterclass pero muy bien todo", "en", "en") is False
    assert matches_study_language("Arda Guler bứt phá đẳng cấp tại Real Madrid | W88 DARK", "en", "en") is False
    assert is_spam_or_ad_post("Arda Guler Co The Vuon Tam | W88 DARK", "Arda Guler Co The Vuon Tam | W88 DARK") is True
    assert "youtu.be" not in scrub_pii("Great goal by Arda Güler youtu.be/abc123XYZ")

    for bot_post in (
        '1/2 🚨 🇹🇷 José Mourinho: "Arda is a special player with incredible quality."',
        '🚨 Fede Valverde: "We all trust Arda Güler completely."',
        '🤍 🌟 Arda Güler: "I am very happy at Real Madrid."',
        '🤍 🐢 Kylian Mbappé on Arda Güler signing new contract: "He deserves everything."',
        'Asked Lewis Hamilton about his recent trip to Egypt and the Rafah border: "There are certain countries that should take more responsibility... We need a huge humanitarian rescue mission [in Gaza]..."',
        'I spoke to Lewis Hamilton about Ferrari upgrades ahead of qualifying: "We are pushing hard."',
        "Arda Güler reaches 15 G/A in his last four UEFA Champions League games: 🅰️🅰️ vs PSV",
        "Güler Stuns Sevilla With A Rocket as Elche 2-3 Real Madrid",
        "Real Madrid vs City matchups that decide it, ranked",
        "Arda Güler's left foot deserves its own highlight reel",
        "Arda Güler, 2032’ye kadar Real Madrid’de!",
        "İspanya LaLiga'nın resmi hesabından Arda Güler ve Mbappé paylaşımı.",
    ):
        assert is_news_or_ticker_post(bot_post, scrub_pii(bot_post)) is True, f"Should exclude bot/wire: {bot_post}"

    # 7. Passing-analogy rejection & strict visible-excerpt (280-char) alignment for HN / Lemmy
    from app.core.live_discourse import EXCERPT_MAX_CHARS, collect_hackernews_posts, matches_query_relevance

    assert matches_query_relevance(
        "Lewis Hamilton",
        "Unpopular take: Even with perfect FSD (say having the robotic equivalent of a Lewis Hamilton in every car), crashes still happen.",
    ) is False
    assert matches_query_relevance(
        "Lewis Hamilton",
        "Lewis Hamilton putting that Ferrari on the front row in the rain was an absolute masterclass.",
    ) is True

    # HN comment where "Lewis Hamilton" only appears past char 280 (between 290 and 350) MUST be rejected!
    hn_offscreen = (
        "Keyboards have had functions that let them play music for decades. >actual artists who use AI "
        "are just leveraging modern synthesizer tools across studios and digital audio workstations to "
        "expand creative expression in countless unexpected directions every single year. "
        "Lewis Hamilton also plays piano."
    )
    assert len(hn_offscreen) > EXCERPT_MAX_CHARS
    hn_res = collect_hackernews_posts(
        "Lewis Hamilton",
        "en",
        fetcher=lambda _ep, prm: {
            "hits": [
                {
                    "objectID": "hn-offscreen-1",
                    "author": "synthfan",
                    "comment_text": hn_offscreen,
                    "created_at": "2026-11-28T14:00:00Z",
                },
                {
                    "objectID": "hn-visible-2",
                    "author": "f1reader",
                    "comment_text": (
                        "Lewis Hamilton said something like that too I think. "
                        + ("Here is some neutral background about regulations and telemetry systems. " * 4)
                        + "This hidden tail beyond 280 chars has terrible awful disaster blunder words!"
                    ),
                    "created_at": "2026-11-28T15:00:00Z",
                },
            ]
        } if prm.get("tags") == "comment" else {"hits": []},
    )
    assert hn_res["count"] == 1
    assert hn_res["funnel"]["excluded_irrelevant"] == 1
    assert len(hn_res["items"][0]["text"]) <= EXCERPT_MAX_CHARS + 1
    assert "terrible" not in hn_res["items"][0]["text"]
    assert "disaster" not in hn_res["items"][0]["text"]

    # 8. Markdown image scrubbing, residual aggregator/press-conference/YouTube bots & pet-namesake anecdotes
    md_dirty = "Lewis Hamilton podium celebration ![Image 2](https://lemmy.world/pictrs/image/abc.webp) ![alt]( ![] ( check [this](https://example.com/a) trailing ]("
    md_clean = scrub_pii(md_dirty)
    assert "![" not in md_clean
    assert "](" not in md_clean
    assert "Image 2" not in md_clean
    assert "https://" not in md_clean
    assert "Lewis Hamilton podium celebration" in md_clean

    for residual_bot in (
        "Developing · Lewis Hamilton arrives at the Ferrari garage ahead of FP1",
        "Lewis Hamilton calls for calm — Reported by Reuters and 6 more outlets",
        "Live map: Lewis Hamilton parade route through Maranello",
        "FIA DRIVERS PRESS CONFERENCE: Lewis Hamilton answers questions in Las Vegas",
        "Pre-Race Press Conference with Lewis Hamilton and Charles Leclerc",
        "YouTube video by Formula 1: Lewis Hamilton Best Overtakes",
        "Referring to the Beyond The Grid Podcast, Lewis Hamilton discussed Ferrari.",
        "🗣️ Lewis Hamilton reflects on a tough weekend and remains confident for Qatar",
        "Lewis Hamilton on proving his doubters wrong ahead of the 2026 campaign",
    ):
        assert is_news_or_ticker_post(residual_bot, scrub_pii(residual_bot)) is True, f"Missed aggregator/press bot: {residual_bot}"

    for namesake in (
        "My neighbor has a dog called Lewis Hamilton that barks at every delivery truck.",
        "We named our cat Lewis Hamilton because he zooms around the living room.",
        "Our puppy is named after the musical, not Lewis Hamilton.",
        "My cousin's hamster is named after Lewis Hamilton.",
    ):
        assert matches_query_relevance("Lewis Hamilton", namesake) is False, f"Missed pet/namesake: {namesake}"


def test_m10_share_google_quotes_profanity_shield_and_quality_ranking():
    """Verify M10 discourse polish: share.google scrub, Devamı X'te, standalone quotes, profanity shield & quality sort."""
    from app.core.live_discourse import (
        collect_live_discourse,
        contains_profanity_or_vulgarity,
        is_news_or_ticker_post,
        is_spam_or_ad_post,
        score_excerpt_quality,
    )
    from app.core.pii_scrub import scrub_pii

    # 1. share.google shortlink scrubbing
    cleaned = scrub_pii("Bekir Bozdağ açıklaması share.google/AbCd123_xY detaylar")
    assert "share.google" not in cleaned
    assert "Bekir Bozdağ açıklaması" in cleaned

    # 2. Devamı X'te / Devamı için news teasers
    for teaser in (
        "Bekir Bozdağ mecliste önemli açıklamalarda bulundu. Devamı X'te:",
        "Gündem değerlendirmesi için tıklayın Devamı için: haber detayı",
    ):
        assert is_spam_or_ad_post(teaser, scrub_pii(teaser)) is True

    # 3. Standalone attributed quote posts
    for quote_post in (
        '"You were only supposed to blow the bloody doors off!" — Michael Caine',
        '"Some men just want to watch the world burn." --Michael Caine',
    ):
        assert is_news_or_ticker_post(quote_post, scrub_pii(quote_post)) is True

    # 4. Bilingual profanity / vulgarity display shield (high precision, zero false positives)
    for profane in (
        "Bu kararın piçine dönen yorumlar kabul edilemez.",
        "What a moron, total nonsense!",
        "Weird joke about a genital cuff in that movie.",
        "Absolute fucking disaster of a sequel.",
        "Tırrık halen bulamadın mı komisyoncu buna kim bakıp ta 31 çekecek laoooo",
        "Berke Özer Sen Türk Degil Vatan Hainisin",
        "Bu kadar şerefsiz bir hamle görmedim.",
    ):
        assert contains_profanity_or_vulgarity(profane) is True, f"Expected profanity detected: {profane}"

    for clean in (
        "Great pic of Michael Caine at the festival!",
        "We need a fair assessment of this classic performance.",
        "Bu kararı daha ileri götürmek için yeni öneriler sunuldu.",
        "Normal şartlarda malzeme maliyeti bu kadar hızlı artmaz.",
        "Michael Caine delivered an unforgettable, moving performance in that scene.",
    ):
        assert contains_profanity_or_vulgarity(clean) is False, f"Unexpected false positive: {clean}"

    # 4b. Pirate movie streaming SEO spam, automated bot footers, rumor/channel prefixes, interview quotes & bulletins
    for spam_post in (
        "Ölüm Odası (The Kill Room) 2023 Türkçe Dublaj HD İzle - tek parça izle",
        "Regaip Kandili kutlama mesajı — bu gönderi yapay zeka ile üretilmiş ve yayınlanmıştır.",
        "Otomatik olarak yayınlanmıştır: güncel gündem özeti",
        "Watch online free full movie HD stream link",
        "Duyum | Galatasaray Berke Özer ile görüştü. Oynamak istiyorum dedi.",
        "Video & Bilgi: Berke Özer hakkında son gelişmeler",
        "Son Dakika: G20 zirvesinde yeni karar alındı",
    ):
        assert is_spam_or_ad_post(spam_post, scrub_pii(spam_post)) is True, f"Missed spam/bot footer: {spam_post}"

    for award_wire in (
        "Yılın Sporcusu Ödülü düzenlenen geceyle törenle verildi.",
        "Kültür Sanat Ödülü usta yönetmene verildi.",
        "Berke Özer: — Evet benim yapmış olduğum bir hata var, sorumluluğu alıyorum.",
        "G20'NİN ZİRVESİ: Liderler yeni ekonomi gündemini açıkladı.",
        "Fransa Ligue 1 takımı Lille'de oynayan Berke Özer, ayın en iyi futbolcusu seçildi.",
        "Putin'den G20'de müthiş hamle geldi..",
    ):
        assert is_news_or_ticker_post(award_wire, scrub_pii(award_wire)) is True, f"Missed press/interview/tabloid wire: {award_wire}"

    # 5. Quality ranking + profanity hidden from displayed excerpts while aggregate N stays statistically honest
    assert score_excerpt_quality(
        "I genuinely think Michael Caine's nuanced acting in The Prestige elevated every single scene he was in.",
        ["positive_support"],
    ) > score_excerpt_quality("Michael Caine #f1 #movie #news #wow #viral", [])

    def _fake_bsky(_ep, _prm):
        return {
            "posts": [
                {
                    "uri": f"at://did:plc:{'a' * 24}/app.bsky.feed.post/mc1",
                    "author": {"handle": "fan1.bsky.social", "displayName": "Cinema Lover"},
                    "record": {
                        "$type": "app.bsky.feed.post",
                        "text": "I genuinely loved Michael Caine's understated performance in Children of Men, it still gives me chills.",
                        "langs": ["en"],
                        "createdAt": "2026-12-09T10:00:00Z",
                    },
                },
                {
                    "uri": f"at://did:plc:{'b' * 24}/app.bsky.feed.post/mc2",
                    "author": {"handle": "angry.bsky.social", "displayName": "Angry User"},
                    "record": {
                        "$type": "app.bsky.feed.post",
                        "text": "Anyone doubting Michael Caine is a total moron and knows nothing about film.",
                        "langs": ["en"],
                        "createdAt": "2026-12-09T11:00:00Z",
                    },
                },
                {
                    "uri": f"at://did:plc:{'c' * 24}/app.bsky.feed.post/mc3",
                    "author": {"handle": "quotefan.bsky.social", "displayName": "Film Quotes"},
                    "record": {
                        "$type": "app.bsky.feed.post",
                        "text": '"Some men just want to watch the world burn." --Michael Caine',
                        "langs": ["en"],
                        "createdAt": "2026-12-09T12:00:00Z",
                    },
                },
            ]
        }

    res = collect_live_discourse(
        "Michael Caine",
        "en",
        ["bluesky"],
        fetchers={"bluesky": _fake_bsky},
        without_model_mode=True,
    )
    # Quote post is excluded as news/bot; profane post is counted in N=2 for statistical honesty
    # but hidden from displayed excerpts with hidden_low_quality_or_profane=1!
    assert res["sample_size"] == 2
    assert res["filtering_funnel"]["hidden_low_quality_or_profane"] == 1
    assert len(res["excerpts"]) == 1
    assert "moron" not in res["excerpts"][0]["excerpt"].lower()
    assert "Children of Men" in res["excerpts"][0]["excerpt"]




