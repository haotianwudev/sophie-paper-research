"""Books: pages of research angles (not summaries), several research labels, the rubric, the review page, the
paper backlog from a book's references, NotebookLM once, epub to text, and the Books tab."""

from __future__ import annotations

import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from sophie_code.extensions.wiki import WikiStore
from sophie_paper_research import books as bk
from sophie_paper_research.book_tools import make_book_tools
from sophie_paper_research.library import Library


def make_epub(path: Path, chapters: list[str]) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>')
        items = "".join(f'<item id="c{i}" href="ch{i}.xhtml" media-type="application/xhtml+xml"/>' for i in range(len(chapters)))
        spine = "".join(f'<itemref idref="c{i}"/>' for i in reversed(range(len(chapters))))   # spine order wins
        z.writestr("OEBPS/c.opf", f"<package><manifest>{items}</manifest><spine>{spine}</spine></package>")
        for i, text in enumerate(chapters):
            z.writestr(f"OEBPS/ch{i}.xhtml", f"<html><body><h1>Chapter {i}</h1><p>{text}</p></body></html>")


@pytest.fixture
def books(tmp_path):
    root = tmp_path / "wiki-root"
    for d in ("options-vol", "synthesis"):
        (root / "wiki" / d).mkdir(parents=True)
    (root / "wiki" / "options-vol" / "variance-risk-premium.md").write_text(
        "---\ntitle: \"VRP\"\ndate: 2026-01-01\n---\n\n## Overview\nIV above RV.\n", encoding="utf-8")
    raw = root / "raw" / "books" / "options-trading"
    raw.mkdir(parents=True)
    (raw / "Writing Naked Puts - Wolfinger.pdf").write_bytes(b"%PDF-1.4 fake")
    (raw / "Iron Condors - Wolfinger.mobi").write_bytes(b"mobi")
    make_epub(raw / "Covered Calls - Place.epub", ["second " * 600, "first " * 600])
    home = tmp_path / "home"
    home.mkdir()
    lib = Library(WikiStore(root), home)
    tools = {t.name: t for t in make_book_tools(lib, SimpleNamespace(home=home), "test/model")}
    return root, home, lib, tools


SAVE = {"slug": "wolfinger-writing-naked-puts", "area": "options-vol", "title": "Writing Naked Puts",
        "file": "raw/books/options-trading/Writing Naked Puts - Wolfinger.pdf",
        "summary": "Strike, expiry and exit rules for naked puts.", "coverage": "a lot",
        "labels": ["put-writing", "strike-selection", "trade-management", "tail-risk"],
        "angles": "### trade-management\n- Buy back at 0.10-0.15 (ch. 4); bears on A1.",
        "parameters": "| parameter | value | when | chapter |\n|---|---|---|---|\n| buy back | 0.10 | any | 4 |",
        "evidence": "Examples and opinion; no backtest.", "authors": "Mark D. Wolfinger", "year": "2013",
        "references": [{"title": "Why Are Put Options So Expensive?", "authors": "Bondarenko", "year": "2014",
                        "why": "cited for the put premium"}],
        "related": ["options-vol/variance-risk-premium", "options-vol/nope"]}


