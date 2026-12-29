"""Offline tests for the quant media category: save, score, list, review generation, viewer API."""

from __future__ import annotations

from sophie_code.extensions.wiki import WikiStore

from sophie_paper_research import media as md
from sophie_paper_research import media_viewer
from sophie_paper_research.library import Library
from sophie_paper_research.media_tools import make_media_tools


def _setup(tmp_path):
    wiki = tmp_path / "wiki"
    home = tmp_path / "home"
    (wiki / "wiki").mkdir(parents=True)
    home.mkdir()
    lib = Library(WikiStore(wiki), home)
    tools = {t.name: t for t in make_media_tools(lib, None, "test/model")}
    return lib, tools


def test_media_save_score_list_and_viewer(tmp_path):
    lib, tools = _setup(tmp_path)
    out = tools["media_save"].invoke({
        "slug": "alpha-architect",
        "area": "factor-investing",
        "title": "Alpha Architect",
        "media_type": "website",
        "status": "recommended",
        "url": "https://alphaarchitect.com",
        "language": "en",
        "summary": "Practitioner summaries of academic factor and allocation papers.",
        "covers": "Value, momentum, trend, asset allocation, backtesting protocols.",
        "strengths": "Translates academic papers cleanly with tables and critiques.",
        "limits": "Firm markets factor ETFs; always check primary paper.",
    })
    assert "saved factor-investing/alpha-architect" in out

    sc = tools["media_score"].invoke({
        "slug": "alpha-architect",
        "relevance": 5, "evidence": 5, "replicable": 4, "risk": 5, "novelty": 3,
        "why": {"relevance": "Core", "evidence": "Paper-grounded", "replicable": "Clear", "risk": "Strong", "novelty": "Curated"},
        "for_research": "1. Weekly scan for newly replicated factor papers.",
    })
    assert "alpha-architect: 90/100 (High)" in sc

    listed = tools["media_list"].invoke({"media_type": "website", "status": "recommended"})
    assert "Alpha Architect" in listed

    review = lib.store.get_page(md.REVIEW_PAGE)
    assert review is not None
    assert "alpha-architect" in review.body

    code, data = media_viewer.api("/api/media", {}, lib.home, lib.store)
    assert code == 200
    assert len(data["media"]) == 1

    code1, one = media_viewer.api("/api/media/one", {"slug": ["alpha-architect"]}, lib.home, lib.store)
    assert code1 == 200
    assert one["item"]["media_type"] == "website"


def test_media_validation_errors(tmp_path):
    _, tools = _setup(tmp_path)
    bad_type = tools["media_save"].invoke({
        "slug": "x", "area": "core", "title": "x", "media_type": "bogus", "status": "recommended",
        "summary": "s", "covers": "c", "strengths": "st", "limits": "l",
    })
    assert bad_type.startswith("Error:")
    bad_status = tools["media_save"].invoke({
        "slug": "x", "area": "core", "title": "x", "media_type": "website", "status": "bogus",
        "summary": "s", "covers": "c", "strengths": "st", "limits": "l",
    })
    assert bad_status.startswith("Error:")
