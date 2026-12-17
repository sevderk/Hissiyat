from __future__ import annotations

import json
import time

from fastapi.testclient import TestClient

from app.core import hybrid_nlp as hn
from app.core.config import Settings
from app.core.live_discourse import clear_discourse_cache, collect_live_discourse
from app.core.text_lab import TextLabInput, analyze_text_lab
from app.core.workspace_history import snapshot, summarize_run_for_compare
from app.main import create_app


def _mock_qwen_scorer(texts):
    """Deterministic fast mock mimicking Qwen2.5-Instruct structured JSON batch output."""
    out = []
    for txt in texts:
        low = txt.casefold()
        if (
            "buhar kazan" in low
            or "soruşturması" in low
            or "soruları yanıtladı" in low
            or "mourinho" in low
            or "real madrid ile" in low
        ):
            out.append({"is_news_or_bot": True, "labels": []})
        elif (
            "not of this earth" in low
            or "ripped anoeta open" in low
            or "bu ayrıcalığı henüz" in low
            or "piste çıkınca yaşına göre" in low
            or "olgunlukla yönetti" in low
        ):
            out.append({"is_news_or_bot": False, "labels": ["positive_support"]})
        elif "lastik stratejisi yüzünden" in low or "tempo kaybetmesi" in low:
            out.append({"is_news_or_bot": False, "labels": ["concern_critique"]})
        elif "bizzat izledim" in low or "at one point, i thought" in low:
            out.append({"is_news_or_bot": False, "labels": ["experience", "positive_support"]})
        elif "yanlış alarma" in low:
            # Lexical regex matches a false-positive word, but Qwen2.5 vetoes it to neutral!
            out.append({"is_news_or_bot": False, "labels": []})
        else:
            out.append({"is_news_or_bot": False, "labels": []})
    return out


def test_parse_qwen_batch_json_handles_raw_fenced_wrapped_and_malformed():
    # 1. Raw JSON array
    parsed1 = hn.parse_qwen_batch_json(
        '[{"id":0,"is_news_or_bot":false,"labels":["positive_support","INVALID"]},'
        '{"id":1,"is_news_or_bot":true,"labels":["concern_critique"]}]',
        2,
    )
    assert parsed1[0] == {"is_news_or_bot": False, "labels": ["positive_support"]}
    assert parsed1[1] == {"is_news_or_bot": True, "labels": []}

    # 2. Markdown-fenced JSON with leading prose
    fenced = 'Sure, here is the result:\n```json\n[{"id":0,"is_news_or_bot":false,"labels":["experience","positive_support"]}]\n```'
    parsed2 = hn.parse_qwen_batch_json(fenced, 1)
    assert parsed2[0] == {"is_news_or_bot": False, "labels": ["experience", "positive_support"]}

    # 3. Wrapped object `{"items": [...]}`
    wrapped = '{"items":[{"id":0,"is_news_or_bot":false,"labels":["need_question"]}]}'
    parsed3 = hn.parse_qwen_batch_json(wrapped, 1)
    assert parsed3[0] == {"is_news_or_bot": False, "labels": ["need_question"]}

    # 4. Completely malformed output -> returns None so batch scorer emits safe chunk fallback
    assert hn.parse_qwen_batch_json("not json at all", 2) is None

    # 5. Single-post JSON parser (used by 1-post-per-prompt GPU batching)
    s1 = hn.parse_qwen_single_json('{"is_news_or_bot": false, "labels": ["experience", "positive_support"]}')
    assert s1["is_news_or_bot"] is False
    assert s1["labels"] == ["experience", "positive_support"]
    assert s1["post_type"] == "personal_opinion"
    assert s1["primary_dimension"] == "experience"
    assert s1["confidence"] == "high"

    s2 = hn.parse_qwen_single_json('```json\n{"is_news_or_bot": true, "labels": ["concern_critique"]}\n```')
    assert s2["is_news_or_bot"] is True
    assert s2["labels"] == []
    assert s2["post_type"] == "news_or_obituary"

    s3 = hn.parse_qwen_single_json('[{"is_news_or_bot": false, "labels": ["need_question"]}]')
    assert s3["is_news_or_bot"] is False
    assert s3["labels"] == ["need_question"]
    assert s3["post_type"] == "personal_opinion"

    assert hn.parse_qwen_single_json("invalid prose") is None

    # Verify classify_hissiyat_batch safely preserves lexical labels when a chunk falls back
    fallback_res = hn.classify_hissiyat_batch(
        ["Bu konuda ciddi bir sorun ve endişe yaşıyoruz."],
        language="tr",
        requested_engine="hybrid_gpu",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
        neural_scorer=lambda batch: [{"_chunk_fallback": True} for _ in batch],
    )
    assert "concern_critique" in fallback_res["segment_labels"][0]
    assert fallback_res["segment_provenances"][0] == "lexical"


