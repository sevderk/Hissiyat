# W3 cross-source research and saved history

Use the local Windows launcher from the repository root.

```powershell
./scripts/start-workspace.ps1 -WithoutModel -PersistentHistory
```

Open the URL printed by the launcher, choose **Research**, and select **Search interest and Wikipedia readership**. Enter a research question, an article title and edition, the original Google Trends Explore link, the CSV, and the shared date range. Verify the resolved article and explicitly confirm the mapping to the exact CSV term. A nearby period can be investigated by copying a completed study into a new draft. Reattach the source file and confirm the mapping again.

For saved history, use the existing loopback PostgreSQL development configuration and explicitly migrate the local development database to `0002_workspace_history`. The launcher does not start Docker or apply migrations. For ordinary Wikimedia or CSV research without PostgreSQL, omit `-PersistentHistory`.

## Measurement

- Wikimedia Analytics validates a canonical article and supplies daily UTC article pageviews for all access methods and the user agent class. An article edition identifies a language, and audience geography is unknown.
- Explore contributes a single geographic series from a user-provided daily CSV. Its values are relative to the original Explore request. The shared window must be within that request and is capped at 90 days. A clipped subset keeps the original scale without normalization.
- Both charts use the same UTC calendar and interactive day control. A date absent from either source is missing for that source. Suppressed values and ambiguous Explore zeros are excluded from calculations. A Wikimedia zero is an observed count when supplied by the provider.
- The direction comparison requires two identical, complete seven-day windows at the start and end of the chosen period. Each change is expressed in the original units. Only pageviews with a positive baseline have a percentage change. Peaks and unusual daily changes are descriptive, and a sustained direction requires three contiguous complete weekly means moving strictly in one direction. These patterns provide no causal or sentiment inference.
- The comparison links to the canonical article, the Analytics scope and the Explore scope. Its SHA-256 fingerprint identifies the local import. The original CSV is required to reproduce the import.

## Saved history

The **Save to local history** action requires explicit consent. Completed public pageview, Explore and combined results are eligible. A versioned snapshot saves the research question, source scope, provenance, bounded normalized chart data and deterministic calculations. It excludes original CSV bytes, restricted Google Trends Research API data, text studies and model output. No public route exposes the store. The loopback proxy uses an HttpOnly SameSite cookie separate from the volatile workspace session. The database stores its digest.

Each browser owner has a limit of 20 results, with a 1 MiB snapshot limit per result. Saving the same result twice preserves its original expiration date. Results expire after 30 days and become inaccessible at expiry. The store prunes expired rows on its next write and permits immediate deletion from the result page. Expired rows may remain physically present while the store is idle. This is a local browser workspace boundary. Keep OS and PostgreSQL access restricted. Losing the cookie prevents reopening that browser's saved results through the application.

When an Explore result is reopened, its deterministic R1 and R2 checks are recomputed from the saved evidence and bounded chart data. Model output and generation actions are excluded from the saved view.

## Live acceptance record

The authorized Turkish-language Wikipedia article **Yapay zekâ** and the Türkiye Explore search term **yapay zeka** had 61 shared usable days in September–October 2026 UTC. The first and last seven-day means were 3,237.43 and 3,091.71 daily Wikipedia pageviews, and 69.14 and 76.86 Explore index points. The changes had different signs. Türkiye applies to the Explore series. Wikipedia audience geography was unknown.

The combined snapshot was still present in PostgreSQL after a FastAPI restart. The same isolated Chrome profile reopened a separate authentic Explore result from saved history after restarting FastAPI, with the record ID and expiration preserved. The combined acceptance result had been saved from an earlier isolated Chrome profile, whose cookie did not survive the interrupted acceptance script. The combined row's persistence was verified at the database layer. A separate Chrome verification confirmed the temporary result and a clear save error with persistence disabled. All eight authorized Wikimedia requests were used during the initial combined, independent-article and article-comparison flows.

## AI upgrade candidate

The previous Qwen3-1.7B evaluation selected the expected focus in 8 of 12 cases. The deterministic baseline and the structural validation check each scored 11 of 12. A rejected candidate used an unsupported pair and the model missed important coverage and zero-baseline caveats. Keep the time-series model gate disabled.

The workstation has a Ryzen 7 5800H, about 15.4 GiB system RAM, and a GeForce RTX 3060 Laptop GPU with 6 GiB VRAM. The installed Qwen3-1.7B Q8_0 weights occupy about 1.83 GB. A next candidate is [Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF), Q4_K_M, on loopback llama.cpp. Allow roughly 2.5 GB for weights, 4 GB free disk, 3–5 GiB VRAM and 8 GiB available system RAM for a single worker with a 4,096-token context. These are planning estimates. Measure latency and peak memory with partial GPU offload or CPU fallback. No new model is required for W3.

Evaluate a frozen bilingual holdout of at least 36 scenarios, including misaligned periods, missing and suppressed observations, ambiguous zeros, zero baselines, trend reversals, dissimilar measurement scales, geography traps, prompt injection and insufficient evidence. Give the model an allowlisted evidence packet. Require typed evidence IDs, source, unit, window and claim role. Recompute every quantitative claim before presentation. Blind-score usefulness of the cross-source synthesis and whether the follow-up question identifies a testable next step. Require zero displayed hallucinated causes, events or unsupported numerical, geographic or measurement claims. Require at least 90% correct handling of uncertainty and a higher blind usefulness score than the unchanged deterministic baseline. Report validation rejections, abstentions, latency and peak memory separately before considering enablement.
