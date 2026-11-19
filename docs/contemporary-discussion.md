# Contemporary discussion research

In the local topic/event workspace, select **Fictional discussion (Lemmy
format)**. The default scope produces 6 fictional posts and 10 fictional
comments. The controls support either record type or both for the fixture.
Use the local AI interpretation action after the results appear. The live Lemmy
source uses the existing one-page, one-record-type search with its separate
access permit. Real-text analysis remains disabled for that source.

Both sources use the same local-record, public-visibility, flags, identity,
publication-time and deduplication checks. Comments retain their verified parent
post reference. Preparation or retrieval time and UTC publication time have
separate labels. Real public metadata uses instance permalinks. The fixture
shows inert identifiers with a reserved domain in the data contract, and never
links those identifiers to a live post. Geographic attribution stays unknown.

Discussion analysis v2 processes eligible English documents. Fixture language
IDs are defined by the fixture. Live native language IDs require a verified
mapping before they can establish English eligibility. Markup and some contact
markers are filtered, but automated screening cannot establish anonymity or
detect all sensitive material. Browser responses omit source text and topic
keywords for this path. The Qwen request receives selected aggregates, without
source text, the query string, permalinks or participant details. The catalogue
keeps post/comment denominators, publication coverage and expression evidence.
The workspace separates retrieved, eligible and analyzed counts. It labels a
first-person past-action match as wording evidence. Establishing an event or
someone's lived experience requires independent evidence. The results distinguish
computed observations and linked evidence from exploratory AI interpretations.
Automatic checks compare citations, scope and numbers with the evidence package.
Scientific validation requires independent review.

Below 12 analyzed documents, grouping is skipped and AI output is restricted to
sample description. The model receives no topic group data for this discussion
path, even for larger samples. Existing grouping diagnostics can be inspected
as exploratory results. No independent thematic validation was conducted.
Single-page coverage depends on search indexing, dates, language eligibility,
moderation and filtering. It cannot support a population estimate.

## Source-use assessment