def test_hybrid_v2_promotes_nuanced_idioms_vetoes_false_positives_and_gates_news():
    texts = [
        "Wenta 2500 Kg/h Buhar Kazanı Paket Ünite İstanbul teslimatı tamamlandı.",
        "Kimi Antonelli yarış sonrası basın toplantısında soruları yanıtladı.",
        "Naaaaahhhh Arda Guler is not of this earth!",
        "Bu ayrıcalığı henüz tam anlamıyla idrak edebildiğimizi düşünmüyorum, Arda Güler olağanüstü bir yetenek.",
        "Mercedes ekibinin lastik stratejisi yüzünden son turlarda tempo kaybetmesi can sıktı.",
        "Sıralama turlarını tribünden bizzat izledim, geçiş anı gerçekten göz kamaştırıcıydı.",
        "Bu yanlış alarma rağmen endişe edilecek bir durum yok, sıradan bir antrenman notu.",
    ]

    # Mode A: exclude_news_bots=True (Live Discourse / 360°) -> news items removed from N!
    res_disc = hn.classify_hissiyat_batch(
        texts,
        language="tr",
        requested_engine="hybrid_gpu",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
        exclude_news_bots=True,
        neural_scorer=_mock_qwen_scorer,
    )
    tel = res_disc["nlp_telemetry"]
    assert res_disc["nlp_engine"] == "hybrid_gpu_v2"
    assert res_disc["gpu_accelerated"] is True
    assert tel["engine"] == "hybrid_gpu_v2"
    assert tel["model_id"] == hn.configured_hybrid_model_id()
    assert tel["fallback_reason"] is None
    assert tel["excluded_neural_news"] == 2
    assert res_disc["excluded_news_indices"] == [0, 1]
    assert res_disc["kept_indices"] == [2, 3, 4, 5, 6]
    assert res_disc["hissiyat_profile"]["total_analyzed"] == 5

    # Kept items:
    # idx 0 (orig 2): slang awe ("not of this earth") -> lexical idiom + neural positive_support -> hybrid
    assert res_disc["segment_labels"][0] == ["positive_support"]
    assert res_disc["segment_provenances"][0] == "hybrid"
    # idx 1 (orig 3): subtle Turkish admiration -> positive_support
    assert "positive_support" in res_disc["segment_labels"][1]
    # idx 2 (orig 4): nuanced Turkish critique -> neural concern_critique
    assert res_disc["segment_labels"][2] == ["concern_critique"]
    assert res_disc["segment_provenances"][2] == "neural"
    # idx 3 (orig 5): lexical experience + neural positive_support -> hybrid
    assert set(res_disc["segment_labels"][3]) == {"experience", "positive_support"}
    assert res_disc["segment_provenances"][3] == "hybrid"
    # idx 4 (orig 6): lexical matched "endişe", Qwen2.5 vetoed it to [] -> neutral + veto counted!
    assert res_disc["segment_labels"][4] == []
    assert res_disc["segment_provenances"][4] == "neutral"
    assert tel["lexical_vetoed_count"] >= 1
    assert tel["neural_promoted_count"] >= 1
    assert res_disc["segment_provenances"].count("hybrid") >= 2

    # Mode B: exclude_news_bots=False (Text & Article Lab) -> ALL 7 segments kept, news marked neutral!
    res_lab = hn.classify_hissiyat_batch(
        texts,
        language="tr",
        requested_engine="hybrid_gpu",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
        exclude_news_bots=False,
        neural_scorer=_mock_qwen_scorer,
    )
    assert res_lab["nlp_telemetry"]["excluded_neural_news"] == 0
    assert len(res_lab["kept_indices"]) == 7
    assert res_lab["hissiyat_profile"]["total_analyzed"] == 7
    assert res_lab["segment_labels"][0] == []
    assert res_lab["segment_provenances"][0] == "neutral"
    assert res_lab["segment_labels"][1] == []
    assert res_lab["segment_provenances"][1] == "neutral"


