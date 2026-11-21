# Product recovery verification

Open the local research workspace with `./scripts/start-workspace.ps1 -WithoutModel -PersistentHistory`. The launcher prints `http://127.0.0.1:3086/tr`, reuses a compatible pair and reports history availability. `-RestartBackend` reloads the verified FastAPI process while preserving the running frontend and the browser's history identity.

## Source validation

The research question is independent of the Explore search term and the Wikipedia article title. Cross-source runs require an explicit confirmation of the resolved article and exact CSV term. The form displays the actual CSV dates before a provider request. The suggested shared interval accounts for the export, Wikimedia's publication cutoff and the 90-day study limit. A selected interval outside actual CSV coverage is rejected before fetching pageviews. Provider gaps are preserved and excluded from calculations.

The owner exports used a two-column `Time` header. These files contain the exact term and measurement timestamps. The country and 0–100 Explore measurement are confirmed by the owner when the file omits those fields. The workspace stores the provenance distinction, labels a reconstructed Explore reference, and keeps such runs on the deterministic analysis path. The reference reproduces the recorded date envelope and term. For a relative or intraday export, the file remains the record of the precise timestamps. The application makes no request to verify the link. Subdaily exports with regular UTC timestamps can be analyzed as Explore-only studies.

CSV parsing errors use separate codes for malformed input, term, geography, link encoding, date scope and unavailable observations. The Explore link builder encodes the raw NFC term once. Wikipedia identity and availability errors are scoped to Wikimedia. The official Trends Research API retains its own execution gate.

## Acceptance matrix

| Case | Browser observation |
|---|---|
| A | `yapay zeka` + `Yapay zekâ` used 49 aligned days, October 1–November 18, 2026 UTC. Both first-to-last seven-day means increased. |
| B | The three-character question and file term `maç` ran against the explicitly confirmed `Futbol` article. 49 aligned days, different directions. |
| C | A double-encoded link was rejected locally. The file-derived link encoded `türkiye` once, and the resolved article `Türkiye` ran over 49 aligned days. Both window means increased. |
| D | The requested `Rüzgâr enerjisi` redirected to `Rüzgâr gücü`. Its October 2025 comparison with `Güneş enerjisi` used 31 days per article. |
| E | The `fenerbahçe` file retained 91 UTC observations spaced 16 minutes apart, from November 20 at 17:20 to November 21 at 17:20. The standalone chart used the original timestamps with no daily resampling. |
| F | The combined result from A was saved, FastAPI restarted on the same port, and the same Chrome profile reopened and refreshed the result through English history. The result, scope, record identifier and expiry matched exactly. |
| G | Malformed input, dates beyond actual file coverage, term mismatch and geography mismatch were rejected locally. Regression tests cover ambiguous article resolution, unreachable Wikimedia and unavailable saved history. |
| H | Method switching retained the chosen question, dates and loaded file. Locale switching and refresh retained the shared question and dates. The CSV file and its approval are held in memory and must be reattached after refresh. |

The live browser cases used the ten authorized Wikimedia requests. CSV contents stayed on the local machine. No new Google Trends Research API request, download, model generation or deployment was performed.
