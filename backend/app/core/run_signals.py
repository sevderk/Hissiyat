"""Backfill anomaly / divergence / peak-lag signals on runs created before M2.

Older in-memory runs and saved PostgreSQL snapshots (format 1) were stored before
the anomaly detector existed, so their ``analysis`` / ``result.data`` objects lack
the ``anomalies`` field. The UI then rendered "no anomalies" even for obvious spikes.
This module deterministically recomputes the signals from the stored normalized
points on load, using exactly the same labels as the live computation paths.
"""

from app.core.cross_study import EXPLORE, TRENDS_API
from app.core.series_analysis import analyze_cross_study, analyze_series

SIGNAL_KEYS = ("anomalies", "divergences", "peak_lag")


def _needs_backfill(container) -> bool:
    return isinstance(container, dict) and any(key not in container for key in SIGNAL_KEYS)


def _series_inputs(run: dict):
    """Return (lines, unit, cadence, labels) for analysis-based run kinds, or None."""
    result = run.get("result") or {}
    kind = result.get("kind")
    data = result.get("data") or {}
    scope = run.get("scope") or {}
    if kind == "wiki_pageviews":
        return [data.get("points") or []], "pageviews", "daily", [data.get("title") or scope.get("title") or ""]
    if kind == "wiki_comparison":
        articles = data.get("articles") or []
        return ([a.get("points") or [] for a in articles], "pageviews", "daily",
                [a.get("title") or "" for a in articles])
    if kind == "trends" and isinstance(data.get("series"), list):
        series = data["series"]
        return ([s.get("points") or [] for s in series], TRENDS_API, data.get("cadence") or "daily",
                [s.get("term") or "" for s in series])
    if kind == "explore" and isinstance(data.get("series"), list):
        series = data["series"]
        term = scope.get("term") or data.get("term") or ""
        labels = [f"{term} ({s.get('region', '')})" if len(series) > 1 else term for s in series]
        return [s.get("points") or [] for s in series], EXPLORE, data.get("interval") or "daily", labels
    return None


def ensure_series_signals(run: dict | None) -> dict | None:
    """Return the run with anomalies/divergences/peak_lag present (copying containers it changes)."""
    if not isinstance(run, dict) or run.get("status") != "completed":
        return run
    result = run.get("result")
    if not isinstance(result, dict):
        return run
    kind = result.get("kind")
    data = result.get("data")
    try:
        if kind == "unified_360" and _needs_backfill(data):
            wiki = data.get("wiki") if isinstance(data.get("wiki"), dict) else None
            trends = data.get("trends") if isinstance(data.get("trends"), dict) else None
            if wiki and trends:
                signals = analyze_cross_study(
                    wiki.get("points") or [], f"Wikipedia: {wiki.get('title') or 'Article'}",
                    trends.get("points") or [], TRENDS_API, f"Google Trends: {trends.get('term') or ''}",
                )
            elif wiki:
                computed = analyze_series([wiki.get("points") or []], "pageviews", "daily",
                                          labels=[f"Wikipedia: {wiki.get('title') or 'Article'}"])
                signals = {key: computed[key] for key in SIGNAL_KEYS}
            elif trends:
                computed = analyze_series([trends.get("points") or []], TRENDS_API, trends.get("cadence") or "daily",
                                          labels=[f"Google Trends: {trends.get('term') or ''}"])
                signals = {key: computed[key] for key in SIGNAL_KEYS}
            else:
                signals = {"anomalies": [], "divergences": [], "peak_lag": None}
            return {**run, "result": {**result, "data": {**data, **signals}}}
        if kind in ("wiki_explore", "wiki_trends") and _needs_backfill(data):
            wiki = data.get("wiki") or {}
            if kind == "wiki_explore":
                signals = analyze_cross_study(wiki.get("points") or [], wiki.get("title") or "Wikipedia",
                                              data.get("explore") or [], EXPLORE, "Google Trends Explore")
            else:
                trends = data.get("trends") or {}
                signals = analyze_cross_study(
                    wiki.get("points") or [], f"Wikipedia: {wiki.get('title') or 'Article'}",
                    trends.get("points") or [], TRENDS_API, f"Google Trends: {trends.get('term') or ''}",
                )
            return {**run, "result": {**result, "data": {**data, **signals}}}
        inputs = _series_inputs(run)
        if inputs is None:
            return run
        analysis = run.get("analysis")
        if isinstance(analysis, dict) and not _needs_backfill(analysis):
            return run
        lines, unit, cadence, labels = inputs
        if not lines or not any(lines):
            return run
        computed = analyze_series(lines, unit, cadence, labels=labels)
        if isinstance(analysis, dict):
            merged = {**analysis, **{key: computed[key] for key in SIGNAL_KEYS}}
        else:
            merged = computed
        return {**run, "analysis": merged}
    except (KeyError, TypeError, ValueError, AttributeError):
        # Malformed legacy snapshots keep rendering exactly as before.
        return run
