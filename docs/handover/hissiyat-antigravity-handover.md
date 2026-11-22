# Hissiyat technical handover for Gemini Antigravity

Updated November 22, 2026, Istanbul time, after the owner feedback refinement. The project owner's product acceptance remains a separate decision.

## Product and supported user journey

Hissiyat is a computer engineering graduation project for user-directed research on online behavior, human expression and social patterns. The intended readers are students and researchers who need bounded source selection, interpretable charts and traceable evidence. Its ordinary research path is **Research → method → source and period → confirm → result → local history**. The interface is Turkish-first and also supports English. Users can supply their own question. The result view otherwise assembles a localized question from the selected canonical article, verified file term or both. This is deterministic.

The local workspace supports:

| Research method | Inputs | Measured output and important boundary |
| --- | --- | --- |
| One Wikipedia article | Language edition, title or short name, valid UTC period, verified article | Daily article pageviews. The measurements count views rather than unique people. Reader geography is unknown. |
| Two Wikipedia articles | Two independently verified identities and a common UTC period in one edition | Original pageview series, coverage and differences over shared days. Titles can redirect, and aliases pointing to the same page cannot form a pair. |
| Google Trends Explore CSV | Authentic file, country/scale confirmation when absent in the header, optional fixed-date or supported rolling link | Request-relative 0–100 index. The file's dates and cadence drive the analysis. Regular UTC intraday exports remain at their original resolution. |
| Wikipedia and Explore CSV | Verified article, single-country daily CSV or worldwide series, shared UTC dates, explicit source mapping | Separate charts and measurements. Directions are compared within each source over complete shared windows. |
| Saved research | Consent on a completed eligible result and the same browser's local history identity | Reopen through Results across refreshes, locales and backend restarts when PostgreSQL is enabled. |

Neither pageviews nor search interest establishes sentiment, exposure, causal events, representative opinion or the number of people. Turkish Wikipedia is a language edition, not a geographic sample. Keep the Google Trends Explore scale distinct from any Research API scale.

## Repository and runtime

| Path | Responsibility |
| --- | --- |
| `frontend/src/app/[locale]/` | Next.js App Router pages, research entry, result routes, methods and curated cases |
| `frontend/src/app/api/research/` | Same-origin Next proxy, local runtime checks, bounded CSV parsing and reviewed projections |
| `frontend/src/components/` and `frontend/src/lib/` | React forms, localized result components, contracts, charts, CSV parsing and evidence validators |
| `frontend/messages/` | Turkish and English UI messages |
| `backend/app/api/v1/` and `backend/app/core/` | FastAPI handlers, Pydantic contracts, provider transport, analysis, session lifecycle and SQLAlchemy Core metadata |
| `backend/migrations/`, `infrastructure/`, `compose.yaml` | Alembic and isolated PostgreSQL service |
| `backend/tests/`, `frontend/scripts/` | Unit, integration, contract and browser verifiers. Read the browser scenario switches before running provider branches. |
| `research/phase_*` | Bounded scientific experiments, sampling/review tools and their checks. A prior approval does not authorize a rerun. |
| `docs/` | Scope decisions, reproducible methodology, provider rights/status and previous verification |

The Windows environment uses Node.js 24.x, npm and Python 3.12. The frontend lockfile pins Next.js 16.4.6, React 19.3.1, next-intl 4.14.9, Tailwind and TypeScript. The backend uses FastAPI, Pydantic, Uvicorn, SQLAlchemy Core and psycopg. Use the repository's current lockfiles and optional dependency groups for analysis, Trends and MiniLM. A clean environment needs dependency setup before running the launcher. Review [README](../../README.md) and [database development](../database-development.md) before changing configuration.

With dependencies and the existing migrated database configured, run from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-workspace.ps1 -WithoutModel -PersistentHistory
```

The canonical URL is `http://127.0.0.1:3086/tr`. The launcher checks the frontend marker, the FastAPI and Next workspace protocol `research-workspace-v8`, shared instance nonce, model-disabled status and the actual history endpoint. Repeat launching reuses the compatible pair at Next.js **3086**, FastAPI **8066**. It refuses stale or unrelated listeners and does not silently shift ports. Use `-NoOpenBrowser` for automation. Add `-RestartBackend -NoOpenBrowser` to restart only the verified checkout-owned FastAPI listener. On upgrade from an old incompatible frontend, identify and close the old checkout-owned process explicitly after protecting any temporary user results. Ports 3084 and 3085 in older reports are historical. PostgreSQL uses **55432** on loopback. Optional llama.cpp is normally **8091** and remains off in the supported startup path.

