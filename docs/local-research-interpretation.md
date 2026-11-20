# Local evidence-grounded research interpretation

## Architecture and scope

The development topic/event workspace can request a local model interpretation
of a completed backend result. `build_evidence` creates a versioned aggregate
package with an opaque ID, exact query/filter scope, date unit, geography,
counts, denominators, units, methods, source references and missing-evidence
facts. Observations, exploratory outputs and insufficiency have separate kinds.
Discussion counts refer to documents. Search summaries retain period units and
ambiguous-zero, missing and suppressed categories.

Only the latest package is held in backend memory. A completed research run
replaces it and shutdown removes it. The endpoint accepts its ID and output
language. Clients cannot submit replacement statistics, model URLs or source
text. An unavailable/replaced ID gets `evidence_expired`. Source authorization
and NLP permission checks run before evidence creation. Interpretation uses the
completed package without source retrieval.
An in-flight generation retains its original package until completion; its
response stays bound to that ID even if another research run replaces the cache.

Verified AI generation is limited to the reconciled Pol.is statement 92,
eligible user-selected Explore CSV imports, and the supported fictional Lemmy
discussion. The other evidence pathways still provide deterministic results.
For prior real-report acceptance and the current CSV provenance boundary, see
[real research reports](real-research-reports.md).

## Approved local model

- Official `Qwen/Qwen3-1.7B-GGUF`, revision
  `90862c4b9d2787eaed51d12237eafdfe7c5f6077`, Q8_0, 1,834,426,016 bytes.
  SHA-256 `061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a`.
  The [model card](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) identifies Apache 2.0.
