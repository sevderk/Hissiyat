from __future__ import annotations

import base64
import io
import json
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pypdf import PdfWriter

from app.api.v1 import research_workspace as rw_api
from app.core import text_lab as tl
from app.core.config import Settings
from app.core.event_analyst import AnalystError
from app.core.workspace_history import extract_run_language, filter_and_sort_history, snapshot, summarize_run_for_compare
from app.main import create_app


def _build_minimal_text_pdf(lines: list[str]) -> bytes:
    """Build a valid minimal 1-page PDF with real extractable Helvetica text (no external deps)."""
    ops = ["BT", "/F1 12 Tf", "72 740 Td", "16 TL"]
    for idx, line in enumerate(lines):
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx == 0:
            ops.append(f"({safe}) Tj")
        else:
            ops.append(f"T* ({safe}) Tj")
    ops.append("ET")
    stream_bytes = "\n".join(ops).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


SAMPLE_TR_ARTICLE = """# Elektrikli Otobüs Dönüşümü ve Şehir Ulaşımı

Büyükşehirlerde elektrikli otobüs hatlarını bizzat kullandım ve yolculuğun ne kadar sessizleştiğini yakından gözlemledim.

Yolcular temiz enerji yatırımını güçlü biçimde destekliyor; gerçekten harika ve umut verici bir ulaşım politikası oldu.

Buna karşın yoğun saatlerde şarj istasyonu yetersizliği ciddi bir sorun ve gecikme riski konusunda endişe büyüyor.

Acaba belediyeler hızlı şarj altyapısını tüm ilçelere ne zaman yayacak ve şebeke yükünü nasıl yönetecek?

Saha testlerini yakından izledim; yeni batarya yazılım güncellemesi sıcak havalarda menzil performansını belirgin biçimde iyileştirdi.

Yine de bakım maliyetlerindeki artış ve yedek parça gecikmesi bazı hatlarda eleştiri konusu olmaya devam ediyor.
"""

SAMPLE_EN_CORPUS = "\n".join([
    "I tried the new offline workspace yesterday and the speed was awesome.",
    "Does anyone know how to configure semicolon delimiters for European CSV exports?",
    "I am worried that scanned PDF tables might fail silently without clear warnings.",
    "We tested the bilingual topic clusters in our seminar and they were genuinely helpful.",
    "Unfortunately memory usage spikes on older laptops which is frustrating.",
    "Could someone share how side-by-side history comparison works across studies?",
    "The Markdown briefing export is fantastic and well done for seminar reports.",
    "Personally I noticed that stripping @handles in RAM makes privacy reviews effortless.",
])


def test_text_lab_markdown_article_flow_hissiyat_and_metadata():
    result = tl.analyze_text_lab(
        tl.TextLabInput(
            file_name="elektrikli-ulasim.md",
            file_base64=base64.b64encode(SAMPLE_TR_ARTICLE.encode("utf-8")).decode("ascii"),
            language="auto",
            segmentation="auto",
        )
    )
    assert result["input_mode"] == "md"
    assert result["language"] == "tr"
    assert result["language_auto_detected"] is True
    assert result["segmentation"] == "article"
    assert result["title"] == "Elektrikli Otobüs Dönüşümü ve Şehir Ulaşımı"
    assert result["nlp_engine"] == "lexical_v1"
    assert result["gpu_accelerated"] is False
    assert result["segment_count"] >= 6
    assert result["word_count"] >= 60
    assert result["estimated_reading_minutes"] >= 0.3
    assert 0.0 <= result["signal_density_pct"] <= 100.0
    assert len(result["flow_bins"]) >= 2

    # Flow bin segment counts sum exactly to total segment_count and shares stay bounded
    assert sum(b["segment_count"] for b in result["flow_bins"]) == result["segment_count"]
    for b in result["flow_bins"]:
        assert 0.0 <= b["signal_density_pct"] <= 100.0
        total_share = sum(b["shares"].values())
        assert 98.5 <= total_share <= 101.5

    # Position tracks 0 -> 100
    positions = [s["pos_pct"] for s in result["segments"]]
    assert positions == sorted(positions)
    assert positions[0] == 0.0
    assert positions[-1] == 100.0
    assert result["excerpts_stripped_on_save"] is False


