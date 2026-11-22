from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError

from app.core.research import ResearchError
from app.core.wiki_pageviews import (
    WikiPageviewScope, collect_points, resolve_article, resolve_wiki_choices,
    run_wiki_pageviews, select_wiki_choices,
)

SCOPE = {"source": "wiki_pageviews", "edition": "en", "title": "Fictional article",
         "start": "2025-10-01", "end": "2025-10-03"}


def row(day, views, **changes):
    return {"project": "en.wikipedia", "article": "Fictional_article", "granularity": "daily",
            "access": "all-access", "agent": "user", "timestamp": f"202510{day:02d}00", "views": views, **changes}


def page(title, pageid=1, **changes):
    """A fictional MediaWiki page record."""
    return {"title": title, "contentmodel": "wikitext", "ns": 0, "pageid": pageid, **changes}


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
        ({"pageprops": {"disambiguation": ""}}, "wiki_disambiguation"),
        ({"missing": True}, "wiki_article_missing"),
        ({"title": "Unexpected article"}, "invalid_response"),
    ]:
        with pytest.raises(ResearchError) as failure:
            resolve_article({"query": {"pages": [article | changes]}}, "Fictional article")
        assert failure.value.code == code


def test_owner_comparison_resolves_disambiguation_by_field_and_reuses_selected_identity(monkeypatch):
    # Reproduce the owner's title inputs using fictional provider metadata and observations.
    requested = "George Russell"
    driver = "George Russell (racing driver)"
    kimi = "Kimi Antonelli"
    scope = WikiPageviewScope.model_validate(SCOPE | {"title": requested, "second_title": kimi})
    assert scope.question is None
    ambiguous = page(requested, 10, pageprops={"disambiguation": ""})
    api = Mock(side_effect=[
        {"query": {"pages": [ambiguous]}},
        {"continue": {"gsroffset": 6}, "query": {"pages": [
            page("George Russell (actor)", 12, index=3, terms={"description": ["<em>not plain text</em>"]}),
            page(driver, 11, index=2, terms={"description": ["Fixture description"]}),
            ambiguous | {"index": 1},
            page("Talk:George Russell", 13, ns=1),
            page("George R.", 14, redirect=True),
        ]}},
        {"query": {"pages": [page(kimi, 20)]}},
        {"items": [row(1, 100, article="George_Russell_(racing_driver)")]},
        {"items": [row(1, 75, article="Kimi_Antonelli")]},
    ])
    monkeypatch.setattr("app.core.wiki_pageviews.read_json", api)
    preview = resolve_wiki_choices(scope)
    first, second = preview["slots"]
    assert first["field"] == "title" and first["requested_title"] == requested
    assert first["status"] == "choice_required" and first["reason"] == "wiki_disambiguation"
    assert [article["title"] for article in first["candidates"]] == [driver, "George Russell (actor)"]
    assert first["candidates"][0]["description"] == "Fixture description"
    assert "description" not in first["candidates"][1]
    assert first["candidates"][0]["article_url"] == "https://en.wikipedia.org/wiki/George_Russell_%28racing_driver%29"
    assert second["field"] == "second_title" and second["article"]["title"] == kimi
    assert preview["articles"] == []
    urls = [urlsplit(call.args[0]) for call in api.call_args_list]
    assert [url.netloc for url in urls] == ["en.wikipedia.org"] * 3
    assert all(url.path == "/w/api.php" for url in urls)
    assert parse_qs(urls[0].query)["titles"] == [requested]
    assert parse_qs(urls[1].query) == {
        "action": ["query"], "format": ["json"], "formatversion": ["2"], "generator": ["search"],
        "gsrsearch": [requested], "gsrnamespace": ["0"], "gsrlimit": ["6"],
        "prop": ["info|pageprops|pageterms"], "ppprop": ["disambiguation"],
        "wbptterms": ["description"], "maxlag": ["5"],
    }
    assert parse_qs(urls[2].query)["titles"] == [kimi]

    with pytest.raises(ResearchError, match="wiki_candidate_invalid"):
        select_wiki_choices(preview, {"second_title": 11})
    with pytest.raises(ResearchError, match="wiki_candidate_invalid"):
        select_wiki_choices(preview, {"title": 20})
    confirmed = select_wiki_choices(preview, {"title": 11})
    assert [article["title"] for article in confirmed["articles"]] == [driver, kimi]
    assert confirmed["articles"][0]["requested_title"] == requested
    assert confirmed["resolved_at"] == preview["resolved_at"]
    assert api.call_count == 3

    result = run_wiki_pageviews(scope, confirmed)
    assert [article["summary"]["total"] for article in result["articles"]] == [100, 75]
    assert "description" not in result["articles"][0]
    assert [urlsplit(call.args[0]).netloc for call in api.call_args_list[3:]] == ["wikimedia.org"] * 2
    assert "/George_Russell_%28racing_driver%29/" in api.call_args_list[3].args[0]
    assert "/Kimi_Antonelli/" in api.call_args_list[4].args[0]


