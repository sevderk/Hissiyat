# Draft for Google Trends Research API support

Subject — Technical and usage clarification for an active Google Trends Research API Alpha account

Hello Google Trends Research API Support,

I am developing Hissiyat, a noncommercial undergraduate research project at Erciyes University. Our Alpha access is active. In two authorized `v1beta getGraph` runs, `terms="career"` returned HTTP 200 with 275 points. A later browser-initiated run with `restrictions_geo="TR"`, `restrictions_startDate="2026-09"` and `restrictions_endDate="2026-10"` returned HTTP 200 with 61 points. Our sanitized record shows the `lines[].term` and `lines[].points[].date` / `value` structure. We retained no raw series and are withholding numeric findings pending clarification.

We have the seven-page *Google Trends API – Getting Started Guide*. Our invited account previously received an access error for the linked developer guide. Could you share the canonical technical documentation applicable to this account and confirm the following?

1. What response schema, field names and example payload apply to `v1beta getGraph`? Does `restrictions_geo="TR"` guarantee the returned series is for Türkiye when geography is absent from the payload? Is there a field or other documented way to verify the returned scope?
2. Are the requested start and end months inclusive? What does each point’s `date` mean, which calendar or time zone applies, how is time resolution selected or reported, and how should partial boundary periods be handled?
3. What does `value` measure? How is its scale defined, and when may values be compared within one series, across requests, or across countries? How are reported zero, missing or skipped points, and privacy-suppressed observations distinguished?
4. Which rate limits, project quotas, history limits, and request or response bounds apply to this account?
5. Which derived summaries or visualizations may an authorized researcher view in an owner-only localhost application? Are observed period counts, coverage dates, an extrema period without its value, endpoint direction, and aggregate charts acceptable? Would a per-period local chart be treated differently?

The supplied guide limits use to noncommercial purposes, prohibits raw-data transfer, and calls for sharing results in summary form. Could you separately confirm:

- Whether transient server-memory processing is permitted, what counts as raw-data transfer, and whether any raw-data retention is permitted.
- Whether an access-controlled local derived summary may be retained, for how long, and under what conditions.
- Which aggregated findings, charts, and attribution may appear in a publicly available thesis or defense.
- Whether a public-facing application may show approved static summaries or perform user-initiated API-backed research, and whether either would require separate approval.

Thank you for helping us keep the research outputs accurate and within the applicable terms.

Best regards,  
Hissiyat project owner
