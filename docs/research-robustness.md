# Research robustness and structured follow-up (R2)

The local Explore result now shows how much the conclusion depends on the
comparison. It reuses the frozen series and evidence package from B2. The
earlier R1 calculations and follow-up choices remain in an expandable section.
The verified V2 interpretation remains an independent option.

## Analysis rules

All calculations compare periods from the same export, on its own relative
0–100 scale and for one geography. The analysis uses a regular daily or weekly
grid from the first to the last returned row, with a maximum span of 3,660 days.
Rows absent from the grid, missing values, suppressed values and ambiguous
zeros are counted separately. Each breaks adjacent sequences and prevents a
complete edge window. A monthly, yearly or irregular series can still use the
source chart and its existing descriptions.

| Check | Calculation and denominator |
| --- | --- |
| Window sensitivity | Compare the means of two nonoverlapping edge windows. Test widths of 3, 7 and 14 periods, with offsets of 0 and 1 period inward from both edges. Each window must have exactly its stated number of eligible observations. |
| Between-half change | Split the grid into equal first and second halves, omitting the middle period when necessary. Use at least seven eligible observations and 80% coverage in each half. Report late minus early means and medians. Recompute the difference after removing one maximum from the higher-mean half. A tie remains zero for this check. |
| Reversals and volatility | Report the median absolute change and the count of changes of at least ten points among valid adjacent pairs. Count reversals among valid overlapping triples. Each leg must change by at least ten points in opposite directions. A peak is an upward reversal returning within five points of the first value. |

For the stability badge, the three bands are at least ten points lower, an
absolute change below ten points, and at least ten points higher. Classify only
when both halves and at least one comparison from each width qualify. Report
agreement when every usable window and all three half contrasts yield the same
band. Otherwise report sensitivity. A failed prerequisite yields insufficient
evidence. The thresholds are descriptive choices and the windows overlap across
settings. This is a robustness check over the tested parameters, without a
significance test or an inference about search volume, sentiment or causes.

## Follow-up, validation and privacy

The application first proposes a deterministic investigation based on which
measurements are available. It gives a peak-removal test priority when a detected
peak and maximum-removal sensitivity are both present. Otherwise it prioritizes
a complete-block check when there are usable windows and halves.

If there are at least two eligible investigations and adequate stability
evidence, the researcher can ask the loopback Qwen model for a proposal. The
model can connect two compatible findings and select a procedure that would
test a specific competing reading. For example, it can connect a half contrast
with reversals and propose comparing reversal rates by half, using the count of
valid triples in each half. The result is a proposed procedure with an unknown
outcome. The existing verified findings are rendered independently of the model.

The prompt contains derived aggregate features and fixed procedures. It omits
raw observations, dates, geography, query, origin URL and run or evidence IDs.
The model schema constrains each complete `focus`, `counterweight` and `test`
combination. The server independently rejects unsupported combinations and
extra fields. The browser recomputes the
visible analytical checks from the displayed series and binds the proposal to
the matching run, package and allowed evidence pair. The user sees localized,
prewritten text and links that open the underlying evidence. Only selection
codes are held in the existing owner-restricted result session. Refresh and
locale changes reuse the same codes. Expiry and deletion use the existing limits.
The route is unavailable in production.

## Controlled comparison

Use the existing approved loopback model and run
`backend/tests/fixtures/evaluate_robustness.py --model-port <port>` with
`backend` on `PYTHONPATH`. The four methods are the deterministic R2
explanation, V2, the first two R1 options in fixed order, and R2's Qwen
proposal. The script predefines the desired procedural test for each fictional
series and scores equivalent procedures mechanically. It randomizes output
ordering before scoring and tests the model with a seeded candidate ordering
and its reverse. Scores measure task fit. The engineering comparison has no
participant ratings or evidence of perceived clarity or preference. The
score of zero for an unrelated investigation is distinct from validator failure.

| Fictional case | Predetermined task | A | B | C | D |
| --- | --- | ---: | ---: | ---: | ---: |
| Flat | Check complete blocks | 2 | 0 | 0 | 0 |
| Sustained increase with local turns | Compare reversal rates by half | 0 | 0 | 0 | 0 |
| Isolated peak | Test the effect of removing the peak | 0 | 0 | 0 | 0 |
| Sparse | Abstain from suggesting a test | 2 | 2 | 2 | 2 |
| Total | Task fit only | 4 | 2 | 2 | 2 |

All four Qwen responses in the two eligible fictional cases passed the
structural checker. The sustained case elicited peak removal and the isolated
peak case elicited a comparison of reversals, in both controlled orders.
Neither met the preassigned target. Sixteen injected invalid or incompatible
responses were rejected. Flat and sparse runs made no R2 model request. V2
reproduced four verified source-summary clauses in each case and suggested
no procedure. The deterministic analysis contributes new measurements. The AI
proposal sometimes provides a more specific procedure than fixed R1 prompts,
but its task fit did not exceed fixed R1, and production-order Chrome and
the controlled trial selected different tests for the fictional peak. Keep
the deterministic explanation as the default and the AI proposal optional.

### Owner-authorized Explore acceptance

Chrome submitted the matching export through the B2 intake. There were
61 eligible daily observations for Türkiye, September 1–October 31, 2026.
No unavailable observation occurred in this run. All six windows qualified.

| Periods per side | At the edges | One period inward |
| --- | ---: | ---: |
| 3 | +11.33 | +15.00 |
| 7 | +7.71 | +2.14 |
| 14 | +7.57 | +6.86 |

Both 30-period halves had full coverage. Late minus early was +6.57 points
for the mean, +7.00 for the median, and +6.29 after removing one maximum.
The median adjacent change was 6.50 points in absolute value. Twelve of
60 pairs reached ten points, and one of 59 eligible triples reversed
direction under the rule. No triple met the isolated-peak rule. The conclusion
is sensitive to the descriptive threshold. The positive three-day comparison
by itself overstates what can be said about the size of the full-period change.

V2 returned four validated descriptive clauses. Fixed-order R1 offered a
persistence check and an edge shift. The deterministic R2 suggestion used
complete blocks at two widths to check the interior of the series. Qwen
returned `{"focus":"movement","counterweight":"halves","test":"compare_reversals"}`.
The linked proposal has a concrete denominator, but one detected reversal gives
little evidence about concentration. A separate fictional peak, with a
26.67-point three-period difference and zero median difference by half, elicited
`{"focus":"halves","counterweight":"movement","test":"exclude_peak"}` in
Chrome. That proposal is specific to the observed fragility. Earlier grammar
allowed individually valid fields to form an incompatible combination. The
server rejected the actual response and preserved the analysis; the final
schema constrains complete compatible combinations.

Set `HISSIYAT_R2=1` when running
`frontend/scripts/verify-research-insights.mjs` to check the new panel with
actual Chrome. Without that variable the script checks R1. Use the existing
workspace launcher, an owned local browser profile, and only an explicitly
authorized matching file for any real input. Real-data acceptance reports
derived summaries and safe procedure codes. Screen captures are fixture-only.

## Advanced sources

The [nine R1 contracts](research-insights.md#official-trends-modes-and-permission-gates)
are unchanged. Future comparisons require separately bound measures with a
verified common scale, scope and denominator. Geographic and related-search
rankings need their own contracts before supporting computed comparisons.
Historical context must come from independent, attributable evidence matched
to date and geography. A daily series for a known term establishes no ability
to retrieve an archive of daily country-wide trending searches. R2 opens no
new provider route. API semantics, display and retention rights still depend on
Google's technical clarification and the existing exact-scope approval.