def test_graceful_fallbacks_without_model_missing_cuda_timeout_and_oom(monkeypatch):
    texts = ["Antonelli piste çıkınca yaşına göre yarışı müthiş bir olgunlukla yönetti."]

    # 1. Lexical explicitly requested -> zero GPU call, zero fallback error
    called = {"n": 0}

    def _spy(batch):
        called["n"] += 1
        return _mock_qwen_scorer(batch)

    lex = hn.classify_hissiyat_batch(
        texts,
        requested_engine="lexical",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
        neural_scorer=_spy,
    )
    assert lex["nlp_engine"] == "lexical_v1"
    assert lex["gpu_accelerated"] is False
    assert lex["nlp_telemetry"]["fallback_reason"] is None
    assert called["n"] == 0

    # 2. -WithoutModel active while hybrid_gpu requested -> clean fallback_reason
    wm = hn.classify_hissiyat_batch(
        texts,
        requested_engine="hybrid_gpu",
        configured_mode="lexical",
        without_model_mode=True,
        neural_scorer=_spy,
    )
    assert wm["nlp_engine"] == "lexical_v1"
    assert wm["nlp_telemetry"]["fallback_reason"] == "disabled_without_model"
    assert called["n"] == 0

    # 3. Missing CUDA (no injected scorer) -> cuda_unavailable fallback
    monkeypatch.setattr(hn, "probe_gpu_environment", lambda force_refresh=False: (False, None))
    no_cuda = hn.classify_hissiyat_batch(
        texts,
        requested_engine="hybrid_gpu",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
    )
    assert no_cuda["nlp_engine"] == "lexical_v1"
    assert no_cuda["nlp_telemetry"]["fallback_reason"] == "cuda_unavailable"

    # 4. Timeout budget exceeded -> inference_timeout fallback
    def _slow_scorer(batch):
        time.sleep(0.05)
        return _mock_qwen_scorer(batch)

    timed_out = hn.classify_hissiyat_batch(
        texts,
        requested_engine="hybrid_gpu",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
        neural_scorer=_slow_scorer,
        budget_seconds=0.01,
    )
    assert timed_out["nlp_engine"] == "lexical_v1"
    assert timed_out["nlp_telemetry"]["fallback_reason"] == "inference_timeout"

    # 5. GPU OOM error -> gpu_oom fallback
    def _oom_scorer(batch):
        raise MemoryError("CUDA out of memory (OOM)")

    oom = hn.classify_hissiyat_batch(
        texts,
        requested_engine="hybrid_gpu",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
        neural_scorer=_oom_scorer,
    )
    assert oom["nlp_engine"] == "lexical_v1"
    assert oom["nlp_telemetry"]["fallback_reason"] == "gpu_oom"


