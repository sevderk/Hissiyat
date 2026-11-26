"""Compare within-source changes on an explicit, shared daily UTC calendar."""

from math import isclose

from app.core.research import ResearchError
from app.core.series_analysis import analyze_cross_study, describe, usable

WIKI = "pageviews"
EXPLORE = "explore_index_points"
TRENDS_API = "trends_api_index"


def cross_csv(scope, csv):
    result, evidence = csv.result_for(scope.explore)
    data = result["data"]
    if data["interval"] != "daily":
        raise ResearchError("cross_daily_required", 422)
    points = data["series"][0]["points"]
    if scope.wiki.start < points[0]["date"] or scope.wiki.end > points[-1]["date"]:
        raise ResearchError("cross_csv_dates", 422)
    if not any(scope.wiki.start <= item["date"] <= scope.wiki.end and usable(item, EXPLORE) is not None
               for item in points):
        raise ResearchError("cross_no_overlap", 422)
    return points, evidence


def compare_sources(wiki, csv_points):
    wiki_points = wiki["points"]
    csv_by_date = {point["date"]: point for point in csv_points}
    explore = [csv_by_date.get(point["date"], {"date": point["date"], "value": None, "status": "missing"})
               for point in wiki_points]
    paired = [usable(left, WIKI) is not None and usable(right, EXPLORE) is not None
              for left, right in zip(wiki_points, explore, strict=True)]
    summaries = [describe(line, unit, "daily") for line, unit in ((wiki_points, WIKI), (explore, EXPLORE))]
    directions = []
    for summary in summaries:
        if not summary["windows"]:
            continue
        difference = summary["windows"]["difference"]
        if isclose(difference, 0, abs_tol=1e-12):
            # The CSV parser admits up to six decimal places. Smaller residuals
            # after averaging a week reflect floating-point arithmetic.
            summary["windows"]["difference"] = difference = 0
        directions.append("rising" if difference > 0 else "falling" if difference < 0 else "flat")
    direction = None
    if len(directions) == 2 and all(paired[:7]) and all(paired[-7:]):
        direction = "same" if directions[0] == directions[1] else "different"
    wiki_label = wiki.get("title") or "Wikipedia"
    cross_signals = analyze_cross_study(wiki_points, wiki_label, explore, EXPLORE, "Google Trends Explore")
    return {"wiki": wiki, "explore": explore, "paired_days": sum(paired), "directions": directions if direction else [],
            "direction": direction, "summaries": summaries,
            "explore_ambiguous_zero": sum(point["value"] == 0 for point in explore),
            **cross_signals}


def compare_wiki_trends(wiki, trends_data):
    """Compare Wikipedia daily pageviews against live Google Trends Research API series."""
    wiki_points = wiki["points"]
    series_entry = trends_data["series"][0]
    trends_cadence = trends_data["cadence"]
    raw_trends_points = series_entry["points"]
    trends_by_date = {point["date"]: point for point in raw_trends_points}
    if trends_cadence == "daily":
        trends_points = [
            trends_by_date.get(point["date"], {"date": point["date"], "value": None, "status": "missing"})
            for point in wiki_points
        ]
        paired = [usable(left, WIKI) is not None and usable(right, TRENDS_API) is not None
                  for left, right in zip(wiki_points, trends_points, strict=True)]
    else:
        start, end = wiki_points[0]["date"], wiki_points[-1]["date"]
        trends_points = [point for point in raw_trends_points if start <= point["date"] <= end] or raw_trends_points
        paired = [usable(left, WIKI) is not None and usable(trends_by_date.get(left["date"], {"status": "missing", "value": None}), TRENDS_API) is not None
                  for left in wiki_points]

    summaries = [
        describe(wiki_points, WIKI, "daily"),
        describe(trends_points, TRENDS_API, trends_cadence),
    ]
    directions = []
    for summary in summaries:
        if not summary["windows"]:
            continue
        difference = summary["windows"]["difference"]
        if isclose(difference, 0, abs_tol=1e-12):
            summary["windows"]["difference"] = difference = 0
        directions.append("rising" if difference > 0 else "falling" if difference < 0 else "flat")
    direction = None
    if trends_cadence == "daily" and len(directions) == 2 and len(paired) >= 14 and all(paired[:7]) and all(paired[-7:]):
        direction = "same" if directions[0] == directions[1] else "different"
    wiki_label = f"Wikipedia: {wiki.get('title') or 'Article'}"
    trends_label = f"Google Trends: {series_entry['term']}"
    cross_signals = analyze_cross_study(wiki_points, wiki_label, trends_points, TRENDS_API, trends_label)
    return {
        "wiki": wiki,
        "trends": {
            "source": trends_data["source"],
            "measurement": trends_data["measurement"],
            "term": series_entry["term"],
            "requested_geography": trends_data["requested_geography"],
            "geography_label_basis": trends_data["geography_label_basis"],
            "cadence": trends_cadence,
            "cached": trends_data.get("cached", False),
            "points": trends_points,
            "summary": series_entry["summary"],
        },
        "paired_days": sum(paired),
        "directions": directions if direction else [],
        "direction": direction,
        "summaries": summaries,
        "trends_ambiguous_zero": sum(point["value"] == 0 for point in trends_points),
        **cross_signals,
    }