Without `-PersistentHistory`, ordinary Wikipedia and CSV analysis can run without PostgreSQL. The launcher never starts Docker Desktop, applies migrations or installs dependencies. The PostgreSQL service is `postgres` in Compose project `hissiyat-dev`, currently pinned to PostgreSQL 18.6 Bookworm. In this verification the already existing authorized container was started; no volumes or schema were recreated.

## Provider contracts and safeguards

### Wikipedia

The MediaWiki Action API uses edition allowlists (`tr`, `en`), `action=query`, `formatversion=2`, normalization, redirects and `prop=info|pageprops`. When an exact title is disambiguation, missing or unsupported, the resolver makes one bounded `generator=search` request for that input, using namespace 0, up to six suggestions and optional `pageterms` descriptions. Candidates are rechecked as canonical namespace-0 article identities with positive safe page IDs. The UI renders descriptions as text and shows each field's identity or actionable issue. The resolver supports redirects but does not silently select a disambiguation candidate. See [MediaWiki Search](https://www.mediawiki.org/wiki/API:Search) and [Pageprops](https://www.mediawiki.org/wiki/API:Pageprops).

The Next proxy forwards the bounded draft request to FastAPI. `POST /api/research/drafts/{id}/wiki-preview` with the draft version discovers evidence. A subsequent request with a field-to-page-ID selection binds the owner's choices to that revision's server-issued candidates without a provider call. An active comparison can resolve one article while the other waits for selection. Only verified complete identities enter Analytics requests. A changed scope invalidates candidate and confirmation state. A stale response cannot start a new form's result. Cross-source analysis additionally requires an explicit term/article mapping. No arbitrary URL or credentials are accepted from the browser.

Wikimedia Analytics uses the canonical article slug, `all-access`, `user` and `daily`, from July 1, 2015 until the conservative two-day delay, at most 90 inclusive days for a run. Response project, canonical slug, date, granularity and measurement are checked. Missing dates remain missing; zero pageviews is an observed numeric value when supplied by the provider. Keep the no-redirect, no-proxy, bounded-response, bounded-timeout and no-automatic-retry behavior. The search result may contain no usable candidate. Edit the title or edition rather than using a guessed match. User questions and CSV bytes are not sent to Wikimedia.

### Explore CSV and cross-source analysis

`frontend/src/lib/trends-csv.ts` handles the verified Turkish/English categorized headers and single-series `Time,<term>` files. These can contain dates or regular UTC minute timestamps. Require the owner's Explore country and 0–100 confirmation where the header omits those fields. Keep `geography_source` and `reference_kind` independent. The file supplies the exact term and observation dates, and user confirmation supplies absent metadata. Next parses the actual bytes again and supplies the SHA-256 and bounded observations. FastAPI verifies file/scope binding, date grid and extrema. References accept only allowlisted HTTPS Explore URLs, with Unicode normalized to NFC and the raw term percent-encoded once. Legacy generated references keep their reconstructed label. New file-only studies do not generate a link. No request is issued to Google when parsing a file.

For regular intraday files, preserve the UTC timestamps and interval. The combined flow requires a daily single series and dates within actual file coverage and Wikimedia's permitted interval. File changes and source edits invalidate the associated confirmation. The source display preserves both exact identities. A browser refresh preserves bounded question, article and date preferences; reattach the file and confirm its origin again. File bytes and the user permissions are in form memory and never in browser storage.

Deterministic results distinguish observed, missing, suppressed and ambiguous-zero data. Explore zeros are excluded from daily cross-series usability. Compare first and last complete seven-day windows per source, label short daily changes separately from sustained movement, and avoid same-axis or raw-unit subtraction across sources. Wikimedia’s UTC days are joined to the CSV’s recorded date labels without shifting them. A daily CSV without a time zone cannot independently establish a UTC conversion. Percentage change is meaningful only on the traffic count series with a positive baseline. The result screen surfaces one measured finding, interactive charts, a few key values and a follow-up. Window statistics, coverage, R1/R2 checks and provenance are in disclosures.

### Official Google Trends Research API and other sources

