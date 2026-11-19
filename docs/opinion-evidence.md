# Opinion evidence and YouTube readiness

## Pol.is biodiversity pilot

Scoop and the Public Engagement Projects team (PEP) facilitated the 2019
Biodiversity HiveMind for New Zealand's biodiversity strategy consultation. The
facilitators report that it ran 5 August–22 September 2019 in New Zealand. The
workspace uses a UTC envelope of 4 August–22 September for statement timestamps.
Consultation geography is context only. Respondent and author geography stays
unknown. The published report links statements 91 and 92 to discussion of pest
control. The pilot restricts display and analysis to those two IDs, and checks
the literal phrase `pest control`, publication dates, moderation and basic text
safety. The report includes seed and demographic statements. Those statements
and their votes are outside the pilot. The approved Phase 10D run verified both
selected statements against the CSV eligibility checks. [Facilitators' report](https://img.scoop.co.nz/media/pdfs/1911/Biodiversity_HiveMind_Final_Report_Scoop.pdf)

The Computational Democracy Project publishes the conversation export under
CC BY 4.0. Attribute Scoop and PEP, the **Biodiversity HiveMind** conversation,
and the Computational Democracy Project as the publisher and sublicensor. Credit
Polis as the collection software and link the requested case study, pinned export
and license. Mark selection, safety filtering and recalculated vote counts as
changes. Privacy and other rights still apply. [Publisher's license](https://github.com/compdemocracy/openData/blob/3be5785c3f5975d31f4578ee8bbf4426d45b7bf2/README.md#licensing), [Pinned conversation](https://github.com/compdemocracy/openData/tree/3be5785c3f5975d31f4578ee8bbf4426d45b7bf2/scoop-hivemind.biodiversity), [Case study](https://compdemocracy.org/case-studies/2019-scoop-hivemind-biodiversity), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### Bounded retrieval for acceptance

One retrieval operation consists of two HTTPS GETs for the following named
files at revision `3be5785c3f5975d31f4578ee8bbf4426d45b7bf2`. The publisher's
Git tree supplies these sizes and blob identities. Combined size is 265,604
bytes (about 259 KiB). Retrieve each once, without credentials, retries or
following to a different host. Do not fetch the complete repository, the stats
history, summary or raw `votes.csv`.

| File | Bytes | Git blob | Fields used |
| --- | ---: | --- | --- |
| `comments.csv` | 52,444 | `09f8d0fed073c8957e05a3be43a9ef657d39dec5` | Statement ID, original timestamp, moderation, text, agreement and disagreement totals |
| `participants-votes.csv` | 213,160 | `b6345c91a8a8418617f98211492ef307aa090296` | Conversation-local participant ID for deduplication and vote cells for selected statement IDs |

Authorized local operation uses `HISSIYAT_LOCAL_POLIS_DIRECTORY` on the backend
with these verified files in an owner-restricted, unsynchronized location outside
Git. Keep the service on loopback, use the existing same-origin research route
in development, and remove the files after acceptance. Inputs are read whole
within fixed byte and row limits. Participant and author identifiers, demographic
and group columns and individual vote rows are never projected, persisted by
the app or sent to Qwen. The selected screened statement text may be displayed
as plain text on the local results page only. Phase 10D verified the selected
rows and file dialect. The automatic content screen can miss names or risks.

### Interpretation contract

Join statement IDs to their exact matrix columns. In the **participant export**,
`1` is agree, `-1` disagree, `0` pass and blank means no response. Raw vote files
and the vote API have a different sign convention. Show counts only if both
directional totals reconcile with the statement table and the statement has at
least five responses. An ambiguous code, missing column or mismatch withholds the
affected statement's counts. The distinct respondent denominator counts each
participant once across statements with published counts. Each statement has
its own denominator. [Export specification](https://github.com/pol-is/polis-documentation/blob/master/data/Export.md#participants-votes), [Upstream vote-sign discussion](https://github.com/compdemocracy/polis/issues/2554)

The report supplies exact aggregates and evidence IDs. The local model chooses
from bounded, checked Turkish or English wording for vote direction and sample
limitations. It receives no statement text, author data or participant-level
records. The backend independently verifies every chosen sentence against the
cited fact. If there are no verified statements with enough responses, it
abstains. Responses measure what those voters selected for that statement. They
cannot establish its author's stance, current opinion, demographics, causal
effects or general population prevalence. Pol.is opinion groups are excluded.
The workspace supports both topic and event scopes against the same bounded
archive. Dates apply to statement publication, since the participant matrix has
no timestamp for each vote.

### Authorized acceptance

The one approved retrieval matched both Git blob identities. The real export
passed schema validation. From 316 statement rows, two met the pilot criteria.
Both statements were published on 12 August 2019 UTC. The Turkish local browser
and Qwen checks confirmed that only statement 92 supported an interpretation.
The bilingual fictional checks covered abstention. The temporary CSVs were
removed at the end of the run. This comparison uses the saved aggregate checks
from Phase 10D and the facilitator's published report.

| Statement | Statement table | Participant export | Decision |
| --- | --- | --- | --- |
| 91 | 67 agree, 94 disagree | 66 agree, 94 disagree, 101 pass. 261 recorded responses. | Withhold its vote distribution. |
| 92 | 224 agree, 54 disagree | 224 agree, 54 disagree, 37 pass. 315 recorded responses. | Report the reconciled counts as historical vote evidence. |

For 91, the join found the exact statement-ID column with no unknown vote
codes. Reversing the vote sign would swap the agree and disagree counts and
cannot explain a one-vote gap with unchanged disagreement. The content, date
and moderation checks select whole statements and do not filter individual
recorded votes in the selected matrix column. Blank cells are unrecorded
responses, so converting them to pass or agree would change the measurement.

The facilitator's report also shows 261 responses for 91 in a displayed
two-group comparison. Its whole percentages and group-level view cannot
reconcile the two export tables. Different export snapshots or voter-inclusion
rules could produce a discrepancy. The retained provenance contains no
row-level link or generation metadata establishing either explanation.
Statement 91 remains excluded from vote interpretation. Statement 92 measures
only the historical participants' recorded responses in this consultation. It
supports no author stance, demographic, current-opinion or population claim.
[Facilitators' report](https://img.scoop.co.nz/media/pdfs/1911/Biodiversity_HiveMind_Final_Report_Scoop.pdf), [Export specification](https://github.com/pol-is/polis-documentation/blob/master/data/Export.md#participants-votes)

## YouTube approval checklist

Use the [Phase 10E application packet](youtube-approval.md) for the current form
fields, evidence requirements, English answers and remaining owner inputs.

1. In an owner-approved Google Cloud project, enable YouTube Data API v3 and
   create a restricted backend key for API calls limited to public video data.
   Public reads can use an API key without viewer OAuth; private data or
   owner-only moderation fields require appropriate OAuth. The Google Trends
   Research API activation has no bearing on this setup. [Authentication](https://developers.google.com/youtube/data/guides/authentication)
2. Start with one known public video. Future scoped discovery can use
   `search.list` with `part=snippet`, `type=video`, a fixed `q`, and video
   publication bounds. `regionCode` governs result availability. It supplies
   no participant location. Retrieve public video comment threads with
   `commentThreads.list(part=snippet,replies,videoId=…,textFormat=plainText)`.
   Embedded replies may be incomplete. `comments.list(part=snippet,parentId=…,
   textFormat=plainText)` retrieves replies for a specific top-level comment.
   Filter commentary dates locally by `publishedAt`. Disabled comments can
   return HTTP 403. YouTube Community post comments are in a separate pilot.
   [Video search](https://developers.google.com/youtube/data/reference/rest/v3/search/list), [Comment threads](https://developers.google.com/youtube/data/reference/rest/v3/commentThreads/list), [Replies](https://developers.google.com/youtube/data/reference/rest/v3/comments/list)
3. Current official defaults are 100 `search.list` calls per day in a separate
   bucket and 10,000 daily shared units for ordinary endpoints. Each comment
   thread or reply page costs one shared unit. Each additional page costs a new
   call and invalid requests still consume quota. Verify the project's actual
   quotas before requesting any expansion. For a proposed first pilot with a
   known video, one thread page and up to two reply pages would consume at most
   three units, with no search or retries. [Quota calculator](https://developers.google.com/youtube/data/determine_quota_cost)
4. For sentiment, stance-like metrics, categorization or Qwen summaries derived
   from YouTube API data, first use the official Audit and Quota Extension form,
   select **Section 5 → Analytics & Reporting**, and request the derived-metrics
   amendment. The form asks for acknowledgment and YouTube determines whether
   the described use case qualifies. Include API project number, users, exact
   methods, daily volume, local dashboard screenshots, privacy-policy and
   deletion handling. Obtain scope-specific acceptance before analysis, and
   state whether public dissemination is requested. Non-commercial study or
   project activation alone gives no derived-metrics authorization. Label derived
   metrics as independently computed. Do not profile users, infer protected
   traits or link personas across sources. [Derived-metrics policy](https://developers.google.com/youtube/terms/derived-metrics-policy), [Developer policy guide](https://developers.google.com/youtube/terms/developer-policies-guide), [Official form](https://support.google.com/youtube/contact/yt_api_form)
5. Proposed raw comment retention is in-memory for the local run. The default
   limited storage rule for non-authorized data is delete or refresh within 30
   calendar days. The accepted amendment can permit applicable statistics and
   derived metrics to be kept for up to 36 months. Comment text remains subject
   to the base rule. Record deletion and refresh procedures and preserve YouTube
   source attribution. Section III.E.4.g requires deletion as soon as possible
   and within seven calendar days for a user's deletion request. Ask which
   private linked excerpts, thesis aggregates and future
   public dashboard views the approved scope permits. A permalink does not
   license reproduction of contributor text. No public display is planned in
   this phase. [Developer policies, section III.E.4](https://developers.google.com/youtube/terms/developer-policies), [Storage amendment](https://developers.google.com/youtube/terms/derived-metrics-policy#data_storage)

The YouTube Researcher Program is a separate application for eligible academic
researchers seeking scaled access. Its current country list omits Türkiye, and
its terms require public availability of findings. Ask YouTube about eligibility
before relying on that route. The bounded pilot follows the Data API developer
audit and amendment path. [Researcher Program scope and countries](https://research.youtube/how-it-works/), [Program conditions](https://research.youtube/policies/)

### Draft project description for the official form

Hissiyat is a non-commercial undergraduate Computer Engineering research
prototype at Erciyes University. The proposed pilot serves a student researcher
and academic supervisor on a local computer. We request approval to analyze a
small, explicitly bounded set of public video comments and replies from the
YouTube Data API v3. We would compute document-level aggregate expression and
sentiment observations and optionally explain those aggregates with a local
language model. The model would never receive comment text or author data.
Public video discovery, if approved, would be limited to explicit topic and
publication scopes. We would discard comment text after the local run and avoid
author profiles, sensitive-trait inference, cross-site identity linkage and
population claims. Please confirm the scope for local analysis, derived metric
retention, links and excerpts, and whether thesis or presentation aggregates
may be shared. Any public-facing version would be reviewed for its own scope.

The offline adapter accepts a bounded, fictional video-thread page and optional
fictional reply pages. It preserves video and parent context, UTC publication
time and an inert permalink shape, removes unsafe or invalid entries, drops
creator metadata and returns unknown geography and language. YouTube comment
resources provide no documented per-comment language field. The adapter has
no HTTP transport, credentials, workspace route, NLP or model integration.
Lemmy.World's acknowledgment does not resolve the pending academic-use request.
