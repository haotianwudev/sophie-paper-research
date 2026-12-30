"""Offline tests for the GitHub repos category: save, score, list, review generation, viewer API."""

from __future__ import annotations

import pytest

from sophie_code.extensions.wiki import WikiStore

from sophie_paper_research import repos as rp
from sophie_paper_research import repos_viewer
from sophie_paper_research.library import Library
from sophie_paper_research.repo_tools import make_repo_tools


def _setup(tmp_path):
    wiki = tmp_path / "wiki"
    home = tmp_path / "home"
    (wiki / "wiki").mkdir(parents=True)
    home.mkdir()
    lib = Library(WikiStore(wiki), home)
    tools = {t.name: t for t in make_repo_tools(lib, None, "test/model")}
    return lib, tools


def test_repo_save_score_list_and_viewer(tmp_path):
    lib, tools = _setup(tmp_path)
    out = tools["repo_save"].invoke({
        "slug": "microsoft-qlib",
        "area": "factor-investing",
        "title": "microsoft/qlib",
        "url": "https://github.com/microsoft/qlib",
        "summary": "Core factor panel and backtest engine.",
        "category": "framework",
        "status": "in-use",
        "what_it_does": "Quantitative research platform.",
        "evidence": "Powers sp500_qlib and cn_qlib.",
        "limits": "Requires binary dump format.",
        "stars": "~20k",
        "license": "MIT",
    })
    assert "saved factor-investing/microsoft-qlib" in out

    sc = tools["repo_score"].invoke({
        "slug": "microsoft-qlib",
        "relevance": 5,
        "evidence": 5,
        "replicable": 5,
        "risk": 4,
        "novelty": 4,
        "why": {"relevance": "Core engine", "evidence": "In use", "replicable": "Works locally", "risk": "Good", "novelty": "Standard"},
        "for_research": "1. Benchmark `qlib.model.riskmodel`.",
    })
    assert "microsoft-qlib: 94/100 (High)" in sc

    listed = tools["repo_list"].invoke({"category": "framework", "status": "in-use"})
    assert "microsoft/qlib" in listed

    review = lib.store.get_page(rp.REVIEW_PAGE)
    assert review is not None
    assert "microsoft-qlib" in review.body
    assert "94" in review.body

    code, data = repos_viewer.api("/api/repos", {}, lib.home, lib.store)
    assert code == 200
    assert len(data["repos"]) == 1
    assert data["repos"][0]["score"] == 94

    code1, one = repos_viewer.api("/api/repos/one", {"slug": ["microsoft-qlib"]}, lib.home, lib.store)
    assert code1 == 200
    assert one["repo"]["status"] == "in-use"
    assert len(one["scores"]) == 1


def test_repo_validation_errors(tmp_path):
    _, tools = _setup(tmp_path)
    bad_cat = tools["repo_save"].invoke({
        "slug": "x", "area": "core", "title": "x", "url": "https://github.com/a/b",
        "summary": "s", "category": "bogus", "status": "open",
        "what_it_does": "w", "evidence": "e", "limits": "l",
    })
    assert bad_cat.startswith("Error:")
    bad_st = tools["repo_save"].invoke({
        "slug": "x", "area": "core", "title": "x", "url": "https://github.com/a/b",
        "summary": "s", "category": "framework", "status": "bogus",
        "what_it_does": "w", "evidence": "e", "limits": "l",
    })
    assert bad_st.startswith("Error:")


def test_repos_and_media_are_a_plugin_of_their_own(tmp_path):
    from types import SimpleNamespace

    from sophie_code.extensions import plugins, wiki as wiki_mod
    from sophie_paper_research import plugin

    if plugins.PLUGIN_API < 4:
        pytest.skip("needs SOPHIE's plugin kit 4")
    root = tmp_path / "wiki-root"
    (root / "wiki").mkdir(parents=True)
    (root / "index.md").write_text("# Index\n", encoding="utf-8")
    ctx = SimpleNamespace(settings=SimpleNamespace(home=tmp_path / "home", wiki_dir=str(root), project=None, model="m", provider="p"),
                          cwd=root, llm=None)
    owned = dict(wiki_mod.OWNED_PAGES)
    try:
        papers, cat = plugin.load(ctx), plugin.load_catalogue(ctx)
    finally:
        wiki_mod.OWNED_PAGES.clear()
        wiki_mod.OWNED_PAGES.update(owned)
    assert not [t.name for t in papers.tools if t.name.startswith(("repo_", "media_"))] and "repo_list" not in papers.prompt
    assert {t.name.split("_")[0] for t in cat.tools} == {"repo", "media"} and cat.kinds == ("library",)
    assert cat.ask_before == ["repo_save", "media_save"] and "repo_list" in cat.prompt and "media_list" in cat.prompt
