# Evidence-grounded research insights (R1)

R1 extends the existing local Explore CSV result. The chart and deterministic
answer remain available. A separate **Additional findings** section computes
within-export changes from the frozen B2 series and its exact evidence package.
Official API summaries, Pol.is, Civil Comments and fictional discussions keep
their existing interpretation paths and limits.

## Claims and checks

| Claim type | Evidence and output |
| --- | --- |
| Observed | The existing CSV chart and period table show the validated uploaded observations. The source link and SHA-256 are in the B2 evidence. |
| Comparison | Compare the means of the first and last three periods if each edge is consecutive and usable and the windows do not overlap. Show absolute differences of at least 10 index points. The intervening periods can differ. |
| Derived | Look for a three-period reversal with opposite changes of at least 10 points each. Choose the triple with the largest weaker leg, breaking ties toward the earliest triple. |
| Hypothesis | Two explicitly unverified investigation options, each attached to a derived claim. An option specifies the question and evidence or comparison needed to test it. |
| Unknown | Coverage, ambiguous zeros, missing and suppressed observations, statistical significance, cross-export comparability, causal interpretation and independently verified historical context. |

The fixed threshold is descriptive and is not a significance test. Windows have
the same number of observations rather than equal elapsed time across different
calendar months. The analysis excludes ambiguous zeros, missing entries and
suppressed values. Gaps or excluded entries break a window. A comparison is only
within one exported relative 0–100 series and one geography. A change in the
index conveys neither absolute search volume nor sentiment. The browser checks
the projected claims, dates, role-specific values, denominators and origin ID
against the underlying chart before displaying them.

The local Qwen request contains method labels, direction, coverage and the fixed
candidate tests. It omits raw file content, URLs, identifiers, locations, dates
and the user's search term. Qwen ranks two distinct candidate IDs. The server
checks the exact field set and matches each ID to the original evidence-derived
candidate list. A second projection verifies the version, run, evidence and
locale in the browser. The model cannot add facts, event names, numbers or
causal claims. A context option calls for an independently attributable,
date- and geography-matched source and a comparison window. It introduces no
event from model memory or suggestion that coincidence establishes causation.

Only the validated IDs are retained in the owner's existing B2 memory session.
Reload and language switching reuse the same IDs. Deletion and expiry discard
them. Model failure or insufficient evidence leaves the original result and
deterministic analysis available. The older V2 option remains independent and
uses its existing safeguards. The ranking is exploratory until it has shown
value in a human evaluation.

## Official Trends modes and permission gates

Source: supplied *Google Trends API – Getting Started Guide*, pages 5–7,
and the project's [recorded outcomes and measurement decision](plans/hissiyat-trends-api-integration-decision-2026-11-20.md).
The local official client did not include a bundled `trends.v1beta` discovery
document. The previously inspected structure and successful account calls cover
`getGraph` only. The general discovery client alone proves no additional
method permission or response schema. No new discovery request was made.

| Planned research mode | Documented call | Account and semantic requirement | R1 state |
| --- | --- | --- | --- |
| Time series for a known term | `getGraph(terms=...)`. The guide documents paired `restrictions_startDate` / `restrictions_endDate` months, `restrictions_geo`, `restrictions_category`, and `restrictions_property`. | Prior HTTP 200 and basic structure. Returned scope, cadence, period boundaries, unit, and missing states require confirmation. | Pending |
| Term comparison | `getGraphAverages(terms=[...])` | No recorded account call. Common scope, scale, aggregation, and denominator must be established before comparing. | Pending |
| Geographic interest | `regions().list(term=...)` | No recorded account call. Verify the region hierarchy, coverage, denominator, and cross-region comparability. | Pending |
| Related top queries | `getTopQueries(term=...)` | Guide example is seeded by one term. Verify response schema, scope, ranking unit, and usage rights. | Pending |
| Related rising queries | `getRisingQueries(term=...)` | Guide describes change relative to a previous range and a special breakout sentinel. The exact reference window, minimum base, and response encoding for this account remain open. | Pending |
| Related top topics | `getTopTopics(term=...)` | Guide describes knowledge-graph entity IDs. An authorized and attributable way to resolve the topic and interpret its rank is required. | Pending |
| Related rising topics | `getRisingTopics(term=...)` | Entity-ID and prior-period semantics apply. The breakout sentinel must not be presented as a numeric percentage. | Pending |
| Historical daily interest for a known term | `getGraph` with documented month restrictions | A historic month restriction does not guarantee daily cadence. The required verified daily output would still measure interest in a known term. | Pending |
| Historical country-wide daily trending searches | No suitable method or archive identified in the supplied evidence | A daily series for a known term and seeded top or rising queries provide no proof of a country-wide historical discovery archive. A licensed source, coverage and ranking contract would have to be established separately. | Unavailable |