def test_save_score_review_and_backlog(books):
    root, home, lib, t = books
    out = t["book_save"].invoke(SAVE)
    assert "saved options-vol/wolfinger-writing-naked-puts" in out and "1 references added" in out and "nope" in out
    page = lib.store.get_page("options-vol/wolfinger-writing-naked-puts")
    m = page.raw_frontmatter
    assert m["book_status"] == "summarized" and m["book_labels"] == SAVE["labels"] and m["book_coverage"] == "a lot"
    assert m["book_written_by"] == "test/model" and "Book" in page.labels
    for name in bk.MODEL_SECTIONS + ("Score", "References to Follow Up", "Related Reading"):
        assert f"## {name}" in page.body
    assert "## Overview" not in page.body           # research angles, not a summary
    assert "Research labels:** put-writing, strike-selection" in page.body
    assert lib.index.candidates(query="expensive")[0]["surfaced_by"] == "book:wolfinger-writing-naked-puts"
    review = lib.store.get_page("synthesis/option-writing-book-review")
    assert "wolfinger-writing-naked-puts" in review.body and "## By Research Label" in review.body

    assert t["book_score"].invoke({"slug": "wolfinger-writing-naked-puts", "relevance": 5, "evidence": 1, "replicable": 4,
                                   "risk": 3, "novelty": 2, "why": {"evidence": "opinion only"},
                                   "for_research": "Test the 0.10 buy-back against A1."}).startswith("wolfinger")
    page = lib.store.get_page("options-vol/wolfinger-writing-naked-puts")
    assert page.raw_frontmatter["book_score"] in (55, "55") and page.raw_frontmatter["book_status"] == "scored"
    assert "opinion only" in page.body and "Test the 0.10 buy-back" in page.body
    assert page.body.index("## How It Can Help Our Research") < page.body.index("## References to Follow Up")
    # a re-save keeps the score and the research section
    t["book_save"].invoke(SAVE | {"evidence": "Still opinion."})
    page = lib.store.get_page("options-vol/wolfinger-writing-naked-puts")
    assert page.raw_frontmatter["book_score"] in (55, "55") and "Test the 0.10 buy-back" in page.body and "Still opinion." in page.body
    assert "| 55 |" in lib.store.get_page("synthesis/option-writing-book-review").body
    # books are not papers
    assert all(p.slug != "wolfinger-writing-naked-puts" for p in lib.papers())


def test_save_refuses_bad_input(books):
    _, _, _, t = books
    assert "unknown labels" in t["book_save"].invoke(SAVE | {"labels": ["put-writing", "astrology"]})
    assert "coverage is" in t["book_save"].invoke(SAVE | {"coverage": "lots"})
    assert "no file" in t["book_save"].invoke(SAVE | {"file": "raw/books/nope.pdf"})
    assert "book_save it first" in t["book_score"].invoke({"slug": "x", "relevance": 1, "evidence": 1, "replicable": 1,
                                                           "risk": 1, "novelty": 1, "why": {}, "for_research": "x"})


def test_list_and_unread(books):
    _, _, _, t = books
    assert "raw/books/options-trading/Writing Naked Puts - Wolfinger.pdf" in t["book_list"].invoke({"unread": True})
    t["book_save"].invoke(SAVE)
    unread = t["book_list"].invoke({"unread": True})
    assert "Naked Puts" not in unread and "Covered Calls" in unread
    assert "Writing Naked Puts" in t["book_list"].invoke({"label": "tail-risk"})
    assert "no book pages match" in t["book_list"].invoke({"label": "rolling"})


def test_epub_text_and_readable(books, tmp_path):
    root, *_ = books
    epub = root / "raw" / "books" / "options-trading" / "Covered Calls - Place.epub"
    text = bk.epub_text(epub)
    assert text.index("first") < text.index("second")      # the spine's order, not the file order
    up, why = bk.readable(epub, tmp_path / "t")
    assert up.suffix == ".txt" and "first" in up.read_text(encoding="utf-8") and not why
    up, why = bk.readable(root / "raw" / "books" / "options-trading" / "Iron Condors - Wolfinger.mobi", tmp_path / "t")
    assert up is None and "does not read .mobi" in why


def test_facts_one_time_use(books, monkeypatch):
    from sophie_code.extensions import notebooklm as nlm

    root, home, lib, t = books
    calls = []
    monkeypatch.setattr(nlm, "ready", lambda: (True, ""), raising=False)
    monkeypatch.setattr(nlm, "create", lambda title: (calls.append(("create", title)), (True, "nb"))[1], raising=False)
    monkeypatch.setattr(nlm, "add_file", lambda nb, path, title="", wait=600: (
        calls.append(("add", Path(path).suffix)), (True, "src"))[1], raising=False)
    monkeypatch.setattr(nlm, "ask", lambda q, nb, sources=(), new=False, timeout=300: (
        calls.append(("ask", "Research angles" in q, list(sources))), (True, "0. Coverage: a lot [1]."))[1], raising=False)
    out = t["book_facts"].invoke({"file": "raw/books/options-trading/Covered Calls - Place.epub"})
    assert "Coverage: a lot [1]." in out and "book_save" in out and "strike-selection" in out
    assert calls[0][0] == "create" and calls[1] == ("add", ".txt") and calls[2] == ("ask", True, ["src"])
    assert "does not read .mobi" in t["book_facts"].invoke({"file": "raw/books/options-trading/Iron Condors - Wolfinger.mobi"})
    assert "no file" in t["book_facts"].invoke({"file": "raw/papers/x.pdf"})
    assert not (home / "papers" / "facts").exists()