def test_text_lab_csv_auto_detect_semicolon_and_override():
    csv_body = (
        "id;date;comment_text;score\n"
        "1;2026-11-01;I tried this tool yesterday and it was awesome for my research.;5\n"
        "2;2026-11-02;How can I export the flow chart as a clean Markdown briefing?;4\n"
        "3;2026-11-03;I am concerned that large files could crash without warning.;2\n"
        "4;2026-11-04;We used the bilingual clustering in class and loved the speed.;5\n"
        "5;2026-11-05;Why does this setting reset when refreshing the browser tab?;3\n"
        "6;2026-11-06;Great work on keeping raw data out of the database cleanly.;5\n"
    )
    b64 = base64.b64encode(csv_body.encode("utf-8")).decode("ascii")

    auto_res = tl.analyze_text_lab(tl.TextLabInput(file_name="survey.csv", file_base64=b64, language="auto"))
    assert auto_res["input_mode"] == "csv"
    assert auto_res["csv_column"] == "comment_text"
    assert auto_res["segmentation"] == "corpus"
    assert auto_res["language"] == "en"
    assert auto_res["segment_count"] == 6

    explicit_res = tl.analyze_text_lab(
        tl.TextLabInput(file_name="survey.csv", file_base64=b64, csv_column="comment_text", language="en")
    )
    assert explicit_res["csv_column"] == "comment_text"
    assert explicit_res["segment_count"] == 6

    with pytest.raises(tl.TextLabError) as exc_info:
        tl.analyze_text_lab(tl.TextLabInput(file_name="survey.csv", file_base64=b64, csv_column="nonexistent_col"))
    assert exc_info.value.code == "text_lab_csv_column_not_found"


def test_text_lab_pdf_extraction_encrypted_empty_and_invalid():
    pdf_bytes = _build_minimal_text_pdf([
        "I tried the new clean transit initiative yesterday and it felt awesome.",
        "However commuters are deeply worried about charging delays during rush hour.",
        "How will city engineers expand fast charging stations across all neighborhoods?",
        "We tested the latest battery software update and saw impressive range gains.",
    ])
    res = tl.analyze_text_lab(
        tl.TextLabInput(
            file_name="transit-report.pdf",
            file_base64=base64.b64encode(pdf_bytes).decode("ascii"),
            language="en",
        )
    )
    assert res["input_mode"] == "pdf"
    assert res["language"] == "en"
    assert res["segment_count"] >= 2
    assert res["word_count"] >= 35

    # Encrypted PDF -> text_lab_pdf_encrypted
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret123")
    enc_buf = io.BytesIO()
    writer.write(enc_buf)
    with pytest.raises(tl.TextLabError) as enc_err:
        tl.analyze_text_lab(
            tl.TextLabInput(
                file_name="locked.pdf",
                file_base64=base64.b64encode(enc_buf.getvalue()).decode("ascii"),
            )
        )
    assert enc_err.value.code == "text_lab_pdf_encrypted"

    # Blank / image-only PDF -> text_lab_pdf_no_text
    blank_writer = PdfWriter()
    blank_writer.add_blank_page(width=200, height=200)
    blank_buf = io.BytesIO()
    blank_writer.write(blank_buf)
    with pytest.raises(tl.TextLabError) as blank_err:
        tl.analyze_text_lab(
            tl.TextLabInput(
                file_name="scan.pdf",
                file_base64=base64.b64encode(blank_buf.getvalue()).decode("ascii"),
            )
        )
    assert blank_err.value.code == "text_lab_pdf_no_text"

    # Corrupt PDF -> text_lab_invalid_pdf
    with pytest.raises(tl.TextLabError) as bad_err:
        tl.analyze_text_lab(
            tl.TextLabInput(
                file_name="broken.pdf",
                file_base64=base64.b64encode(b"NOT_A_REAL_PDF_STREAM").decode("ascii"),
            )
        )
    assert bad_err.value.code == "text_lab_invalid_pdf"


