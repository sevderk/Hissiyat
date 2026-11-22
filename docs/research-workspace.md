# Local research workspace and result lifecycle

## Run research

### Wikipedia pageviews

Run the launcher from the project root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-workspace.ps1 -WithoutModel -PersistentHistory
```

Open the canonical address printed by the launcher, <http://127.0.0.1:3086/tr>.
An incompatible listener produces an explicit error. The launcher keeps the
canonical port and leaves the other process alone. Open **Research**, select
**One Wikipedia article**, choose the Turkish or English edition, and enter a
name or title. Choose 2–90 days and verify the article. When choices appear,
select the intended article and check its source link before running. The
research question is optional.
The window is inclusive in UTC and starts no earlier than 2015-07-01.
Hissiyat imposes the 90-day limit and a two-day availability buffer.

The backend first checks the title, article namespace and any documented
normalization or redirect via the official
[MediaWiki Action API](https://www.mediawiki.org/wiki/API:Query). It then
requests the resolved page's daily counts, `all-access/user`, from the
[Wikimedia Analytics API](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html#_get-number-of-page-views-for-a-page).
Requests use an identifying User-Agent and do not follow HTTP redirects
or retry provider errors. Invalid windows stop locally. A bounded MediaWiki
search provides candidates for an unresolved title. A disambiguation page
cannot supply pageviews. The user selects a valid candidate before research.

The chart and summary use exact pageview counts. The total covers only
days returned by Wikimedia. Missing dates appear as gaps, distinct
from observed zero. The peak is the greatest reported daily count,
with the earliest date used for ties. Redirect aliases are not added to
the canonical article's series. The current title is resolved at run
time, so a historical rename can affect coverage. A view count measures
page requests. It does not identify readers, their location, search
interest or opinions. [Wikimedia's definition](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/concepts/page-views.html).

Only the title, language edition and dates are sent to Wikimedia. No
article text or user records are retrieved. Validated aggregates and
provenance stay in the existing bounded in-memory session. The source
links identify the article and exact analytics query. The Analytics
data is [CC0 1.0](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html).
No provider key, database or AI interpretation is needed. This flow
does not change Google Trends eligibility.

### W2 compares two articles and analyzes measured periods

In **Research**, select **Two Wikipedia articles**. Enter both names or
titles, one edition, and one UTC range. Check both resolved articles
before starting. Two different aliases of the same page cannot be
compared. Resolutions are bound to that draft and version. Changing
title, edition or dates invalidates the confirmation. A repeat of the
same confirmation or run in the same session reuses its stored record.
The result shows both the title resolution time and the analytics
retrieval time. Refreshing a result or opening it from History does
not fetch again. Results are retained by the existing bounded session
and expire or disappear when its backend restarts unless saved to PostgreSQL.
The launcher checks that the v8 frontend and FastAPI agree on the workspace
protocol. It uses a separate versioned development build directory to avoid
loading assets from a previous workspace version.

Both lines use daily `all-access/user` observations in one Wikipedia
edition. Wikimedia separates traffic it classifies as automated or
spider. The app does not count distinct people. Absolute differences
are based only on dates with observations for both articles. Per-series
totals, means, medians and extrema describe each series' own usable
observations and can have different denominators. Exact source links
and the edition are bound to the result.

Wikimedia and Explore CSV share the same descriptive analysis code.
The difference between first and last seven-day means is shown only
for two non-overlapping complete daily windows. Percentage change is
limited to pageviews with a positive first-window mean. Explore stays
in relative index points within one export. Reported Explore zeros with
ambiguous meaning and suppressed or missing points are excluded from
this analysis. An observed Wikimedia zero remains zero. A daily move
is flagged when its absolute difference reaches three times the
median absolute change, with a floor of 10 pageviews or 5 index points.
Only adjacent usable dates are compared. The last three complete,
consecutive seven-day means describe sustained movement when each
step has the same direction. This is descriptive and implies no
significance or cause.

The W2 assistant sends only verified descriptive facts, time bounds,
and measurement context to the local Qwen model. Output is restricted
to compatible observation and follow-up IDs. The view keeps the
measured facts available if the model fails. In the twelve-case test,
Qwen selected the expected focus and follow-up in 8 cases, versus 11
for the deterministic selection. Eleven model outputs passed the
evidence check. One incompatible pair was rejected. Qwen also missed
the key limitation in a missing-window case and a zero-baseline
case. The W2 AI panel stays unavailable to users because the model
did not improve on the baseline. Existing supported V2 interpretation
paths are unchanged.

#### W2 browser acceptance on 2026-11-21

Chrome used the normal workspace on port 3085. Both comparisons
matched all 31 UTC dates (2025-10-01 to 2025-10-31). The official title
resolver mapped the entered Rüzgâr enerjisi title to Rüzgâr gücü.

| Turkish Wikipedia articles | First article views | Second article views | Absolute difference |
| --- | ---: | ---: | ---: |
| Yanardağ and Deprem | 1,577 | 10,445 | 8,868 |
| Güneş enerjisi and Rüzgâr gücü | 1,239 | 322 | 917 |

The two paired runs each made two title lookups and two daily series
requests. Mercury was rejected after one title lookup as a
disambiguation page. The existing COVID-19 pandemic article and a 2015
period were used to verify an empty analytics result in two requests.
The reversed date range stopped before submission. There were eleven
Wikimedia requests in total. Reload, locale switching and history
returned the same result without new provider requests.

The owner's authorized Explore export for `yapay zeka`, Türkiye,
2026-09-01 to 2026-10-31, had 61 usable daily records in the original
0–100 index. The first seven days averaged 69.14 and the last seven
averaged 76.86, a difference of 7.71 index points. The browser computed
the means independently from the validated series. The source file
and individual values were not copied into this repository or
verification record. No Google Trends API request was made.

#### Live verification on 2026-11-21

The original GDELT DOC 2.0 `TimelineVolRaw` request for `"solar energy"`
over the last seven days returned HTTP 429 without a Retry-After header.
It was not retried. Wikimedia's article lookup and per-article analytics
both returned HTTP 200. In Chrome on the normal launcher address, both of
these user-entered scopes produced validated results. No sample data was
substituted.

| Article and edition | UTC window | Returned days | Total pageviews | Peak daily count |
| --- | --- | ---: | ---: | --- |
| Solar energy, English | 2025-10-01 to 2025-10-31 | 31 | 12,759 | 683 on 2025-10-14 |
| Yanardağ, Turkish | 2025-10-01 to 2025-10-31 | 31 | 1,577 | 97 on 2025-10-19 |

Chrome checked the sum and peak against returned observations, the
provider link, chart units, keyboard selection, and an invalid range
before submission. Locale switching, reload and the result history
preserved the same result. The task used nine public requests in total:
one GDELT request, two Wikimedia probe requests, two requests for the
first successful browser result, and four for the final two-topic
browser verification. No Google Trends request was made.

### Existing sources

Start with a question on **Home** or open **Research → Search interest**.
For an eligible scope, T1 offers the official API check first. Unavailable
methods have a clearly labeled simulation. Read the
[T1 workflow and method boundaries](trends-api-first-t1.md).
The [T2 acceptance record](trends-api-acceptance-t2.md) documents the live
diagnostic boundary and the separately gated top-query summary.

Use `scripts/start-workspace.ps1 -WithoutModel -PersistentHistory` and open
the canonical loopback URL it prints, `http://127.0.0.1:3086/tr`. The launcher
checks that the Next proxy reaches the same FastAPI workspace instance and
can read the research history route. Occupied incompatible ports fail
explicitly. Other listeners are preserved. `-RestartBackend` restarts only the
managed FastAPI listener from this checkout and keeps the same browser origin.
The separate saved-history cookie identifies records across the restart.
Unsaved results remain tied to the old backend session.
Workspace development files live in `frontend/.next-workspaces`, separately
from production output. A production build can run without deleting assets
from an active research session.