The reusable server-side `trends_capabilities` registry validates **offline
planning intents**. Its conservative local limits are a single known term or a
two-term comparison, a TR pilot where appropriate, and at most 12 completed
months. It accepts only the unrestricted guide examples for non-graph methods
at this stage. Graph properties listed in the guide are `images`, `news`,
`froogle`, `youtube`, and `web`. The registry exposes no execution transport,
response import, or retention grant. Future live work must prove exact per-method
account access, measurement semantics, quota and display/retention rights,
followed by exact-scope one-use authorization. The B2 live gate is unchanged.

The guide restricts API use to noncommercial purposes, prohibits raw-data
transfer and requires summary sharing. Neither a complete live schema nor an
approved display profile was derived from the guide. R1 retains no provider
payload and shows no new API modes in the normal research workspace.

## Acceptance results

The local Qwen3-1.7B Q8_0 run compared three fictional cases. The mixed case
produced a +36.67-point window comparison and a +35/−25-point reversal. The
monotonic case produced a +15-point comparison and no reversal. The sparse
case with ambiguous zeros and gaps produced neither feature. The legacy V2
path returned four validated clauses in each case, all based on existing
chart statistics and measurement notes. The deterministic R1 path contributed
the temporal features. Qwen produced two evidence-bound follow-up tests for
each eligible case, selected the same two options that a fixed first-two
ordering would select, and received no request in the sparse case. In this
evaluation, all 12 injected invalid answers were rejected. The two methods
therefore have demonstrated different output roles, with no observed ranking
advantage over fixed ordering and no measured human preference.

One owner-authorized Explore export passed the B2 workflow in real Chrome.
It contained 61 usable daily observations for Turkey from September 1 to
October 31, 2026. The October 29–31 mean exceeded the September 1–3 mean
by 11.33 index points. The October 25–27 reversal was −10 and then +12 points.
These are comparisons inside one export. Qwen selected a comparison with
other disjoint windows and a boundary-sensitivity check. Both are proposed
tests. The data supplied no independent historical context. The Chrome run
verified evidence binding, rejection of incompatible responses and reuse of
the result after language switching and reload. Only fictional runs produced
screenshots.

## Repeat the acceptance

- Run `backend/tests/fixtures/evaluate_insights.py --model-port <local port>`
  with `backend` on `PYTHONPATH`. The CLI uses the installed approved model and
  fictional prepared proof values. It records deterministic feature counts,
  V2 clauses, R1 priority IDs, scope and denominators, abstention and deliberately
  invalid payload outcomes. Clarity is assessed by inspecting the anchored
  questions in the browser. This is engineering evidence, without participant
  ratings or claims of user preference.
- Run `node frontend/scripts/verify-research-insights.mjs` against the standard
  local workspace. Set `FRONTEND_BASE_URL` to its loopback address and
  `HISSIYAT_R1_MODEL=ready` when Qwen is enabled. A separate
  `FRONTEND_PRODUCTION_URL` verifies the private-route boundary. The default
  input is the checked-in fictional CSV. Only with owner permission use
  `HISSIYAT_R1_CSV` for the matching owner export. Chrome saves screenshots only
  for the fictional workflow.

R1 is a separate milestone. It changes none of the approval requirements or
deliverables for B4, B5 or B6.