- **Retrieval.** Lemmy.World terms cover its API and allow good-faith use of
  provided methods subject to eligibility, privacy and non-disruption rules.
  Earlier separately authorized retrievals succeeded. The v0.19 search contract
  documents page size, sort and result types, with no date or language filter.
  Dates are applied to the returned page. Comment views may include creator
  metadata and a parent post. [Instance terms](https://legal.lemmy.world/tos/),
  [Search contract](https://join-lemmy.org/lemmy-js-client-docs/v0.19/interfaces/Search.html),
  [Comment view](https://join-lemmy.org/lemmy-js-client-docs/v0.19/interfaces/CommentView.html).
- **In-memory NLP and derived summaries.** The published rules do not establish
  a clear authorization for this project's local non-commercial analysis or the
  publication of derived findings. The absence of an express research clause
  leaves the question open. The planned pilot awaits source-specific clarification.
  The instance's API rules, contributor rights over wording, the project's lawful
  basis for handling personal data, and permission for public redistribution all
  need separate review. Suppressing quotes, handles and small identifiable groups
  reduces disclosure. [Instance terms](https://legal.lemmy.world/tos/),
  [Instance privacy notice](https://legal.lemmy.world/privacy-policy/).
- **Excerpts.** Public visibility supplies no verified reuse license for a
  contributor's wording. Excerpts, quotes and user identifiers are outside the
  proposed pilot. Record links would be visible locally only and are excluded
  from any proposed public aggregate export until confirmed.
- **One alternative reviewed.** Hacker News documents public item and comment
  access in its official API. The repository's software license gives no
  independent permission for contributor text and the YC website terms restrict
  extraction and reuse except where authorized. This does not resolve the
  proposed research use, and item-by-item discussion retrieval would not fit the
  one-request topic pilot. [Official Hacker News API](https://github.com/HackerNews/API),
  [YC terms](https://www.ycombinator.com/legal#terms-of-use).

## Bounded real-data acceptance protocol

One unauthenticated `GET` to `https://lemmy.world/api/v3/search` with
`q=linux`, `type_=Comments`, `listing_type=Local`, `sort=New`, `limit=25`.
The local date filter is **2026-11-06 through 2026-11-19 inclusive (UTC)**.
The previous metadata verification returned 25 items, of which four passed
the date and safety screen. This single-page result is an observed count. The
four items were never verified as eligible English texts. Reaching 12 eligible
texts from 25 returned items would require at least 48% to pass all checks.
Treat the proposed request as a feasibility check. Its date window and search
index can yield a different result of unknown size. If the window is changed
before execution, record the new dates and obtain approval for that scope.

1. **Research question.** Among screened public comments returned by `linux`,
   what explicit requests for technical information, guidance or support occur,
   and how many documents contain first-person past-action wording? Use a
   topic scope. The query alone cannot identify an event. Use the comment as the
   unit of analysis. Use parent posts only to verify visibility, safety and thread
   membership. Do not analyze parent post bodies. Measure rules per analyzed
   document, with categories allowed to overlap.
2. **Sampling and safety.** Apply the inclusive date window to each comment's
   UTC publication time. Require local public records, a canonical source link,
   a verified parent, and valid visibility and safety flags. Exclude deleted,
   removed, sensitive or restricted material, uncertain flags, invalid dates,
   unverified English, duplicates by source reference or normalized text, and
   texts that fail local contact, markup or input-limit screens. Stop the text
   analysis if screening cannot manage a serious privacy risk. Search indexing,
   newest-first ranking, moderation and filters restrict coverage. Geography is
   unknown throughout.
3. **Decision rules.** Record retrieved items, eligibility before text screening,
   eligible distinct English texts, exclusions, analyzed documents, observed UTC
   coverage and thread counts. Require at least 12 eligible English comments for
   exploratory grouping. Below 12, describe feasibility and withhold thematic
   interpretation. For wording observations across threads, the proposed pilot
   requires at least three distinct threads with no thread contributing more than
   half the analyzed documents. Otherwise report sample concentration and abstain
   from cross-thread interpretation. These are pilot guardrails, with independent
   review still needed for any thematic claims. If the methods cannot establish
   distinct groups, withhold grouping claims. Report no population rates, causal
   claims, stance, psychological states or trends from this page.
4. **Data handling.** Keep eligible text in memory for local analysis and
   discard it afterward. Drop creator fields; no media, excerpts or external
   model calls. Qwen receives aggregate evidence only. Confirm permission before
   displaying local source links. Keep public reporting to expressly permitted,
   non-identifying aggregate findings. The run uses one request. There is no
   pagination, retry, query expansion, provider switch or full-thread retrieval.
5. **Before and after authorization.** Record the provider's response and the
   source-specific processing basis. Verify the live English language-ID mapping,
   text-use permission gate and release scope before enabling real analysis.
   Get owner approval for the exact one-request scope. On execution, check the
   actual denominators, date scope, sample concentration, evidence references,
   privacy projection and production restrictions. Apply the abstention and
   publication rules to the final output. The fictional acceptance run does not
   verify eligibility, permissions or interpretation quality on real comments.

### Draft provider inquiry

**Subject** Permission for a one-request academic pilot on public Lemmy.World comments

I am developing Hissiyat, a non-commercial Computer Engineering graduation
project at Erciyes University. Would Lemmy.World permit a single unauthenticated
request to `/api/v3/search` for the 25 newest local public comments matching
`linux`, with a local 6–19 November 2026 UTC date filter? May we process eligible
comment text transiently in memory using local NLP and an offline model that
receives aggregate counts only? Raw text, creator fields and media would not
be retained or displayed.
Can we show vetted comment and parent-post links privately within the local
research session? May we use de-identified aggregate counts and methods in a
thesis or presentation without excerpts, links, handles or individual results?
Please let us know any community approvals, data-use conditions, limits or
contributor rights we should account for. We will seek separate permission for
any future excerpt use. The contact channel is listed in the
[Lemmy.World terms](https://legal.lemmy.world/tos/#contact-information-reporting-harmful-content).

This inquiry is a draft. The pilot still needs a verified source-use basis and
explicit owner approval. A later multi-source study should first match topic,
date range, sampling unit and measurement definitions. Search interest and
discussion expressions remain separate evidence families.

## Offline acceptance

The 16-document fixture ran through the existing workspace and local Qwen
without a provider request. The Turkish topic report took about 24 seconds
at 430 px. The English event report took about 13 seconds at 1,365 px. Both
cited 11 matches for reported past-action wording. Earlier English responses
put the match count in the sample overview. The evidence verifier withheld
those responses. The accepted report placed the count in the expression finding.
The one-comment test skips clustering and marks the evidence insufficient.
These checks cover software behavior on fictional records.