For **Explore CSV**, select the file and confirm missing country and scale
information when asked. An optional matching Explore link is recorded as a
source reference. Supported rolling links cover the last one or seven days.
Without a known export instant, the rolling link establishes compatibility
with the exported observation span, while the file supplies the actual
timestamps. If an optional link fails validation, correct or remove it to
run with the file alone. This does not relax file validation or shift dates.
The Next server rechecks the reference and parses the original upload.
FastAPI binds the plot to the validated scope and exact file fingerprint.
A resumed or copied draft requires the file to be selected again.

For text research, choose **Text → Local text collection**. Verify a documented
analysis basis and inspect coverage before executing the chosen method. See
[the B4A text intake and research methods](local-text-study.md).

The **Results** link reopens independent runs in the same browser session.
Refreshing, using another tab and changing the interface language preserve
the opaque result ID. A completed result stays frozen. Copy its scope to make
a new draft. Cancelling discards a late result and does not restore a spent
provider approval.

## Local storage and boundaries

The browser carries an opaque, HttpOnly, SameSite=Strict session cookie.
FastAPI keeps drafts, normalized CSV points, allowed API summaries and
linked evidence in process memory. Each session is limited to 24 hours,
24 draft records, 20 run records and 8 MiB of result records. File bytes
are used only for validation and are not retained. A restart clears access.
Expired records are removed from memory and a visible result closes at its
expiry. The API profile may apply a shorter permitted lifetime. No database, disk
archive, public sharing or model inference is required to use the results.

