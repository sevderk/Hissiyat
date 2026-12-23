<div align="center">

# Hissiyat

**Comprehensive Attention Research Studio**

*Don't just search—go beyond it.*

[![Türkçe README](https://img.shields.io/badge/README-T%C3%BCrk%C3%A7e-0f766e?style=flat-square)](./README.tr.md)
[![Next.js 16](https://img.shields.io/badge/Frontend-Next.js%2016%20%7C%20React%2019-111827?style=flat-square)](#architecture)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.12-0369a1?style=flat-square)](#architecture)
[![PostgreSQL 18.6](https://img.shields.io/badge/Database-PostgreSQL%2018.6-336791?style=flat-square)](#architecture)
[![Hybrid NLP](https://img.shields.io/badge/Local%20GPU-Qwen2.5--3B%20NF4-4f46e5?style=flat-square)](#three-tier-hybrid-ai-pipeline)

</div>

---

**Hissiyat** is a local-first, bilingual (**Turkish & English**) AI-assisted research platform that brings together **Google Trends**, **Wikimedia Pageviews**, **dated open news streams**, and **open public social discourse** inside one cohesive studio. Instead of reducing lived human commentary to a single positive/negative sentiment score or letting LLMs guess over raw charts, Hissiyat enforces strict unit separation, evidence-gated event explanations (`[E1..En]`), four-dimensional semantic discourse profiling, and RAM-only privacy boundaries.

Developed as a Computer Engineering graduation project at **Erciyes University**.

---

## Core Capabilities

- **360° Topic Analysis:** Aligns canonical MediaWiki/Wikimedia daily pageviews, edit bursts, normalized Google Trends series, `[E1..En]` evidence-gated **AI Event Detective** explanations, **Online Human Discourse**, and a 14-country / 16-language **Global Spread Map** in one workspace.
- **Monthly & 2026 Annual Pulse Studio (`/pulse`):** Explores trending topics globally or by country (`ALL`, `TR`, `US`, `GB`, `DE`, `FR`) across 30-day, monthly, and full-year horizons with persistence badges (*Persistent*, *Periodic Wave*, *Single-Month Spike*), month-by-month timelines, Wikimedia-verified **Ripple Effect** discovery, and evidence-backed annual briefs.
- **Live Split-Screen Comparison (2–4 Topics):** Benchmarks multiple topics side-by-side with aligned time-series, shared vs. distinctive TF-IDF theme matrices, four-dimensional discourse deltas, and comparative summaries.
- **Online Human Discourse (SSOT Pipeline):** Aggregates open-API discussions from **Bluesky, Mastodon, Lemmy, and Hacker News**, strips promos, plain obituaries, compound profanity, PII, and bare shortlinks in RAM, and classifies genuine personal voices into four communicative dimensions (*Experience & Observation*, *Need & Information Seeking*, *Concern & Critique*, *Positive & Support*) plus *Neutral / Informative*.
- **Text & Document Pattern Lab:** Analyzes user-pasted text or uploaded `.txt`, `.md`, `.csv`, and `.pdf` files locally for segment-level flow, four-dimensional profiles, and TF-IDF themes.
- **Case Gallery & Persistent History:** Includes 12 verified live case presets across 7 categories, historical validation archives (*Civil Comments*, *Pol.is*), Markdown/JSON/PDF report exports, and browser-scoped 30-day PostgreSQL history.
- **Bilingual & Dual-Theme UI:** Full `TR` / `EN` localization (including UI-locale-aligned collective discourse summaries and cached 1-click excerpt translation) with persistent **Editorial Light** and **Obsidian Dark** themes.

---

## Visual Tour (English & Turkish UI)

### Home & Research Studio

| English UI | Turkish UI |
| :---: | :---: |
| <img width="380" alt="en_home" src="https://github.com/user-attachments/assets/b14a1095-0210-40e6-9c48-a82aa495835c" /> | <img width="380" alt="sekil3_1_anasayfa" src="https://github.com/user-attachments/assets/d2a43bed-53b2-4a10-a216-33cc3db07fd6" /> |
| **Home Page (`/en`)** — Headline, live 4-layer preview, Pulse entry, 4 engines, and featured case presets. | **Ana Sayfa (`/tr`)** — Ana başlık, 4 katmanlı canlı önizleme, Gündem Nabzı, 4 motor ve Seçili Vakalar. |
| <img width="380" alt="en_research" src="https://github.com/user-attachments/assets/1d44bf49-30c5-467a-a918-031944e46226" /> | <img width="380" alt="sekil3_2_arastirma_studyosu" src="https://github.com/user-attachments/assets/ed807fef-de9a-4973-9c3d-cb0ca9065d2c" /> |
| **Research Studio (`/en/research`)** — 4 primary studio cards and collapsible single-source / CSV tools. | **Araştırma Stüdyosu (`/tr/research`)** — 4 birincil modül kartı ve açılır tekil kaynak / CSV araçları. |

### 360° Topic Analysis (Overview, AI Event Detective & Global Spread Map)

| English UI | Turkish UI |
| :---: | :---: |
| <img width="380" alt="en_graphs" src="https://github.com/user-attachments/assets/58af7f3d-7af9-4c02-8016-0fb22d9eee31" /> | <img width="380" alt="sekil3_3_360_genel" src="https://github.com/user-attachments/assets/12488673-c223-4987-8387-081ba86af3ad" /> |
| **Overview & Charts** — Aligned Wikimedia views, normalized Google Trends, and Wikipedia edit spikes. | **Genel Bakış & Grafikler** — Hizalı Wikipedia, normalize Google Trends ve düzenleme patlamaları. |
| <img width="380" alt="en_event" src="https://github.com/user-attachments/assets/ed53b721-2f82-46fa-87fb-495b9934e275" /> | <img width="380" alt="sekil3_4_360_olay" src="https://github.com/user-attachments/assets/a605a358-1e34-4dc8-b26d-87eeebb8c220" /> |
| **AI Event Detective** — Automated peak detection paired with dated `[E1..En]` news evidence hypotheses. | **AI Olay Dedektifi** — Otomatik zirve tespiti ve tarihli `[E1..En]` haber kanıtlı olay hipotezleri. |
| <img width="380" alt="en_map" src="https://github.com/user-attachments/assets/004d06e8-fe2c-4e45-b469-cbc5bbb16d6d" /> | <img width="380" alt="sekil3_5_360_harita" src="https://github.com/user-attachments/assets/ab2aa501-324e-44fd-8970-de6446a8f09b" /> |
| **Global Spread Map** — 14-country Google Trends spread index and 16-language Wikipedia distribution. | **Küresel Harita** — 14 ülke Google Trends yayılım endeksi ve 16 dil sürümü Wikipedia dağılımı. |

### Pulse Studio (Monthly / 30-Day & 2026 Annual Summary)

| English UI | Turkish UI |
| :---: | :---: |
| <img width="380" alt="en_month" src="https://github.com/user-attachments/assets/e911cb4f-11ee-4ba7-81c4-94f4a6b2d47b" /> | <img width="380" alt="sekil3_6a_gundem_aylik" src="https://github.com/user-attachments/assets/2de80332-f988-4ddf-8448-7c4dd1fd47d5" /> |
| **Last 30 Days / Monthly Pulse** — Trending cards, *Why did interest surge?*, verified *Ripple Effects*, and live discourse. | **Son 30 Gün / Aylık Gündem Nabzı** — Öne çıkan kartlar, kanıtlı olay açıklaması, *Zincirleme İlgi* ve söylem akışı. |
| <img width="380" alt="en_year" src="https://github.com/user-attachments/assets/31c6db08-91aa-4cca-af37-564c96e40705" /> | <img width="380" alt="sekil3_6b_gundem_yillik" src="https://github.com/user-attachments/assets/f690632c-83fb-4e95-add3-3ecdffc5cb36" /> |
| **2026 Annual Summary** — *Month-by-Month 2026* ribbon, `[E1..E10]` annual brief, and persistence-badged top 10 topics. | **2026 Yıllık Gündem Özeti** — *Ay Ay 2026* şeridi, `[E1..E10]` yıllık sentez ve kalıcılık rozetli ilk 10 konu. |

### Live Comparison Studio & Text Pattern Lab

| English UI | Turkish UI |
| :---: | :---: |
| <img width="380" alt="en_compare" src="https://github.com/user-attachments/assets/7abd08df-6f8e-473f-b821-576d5a7c8e19" /> | <img width="380" alt="sekil3_7_karsilastirma" src="https://github.com/user-attachments/assets/4a6845d0-e12a-4bfc-a941-6fb183e4fc0a" /> |
| **Live Comparison (2–4 Topics)** — Multi-topic chart, performance matrix, 4D discourse deltas, and TF-IDF themes. | **Canlı Karşılaştırma (2–4 Konu)** — Çoklu grafik, performans matrisi, 4 boyutlu söylem farkı ve TF-IDF temaları. |
| <img width="380" alt="en_textlab" src="https://github.com/user-attachments/assets/62ef1f9b-5715-4d30-a7f8-c774abca2f48" /> | <img width="380" alt="sekil3_8_metin_lab" src="https://github.com/user-attachments/assets/f62ecaf2-d6d1-4732-9d45-38db6810cf95" /> |
| **Text & Document Pattern Lab** — Local segment flow chart and four-dimensional discourse profile for custom texts/files. | **Metin & Makale Örüntü Laboratuvarı** — Kullanıcı metin ve belgelerinde yerel akış grafiği ve 4 boyutlu profil. |

---

## Architecture

Hissiyat runs locally on loopback (`127.0.0.1`) with strict separation between the browser, proxy, compute tiers, and storage:

- **Frontend (`frontend/`, Port `3086`):** Next.js 16 (App Router), React 19, TypeScript, `next-intl`, and a same-origin API proxy (`/api/research/[...workspace]/route.ts`) enforcing the `research-workspace-v17` protocol, instance nonce matching, route allowlists, and payload/timeout limits.
- **Backend (`backend/`, Port `8066`):** Python 3.12, FastAPI, Pydantic, SQLAlchemy Core, `psycopg`, and a unified Single Source of Truth (SSOT) discourse pipeline (`live_discourse.py`) shared across Pulse, 360°, standalone Online Human Discourse, and Live Comparison.
- **Persistence (`Docker`, Port `55432`):** PostgreSQL 18.6 managed by Alembic migrations (`0001_text_foundation`, `0002_workspace_history`). Browser-scoped `workspace_saved_runs` stores versioned JSONB summaries only (max 20 runs/browser, 1 MiB/run, 30-day TTL).

### Three-Tier Hybrid AI Pipeline

| Tier | Runtime / Model | Responsibilities |
| :--- | :--- | :--- |
| **1. Local CPU** | Deterministic Python engine + TF-IDF | Time-series alignment, spike/plateau & persistence metrics, Wikimedia ripple verification, `O(N)` ReDoS-safe PII & shortlink scrubbing, pre-LLM promo/obituary/compound-profanity filters, TF-IDF theme extraction, offline fallback classifier. |
| **2. Local GPU** | RTX 3060 (6 GB VRAM) — `Qwen2.5-3B-Instruct` (4-bit NF4) | Structured semantic classification (`post_type`, single `primary_dimension`, `confidence`) with sarcasm/negation awareness, background warmup, batching, and automatic CPU fallback — keeping raw posts off external clouds. |
| **3. Cloud LLM (On-Demand)** | Task-tiered Gemini cascade (`3.8-flash` → `3.6-flash` → `4-helium` → `3.5-flash-lite`) | Triggered only by explicit user action; routes synthesis vs. lightweight tasks (`3.5-flash-lite` first), splits RPD (6h) / RPM (65s) cooldowns, falls through `404`/`MAX_TOKENS`, and caches event/comparison briefs & translations for 30 min in RAM. |

---

## Privacy, Epistemic & Data Boundaries

- **RAM-Only Social Posts:** Raw posts from Bluesky, Mastodon, Lemmy, and Hacker News are scrubbed of handles, emails, phones, and bare shortlinks strictly in volatile memory (15-min RAM TTL) and are **never** written to PostgreSQL, Git, or report exports.
- **Separate Units & Scopes:** Wikipedia pageviews are never summed with Google Trends indices; Wikipedia language editions (e.g., `tr.wikipedia.org`) are explicitly distinguished from geographic country samples.
- **No Causality Overclaims:** Temporal co-occurrence with dated news headlines is framed as correlation/overlap, never proven causation. When fewer than 2 high-confidence personal voices remain after filtering, Hissiyat abstains honestly instead of padding cards.
- **Credential Isolation:** API keys stay strictly in local server `.env` files and are never exposed to the browser or committed to Git.
- **Data Attribution:** Search interest data is sourced from Google Trends (Google Trends Research API v1beta and Google Trends Explore). Citing Google Trends as a data source does not imply that Google endorses or recommends this project or the research presented.

---

## Runtime & Access Scope

Hissiyat is designed as a **local-first academic research station** rather than a public multi-tenant web service. Full end-to-end execution depends on authorized server-side credentials—specifically **Google Trends Research API (`v1beta`)** academic access and optional **Gemini API** keys—as well as an optional CUDA-capable GPU (6 GB+ VRAM) for local 4-bit `Qwen2.5-3B-Instruct` inference and local Docker/PostgreSQL for persistent history. All credentials and restricted datasets are intentionally excluded from this repository in compliance with provider terms and privacy boundaries.

---

## Verification & Quality Gates

| Suite | Result | Scope |
| :--- | :--- | :--- |
| Backend unit tests (`pytest -q`) | **801 passed** | Structured NLP calibration, pre-LLM filters, 429 cascade, `ui_locale` alignment, SSOT 4-surface parity, Trends normalization, transient retry & no-negative-caching guards. |
| PostgreSQL integration (`pytest -q -m integration`) | **97 passed** | Isolated test database rollback, 30-day TTL, browser cookie scoping, 20-run / 1 MiB limits. |
| Schema check (`alembic -x target=development check`) | **0 drift** | Exact parity between Alembic migrations and SQLAlchemy Core metadata. |
| Frontend static & unit (`lint`, `typecheck`, `node --test`) | **0 errors, 136/136 passed** | Zero `Intl.DisplayNames`, zero decorative emojis, `v17` proxy allowlist, bilingual copy checks. |
| Production build & 7-route Chrome CDP audit | **29/29 routes, 0 errors** | Zero console errors, zero hydration warnings, Light/Dark cookie persistence across `/tr/*` and `/en`. |

---

## Academic Context

- **Author:** Sevde Rumeysa Kaymaz ([@sevderk](https://github.com/sevderk))
- **Advisor:** Prof. Dr. Bilal Babayiğit
- **Institution:** Erciyes University, Faculty of Engineering, Department of Computer Engineering
- **Project:** Graduation Thesis (*Bitirme Ödevi*), 2026–2027
