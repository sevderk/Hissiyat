# T1 API-first Trends research

## How to use the local workspace

Start the existing `scripts/start-workspace.ps1 -WithoutModel` launcher. On
Home or under **Research → Search interest**, type a question or choose an
example. The question router recognizes bounded Turkish and English intents,
quoted terms, a small country vocabulary and explicit ISO dates. Review
the selected method and fill in the missing scope. Compound questions offer
individual compatible methods. Each live execution still has one exact scope.
The whole question stays in the component state. Only the selected structured
scope is sent to the same-origin workspace.

Select **Check this API scope** for an eligible time-series scope. This is a
local preflight. It does not create a draft, send discovery, or consume the
permit. When the scope is ready, a separate **Run approved API study** action
uses the original workspace draft and run path. The backend checks the exact
scope again and consumes the existing one-use approval before provider I/O.
The button is labeled **Run offline API test** when a fixture is present.
Account access, local credential status, exact approval, and live measurement
and display review are distinct. Provider authorization, denied access,
rate limiting, unknown measurement and local preflight failures have separate
outcomes. There is no automatic retry or substitution after a provider failure.

For unavailable scopes, explicitly select **Run simulation**. The same
local history, expiry, locale, and isolation apply. A simulated result has a
separate source discriminator, fictional measurement label and no empirical
evidence package. It is excluded from the model's accepted sources.
Time-series study also offers an independent Explore CSV import. User-provided
text, the B4 pilot, the historical cases and the fictional discussion lab
remain accessible in the workspace.

## Method and evidence boundary

Documented signatures come from the owner's *Google Trends API – Getting
Started Guide*, pages 5–7. The archived, sanitized records confirm that
the account successfully called `getGraph` with 275 observations and in a
later run with 61 observations. No raw payload was retained. The records
do not certify returned country, cadence, scale or status rules. The guide
specifies noncommercial use, no raw-data transfer and summary form for
shared results. It describes ambiguous zeroes, but has no full v1beta wire
contract or project quota. [Earlier decision and verification](trends-research-preview.md).

| Capability | Implemented request | Account observation | Result status in T1 |
| --- | --- | --- | --- |
| Known-term history | `getGraph(terms=...)`, with paired month and documented option names in the builder | HTTP 200 and structure only | Complete reviewed summary path tested with fixture. Live summary is gated. The currently wired live workspace is a plain term, TR, up to 12 completed months and default filters. |
| Comparison | `getGraphAverages(terms=[...])` | No account call recorded | SDK construction and shared-scale simulation tested. Actual scope, shared scale, aggregation and response mapping must be verified. |
| Geographic interest | `regions().list(term=...)` | No account call recorded | SDK construction and fictional region indices. Live response scope, hierarchy, denominators, and comparability require review. |
| Top related searches | `getTopQueries(term=...)` | No account call recorded | SDK construction and fictional ordering. Wire schema, value role and allowed display require review. |
| Rising searches | `getRisingQueries(term=...)` | No account call recorded | SDK construction and simulation. Guide documents prior-window percent change and the `Double.MAX_VALUE` breakout sentinel. The sentinel is a separate typed state. Exact account response fields and comparison periods are unverified. |
| Top related topics | `getTopTopics(term=...)` | No account call recorded | SDK construction and simulated IDs. The guide documents entity identifiers. A permitted resolver and live rank contract are pending. |
| Rising topics | `getRisingTopics(term=...)` | No account call recorded | SDK construction and distinct simulated identifiers and growth. Wire field, previous-window and resolver review are pending. |
| Historical daily interest | `getGraph` | No verified daily cadence | Daily simulation of a known term. Month filters do not imply daily output. |
| Historical daily top searches | No assigned Research API method | Separate capability | Date-and-place simulation only. No provider rows or invented real events. |