def test_plugin_and_books_tab(books):
    from sophie_code.extensions import wiki as wiki_mod
    from sophie_code.extensions.viewer import tab_html
    from sophie_paper_research import books_viewer, plugin

    root, home, lib, t = books
    ctx = SimpleNamespace(settings=SimpleNamespace(home=home, wiki_dir=str(root), project=None), cwd=root, llm=None)
    p = plugin.load(ctx)
    names = {x.name for x in p.tools}
    assert {"book_list", "book_facts", "book_save", "book_score"} <= names and {"book_facts", "book_save"} <= set(p.ask_before)
    assert "book_save" in wiki_mod.OWNED_PAGES["book_"] and "not a summary" in p.prompt
    wiki_mod.OWNED_PAGES.pop("paper_"), wiki_mod.OWNED_PAGES.pop("book_")

    t["book_save"].invoke(SAVE)
    store = WikiStore(root)
    code, data = books_viewer.api("/api/books", {}, home, store)
    assert code == 200 and [b["slug"] for b in data["books"]] == ["wolfinger-writing-naked-puts"]
    assert set(data["labels"]) == set(SAVE["labels"]) and data["unread"] == 2
    code, one = books_viewer.api("/api/books/one", {"slug": ["wolfinger-writing-naked-puts"]}, home, store)
    assert code == 200 and "## Research Angles" in one["body"] and one["events"][0]["kind"] == "book saved"
    assert books_viewer.api("/api/books/one", {"slug": ["nope"]}, home, store)[0] == 404
    assert books_viewer.api("/api/books", {}, home, None)[0] == 404
    tab = books_viewer.tab()
    page = tab_html(tab.name, tab.body(), active=tab.path)
    assert tab.path == "/books" and tab.shared_header and page.count("<header>") == 1 and "mdRender(" in page


def test_cli_book_commands(books, tmp_path, capsys):
    import json

    from sophie_paper_research.cli import main

    root, home, lib, _ = books
    base = ["--wiki", str(root), "--home", str(home)]
    assert main(base + ["book-list", "--unread"]) == 0 and "Writing Naked Puts" in capsys.readouterr().out
    args = tmp_path / "save.json"
    args.write_text(json.dumps(SAVE), encoding="utf-8")
    assert main(base + ["book-save", str(args), "--by", "anthropic/claude-opus-5-5"]) == 0
    assert "saved options-vol/wolfinger-writing-naked-puts" in capsys.readouterr().out
    page = WikiStore(root).get_page("options-vol/wolfinger-writing-naked-puts")
    assert page.raw_frontmatter["book_written_by"] == "anthropic/claude-opus-5-5"
    args.write_text(json.dumps(SAVE | {"labels": ["bogus"]}), encoding="utf-8")
    assert main(base + ["book-save", str(args)]) == 1


def test_find_checks_a_fact_with_its_chapter(books):
    root, home, lib, t = books
    txt = root / "raw" / "books" / "options-trading" / "Notes.txt"
    txt.write_text("Contents\nChapter 1 Intro\nSell puts.\n\nChapter 2 Exits\nBuy back at $0.05 with one week left.\n",
                   encoding="utf-8")
    out = t["book_find"].invoke({"file": "raw/books/options-trading/Notes.txt", "words": '"one week" 0.05'})
    assert "Chapter 2 Exits" in out and "Buy back at $0.05" in out and "Chapter 1" not in out
    assert "not found" in t["book_find"].invoke({"file": "raw/books/options-trading/Notes.txt", "words": "gamma"})
    assert "section" in t["book_find"].invoke({"file": "raw/books/options-trading/Covered Calls - Place.epub", "words": "first"})
    assert "not .mobi" in t["book_find"].invoke({"file": "raw/books/options-trading/Iron Condors - Wolfinger.mobi", "words": "x"})
    assert "chapter" in bk.PROMPT.lower() and "book_find" in bk.NEXT


