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
