# B4A local text research

Open Research → Text → Local text collection. B4A uses the existing draft,
owner session, result history, copy, delete and expiry lifecycle. No external
provider, language model or database is needed. Real-data acceptance is open.

This page records the B4A baseline. The
[B4B pilot](civil-text-pilot.md) adds a separately authorized Civil Comments
source, expands the upload limits to 720 KiB and 400 rows, and documents the
additional resource and topic sensitivity checks.

## Corpus decision

| Source | Existing evidence and B4A decision |
| --- | --- |
| Civil Comments/Jigsaw | Documented CC0 1.0, a pinned historical archive, and aggregate findings from bounded pilots. Those pilots used an in-memory archive and text. No approved reusable archive was found in the checked locations. This is the first candidate for a locally available benchmark. |
| Pol.is Biodiversity HiveMind | Attributed CC BY 4.0 statement 92 and reconciled votes. Prior local handling was limited to selected statements and temporary handling. The statement and votes are insufficient for text-corpus analysis. |
| CareerNet v1.1 and Khamis | Historical experiments and aggregate evaluations. CareerNet is documented as CC BY 4.0. Private review records and the prior bounded approvals do not grant new corpus access. Copyright and privacy decisions remain separate. |
| Lemmy, Bluesky, Wikimedia and other provider candidates | Bounded earlier verifications and fictional adapters. Wikimedia used a single-page attributed scope. No reusable local corpus or new acquisition authorization. Rights and scope remain source-specific. |
| Laboratory and B4A fixtures | Fictional records for regression testing. |
| Explore CSV | Relative search interest. A separate measurement family. |

The inventory used the source-policy and ingestion records and checked the
expected file names in the project, artifacts, the local Hissiyat directory
and Downloads. Private research records were left unopened. See
[Civil Comments](civil-policy-comparison.md), [Pol.is](opinion-evidence.md),
[CareerNet](../research/phase_4c/README.md), and [ingestion](controlled-ingestion.md).

For real acceptance, supply an already local, eligible, de-identified English
CSV. Keep a separate decision record identifying source, exact version, licence
and attribution, local processing authority, privacy exclusions and permission
for aggregate-only local display for up to 24 hours. Prefer a bounded English
subset of the pinned Civil Comments release, with archive and subset
fingerprints, documented selection and a privacy review. A sufficiently
varied collection of the researcher's documented original writing is also
eligible. Select a source whose metadata and samples support the question.
Run import, preview, analysis and revisit end to end. New archive acquisition
and real-data evaluation need source-specific approval.

## Intake and privacy

- UTF-8 CSV, optional BOM, up to 192 KiB, 180 rows and 1,800 characters per
  text field. Exact column mapping with flexible order: `text`, `language`
  (`en`, `tr`, `und`), `kind` (`post`, `comment`, `document`) and optional
  `date` (ISO date). Identity and additional columns are rejected. A selected
  date interval is inclusive and excludes undated records.
- The server requires an explicit original-authorship, reviewed CC0 1.0,
  reviewed CC BY 4.0 or fictional policy, a review code and a constrained
  collection reference. Licensed texts require a credential-free HTTPS release
  address. The reference is displayed as text and never fetched. The upload
  records the owner's attestation. It cannot verify rights independently.
  Collections that require tighter retention or further approvals are
  ineligible for this workflow.
- Before execution the owner inspects aggregate coverage from the exact
  uploaded fingerprint. Draft changes invalidate the preview. Execution
  rechecks the bytes and scope. Upload bytes, text and per-document assignments
  are absent from the saved result. The owner session holds metadata,
  fingerprints and aggregates in memory under the existing limits.
- A conservative screen excludes contact cues, long digit runs, markup,
  unsafe controls and known credential shapes. It can miss private material
  or flag valid content. De-identify material before upload. Imported text is
  never sent to a language model or interpreted as markup or instructions.
  Results contain fixed vocabulary labels and aggregates only.

## Measurements and reproducibility

`TEXT-01` reports input metadata, dates and mutually exclusive exclusions.
Eligible records pass the scope, privacy screen and a three-word minimum.
The exact duplicate key uses NFKC, declared-language case folding and
whitespace normalization. The first eligible duplicate is retained. Counts
refer to documents and records, without a unique-person estimate.

`TEXT-02` reports one selected analysis:

- **Recurring terms and phrases.** Count each fixed lexicon label once per
  eligible document and display up to 12 labels with support of at least three
  documents. Repeat with punctuation-insensitive deduplication. Show both
  denominators and hide low-support alternative counts. English and Turkish
  use separate bounded lexicons without stemming, translation or automatic
  language identification.
- **Exploratory topics.** English TF-IDF plus the existing seeded two-group
  NMF (seed 42, up to 500 iterations). Require 12 eligible vocabulary-bearing
  documents and lexical variation. Withhold the partition if either group has
  fewer than three assignments. Show modeled and unassigned counts, repeated
  labels and co-occurrence of the leading two labels with the group size as
  denominator. Repeat after dropping features appearing in only one document
  and report adjusted Rand index on common assignments where defined.
  Co-occurrence is a descriptive check. Agreement does not establish topic
  meaning or generalizability.

MiniLM, AI interpretation, and direct period or group comparisons are
unavailable. Date scope filters one run. Separate runs can differ in sample
composition. The English pilot remains primary. Turkish term counting is a
limited feasibility feature.

## Fictional acceptance and human evaluation

The fixture has 24 rows. English coverage is 15 eligible, four outside scope,
two privacy flags, one empty text, one short text and one duplicate. A stricter
duplicate rule gives 14 documents. Library occurs in 8/15 and 7/14. The topics
split is 8/7; both leading pairs co-occur in every document of their respective
group. The alternative run yields ARI 1.0 on 15 common assignments. This
separated fixture is an engineering control. Turkish `kütüphane erişim`
occurs in 3/3 documents and only two of those documents have dates. A
comments-only topic run abstains with seven eligible documents.

Use the installed Chrome and existing local workspace. Run
`frontend/scripts/verify-research-workspace.mjs` with `HISSIYAT_B4A=1`.
An optional `FRONTEND_PRODUCTION_URL` checks production privacy. With the flag
absent the script runs the existing B2 journey. Only fictional material is
used for B4A screenshots.

For human evaluation, predefine a coverage task, a denominator and duplicate
rule task, and a blind topic-label task using permitted representative examples
reviewed separately. Ask evaluators to distinguish word patterns from feelings
or prevalence. Record scope understanding, label agreement, alternative
descriptions and preprocessing sensitivity separately. Report abstention and
disagreement. No new human evaluation was conducted.