def test_text_lab_immediate_pii_scrubbing_and_validation_errors():
    pii_text = "\n\n".join([
        "Contact @secret_user at researcher@example.edu or +90 532 555 12 34 about https://private.example.org/doc.",
        "I tried this system with @another_handle yesterday and the experience was truly awesome.",
        "Why does support@company.com fail to respond when users raise urgent concerns?",
        "We tested the updated workflow and noticed a major improvement in overall reliability.",
    ])
    res = tl.analyze_text_lab(tl.TextLabInput(text=pii_text, language="en"))
    joined = " ".join(seg["text"] for seg in res["segments"])
    assert "@secret_user" not in joined
    assert "@another_handle" not in joined
    assert "researcher@example.edu" not in joined
    assert "support@company.com" not in joined
    assert "https://private.example.org" not in joined
    assert "532 555 12 34" not in joined

    # Unsupported extension
    with pytest.raises(tl.TextLabError) as ext_err:
        tl.analyze_text_lab(tl.TextLabInput(file_name="archive.docx", file_base64=base64.b64encode(b"abc").decode()))
    assert ext_err.value.code == "text_lab_unsupported_format"

    # Empty input rejected at Pydantic schema boundary with text_lab_empty_input
    with pytest.raises(ValidationError, match="text_lab_empty_input"):
        tl.TextLabInput(text="   ")

    # Too short
    with pytest.raises(tl.TextLabError) as short_err:
        tl.analyze_text_lab(tl.TextLabInput(text="Hi there"))
    assert short_err.value.code == "text_lab_too_short"

    # Oversized (> 5 MB)
    huge = base64.b64encode(b"a" * (tl.MAX_UPLOAD_BYTES + 128)).decode("ascii")
    with pytest.raises(tl.TextLabError) as size_err:
        tl.analyze_text_lab(tl.TextLabInput(file_name="huge.txt", file_base64=huge))
    assert size_err.value.code == "too_large"
    assert size_err.value.status == 413


def test_pluggable_classifier_interface_contract():
    classified = tl.classify_segments(
        [
            "I tried this new method and it was awesome!",
            "Why does this issue keep failing with serious delays?",
            "The library opened in 1994.",
        ],
        language="en",
        engine="lexical",
    )
    assert classified["nlp_engine"] == "lexical_v1"
    assert classified["gpu_accelerated"] is False
    assert len(classified["segment_labels"]) == 3
    assert "hissiyat_profile" in classified
    assert classified["hissiyat_profile"]["total_analyzed"] == 3


