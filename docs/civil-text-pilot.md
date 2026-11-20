# B4B historical Civil Comments pilot

## Source and rights

The [TensorFlow Datasets catalog](https://www.tensorflow.org/datasets/catalog/civil_comments)
and [Google dataset card](https://huggingface.co/datasets/google/civil_comments/blob/main/README.md)
identify the underlying public Civil Comments text and the Jigsaw dataset as
CC0. Comments date from 2015–2017 and came from voluntary participation on
approximately 50 English-language news sites. The original archive included
comment text, dates, article and publication metadata and civility labels,
without user IDs. Jigsaw added crowd labels, including toxicity fractions and
identity mentions. These scores are fractions of raters, with differences in
participation and judgment. They are not verified facts about a writer.

The current TFDS default is 1.2.4. Its package is 427.41 MiB and includes
additional context fields. The Google Hugging Face default exposes text and
basic labels, with insufficient publication and date metadata for this pilot
as documented there. B4B uses the smaller Jigsaw expanded public-leaderboard
test split, mirrored at revision `9beb047ad342ac2c3ac209d2d74e0b7c833fe294`.
This is the exact 97,320-row split used in the earlier
[recorded Hissiyat pilots](civil-policy-comparison.md), with article and
publication IDs and timestamps. The mirror is a distribution endpoint for
those pinned bytes. Neither TFDS's builder version nor the mirror revision
describes the original all-comments archive.

The artifact is `data/test_public_expanded.csv.gz`, 16,425,656 bytes, SHA-256
`a5a8fba390af3f17639b1bcef9b1c1b38373d3e45728f7eb814bfe5f3ea1c3d2`.
A separately approved credential-free HTTPS retrieval runs from
`app.local_civil_pilot`. It has a strict byte limit and uses the existing
pinned URL and limited delivery redirect. The backend verifies the digest
and the parser checks the exact row count and required fields. No retry or
broader download forms part of the authorization.

[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) permits use
of the covered material in copyright terms. Privacy, accessibility and
local display choices are separate. B4B confines handling to a local
screened sample and aggregate evidence. It makes no legal or ethical
determination about reidentification through public copies of the archive.
No original comments, thread excerpts, identities, labels about individuals
or row-level assignments leave the processor.

## Predefined sample and scope

1. Scan the fixed archive with no topic, outcome or vocabulary filter. Require
   a valid 2015–2017 UTC timestamp and valid article, publication and source
   record identifiers. These IDs are used only inside the processor.
2. Normalize compatibility characters and whitespace. Require at least three
   words and at most 1,800 characters. Exclude personal contact cues, markup,
   controls and known credential shapes. Require at least two distinct English
   function words, approved moderation, a positive toxicity rater count,
   toxicity below 0.2 and zero on the six configured safety labels (sexual
   explicitness, obscenity, threat, severe toxicity, insult and identity
   attack). Missing or invalid label values fail closed. The filters may miss
   identifiers or harmful content and can also exclude safe or multilingual
   writing. No human reviewed these labels for this pilot.
3. Deduplicate normalized text and repeated source record IDs across eligible
   rows. Rank by SHA-256 of seed `20261120` and the hash of the source record
   ID. Keep the best 2,880 candidates in a fixed heap. In rank order select up
   to 360, enforcing two per article and 36 per publication. Reject equal
   token sequences and, for sufficiently long records, trigram Jaccard
   similarity of at least 0.90 among selected candidates. Report exact
   duplicates at archive scope and near-duplicate skips at selection scope
   separately. The retained sample contains only local CSV text, English
   metadata, comment type and the UTC day. No original CSV or sample is
   written to disk.
4. Preserve archive and sample SHA-256, date bounds, aggregate exclusions, seed,
   diversity coverage and year counts as provenance. An owner-only one-use
   code binds the sample held in server memory to a local browser session.
   Raw bytes do not enter the browser. The normal workspace has no corpus
   registered by default. End the dedicated process when verification is
   finished.

Selection is conditioned on this competition split, publication participation,
valid metadata and the screening rules. The caps reduce dominance but do not
make selection proportional or representative. English is a screened assumption.
No geography, article topic reconstruction or unique-person count is inferred.
Year counts are coverage checks. Compare temporal change only in a later design
with sufficiently large per-period eligible samples and comparable publication
mix. Review at least 60 records per year as an initial coverage threshold.
Compare publication proportions for 2016 and 2017 with total variation
distance (0 is identical, 1 is disjoint) using internal counters. A distance
above 0.20 is a predeclared reason to withhold even a simple year contrast.
Small distance is a coverage check and leaves article and selection effects
unresolved. The date-scoped B4B view describes its own subset.

## Analysis and engineering controls

Preserve B4A's bounded English lexicon and explicit denominator. Compare exact
and punctuation-insensitive deduplication. For NMF, compare the same documents
and two groups across the default initialization, the singleton-feature
exclusion, and random initializations at seeds 17 and 101. Report ARI only with
its common-assignment denominator, label support, small-group abstention and
iteration limits. A top-label pair count is descriptive and covers only those
labels in that group. Evaluate interpretability separately from partition
agreement. No real-text AI interpretation is enabled.

Upload limits are 720 KiB and 400 rows, with the existing 1,800-character field
cap. Requests remain bounded before CSV decoding. Preview and fitting share one
CPU slot. Each has a 15-second result deadline. If a worker returns late or
cancellation occurs, it keeps the slot until it actually exits and the result
is discarded. A 400-row synthetic stress case (724,819 bytes) took 0.239 s to
prepare and 2.806 s to analyze in the measured cold Python run, with peak
working set 162.5 MiB. These are host observations, not a production capacity
guarantee.

## Browser acceptance and evidence record

The normal local text form includes **Prepared Civil Comments pilot**.
The ordinary application can show the entry but does not acquire data or
register the source. With a separate exact-scope approval, the operator can
start `python -m app.local_civil_pilot --authorized-retrieval --port <port>`
from the backend environment, supplying a private randomly generated
48-character hexadecimal code at the hidden prompt. Configure the loopback
frontend to that backend port. Keep the code out of scripts, logs and Git.
The single launch makes one acquisition attempt. Stop the local process at
the end of the authorized use. A new acquisition needs separate approval.

In the approved study, Chrome uses the actual local source, displays the safe
provenance and executes the same text analysis routes used by B4A. Compare two
separate term runs with identical scopes, inspect the topic result across
initializations, and select a narrow low-coverage date scope to check
abstention. Verify keyboard disclosure, locale switching, reload, history and
production denial. Keep the aggregate acceptance record outside Git alongside
its archive and sample hashes. The record contains no claim code, archive,
raw membership list or per-document assignment.