- **Research API Alpha access was confirmed.** An approved `v1beta getGraph(terms="career")` returned HTTP 200 with 275 observations. A later restricted `career`, TR, September–October 2026 diagnostic returned 61 points after official discovery. The verified layout had a term and point date/value types; it did not independently attest geography, unit, aggregation, suppression meaning or publication rights. The supplied guide establishes the official SDK, month-format restrictions, noncommercial use, raw-data non-transfer and summary-sharing limits. The public Alpha description of consistent scaling is not evidence that arbitrary observed wire values follow a proven contract. Hissiyat disables empirical live display pending a reviewed scope/measurement/rights profile; activation or key existence does not unlock it. Review [T2 evidence](../trends-api-acceptance-t2.md) and [Trends preview](../trends-research-preview.md). No new Trends Research API calls were made in this recovery.
- **Lemmy, Bluesky and Wikipedia discussion:** bounded prior verifications and privacy-controlled fixture paths exist. Contemporary participant text analysis and public excerpts require source-specific usage, privacy and redistribution review. A public read endpoint does not grant reuse rights. See [discussion workflow](../contemporary-discussion.md).
- **YouTube:** only approval preparation and offline readiness are documented. No live product integration was accepted. See [YouTube approval](../youtube-approval.md). Reddit, X, scraping, GDELT retries and paid providers were outside this recovery.
- **Historical text and opinion:** [Civil Comments/Jigsaw](../civil-policy-comparison.md) used CC0 historical data with time, query, article and safety limits. Repository case data expose vetted aggregates, not raw comments. The test archive had 97,320 records in a pinned release; selected samples and policy comparisons describe those selected 2015–2017 records. Do not combine those comments and 2026 Trends observations as measurements of the same event or population. [Pol.is Biodiversity HiveMind](../opinion-evidence.md) uses attributed CC BY 4.0 data, a reconciled statement and vote denominator rather than population opinion. The case view uses statement 92 and 315 responses. Follow the source-specific scope for any new access.
- **CareerNet v1.1 and Khamis:** prior licensed/controlled work and aggregates do not grant later raw access or publication of reviewer judgments. CareerNet CC BY 4.0 does not establish a personal-data processing basis on its own. CareerNet work used 80 reviewed questions, a 76-question sensitivity analysis and a separate blinded 12-question pilot. Keep private assessment records, keys and individual outputs out of Git. See [preparation](../../research/phase_4c/README.md), [review](../../research/phase_4e/README.md), [methods comparison](../../research/phase_5a/README.md) and [blind workflow](../../research/phase_5b/README.md).

## Persistence, data protection and AI

Explicit save accepts completed pageviews, Explore and combined results. PostgreSQL stores a versioned JSONB snapshot with scope, canonical identities, bounded normalized chart points and deterministic summaries. The `workspace_saved_runs` primary key combines the browser-owner digest and run ID. A separate HttpOnly SameSite history cookie survives the 24-hour volatile session. Tenancy is scoped to that local browser, with lookup and deletion under its identity. Preserve the cookie when testing restart. Up to 20 saved runs per browser and 1 MiB per snapshot are accepted. Saving again is idempotent and keeps the original expiry. Runs become inaccessible after 30 days. Physical cleanup is lazy on writes; rows may remain while the store is idle. Source CSV bytes, restricted provider payloads, model output and private text studies are excluded. A failed save keeps the result temporary and reports the actual error.

Alembic uses explicit guarded local targets. `0001_text_foundation` defines `data_sources`, `source_policies`, `collection_events`, `source_records`, and `text_versions`. `0002_workspace_history` adds the saved-run snapshot table and expiry index. `alembic_version` is bookkeeping. SQLAlchemy Core uses explicit public-schema references for write paths. Migration checks inspect the actual psycopg destination. Synthetic ingestion has its own fixture-authorization and SQL logging protections. Keep `hissiyat_dev` and `hissiyat_test` isolated. Do not run downgrade, reset volumes, recreate research data or write development fixtures as part of migration inspection.

Server-only environment settings carry secrets. Preserve ignored local environment files and owner-restricted research directories. Production does not expose the private workspace, local proxy, launcher or local text/interpretation execution. The development proxy enforces loopback, same-origin mutation, allowed paths and the peer protocol/nonce. The record of a provider permission is scoped to that source and action. Avoid logging keys, raw third-party text, source identifiers, private annotations and CSV content. Preserve the original protected thesis documents unchanged.