- Portable Windows CPU llama.cpp `b12359`, 25,097,509-byte archive.
  SHA-256 `837c1655e87df3b66989f4be33a792a1399c785bf259038dc75c900096683e69`.
  Runtime build 12359 / `b1b770d90` uses the
  [MIT license](https://github.com/ggml-org/llama.cpp/blob/b12359/LICENSE).

The owner approved both artifacts outside Git before download. The completed
files were reused after interruption and both digests verified again. No second
model download was required. The CPU runtime uses four threads, one slot, an
8,192-token context, offline mode, disabled logging and disabled web UI on
`127.0.0.1`. No system PATH or startup setting changes. The observed model
process working set on the owner's 16 GB / Ryzen 7 5800H machine was about 2.9–3.5 GB.
The starter disables reasoning and uses the built-in ChatML template without
the Jinja/native PEG chat parser. This avoids the observed native parser failure.
A small conflicting-instruction probe verified that schema constraints actually
apply. The pure-content parser was rejected during development because it
ignored those constraints. Application-side JSON/claim validation remains enabled.

## Owner operation

Run these commands from the repository root in separate PowerShell terminals.

```powershell
# Terminal 1 verifies existing files and starts the model without downloading.
.\scripts\start-local-ai.ps1
```

```powershell
# Terminal 2 uses the existing backend environment.
Set-Location backend
$env:HISSIYAT_ENVIRONMENT = 'development'
$env:HISSIYAT_LOCAL_RESEARCH = '1'
$env:HISSIYAT_LOCAL_INTERPRETATION = '1'
$env:HISSIYAT_LOCAL_INTERPRETATION_PORT = '8091'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

```powershell
# Terminal 3 can match another backend port using HISSIYAT_LOCAL_RESEARCH_PORT.
$env:HISSIYAT_LOCAL_RESEARCH = '1'
npm.cmd --prefix frontend run dev
```

Open `/tr` or `/en`, load the existing fictional discussion example, run the
research and select **AI Research Interpretation**. The interface sends only
the evidence ID and language through its same-origin proxy. Backend port 8000
and model port 8091 are separate. Docker and PostgreSQL are unnecessary.
Production disables the local interpretation route and controls.

## Generation and checks

The reconciled Pol.is case, eligible Explore CSV imports, and supported fictional
discussion use `research_interpretation_v2`. Qwen composes a single paragraph
by selecting sentences from a bilingual, evidence-specific allowlist. Every
selection is rechecked on the server against the exact alternatives for its
evidence fact. The model cannot substitute votes, units, periods, expression
counts, or references. It receives no user query text or raw source records.
The UI discloses this constrained composition and places citations and scientific
details behind a disclosure.

The legacy V1 free-form generator has been disabled. It could verify that both
numbers occurred in a fact while accepting a sentence that reversed their
roles. The backend derives the sentence plan from its held evidence before
contacting the model. A package with no eligible plan returns HTTP 422 with
`interpretation_not_supported`. The deterministic result and evidence remain
available. A discussion with no matching records keeps its separate
`no_matching_evidence` behavior. An Explore CSV requires at least two numeric
observations to support an interpretation.

The same-origin proxy checks the backend's loopback status endpoint with a HEAD
request before generation. A missing or different V2 version blocks the POST.
The API, proxy and browser reject older or incompatible reports. No language
switch, timeout or model failure triggers a second attempt or a fallback.
The HEAD capability probe does not contact the model.

The model adapter sends only allowed sentence choices and fixed instructions to
`/v1/chat/completions` on the configured loopback port. Proxies, redirects,
streaming and prompt caching are disabled. The runtime must identify itself as
`hissiyat-qwen3-1.7b`. Unknown fields, wrong types, tool calls, malformed
responses and sentences outside the exact field-specific choices are withheld.
The backend assigns the final scope, language and evidence IDs. Failures use
fixed sanitized messages. The existing busy flag and 150-second model timeout
remain in effect.

## Limits

The model composes from known sentences. Correctness still depends on the
application's evidence builders, measurement and sentence templates. The local
service and host processes are trusted. The version and model alias are protocol
checks without cryptographic attestation.

Topic partitions and expression rules retain their thematic and psychological
limitations. Date coverage alone cannot establish a temporal comparison.
Search-interest summaries support no emotion, opinion, causal or absolute-count
inference. Model explanations retain these boundaries.

## Verification

Backend unit tests use fictional/mocked material. Frontend contracts check scope,
citations and privacy projections. The current product acceptance uses
`frontend/scripts/verify-stabilization.mjs` against the running local workspace.
It tests real V2 generation for the reconciled Pol.is case and the fictional
discussion run, binding to the selected evidence, and graceful failure. The
[B2 verifier](research-workspace.md#offline-browser-acceptance) covers Explore
and the offline Trends integration. Both use a Chrome profile with
non-loopback DNS blocked. They retrieve no dataset and invoke no provider.

```powershell
Set-Location frontend
$env:FRONTEND_BASE_URL = 'http://127.0.0.1:3084'
$env:HISSIYAT_B3_MODEL = 'ready'
# Optional when a separate local production build is running.
$env:FRONTEND_PRODUCTION_URL = 'http://127.0.0.1:3085'
node scripts/verify-stabilization.mjs
```

### Historical acceptance before B0 (2026-11-19)

- Backend: `python -m pytest -q` — 482 passed, 90 PostgreSQL integration tests
  deselected. One existing Starlette/httpx deprecation warning. `compileall`
  and `pip check` succeeded. PostgreSQL and Docker were not started.
- Frontend: `node --test scripts/*.test.mjs` — 43 passed; ESLint, TypeScript
  and the Next.js 16.4.6 production build succeeded. Next.js warned about an
  unrelated lockfile outside the repository.
- Existing bilingual route checks passed in development and production,
  including offline MiniLM/NMF comparison, request limits and production gates.
- Real Qwen generation through the browser: Turkish topic / 16 fictional
  documents, exploratory, 21 seconds; English event / 2 fictional documents,
  insufficient, 12 seconds. Both displayed model-generated prose with valid
  references. The English overview explicitly declined thematic conclusions.
  The Turkish result described 11 matched documents and two groups of 8,
  without asserting validated themes. No deterministic response substituted for
  model generation.
- Isolated Chrome checked Turkish at 430 px and English at 1,365 px, evidence
  anchors, no horizontal overflow, production route/UI restrictions and
  loopback-only browser requests. The test backend also blocked non-loopback
  socket connections and had no configured source approvals or API credentials.
- Development failures were withheld, including native-parser errors, copied
  placeholders, wrong language/script, invalid lengths and unsupported claims.
  Earlier broad numeric-token checks missed a reversed fraction; explicit
  numerator/denominator regression checks now cover that known pattern. These
  tests do not establish a universal semantic validation guarantee.

No real research experiment or authenticated source request was repeated.
Model artifacts remain outside Git. The two existing untracked thesis
documents retained their original SHA-256 digests and were excluded from the commit.