The seven SDK calls share one bounded request builder and the official SDK
operation dispatcher. The non-graph methods use only the signatures from the
guide's examples without extra restrictions. The fictional discovery document
tests construction offline. The simulated responses implement a Hissiyat-only
contract. Google response fields are neither guessed nor accepted by those
simulations. The graph response adapter and its measurement and summary
profile remain authoritative for real graph results. The live profile is
unset. Browser output omits API points, credentials and response payloads.
Only reviewed derived coverage, cadence, direction and peak date can enter a
real local summary. Unknown or unsupported shapes fail closed.

Google Cloud documents recent daily top and rising partitions with a 30-day
retention period. Their rolling historical index enrichment is for terms in
those retained lists. It does not provide archived rankings of the original
top terms on arbitrary old days. International tables may have subregional
scope. A future daily-rank integration needs verified whole-country coverage
and rank semantics, access and cost authorization, display rights and an
approved archive for older dates. T1 queries no BigQuery data. [Google Cloud
dataset documentation](https://cloud.google.com/blog/products/data-analytics/international-google-trends-datasets-in-bigquery).

CSV V2 interpretation remains optional near the answer. B0 still rejects
legacy V1 interpretation and unsupported evidence. The new simulated findings
and the API summary have no compatible V2 sentence plan. Their displayed
explanations are deterministic. Neither simulated nor real provider observations
are sent to Qwen by T1.

## Activation sequence for T2

1. Obtain the account-specific response schema and Google confirmation of
   geographic binding, month and period boundaries, cadence, units, zero and
   suppression, permitted local summary fields and retention, attribution,
   storage and project rate limits. Confirm terms before publishing summaries.
2. Review a real profile and keep it restricted to the approved projection.
   If an additional live run is still necessary, ask for approval for exactly
   one discovery and one `v1beta getGraph(terms="career", restrictions_geo="TR",
   restrictions_startDate="2026-09", restrictions_endDate="2026-10")`. Report
   only the approved scope checks, match of documented field types, status
   counts and the permitted aggregate. Do not reuse earlier permits or make a
   live call solely to reproduce an already known HTTP 200.
3. Take the next useful method individually. Start with a seeded related or
   rising query once its response and display are confirmed. Require an
   explicit shared-scale contract before comparisons. Keep historical daily
   ranking separate.

## Verification entry points

- `HISSIYAT_T1=normal` exercises the local UI in Chrome with no provider permit.
- `HISSIYAT_T1=fixture` runs the same Chrome script against a fresh
  `workspace_browser.py` instance with an exact fictional permit and an
  outbound socket guard.
- The usual `verify-research-workspace.mjs` modes and the R1/R2, B1/B3 and
  B4 browser verifications remain usable.

## T1 file inventory

- `backend/app/api/v1/research_workspace.py`
- `backend/app/core/research_workspace.py`
- `backend/app/core/trends_capabilities.py`
- `backend/app/core/trends_study.py`
- `backend/app/trends_preview.py`
- `backend/tests/unit/test_research_workspace.py`
- `backend/tests/unit/test_trends_study.py`
- `docs/research-workspace.md`
- `docs/trends-api-first-t1.md`
- `frontend/messages/research-en.json`
- `frontend/messages/research-tr.json`
- `frontend/messages/trends-study-en.json`
- `frontend/messages/trends-study-tr.json`
- `frontend/scripts/research-catalog.test.mjs`
- `frontend/scripts/trends-study.test.mjs`
- `frontend/scripts/verify-research-entry.mjs`
- `frontend/scripts/verify-research-workspace.mjs`
- `frontend/scripts/verify-routes.mjs`
- `frontend/src/app/[locale]/page.tsx`
- `frontend/src/app/[locale]/research/page.tsx`
- `frontend/src/app/api/research/[...workspace]/route.ts`
- `frontend/src/app/globals.css`
- `frontend/src/components/research-result-layout.tsx`
- `frontend/src/components/research-workspace-form.tsx`
- `frontend/src/components/research-workspace-results.tsx`
- `frontend/src/components/trends-study-result.tsx`
- `frontend/src/components/trends-workbench.tsx`
- `frontend/src/lib/research-catalog.ts`
- `frontend/src/lib/research-workspace.ts`
- `frontend/src/lib/trends-study-copy.ts`
- `frontend/src/lib/trends-study.ts`