def test_text_lab_api_routes_brief_and_snapshot_privacy(monkeypatch):
    settings = Settings(_env_file=None, environment="development", local_research="1", gemini_api_key=None)
    app = create_app(settings)
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    headers = {"X-Hissiyat-Local-Research": "1"}

    caps = client.get("/api/v1/local/workspace/capabilities", headers=headers)
    assert caps.status_code == 200
    assert caps.json()["workspace_protocol"] == "research-workspace-v13"

    resp = client.post(
        "/api/v1/local/workspace/runs/text-lab",
        headers=headers,
        json={"title": "Feedback Corpus", "text": SAMPLE_EN_CORPUS, "language": "auto", "segmentation": "corpus"},
    )
    assert resp.status_code == 201
    session_token = resp.headers.get("X-Hissiyat-Workspace-Session")
    assert session_token and len(session_token) == 32
    run = resp.json()
    run_id = run["id"]

    # Scope must NEVER hold raw text or file bytes
    assert run["source"] == "text_lab"
    assert "text" not in run["scope"]
    assert "file_base64" not in run["scope"]
    assert run["result"]["kind"] == "text_lab"
    assert run["result"]["data"]["segment_count"] == 8
    assert run["result"]["data"]["nlp_engine"] == "lexical_v1"
    assert len(run["result"]["data"]["segments"]) == 8

    # GET /runs/{id} with session header retrieves RAM result
    auth_headers = {**headers, "X-Hissiyat-Workspace-Session": session_token}
    fetched = client.get(f"/api/v1/local/workspace/runs/{run_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["result"]["data"]["title"] == "Feedback Corpus"

    # Brief without Gemini key -> key_missing
    brief_missing = client.post(
        f"/api/v1/local/workspace/runs/{run_id}/text-brief",
        headers=auth_headers,
        json={"language": "en"},
    )
    assert brief_missing.status_code == 200
    assert brief_missing.json()["ai_status"] == "key_missing"
    assert brief_missing.json()["brief"] is None

    # Mock Gemini verified synthesis + cache hit
    settings_ai = Settings(_env_file=None, environment="development", local_research="1", gemini_api_key="test-fake-key")
    app_ai = create_app(settings_ai)
    client_ai = TestClient(app_ai, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    run_ai_resp = client_ai.post(
        "/api/v1/local/workspace/runs/text-lab",
        headers=headers,
        json={"title": "Feedback Corpus", "text": SAMPLE_EN_CORPUS, "language": "en", "segmentation": "corpus"},
    )
    assert run_ai_resp.status_code == 201
    ai_run_id = run_ai_resp.json()["id"]
    ai_headers = {**headers, "X-Hissiyat-Workspace-Session": run_ai_resp.headers["X-Hissiyat-Workspace-Session"]}

    call_count = {"n": 0}

    class _FakeProvider:
        model = "gemini-2.5-flash"

        def analyze(self, prompt: str, payload: dict) -> dict:
            call_count["n"] += 1
            return {
                "headline": "Users praise offline speed while flagging PDF and memory concerns",
                "summary": "Feedback highlights strong enthusiasm for offline speed, bilingual clustering, and Markdown briefings, balanced against practical questions about CSV delimiters and memory spikes on older laptops.",
                "dominant_themes": [
                    "Fast offline speed and clean Markdown briefing exports",
                    "Questions around CSV delimiter setup and history comparison",
                    "Concerns over scanned PDF warnings and memory spikes",
                ],
                "caveat": "This synthesis reflects only the uploaded 8-segment corpus and does not generalize to all users.",
            }

    monkeypatch.setattr(rw_api, "event_analyst_provider", lambda _req: (_FakeProvider(), None))
    brief_ok = client_ai.post(
        f"/api/v1/local/workspace/runs/{ai_run_id}/text-brief",
        headers=ai_headers,
        json={"language": "en"},
    )
    assert brief_ok.status_code == 200
    bdata = brief_ok.json()
    assert bdata["ai_status"] == "verified"
    assert bdata["brief"]["headline"].startswith("Users praise")
    assert bdata["cached"] is False
    assert call_count["n"] == 1

    # Second call uses cache (no duplicate LLM call)
    brief_cached = client_ai.post(
        f"/api/v1/local/workspace/runs/{ai_run_id}/text-brief",
        headers=ai_headers,
        json={"language": "en"},
    )
    assert brief_cached.status_code == 200
    assert brief_cached.json()["cached"] is True
    assert call_count["n"] == 1

    # Explicit provider error diagnostics path (e.g., Gemini 429 rate limit)
    monkeypatch.setattr(
        rw_api,
        "event_analyst_provider",
        lambda _req: (_FakeProvider(), AnalystError("gemini_rate_limited", 429, detail="quota exceeded")),
    )
    brief_err = client_ai.post(
        f"/api/v1/local/workspace/runs/{ai_run_id}/text-brief",
        headers=ai_headers,
        json={"language": "tr"},
    )
    assert brief_err.status_code == 200
    assert brief_err.json()["ai_status"] == "provider_error"
    assert brief_err.json()["ai_error"]["code"] == "gemini_rate_limited"

    # Snapshot privacy check: raw segments stripped completely!
    snap = snapshot(run, "2026-11-28T12:00:00+00:00")
    snap_json = json.dumps(snap)
    assert "semicolon delimiters" not in snap_json
    assert "older laptops" not in snap_json
    assert snap["run"]["result"]["data"]["segments"] == []
    assert snap["run"]["result"]["data"]["excerpts_stripped_on_save"] is True

    # History metadata / filter / compare summary helpers
    assert extract_run_language(snap["run"]) == "en"
    summary = summarize_run_for_compare(snap["run"])
    assert summary["kind"] == "text_lab"
    assert summary["discourse_sample"] == 8
    assert summary["primary_peak"]["unit"] == "words"
    assert summary["hissiyat_profile"] is not None

    filtered = filter_and_sort_history(
        [snap["run"]],
        kind="text_lab",
        language="en",
    )
    assert len(filtered) == 1
