"""What book_save, repo_save and media_save must not lose: another page, or what a rewrite leaves out."""

import pytest
from sophie_code.extensions.wiki import WikiStore

from sophie_paper_research.book_tools import make_book_tools
from sophie_paper_research.library import Library
from sophie_paper_research.media_tools import make_media_tools
from sophie_paper_research.repo_tools import make_repo_tools

REPO = {"slug": "kelly", "area": "core", "title": "a/kelly", "url": "https://github.com/a/kelly", "summary": "s",
        "category": "framework", "status": "open", "what_it_does": "w", "evidence": "e", "limits": "l"}
MEDIA = {"slug": "kelly", "area": "core", "title": "Kelly blog", "media_type": "bilibili", "status": "active",
         "summary": "s", "covers": "c", "strengths": "s", "limits": "l"}
BOOK = {"slug": "kelly", "area": "core", "title": "Kelly", "file": "raw/books/k.txt", "summary": "s", "labels": [],
        "coverage": "none", "angles": "a", "parameters": "p", "evidence": "e"}


@pytest.fixture
def lib(tmp_path):
    (tmp_path / "w" / "wiki").mkdir(parents=True)
    (tmp_path / "w" / "raw" / "books").mkdir(parents=True)
    (tmp_path / "w" / "raw" / "books" / "k.txt").write_text("x", encoding="utf-8")
    (tmp_path / "h").mkdir()
    return Library(WikiStore(tmp_path / "w"), tmp_path / "h")


def tools(lib):
    made = make_book_tools(lib, None, "m") + make_repo_tools(lib, None, "m") + make_media_tools(lib, None, "m")
    return {t.name: t for t in made}


@pytest.mark.parametrize("name, args", [("book_save", BOOK), ("repo_save", REPO), ("media_save", MEDIA)])
def test_a_new_page_never_replaces_another_one(lib, name, args):
    lib.store.write_page(path="core/kelly", title="Kelly", body="my own notes", page_type="concept", summary="s")
    out = tools(lib)[name].invoke(args)
    assert out.startswith("Error") and "already another page" in out
    assert "my own notes" in lib.store.get_page("core/kelly").body


@pytest.mark.parametrize("name, args", [("repo_save", REPO), ("media_save", MEDIA)])
def test_only_web_addresses_are_stored(lib, name, args):
    assert tools(lib)[name].invoke({**args, "url": "javascript:alert(1)"}).startswith("Error")
    assert lib.store.get_page("core/kelly") is None


def test_a_rewrite_keeps_what_it_leaves_out(lib):
    lib.store.write_page(path="core/notes", title="Notes", body="n", page_type="concept", summary="s")
    t = tools(lib)
    first = {**MEDIA, "url": "https://x.test", "language": "zh", "related": ["core/notes"], "sources": ["raw/a.md"]}
    t["media_save"].invoke(first)
    t["media_save"].invoke({**MEDIA, "status": "archived"})
    page = lib.store.get_page("core/kelly")
    front = page.raw_frontmatter
    assert (front["media_url"], front["media_language"], front["media_status"]) == ("https://x.test", "zh", "archived")
    assert "core/notes" in page.related and "[[core/notes|" in page.body and page.sources == ["raw/a.md"]
    t["media_save"].invoke({**MEDIA, "related": []})
    assert "core/notes" not in lib.store.get_page("core/kelly").related

    t["repo_save"].invoke({**REPO, "slug": "r", "related": ["core/notes"], "sources": ["raw/b.md"], "license": "MIT"})
    t["repo_save"].invoke({**REPO, "slug": "r", "status": "tried"})
    page = lib.store.get_page("core/r")
    assert "core/notes" in page.related and page.sources == ["raw/b.md"] and page.raw_frontmatter["repo_license"] == "MIT"