The official Trends form is scoped to a single term, Türkiye and up to
12 completed months. A reviewed profile must cover the observed measure,
the projected fields and retention. The live profile is currently unset.
Local key configuration and an exact, single-use owner approval also apply.
The only browser output after a successful API run is the permitted summary
and its evidence. The API has no visualization of raw points, CSV export, or
AI interpretation. A provider failure leaves Explore as a separate choice.
The scope check for the recorded T2 request displays its redacted record
count without making a new provider call.
[Integration decision](plans/hissiyat-trends-api-integration-decision-2026-11-20.md).

The workspace and its private endpoints operate only in development on
loopback. The principal Wikipedia, CSV and cross-source views present
deterministic findings and put detailed statistics and source methodology in
disclosures. Owner-confirmed geography, rolling references and CSV-only
imports do not unlock V2 evidence generation. The supported launcher runs
with the model disabled. Older controlled V2 paths are bound to the selected
evidence and require the separate model safeguards. Pol.is uses the fixed
statement 92 package and Civil Comments presents prepared findings.

The **Lab** runs a fixed fictional discussion collection and links each result
to the same local history and expiry. It keeps the optional text analysis tool
separate from these runs. The tool offers NMF when no MiniLM directory is
configured and shows its configuration state before analysis.

## Offline browser acceptance

Use existing dependencies and an isolated loopback frontend with
`HISSIYAT_LOCAL_RESEARCH=1`. The test backend script
`backend/tests/fixtures/workspace_browser.py` uses the fictional provider
transport with an exact fictional approval for `career` in Türkiye for
September–October 2026. It blocks outbound sockets and points to an
unused model port. Run it from `backend` with that directory on
`PYTHONPATH`, passing an unused port. Configure the frontend's
`HISSIYAT_LOCAL_RESEARCH_PORT` to the same port.

From `frontend`, run `node scripts/verify-research-workspace.mjs`.
Set `FRONTEND_BASE_URL` to the local frontend origin and optionally set
`FRONTEND_PRODUCTION_URL` to an isolated local production build.
The script uses fictional CSV files and the official adapter with fictional
responses. It performs no live acceptance or real-data interpretation.
To exercise a rejected provider response, pass `missing_metadata`,
`wrong_geography`, `invalid_date` or `unverified_units` after the fixture
backend port and set `HISSIYAT_B2_PROVIDER_CHECK` to the same value for the
Chrome script. Start a fresh fixture backend for each scenario.

## B3 Chrome acceptance

Run `node scripts/verify-stabilization.mjs` from `frontend` against the standard
loopback launcher. Set `FRONTEND_BASE_URL` to its address. Use
`HISSIYAT_B3_MODEL=model_disabled` against a `-WithoutModel` session and
`HISSIYAT_B3_MODEL=ready` against an enabled workspace with the installed Qwen.
Set `FRONTEND_PRODUCTION_URL` for a separate loopback production build and
`HISSIYAT_B3_SCREENSHOTS` to save acceptance screenshots to an existing folder.
The Chrome profile blocks external hostname resolution and the verifier checks
its request log. No new dataset or provider permission is needed.

| Routes | Interactions and acceptance |
| --- | --- |
| Home, research, catalog and source details | Research-question selection, matching sources, catalog filtering and honest source readiness in both locales. |
| Pol.is case | Vote segments via keyboard, 315-response denominator, source disclosure, explicit disabled state, actual V2 output and citations with Qwen, injected timeout and connection loss, and explicit successful retry. |
| Civil Comments case and Methods | Separate 2/100 and 1/76 findings, source and method navigation, ARI and coverage tables, and unsupported AI status. |
| Methods | Expand the historical, local comparison and fictional dashboard panels. Change cohorts, inspect the search-interest chart and values, and check locale messages and document width at 320, 390 and 1440 CSS pixels and a 200% desktop reflow equivalent. |
| Laboratory and results | 0, 6 and 16 fictional records in separate runs, valid NMF, unavailable MiniLM before analysis, keyboard-accessible evidence, and actual run-bound V2 in an enabled workspace. |
| Explore CSV and Trends | Run the B2 fixture verifier for reload, language switching, second result, resuming earlier results and the gated official API. |
| Local production build | Prepared cases and methods remain available. Local model and workspace APIs and the fictional demo proxy are closed. |
