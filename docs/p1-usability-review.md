# P1 usability review

## What first-time visitors encountered before the changes

The baseline was walked in desktop and mobile Chrome with the local application, the published Pol.is case, and fictional files for text and Explore upload. The approved B4B run provided the prior real-text acceptance record. No provider was contacted for this review.

| Task | Observed friction |
| --- | --- |
| Start from home | The voting chart took most of the first mobile screen. The three routes below it omitted a direct way to study one's own texts. Fictional experiments had the same prominence as work with available evidence. |
| Choose a question and source | The text question described a historical case while its sources also offered analysis of a user's own file. Selecting a question repeated the chooser before presenting its sources. CSV and the unavailable official API competed for attention. |
| Understand Pol.is | The case description, opening paragraph and chart repeated vote figures and historical context. The essential limit on what the sample represents competed with method and AI content. |
| Study local text | The first fields asked for rights and review identifiers before showing the question and the file requirements. The real Civil pilot appeared inside the rights selector, where its code was hard to discover or obtain. A completed result led with vocabulary and model accounting. The exploratory English mobile run also reported horizontal overflow during navigation. |
| Read a Trends result | The answer listed first, last, peak and trough together. Coverage, a detailed data table, responsiveness to time-window choice, evidence and optional AI each occupied separate sections. On mobile it took several scrolls to see what to do next. |

P1 prioritizes the research question, available evidence, a direct answer with a chart or short list, a visible interpretation limit and a practical next action. Detailed numbers and provenance remain available through a common disclosure.

## Reopening the authorized Civil Comments result

Use the existing local launcher with `-CivilEvidencePath` pointing to the existing
`civil-b4b-aggregate-evidence.json` outside the checkout. The path stays on the
server. The local workspace checks the original B4B acceptance record's exact
size and SHA-256, then makes its selected aggregate evidence available on Home,
under Text research, and under Results. The saved study is a read-only view
of the earlier run. Any new acquisition requires separate approval. Production
and requests outside the established local-workspace boundary cannot open it.

The text workspace also links to the existing one-use-code flow for a separately
authorized in-memory sample. Selecting that flow does not launch an acquisition
or grant access to the sample. It keeps the original owner-session claim and
privacy controls.

## Files changed in P1

- Entry, sources and result routes in `frontend/src/app/[locale]/` include
  `page.tsx`, `research/page.tsx`, `research/civil-pilot/page.tsx`,
  `results/page.tsx`, `cases/[caseId]/page.tsx`, `catalog/page.tsx` and
  `catalog/[sourceId]/page.tsx`.
- The result and form components in `frontend/src/components/` include
  `product-cases.tsx`, `research-result-layout.tsx`, `research-robustness.tsx`,
  `research-workspace-form.tsx`, `research-workspace-results.tsx`, `result-lead.tsx`,
  `text-study.tsx`, `topic-research.tsx` and `trends-csv-results.tsx`.
  Shared layout rules are in `frontend/src/app/globals.css`.
- Local saved-result loading and navigation use `frontend/src/lib/civil-archive-server.ts`,
  `frontend/src/lib/research-catalog.ts` and `scripts/start-workspace.ps1`.
- Copy changes cover `frontend/messages/{en,tr}.json`,
  `frontend/messages/research-{en,tr}.json` and
  `frontend/messages/text-study-{en,tr}.json`.
- Verification uses `frontend/scripts/civil-archive.test.mjs`,
  `frontend/scripts/research-catalog.test.mjs`,
  `frontend/scripts/verify-local-ai.mjs`,
  `frontend/scripts/verify-research-entry.mjs`,
  `frontend/scripts/verify-research-insights.mjs` and
  `frontend/scripts/verify-research-workspace.mjs`, plus
  `frontend/scripts/verify-routes.mjs`. This document records the
  baseline review and owner launch procedure.