TF-IDF + NMF and pinned `sentence-transformers/all-MiniLM-L6-v2` ONNX + K-means are existing local English exploratory methods. ARI measures partition agreement, and stability differs by k and method. On the 76 common CareerNet questions, primary/sensitivity ARI at k=2 was approximately 0.75 for NMF and 0.95 for MiniLM. These results are sample-specific. Rules for expressed emotion, needs and experiences provide observed text patterns; they are not validated psychological inference. Older reports contain further results with their individual denominators.

The installed optional runtime is llama.cpp CPU with Qwen3-1.7B Q8_0. It was previously used for tightly validated V2 evidence clauses. B0 blocks legacy V1 generation before model execution because supported values could be assigned an incorrect numerical role. W2's 12-case comparison found expected focus and follow-up in 8/12 model cases and 11/12 deterministic cases, with 11/12 model outputs passing structural evidence validation. A model choice was rejected and the model missed material coverage and zero-baseline caveats. The workspace starts with Qwen disabled, and the time-series AI quality gate remains closed. Any new model, downloads, or stronger product claim needs separate approval and a frozen bilingual evaluation. New generated text must validate source, date, unit, role, denominator and every numeric claim, and must abstain under weak evidence.

## Verified acceptance and commands

Earlier v7 ordinary Chrome verification at the canonical address observed the following, with distinct scopes and original source units:

| Scenario | Verified result |
| --- | --- |
| Baseline, previous v6 | With English edition and October 1–November 1, a blank independent question stopped the form before any request. With a question, `George Russell` matched a disambiguation page and the old resolver stopped before the second lookup. |
| Repaired v7 F1 comparison | Official candidate **George Russell (racing driver)** selected explicitly. **Kimi Antonelli** resolved independently. The default question used both canonical titles. October 1–November 1, 2026 yielded 32 common days and 145,452 versus 461,602 pageviews. |
| Independent pair | **Güneş enerjisi** and **Rüzgâr gücü** (entered as `Rüzgâr enerjisi`) yielded 1,239 and 322 views over 31 October 2025 days. |
| Single article | Turkish **İstanbul** ran with no custom question and yielded 44,530 views over 31 October 2025 days. |
| Real standalone CSV | **fenerbahçe** displayed 91 observations every 16 minutes, November 20 17:20 through November 21 17:20 UTC. |
| Real combined case | **Yapay zekâ** and the **yapay zeka** Türkiye Explore file had 49 shared days from October 1 to November 18, 2026. Wikipedia total 276,969. First versus last seven-day means changed by +19,946.14 views/day and +1.57 Explore points. |
| Durability and errors | The same Chrome profile saved the F1 result, refreshed, navigated away, then reopened it in English after a verified FastAPI restart with an unchanged Next process. Scope, sources, measurements and expiry matched exactly. Reversed dates, intraday for daily cross-source analysis and stale errors across modes were exercised in Chrome. Missing candidates, unavailability and forged candidate IDs are covered by offline regressions. |

The live browser run used the individually authorized Wikimedia scopes, including the independent energy pair. It did not use mocked provider data as live evidence. Keep actual screenshots, test runner and per-scope request ledger outside the repository, and obtain fresh approval before a new live run. Do not substitute an embedded preview or a successful HTTP health check for this owner-oriented workflow.

### v8 owner feedback refinement

The previous standalone form ran both files through a required fixed-date link check. A seven-day rolling reference failed because it could not be parsed as absolute dates. The daily file failed because October 31 preceded the visible link’s November 1 start. Both original `gram altın` files parse in ordinary Chrome. The first has 43 observations four hours apart from November 15 08:00 to November 22 08:00 UTC. Its rolling reference can be attached. The other has 21 recorded dates from October 31 to November 20, 2026. Chrome accepted it after explicitly removing the incompatible reference and from a fresh English draft with no link. A compatible absolute reference input also passed. Complete original URL strings and exact export instants were unavailable, so reference inputs used for those checks were assembled from the reported parameters. The reason for Google’s differing date labels is undetermined. The files do not identify geography. The browser requested country and scale confirmation and labeled it as user-supplied.

The file-only flow keeps a null link and the SHA-256 of the bytes. A compatible rolling link checks term, region, cadence and maximum span. Its relative query cannot establish a historical export instant. Absolute links are checked locally against actual dates, terms and geography. Local matching is not proof that Google generated the uploaded bytes. Old reconstructed links remain labeled as such when reopening older history. Only original matching links with file-derived geography can grant a CSV V2 evidence package. No Google request was made.