def test_facts_in_two_halves_when_the_answer_is_too_large(books, monkeypatch):
    from sophie_code.extensions import notebooklm as nlm

    root, home, lib, t = books
    asked = []

    def ask(q, nb, sources=(), new=False, timeout=300):
        asked.append(q)
        if len(asked) == 1:
            return False, "rpc failed: chat.ask (RPCResponseTooLargeError)"
        return True, ("first half" if "0. Coverage" in q else "second half")

    monkeypatch.setattr(nlm, "ready", lambda: (True, ""), raising=False)
    monkeypatch.setattr(nlm, "create", lambda title: (True, "nb"), raising=False)
    monkeypatch.setattr(nlm, "add_file", lambda nb, path, title="", wait=600: (True, "src"), raising=False)
    monkeypatch.setattr(nlm, "ask", ask, raising=False)
    out = t["book_facts"].invoke({"file": "raw/books/options-trading/Writing Naked Puts - Wolfinger.pdf"})
    assert "first half" in out and "second half" in out and len(asked) == 3
    # halves still too large: 4 parts, then one question per part
    asked.clear()

    def ask2(q, nb, sources=(), new=False, timeout=300):
        asked.append(q)
        import re

        big = len(re.findall(r"(?m)^\d+\. ", q)) > 1   # the full prompt, halves and quarters are "too large"
        return (False, "rpc failed (RPCResponseTooLargeError)") if big else (True, q.split("\n")[-1][:12])

    monkeypatch.setattr(nlm, "ask", ask2, raising=False)
    out = t["book_facts"].invoke({"file": "raw/books/options-trading/Writing Naked Puts - Wolfinger.pdf"})
    assert len(asked) == 1 + 2 + 4 + 13 and "12. Research" in out and "0. Coverage" in out
    a, b = bk.prompt_halves()
    assert "0. Coverage" in a and "6. Rolling" in a and "7. Sizing" not in a and "12. Research angles" in b
    assert a.startswith("Answer only from this book") and b.startswith("Answer only from this book")


def test_contents_lines_do_not_open_a_chapter(monkeypatch, tmp_path):
    pages = ["Chapter 2: Placing a Trade ..........................................  45", "Chapter 1 The Horse Race\nsell time",
             "more on the race", "Chapter 2 Placing a Trade\nDelta 10"]

    class Page:
        def __init__(self, t):
            self.t = t

        def extract_text(self):
            return self.t

    import pypdf
    monkeypatch.setattr(pypdf, "PdfReader", lambda path: SimpleNamespace(pages=[Page(x) for x in pages]))
    where = [w for w, _ in bk.sections(tmp_path / "b.pdf")]
    assert where == ["p. 1", "p. 2 · Chapter 1 The Horse Race", "p. 3 · Chapter 1 The Horse Race",
                     "p. 4 · Chapter 2 Placing a Trade"]


def test_find_in_a_long_single_section(books):
    root, home, lib, t = books
    txt = root / "raw" / "books" / "options-trading" / "Long.txt"
    filler = "lorem ipsum dolor " * 400
    txt.write_text(filler + "first: sell the 10 delta put. " + filler + "second: sell the 10 delta put again. " + filler,
                   encoding="utf-8")
    out = t["book_find"].invoke({"file": "raw/books/options-trading/Long.txt", "words": '"10 delta" put'})
    assert "first:" in out and "second:" in out and "% in" in out and out.count("first:") == 1
    assert "not found" in t["book_find"].invoke({"file": "raw/books/options-trading/Long.txt", "words": "first again"})


def test_quant_kind_asks_the_quant_questions(books, monkeypatch):
    from sophie_code.extensions import notebooklm as nlm

    root, home, lib, t = books
    asked = []
    monkeypatch.setattr(nlm, "ready", lambda: (True, ""), raising=False)
    monkeypatch.setattr(nlm, "create", lambda title: (True, "nb"), raising=False)
    monkeypatch.setattr(nlm, "add_file", lambda nb, path, title="", wait=600: (True, "src"), raising=False)
    monkeypatch.setattr(nlm, "ask", lambda q, nb, sources=(), new=False, timeout=300: (asked.append(q), (True, "ok"))[1],
                        raising=False)
    f = "raw/books/options-trading/Writing Naked Puts - Wolfinger.pdf"
    t["book_facts"].invoke({"file": f, "kind": "quant"})
    assert "2. Signals" in asked[-1] and "Strikes" not in asked[-1]
    assert "kind is one of" in t["book_facts"].invoke({"file": f, "kind": "poetry"})
    assert len(bk.prompt_parts(2, bk.QUANT_PROMPT)) == 2 and "factor-investing" in bk.LABELS
