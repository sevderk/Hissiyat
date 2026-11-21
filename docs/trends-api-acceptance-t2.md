# T2 Google Trends Research API acceptance

## Documentation and authorization

The account-specific seven-page *Getting Started Guide* establishes v1beta
discovery, the official Python client, the `getGraph(terms=...)` request, and
the example `getTopQueries(term=...)`. It documents ISO geography restrictions,
paired date restrictions formatted YYYY-MM, and noncommercial use. Results
may be shared in summary form. Raw API data is non-transferable. The guide
explains that a zero may represent no volume or privacy protection.

Google's [public Alpha description](https://developers.google.com/search/apis/trends)
describes consistent scaling across requests, distinct from Explore's
request-relative 0–100 index, and daily, weekly, monthly and yearly
aggregation. It does not map those claims to the observed v1beta fields
for this project. The [support page](https://developers.google.com/search/apis/trends/help)
and [documentation troubleshooting page](https://developers.google.com/search/apis/trends/help/cant-access-docs)
direct Alpha users to the same account that received the invitation, with
Workspace administrator enablement if applicable. The official guide
link returned HTTP 404 in the public check. The owner previously
reported a 404 or access failure while using their invited account. No
account was opened by the task. The active API access remains independently
established by the [preceding authorized records](trends-research-preview.md#authorized-verification-result).
The installed official SDK version is 2.202.0. Its local discovery bundle
contains no Trends v1beta document. No discovery was downloaded for this
inspection.

| Property | Established | Still required for the live product |
| --- | --- | --- |
| Request | Single term and paired month filters plus TR accepted in the earlier HTTP 200 case | Boundaries and guarantee that filtering applies to every returned point |
| Wire fields | Earlier graph records show a single term line with point date and value types | Account-specific full graph schema, scope binding and response field roles |
| Periods | Request uses YYYY-MM. The public Alpha page advertises multiple aggregations | Point date meaning, cadence selection, reference time zone and first/last period rules |
| Measurement | Public Alpha advertises consistent API scaling. Explore has a separate relative index | Account-specific value unit, valid comparisons across requests and missing or suppressed encoding |
| Rights | Noncommercial use, summary sharing, raw transfer prohibited | Exact allowed local summary fields, private visualizations, retention period and permitted publication use |
| Limits | Hissiyat bounds the client to one discovery attempt and one request attempt | Account quota and applicable call pricing |

## Exact live diagnostic and scientific gate

The isolated diagnostic reuses the existing official transport. Its hosted
owner enters the key through a non-echoing local terminal. It is configured
for exactly `getGraph(terms="career", restrictions_geo="TR",
restrictions_startDate="2026-09", restrictions_endDate="2026-10")`
through v1beta. No additional method, term, country or retry is included.
Only a new report in a private directory is accepted. A reservation is
created before the prompt and prevents a repeat from the same launch.
The report is replaced atomically. A reservation without a terminal
report does not establish the number of network attempts.

The new census counts allowlisted field and type occurrences for the root,
line and every point. It checks whether the date tokens are valid, in
strict order and within the requested month labels. It writes no dates,
unrecognized field names, measurement values, credentials, URLs, raw
response or exception text. Token checks describe encoded strings. They
leave period meaning, cadence and actual geography unresolved. HTTP
access, response shape, measurement, display and user acceptance are
separate outcomes. No live measurement or rights profile is enabled
by the diagnostic.

The owner authorized this exact diagnostic. The private report recorded two
HTTPS attempts, one discovery and one `getGraph` returning HTTP 200.
The field census found one `lines` array, one line with `term` (string)
and `points` (array), and 61 points with `date` (string) and `value`
(integer). It found no additional fields at these levels. All 61 date
tokens were valid calendar dates in increasing order within the requested
month labels. The response did not independently attest geography or
define cadence, scale or suppression. Provider access and the observed
wire shape are confirmed for this run. The measurement contract and
display rights remain unverified. The workspace therefore withholds
empirical measurement findings from this response.

## Owner acceptance repair

The guide's usage section permits noncommercial use under Google's API
terms and requires summary form when sharing results. It prohibits
transferring raw data. It supports private research processing for this
purpose and does not require a separate approval for each summary field.
The API scope check now shows the known count of 61 returned point records
for the exact recorded request. It does not contact Google and displays
no provider values, per-point dates, regional claims, or search-interest
measure. The pre-existing redacted count is the sole empirical figure
released by this check. A synthetic response never inherits it.

Hissiyat applies its own implementation and safety limits:

| Hissiyat limit | Basis and effect |
| --- | --- |
| Loopback development only, no default credential or permit, exact single-use owner authorization | Local privacy and scope controls. The guide requires approved account access and terms compliance. It does not require Hissiyat's per-run approval model. |
| One term, Türkiye only for live graph, default web property, no category or topic ID, a 12-completed-month window starting no earlier than January 2000 | The accepted product slice and local validation limits. The guide documents other geographic codes, filters and topic IDs, and its graph example exceeds 12 months. The recorded authorization covers one narrower request. |
| Different simulated scopes for related queries, regions, rankings and comparisons | Hissiyat implements the documented slices whose outputs it can represent. A term-only example establishes a request shape. It does not establish the default geography, period or ranking meaning of the response. |
| Required explicit geography, cadence and status fields, uninterrupted intervals and fixed calendar anchors in the full graph adapter | Local contract choices from the offline fixture. The recorded response has none of those extra fields. An authoritative guarantee can establish a property without an echoed field. A documented gap encoding can support sparse periods. Neither can be replaced by guessing from 61 records. |
| One named measurement, summary-only allowlist, session TTL, row and payload caps, no stored raw API response or model access | Local implementation and minimization controls. The guide requires non-transfer of raw data and summary sharing. It gives no Hissiyat TTL, transport bound, contract name, or AI requirement. |

The provider-confirmed access and response count are separate from the
scientific questions about aggregation, geography and score semantics.
Raw-series visualization or redistribution is outside this workflow.
Derived charts, metrics that depend on unverified field meaning, and
retention beyond the current scope require a documented basis before
they can be enabled. The app continues to offer a separately labeled
simulation and Explore CSV.

When a reviewed graph profile exists, the existing question preflight
and single-use workspace path can render an allowed summary. T2 binds
the browser view to the stored evidence scope and observed summary fact.
The workspace rejects responses with missing, inconsistent or unreviewed
measurement information. Existing session ownership, approved retention
limits, cancellation and raw-point exclusion apply. A failed API run
retains its error and does not start a different source.

## Why port 3085 does not show live results

**Decision.** Display the archived count for the exact recorded request as
response coverage. Do not treat it as a new run or a search-interest
finding. The receipt contains no individual values or dates and cannot
yield a direction, peak, change or aggregated chart. The preceding
single-use approval was for a structural diagnostic and is spent. The
normal browser has no live run to open.

The supplied account guide, pages 5–7, describes the noncommercial and
summary-form restrictions, the `getGraph` call and date/geography request
parameters, and the ambiguity of zero. Its example does not define
`points[].date` or `points[].value`. Google's
[Alpha announcement](https://developers.google.com/search/blog/2025/07/trends-api)
defines Alpha data generally as consistently scaled search interest,
distinct from absolute search counts and the Explore 0–100 scale. It also
describes country/subregion breakdowns and four aggregation choices. It
does not identify the default granularity, period alignment, validity
codes or field binding of this particular discovery-based `v1beta`
response. The all-points T2 receipt only attests string dates, integer
values, increasing dates within the requested month labels, and absence
of extra fields. The authenticated technical guide remains missing from
the evidence set. The public entry still returns 404 without the invited
account. This is a documentation gap, while provider access was confirmed
by HTTP 200. [Google's documentation access instructions](https://developers.google.com/search/apis/trends/help/cant-access-docs).

The account guide permits research results to be shared in summary form
and does not prescribe a second Google approval for each genuine
aggregate. The general [Google APIs Terms, §§2, 4 and 5](https://developers.google.com/terms)
require documented access, confidential credentials, respect for
provider limits and applicable content restrictions. Terms specific to
the API govern any conflict. The defensible local scope is attributed,
derived summary output in transient memory without releasing raw points,
creating a permanent copy, or sending them to external services. A
per-point plot can reproduce the source series and falls outside this
scope. Any account-specific display, attribution or cache requirement
still applies. A localhost bind blocks remote access. It is not proof
of personal identity on a shared machine.

Guard classification uses **Google** for a documented source requirement,
**Science** for a prerequisite of the proposed claim, and **Hissiyat** for
an application policy or implementation limit.

| Gate and point of enforcement | Classification and exact effect |
| --- | --- |
| Approved Google account, documented API access, confidential SDK key, provider limits and usage conditions | **Google.** The exact method and monthly filters reached the provider and returned HTTP 200. Existing access does not populate a local server key or authorize a fresh call in Hissiyat. |
| Development opt-in and loopback, same-origin Next request, matching FastAPI protocol and internal request headers | **Hissiyat.** Product and credential protections. The 3085 frontend and 8065 backend pass them. They do not establish API entitlement and do not identify the owner on a shared machine. |
| `official_access` requires `TrendsProfile.permits_live_summary()` | **Hissiyat.** First hard stop. `LIVE_TRENDS_PROFILE` is `None` and the standard launcher injects none. The function returns `pending_live_acceptance` before key or approval checks. The gate bundles a reviewed schema, a `live_accepted` flag and a positive summary TTL of at most 24 hours. Google has no such profile or TTL setting. |
| `configured_trends_key`, `app.local_workspace` | **Google** requires applicable credentials and confidentiality. **Hissiyat** requires local server configuration and bounds key syntax. The standard launcher explicitly sets the key, permit and summary settings to `None`. The key used in the previous diagnostic was not carried into this process. A separate SDK dependency must be present in any future executing environment. |
| `approved_research`, exact validated request equality and consumption in `start_run` | **Hissiyat.** Only one configured provider grant can arm the application, and it is consumed before outbound work. A browser scope check does not arm it. The T2 diagnostic did not issue a grant to port 3085. Session ownership, a reviewed draft version, confirmation, capacity and deduplication protect the same execution path. |
| `app.trends_preview --workspace` and `HISSIYAT_GOOGLE_TRENDS_SUMMARY_CONTRACT` | **Hissiyat.** The alternate console can supply a key and permit, but calls `create_app(settings)` without a `TrendsProfile`. The environment summary mapping is parsed only by the legacy `/local/research` route. Filling it cannot unlock the current `/local/workspace/runs` route. A future implementation needs one explicit profile injection at the normal owner-run server entry point. |
| `OfficialScope.provider_scope` and `PlannedScope.sdk_request` | **Google** documents paired YYYY-MM and ISO geo restrictions. **Hissiyat** narrows this to a single plain term, topic mode, TR, default property, no category, completed months, 12 months maximum and a floor of January 2000. Those limits are not the Google Alpha retention window or a Google ban on broader queries. |
| `SingleSend`, `allowed_query`, SDK discovery, request and response bounds | **Google** requires documented access and respecting enforced quota. **Hissiyat** selects HTTPS destinations, disables redirected requests and retries, limits discovery/query attempts, request time and payload size, blocks wire logs and rejects invalid JSON or an unavailable method. Provider responses such as 401/403/429 are separate from a local preflight refusal. |
| `graph_line` and local numeric/structure validation | **Science.** A valid series has the requested term, bound observations and valid finite numeric values before statistical use. **Hissiyat** sets one line and an application limit of 2,000 points, restricts numeric range and requires distinct mapping fields. An HTTP 200 alone proves none of the research meanings. |
| `SummaryContract`, `adapt_graph`, `summarize_graph` | **Science.** An interest direction requires comparable, usable measurements and meaningful time ordering. A calendar or regional claim needs evidence for that period or location. Known ambiguous zeros cannot be assigned a literal volume. **Hissiyat** demands echoed geography and cadence, a separate per-point availability status, dense calendar steps and certain anchors, plus the single configured measurement label. These particular fields and a dense sequence are not Google requirements. They are absent in the real response and belong to the existing full-summary adapter. A provider guarantee or documented code/omission can establish semantics without those literal fields. |
| Workspace evidence construction and `ApiResult` projection | **Science.** The method, term, dates, measurement and provenance must agree before the browser shows a finding. **Hissiyat** requires the current rich `search_summary` fact and its exact matches, which include scope, cadence and availability counts. The current result view cannot truthfully represent a smaller finding without a smaller claim contract. Source attribution and the exclusion of raw provider points uphold documented **Google** terms. |
| `related_access` and `project_top_queries` | **Hissiyat** defines a separate term-only permission, profile, TTL, reviewed vocabulary and row cap. No live profile is configured. **Science** requires a verified rank meaning and source scope before presenting provider-derived ranks. **Google's guide** has a term-only request example, which supplies no response field or ordering contract. This method does not block `getGraph`. |

### Smallest path to an actual search-interest finding

Ask Google's Trends API support for the specification applicable to
`v1beta getGraph` on the invited account. The narrow request is to confirm
that `value` ranks the same search-interest measure across usable points
within one returned line, how to exclude missing/private/sentinel values,
and that `date` supplies unambiguous chronological order for the same
requested scope. Ask whether the existing noncommercial summary rule has
any extra account-specific limit on an attributed, owner-only,
memory-only direction and count. Request the scope guarantee only if the
result is to assert returned geography. Exact cadence, daily labels,
interval completeness and cross-request scaling are unnecessary for a
direction explicitly limited to the first and last usable returned
observations. Absolute units, exact scores, dates, raw charts, and
cross-query comparisons are also outside that narrow result.

Once that evidence exists, use a narrow contract that captures the
documented binding and abstains if fewer than two comparable observations
survive. Wire it through the owner-operated local server entry point
with a non-echoing key prompt and a fresh exact-scope approval. Compute
the direction once server-side and send only the direction, usable count
and source/scope labeling. No old approval may be reused. Another
structural call before the documentation answer cannot establish units,
status encoding or usage rights. No authenticated request was sent for
this review.

## Related searches

T2 adds a term-only `getTopQueries` execution branch through the same SDK,
scope review, one-use execution and result history. Its separate reviewed
profile must bind the exact returned seed field, bounded rows, query field
and provider ordering. It must authorize the specific local projection
and retention. A missing profile or approval blocks transport. The
ordinary launcher has no live related-query profile. The graph approval
cannot authorize related searches.

The projection matches returned search strings against a bounded local
vocabulary and emits only curated concept IDs, ranked positions and
counts. It rejects invalid rows and canonical duplicates. Raw query
strings and scores do not enter the browser. An empty match set is
reported as insufficient evidence. The fixture contract's field names
describe only the offline test. It does not assert Google's actual schema,
ranking unit or geography and period semantics. The guide example
specifies only a seed term, so T2 sends no geographic or date restrictions
for this method. Simulations remain separately labeled, and CSV remains
a secondary option for time series.

## Google clarification required

Request the canonical documentation for this invited account and the
definitions of the graph date and value fields, including interval bounds,
geography guarantees, comparability, missing points, and suppression.
Confirm applicable quotas and call pricing. Ask which derived fields,
charts and retention periods are allowed in an access-controlled local
workspace, and which findings may appear in a public thesis. For
`getTopQueries`, request its response schema, ranking rules, supported
date or geography parameters, and limits on displaying derived query
categories. Obtain those answers before requesting a separate live
related-query diagnostic.

## AI acceptance boundary

B0 V2, R1 and R2 remain in place. The new Graph and related-query views
display deterministic, source-grounded findings. The next AI synthesis
needs one verified evidence package per API method with a contract
revision, exact scope, allowed retention, defined unit and denominator,
explicit unknowns, and an allowed set of claims. The methods can be
combined only after their observation populations and dates are shown
to be compatible. A historical explanation also requires an independently
sourced context fact with its own source and timestamp. Correlation and
search interest cannot supply a causal or population claim. Retain V2
clause validation and abstention. Exclude raw observations from model input.