The owner authorized eight read-only Wikimedia operations. The browser used exactly four exact identity checks and four daily series lookups. It showed 145,452 versus 461,602 pageviews on 32 common days for the English racing comparison, 44,530 pageviews on 31 days for Turkish İstanbul, and 49 jointly dated observations for Turkish Yapay zekâ with the authorized Türkiye Explore CSV. That combined case showed 276,969 Wikimedia pageviews and independent Explore index measurements. A server setting limited this verification to exact title checks and suppressed candidate discovery on misses. Ordinary candidate selection was restored with the launcher afterward. No automatic retries occurred.

The live checks preceded a shared chart-axis alignment fix. Final desktop and mobile Chrome checks used both an authentic CSV and the already saved racing result, without new provider calls. All graph labels matched their grid lines within 0.02 CSS pixels. The earlier saved result survived a confirmed FastAPI restart, refresh and Turkish–English switching. Copying both rolling and file-only scopes retained the reference type and digest without attaching file bytes. Chrome also rejected a reversed range and an intraday file in the daily combined flow before provider access.

From the backend directory, with the pinned development dependencies available:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q -m integration
.\.venv\Scripts\python.exe -m alembic -x target=development current
.\.venv\Scripts\python.exe -m alembic -x target=development check
```

The backend virtual environment on Windows lacks the optional Google SDK. The verifier appended the already installed offline SDK site-packages only to the test process before invoking pytest. Use the pinned `requirements-trends.txt` in a new approved environment when those SDK tests are required. The refinement recorded 682 unit passes and 91 PostgreSQL integration passes with rollback isolation. The known Starlette TestClient dependency warning did not fail either suite. The development revision remained at `0002_workspace_history` and Alembic detected no schema differences.

From the frontend directory:

```powershell
npm run lint
node --disable-warning=ExperimentalWarning --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test scripts/*.test.mjs
npm run typecheck
npm run build
```

The refinement frontend suite recorded 93 passes. ESLint, TypeScript and the final production build passed. The isolated loopback production smoke test checked both locales and confirmed HTTP 404 for private research and model endpoints, including launcher, workspace capabilities and saved history. See [workspace verifier instructions](../research-workspace.md) before enabling any explicitly live browser scenario.

## Git state and next priorities

Local `main` remains at `ff329aba93f6ecf5823ca24de4f20316be47857f` (`checkpoint/product-recovery-technical`). Its parents include `checkpoint/w3-technical` at `44dd66d89710ae6b54f2a89ff8182780b53ee4bc`, `checkpoint/w2-technical` at `47a2ab255a8a80c46369f95278d4b74892beda44`, and earlier B0–B3, R1/R2, T1, T2 and Wikimedia checkpoint refs. These technical refs do not establish owner acceptance. The local `origin/main` reference remains `4b52274cbb8021f2f04433312fa4d8857ed5cf8d` and local `main` is ahead 14. This task did not update the remote. Run `git status --short --branch` and inspect every path when taking over. Candidate resolution, optional question and CSV scope work, launcher v8, results, regressions and this handover remain unstaged. The unrelated source-support draft and two thesis documents remain outside the checkpoint. The earlier recovery backup is stored in an owner-only directory outside Git.

1. Keep existing owner acceptance observations and saved local results. Use the automated ordinary Chrome checks for regression without repeating the owner's manual acceptance cycle.
2. Review the pending diff and test artifacts, then checkpoint only the verified scope after explicit authorization. Retain fixed provenance and meaningful errors as acceptance criteria.
3. Prioritize complete coverage and honest source boundaries before enabling additional data providers. Obtain authoritative confirmation and a safe test design before allowing official Trends API measurements to appear as results.
4. For contextual AI, first define one bounded research topic and obtain approval for specific authoritative dated sources, such as official Formula 1 and FIA records for a racing case. Check reuse conditions and store source URLs, publication/event dates and a minimal claim-level evidence record. Keep observed measurements, dated facts, hypotheses, alternatives and uncertainty distinct. Validate citations, entities, dates, units, numerical roles and denominators. Require abstention when dated corroboration is unavailable. Evaluate against the deterministic baseline on a frozen bilingual set with blind human scoring of relevance, citation accuracy and unsupported claims before exposing results. A new model, download, external source or service requires separate approval. Cloud deployment and shared accounts remain separate decisions.