def test_a_single_search_candidate_still_requires_explicit_choice(monkeypatch):
    scope = WikiPageviewScope.model_validate(SCOPE | {"title": "maç", "edition": "tr"})
    api = Mock(side_effect=[
        {"query": {"normalized": [{"from": "maç", "to": "Maç"}],
                   "pages": [{"title": "Maç", "ns": 0, "missing": True}]}},
        {"query": {"pages": [page("Kurgusal spor", 17)]}},
    ])
    monkeypatch.setattr("app.core.wiki_pageviews.read_json", api)
    preview = resolve_wiki_choices(scope)
    assert preview["articles"] == []
    assert preview["slots"][0]["status"] == "choice_required"
    assert preview["slots"][0]["reason"] == "wiki_article_missing"
    candidate = select_wiki_choices(preview, {"title": 17})["articles"][0]
    assert candidate["requested_title"] == "maç"
    assert candidate["article_url"] == "https://tr.wikipedia.org/wiki/Kurgusal_spor"
    assert parse_qs(urlsplit(api.call_args_list[1].args[0]).query)["gsrsearch"] == ["maç"]
    assert api.call_count == 2


def test_unavailable_exact_title_without_candidates_remains_unresolved(monkeypatch):
    scope = WikiPageviewScope.model_validate(SCOPE)
    api = Mock(side_effect=[
        {"query": {"pages": [page(scope.title, ns=4)]}},
        {"batchcomplete": True},
    ])
    monkeypatch.setattr("app.core.wiki_pageviews.read_json", api)
    preview = resolve_wiki_choices(scope)
    assert preview["articles"] == []
    assert preview["slots"] == [{"field": "title", "requested_title": scope.title,
                                 "status": "not_found", "reason": "wiki_article_unsupported", "candidates": []}]
    assert api.call_count == 2


def test_exact_only_wiki_scope_does_not_request_candidates(monkeypatch):
    scope = WikiPageviewScope.model_validate(SCOPE)
    api = Mock(return_value={"query": {"pages": [{"title": scope.title, "ns": 0, "missing": True}]}})
    monkeypatch.setattr("app.core.wiki_pageviews.read_json", api)
    preview = resolve_wiki_choices(scope, search_missing=False)
    assert preview["articles"] == []
    assert preview["slots"][0]["reason"] == "wiki_article_missing"
    assert preview["slots"][0]["candidates"] == []
    assert "generator" not in parse_qs(urlsplit(api.call_args.args[0]).query)
    api.assert_called_once()


@pytest.mark.parametrize("code", ["provider_unavailable", "rate_limited", "invalid_response"])
def test_provider_failure_is_not_misreported_as_ambiguous_and_never_retries(monkeypatch, code):
    api = Mock(side_effect=ResearchError(code, 502))
    monkeypatch.setattr("app.core.wiki_pageviews.read_json", api)
    with pytest.raises(ResearchError, match=code):
        resolve_wiki_choices(WikiPageviewScope.model_validate(SCOPE))
    api.assert_called_once()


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