def test_m8_api_capabilities_discourse_text_lab_and_privacy_snapshot(monkeypatch):
    clear_discourse_cache()
    hn.set_test_neural_scorer(_mock_qwen_scorer)
    monkeypatch.setattr(hn, "probe_gpu_environment", lambda force_refresh=False: (True, "NVIDIA GeForce RTX 3060 Laptop GPU"))

    try:
        # Live discourse integration with hybrid GPU v2 + Layer 2 neural news exclusion!
        def _fake_bsky(_endpoint, _params):
            return {
                "posts": [
                    {
                        "uri": f"at://did:plc:{'a' * 24}/app.bsky.feed.post/1",
                        "author": {"handle": "fan1.bsky.social", "displayName": "Fan1"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "Kimi Antonelli piste çıkınca yaşına göre yarışı müthiş bir olgunlukla yönetti.",
                            "createdAt": "2026-11-28T10:00:00Z",
                            "langs": ["tr"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'b' * 24}/app.bsky.feed.post/2",
                        "author": {"handle": "fan2.bsky.social", "displayName": "Fan2"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "Kimi Antonelli yarışında Mercedes ekibinin lastik stratejisi yüzünden tempo kaybetmesi can sıktı.",
                            "createdAt": "2026-11-28T10:05:00Z",
                            "langs": ["tr"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'c' * 24}/app.bsky.feed.post/3",
                        "author": {"handle": "editorfan.bsky.social", "displayName": "EditorFan"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "Kimi Antonelli Real Madrid ile olan dostluk etkinliğine katıldı.",
                            "createdAt": "2026-11-28T10:10:00Z",
                            "langs": ["tr"],
                        },
                    },
                ]
            }

        disc = collect_live_discourse(
            "Kimi Antonelli",
            "tr",
            ["bluesky"],
            fetchers={"bluesky": _fake_bsky},
            nlp_engine="auto",
            configured_nlp_mode="hybrid_gpu",
            without_model_mode=False,
        )
        assert disc["nlp_telemetry"]["engine"] == "hybrid_gpu_v2"
        assert disc["nlp_telemetry"]["neural_promoted_count"] == 2
        assert disc["nlp_telemetry"]["excluded_neural_news"] == 1
        # The 3rd post was excluded by Qwen2.5 is_news_or_bot=true -> N = 2 human comments!
        assert disc["sample_size"] == 2
        assert disc["source_counts"]["bluesky"] == 2
        assert disc["filtering_funnel"]["excluded_neural_news"] == 1
        assert disc["filtering_funnel"]["human_sample_n"] == 2
        assert disc["low_human_sample"] is True
        provs = {ex["provenance"] for ex in disc["excerpts"]}
        assert provs == {"neural"}

        # Edge case: when ALL candidates are excluded by Qwen2.5 as news -> N=0 cleanly, zero IndexError!
        def _all_news_bsky(_endpoint, _params):
            return {
                "posts": [
                    {
                        "uri": f"at://did:plc:{'d' * 24}/app.bsky.feed.post/4",
                        "author": {"handle": "regularuser.bsky.social", "displayName": "Regular"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "Kimi Antonelli Real Madrid ile özel etkinlikte boy gösterdi.",
                            "createdAt": "2026-11-28T10:15:00Z",
                            "langs": ["tr"],
                        },
                    }
                ]
            }

        clear_discourse_cache()
        disc_zero = collect_live_discourse(
            "Kimi Antonelli",
            "tr",
            ["bluesky"],
            fetchers={"bluesky": _all_news_bsky},
            nlp_engine="auto",
            configured_nlp_mode="hybrid_gpu",
            without_model_mode=False,
        )
        assert disc_zero["sample_size"] == 0
        assert disc_zero["excerpts"] == []
        assert disc_zero["source_counts"]["bluesky"] == 0
        assert disc_zero["filtering_funnel"]["excluded_neural_news"] == 1
        assert disc_zero["filtering_funnel"]["human_sample_n"] == 0
        assert disc_zero["low_human_sample"] is True

        # FastAPI /capabilities & POST /runs/text-lab in hybrid_gpu mode
        settings = Settings(_env_file=None, environment="development", local_research="1", nlp_engine="hybrid_gpu")
        app = create_app(settings)
        client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
        headers = {"X-Hissiyat-Local-Research": "1"}

        caps = client.get("/api/v1/local/workspace/capabilities", headers=headers)
        assert caps.status_code == 200
        cdata = caps.json()
        assert cdata["workspace_protocol"] == "research-workspace-v17"
        assert cdata["nlp"]["active_engine"] == "hybrid_gpu_v2"
        assert cdata["nlp"]["gpu_available"] is True
        assert "RTX 3060" in cdata["nlp"]["gpu_name"]
        assert cdata["nlp"]["model_id"] == hn.configured_hybrid_model_id()
        assert cdata["nlp"]["without_model_mode"] is False

        text_payload = "\n\n".join([
            "Antonelli piste çıkınca yaşına göre yarışı müthiş bir olgunlukla yönetti.",
            "Mercedes ekibinin lastik stratejisi yüzünden son turlarda tempo kaybetmesi can sıktı.",
            "Sıralama turlarını tribünden bizzat izledim, geçiş anı gerçekten göz kamaştırıcıydı.",
            "Wenta 2500 Kg/h Buhar Kazanı Paket Ünite İstanbul teslimatı tamamlandı.",
        ])
        res = client.post(
            "/api/v1/local/workspace/runs/text-lab",
            headers=headers,
            json={"title": "F1 Notları", "text": text_payload, "language": "tr", "nlp_engine": "auto"},
        )
        assert res.status_code == 201
        run = res.json()
        data = run["result"]["data"]
        assert data["nlp_telemetry"]["engine"] == "hybrid_gpu_v2"
        assert data["nlp_telemetry"]["gpu_accelerated"] is True
        assert data["nlp_telemetry"]["neural_promoted_count"] == 2
        # Text Lab MUST keep all 4 segments (exclude_news_bots=False)!
        assert data["segment_count"] == 4
        assert data["nlp_telemetry"]["excluded_neural_news"] == 0
        assert any(seg["provenance"] == "neural" for seg in data["segments"])
        assert any(seg["provenance"] == "hybrid" for seg in data["segments"])

        # Saving to PostgreSQL strips raw segments while preserving nlp_telemetry & compare summary!
        snap = snapshot(run, "2026-12-03T12:00:00+00:00")
        snap_json = json.dumps(snap)
        assert "lastik stratejisi" not in snap_json
        assert snap["run"]["result"]["data"]["segments"] == []
        assert snap["run"]["result"]["data"]["nlp_telemetry"]["neural_promoted_count"] == 2

        cs = summarize_run_for_compare(snap["run"])
        assert cs["nlp_telemetry"]["engine"] == "hybrid_gpu_v2"
        assert cs["nlp_telemetry"]["neural_promoted_count"] == 2

        # Direct analyze_text_lab with requested lexical override works on same server!
        lex_only = analyze_text_lab(
            TextLabInput(text=text_payload, language="tr", nlp_engine="lexical"),
            configured_nlp_mode="hybrid_gpu",
            without_model_mode=False,
        )
        assert lex_only["nlp_telemetry"]["engine"] == "lexical_v1"
        assert lex_only["nlp_telemetry"]["neural_promoted_count"] == 0

        # Background warmup skips cleanly under pytest and GPU scoring caps at 48 candidates!
        assert hn.start_background_gpu_warmup() is False
        assert hn.MAX_NEURAL_SEGMENTS == 48
        assert hn.DEFAULT_BATCH_SIZE == 16
        assert hn.DEFAULT_MAX_NEW_TOKENS == 64

        # Topic-conditioned prompt builder vs general-document prompt builder (Text Lab)
        topic_msgs = hn._build_qwen_messages("Lewis Hamilton said something like that too I think.", topic="Lewis Hamilton")
        assert topic_msgs[0]["content"] == hn._TOPIC_SYSTEM_PROMPT
        assert topic_msgs[1]["content"].startswith("Topic: Lewis Hamilton\nPost: ")
        doc_msgs = hn._build_qwen_messages("General article paragraph without topic.", topic=None)
        assert doc_msgs[0]["content"] == hn._DOCUMENT_SYSTEM_PROMPT
        assert not doc_msgs[1]["content"].startswith("Topic:")

        # New structured post_type/primary_dimension/confidence + legacy kind/about_topic JSON schema parsing
        parsed_off = hn.parse_qwen_single_json('{"kind": "off_topic_analogy", "labels": ["positive_support"]}')
        assert parsed_off["is_news_or_bot"] is True and parsed_off["labels"] == [] and parsed_off["post_type"] == "off_topic_mention"
        parsed_news = hn.parse_qwen_single_json('{"kind": "news_or_bot", "labels": ["concern_critique"]}')
        assert parsed_news["is_news_or_bot"] is True and parsed_news["labels"] == [] and parsed_news["post_type"] == "news_or_obituary"
        parsed_human = hn.parse_qwen_single_json('{"kind": "human_about_topic", "labels": ["concern_critique"]}')
        assert parsed_human["is_news_or_bot"] is False and parsed_human["labels"] == ["concern_critique"] and parsed_human["post_type"] == "personal_opinion"
        parsed_about = hn.parse_qwen_single_json('{"about_topic": false, "is_news_or_bot": false, "labels": ["positive_support"]}')
        assert parsed_about["is_news_or_bot"] is True and parsed_about["labels"] == [] and parsed_about["post_type"] == "off_topic_mention"
        parsed_v3 = hn.parse_qwen_single_json('{"post_type": "personal_opinion", "primary_dimension": "experience", "confidence": "high"}')
        assert parsed_v3 == {
            "post_type": "personal_opinion",
            "primary_dimension": "experience",
            "confidence": "high",
            "is_news_or_bot": False,
            "labels": ["experience"],
        }

        # Layer 1 praise & firsthand viewing idioms + preservation of lexical positive_support on verified human posts
        from app.core.expression_signals import classify_hissiyat_dimensions

        for praise in (
            "Ulan şu sitede Arda Güler haberlerini okudukça nasıl göğsüm kabarıyor var ya Utanmasam oturup ağlıcam",
            "Bu ayrıcalığı henüz tam anlamıyla idrak edebildiğimizi düşünmüyorum.",
            "Excellent game from Arda Guler in the absence of Bellingham.",
            "Arda Guler is probably top two chance creator itw and he is not second",
            "Naaaaahhhh Arda Guler is not of this earth!!",
        ):
            assert "positive_support" in classify_hissiyat_dimensions(praise), f"Missed praise: {praise}"
        assert "experience" in classify_hissiyat_dimensions("neyse arda güler izlemiş olduk en azından güzel oldu")

        # Semantic-first authority: Qwen2.5's communicative-intent verdict MUST replace lexical tags cleanly
        # with ZERO legacy keyword union leaks (even when lexical regex matched positive_support or need_question)!
        semantic_override = hn.classify_hissiyat_batch(
            [
                "canlı ispanya seçimlerini izliyorum, arda güler de bu hafta çok iyi top oynadı tebrik ediyorum",
                "i need everyone to watch Avengers Doomsday not because it's a good movie (it's not)",
            ],
            language="tr",
            topic="Arda Güler",
            requested_engine="hybrid_gpu",
            configured_mode="hybrid_gpu",
            without_model_mode=False,
            neural_scorer=lambda batch: [
                {"is_news_or_bot": False, "labels": ["experience"]},
                {"is_news_or_bot": False, "labels": ["concern_critique"]},
            ][: len(batch)],
        )
        assert semantic_override["segment_labels"][0] == ["experience"]
        assert semantic_override["segment_labels"][1] == ["concern_critique"]
        seen_batch_len = {"n": 0}

        def _count_scorer(batch):
            seen_batch_len["n"] = len(batch)
            return [{"is_news_or_bot": False, "labels": ["positive_support"]} for _ in batch]

        capped = hn.classify_hissiyat_batch(
            [f"Authentic human fan comment #{i} about Arda Güler." for i in range(55)],
            language="en",
            topic="Arda Güler",
            requested_engine="hybrid_gpu",
            configured_mode="hybrid_gpu",
            without_model_mode=False,
            neural_scorer=_count_scorer,
        )
        assert seen_batch_len["n"] == 48
        assert capped["nlp_telemetry"]["neural_promoted_count"] == 48
        assert sum(capped["kept_neural_scored"]) == 48
        assert capped["kept_neural_scored"][:48] == [True] * 48
        assert capped["kept_neural_scored"][48:] == [False] * 7

        # When N > MAX_NEURAL_SEGMENTS (48), displayed top-25 excerpts MUST come strictly from
        # Qwen2.5 GPU-verified human_about_topic survivors rather than unscored lexical tail items!
        def _gpu_verified_scorer(batch):
            return [
                {"is_news_or_bot": (idx % 3 == 0), "labels": ["positive_support"] if idx % 3 != 0 else []}
                for idx, _ in enumerate(batch)
            ]

        hn.set_test_neural_scorer(_gpu_verified_scorer)
        posts_60 = [
            {
                "uri": f"at://did:plc:{'c' * 24}/app.bsky.feed.post/lh{i:02d}",
                "author": {"handle": f"fan{i:02d}.bsky.social", "displayName": f"Fan {i:02d}"},
                "record": {
                    "$type": "app.bsky.feed.post",
                    "createdAt": f"2026-11-{(28 - (i // 3)):02d}T{(23 - (i % 24)):02d}:00:00Z",
                    "text": (
                        f"I really admire Lewis Hamilton on lap {i:02d}, his racecraft keeps getting better!"
                        if i < 48
                        else f"UNSCORED_TAIL_{i:02d} Lewis Hamilton terrible awful disaster blunder!"
                    ),
                    "langs": ["en"],
                },
            }
            for i in range(60)
        ]
        ordered_res = collect_live_discourse(
            "Lewis Hamilton",
            "en",
            ["bluesky"],
            max_per_source=60,
            fetchers={"bluesky": lambda _ep, _prm: {"posts": posts_60}},
            nlp_engine="hybrid_gpu",
            configured_nlp_mode="hybrid_gpu",
            without_model_mode=False,
        )
        assert len(ordered_res["excerpts"]) == 25
        assert all("UNSCORED_TAIL_" not in ex["excerpt"] for ex in ordered_res["excerpts"])
        assert all("concern_critique" not in ex["dimensions"] for ex in ordered_res["excerpts"])
    finally:
        hn.set_test_neural_scorer(None)
        clear_discourse_cache()


def test_emotional_indecision_excluded_from_need_question_lexical_and_hybrid():
    """Verify emotional indecision / ambivalence routes to neutral instead of need_question."""
    from app.core.expression_signals import classify_hissiyat_dimensions, is_pure_emotional_indecision

    indecisive = [
        "Still don't know how I feel about Avengers: Doomsday honestly.",
        "I'm really on the fence and have mixed feelings about this reboot.",
        "Bu film hakkında ne hissedeceğimi bilmiyorum, biraz kararsızım.",
        "Açıkçası kafam karışık ve iki arada kaldım, emin değilim.",
    ]
    for sample in indecisive:
        assert is_pure_emotional_indecision(sample) is True, f"Expected pure indecision: {sample}"
        assert "need_question" not in classify_hissiyat_dimensions(sample), f"Misclassified as need_question: {sample}"

    # Explicit factual / help questions MUST still classify as need_question even if paired with uncertainty
    explicit_q = "Kararsızım, sizce Avengers: Doomsday için IMAX biletleri nereden alınır?"
    assert is_pure_emotional_indecision(explicit_q) is False
    assert "need_question" in classify_hissiyat_dimensions(explicit_q)

    # Even if a neural scorer mistakenly returns need_question on pure indecision, hybrid fusion vetoes it to neutral!
    res = hn.classify_hissiyat_batch(
        ["Still don't know how I feel about avengers doomsday"],
        language="en",
        topic="Avengers: Doomsday",
        requested_engine="hybrid_gpu",
        configured_mode="hybrid_gpu",
        without_model_mode=False,
        neural_scorer=lambda batch: [{"is_news_or_bot": False, "labels": ["need_question"]} for _ in batch],
    )
    assert res["segment_labels"] == [[]]

