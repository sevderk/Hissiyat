from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.core.research import ResearchError
from app.core.wiki_pageviews import WikiPageviewScope, collect_points, resolve_article, run_wiki_pageviews

SCOPE = {"source": "wiki_pageviews", "edition": "en", "title": "Fictional article",
         "start": "2025-10-01", "end": "2025-10-03"}


def row(day, views, **changes):
    return {"project": "en.wikipedia", "article": "Fictional_article", "granularity": "daily",
            "access": "all-access", "agent": "user", "timestamp": f"202510{day:02d}00", "views": views, **changes}


@pytest.mark.parametrize("changes", [
    {"title": "Fictional|other"}, {"edition": "invalid"}, {"start": "2025-10-04"},
    {"start": "2015-06-30"}, {"start": "2025-02-30"}, {"end": "2026-12-12"},
    {"question": " "}, {"question": "two\nlines"}, {"question": "x" * 241},
])
def test_scope_rejects_invalid_input_before_transport(changes):
    with pytest.raises(ValidationError):
        WikiPageviewScope.model_validate(SCOPE | changes)


def test_resolution_requires_exact_article_or_documented_redirect():
    article = {"title": "Fictional article", "contentmodel": "wikitext", "ns": 0, "pageid": 1}
    query = {"redirects": [{"from": "Fixture alias", "to": "Fictional article"}], "pages": [article]}
    assert resolve_article({"query": query}, "Fixture alias") == ("Fictional article", 1)
    for changes, code in [
        ({"ns": 1}, "wiki_article_unsupported"),
        ({"pageprops": {"disambiguation": ""}}, "wiki_article_unsupported"),
        ({"missing": True}, "wiki_article_missing"),
        ({"title": "Unexpected article"}, "invalid_response"),
    ]:
        with pytest.raises(ResearchError) as failure:
            resolve_article({"query": {"pages": [article | changes]}}, "Fictional article")
        assert failure.value.code == code


def test_gaps_are_distinct_from_observed_zeros_and_totals_remain_traceable():
    scope = WikiPageviewScope.model_validate(SCOPE | {"question": "maç"})
    assert scope.question == "maç"
    points, summary = collect_points({"items": [row(3, 19), row(1, 0)]}, scope, "Fictional_article")
    assert points == [{"date": "2025-10-01", "value": 0, "status": "observed"},
                      {"date": "2025-10-02", "value": None, "status": "missing"},
                      {"date": "2025-10-03", "value": 19, "status": "observed"}]
    assert summary == {"total": 19, "observed_days": 2, "missing_days": 1, "peak_views": 19,
                       "peak_day": "2025-10-03", "peak_ties": 1}


@pytest.mark.parametrize("rows", [
    [row(1, 4), row(1, 3)], [row(4, 2)], [row(1, True)], [row(1, -2)],
    [row(1, 4) | {"agent": "spider"}], [row(1, 4) | {"article": "Another_article"}],
])
def test_provider_observations_must_match_the_scope_and_unit(rows):
    with pytest.raises(ResearchError, match="invalid_response"):
        collect_points({"items": rows}, WikiPageviewScope.model_validate(SCOPE), "Fictional_article")


def test_transport_is_two_fixed_official_requests_or_stops_after_failure(monkeypatch):
    scope = WikiPageviewScope.model_validate(SCOPE)
    api = Mock(side_effect=[
        {"query": {"pages": [{"title": scope.title, "contentmodel": "wikitext", "ns": 0, "pageid": 1}]}},
        {"items": [row(1, 5)]},
    ])
    monkeypatch.setattr("app.core.wiki_pageviews.read_json", api)
    result = run_wiki_pageviews(scope)
    assert result["summary"]["total"] == 5
    assert api.call_args_list[0].args[0].startswith("https://en.wikipedia.org/w/api.php?")
    assert api.call_args_list[1].args[0] == result["api_url"]
    assert result["api_url"].endswith("/all-access/user/Fictional_article/daily/2025100100/2025100300")
    api.reset_mock(side_effect=True)
    api.side_effect = ResearchError("rate_limited", 429)
    with pytest.raises(ResearchError, match="rate_limited"):
        run_wiki_pageviews(scope)
    api.assert_called_once()
