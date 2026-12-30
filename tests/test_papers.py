"""sophie-paper-research: the library model, import of the hand-made library, the tools, search, the viewer tab."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from sophie_code.extensions.wiki import WikiStore, parse_frontmatter
from sophie_paper_research import score as scoring
from sophie_paper_research.library import Library, later
from sophie_paper_research.migrate import migrate, parse_candidates
from sophie_paper_research.tools import make_tools

OLD_PAGE = """---
path: options-vol/bates-2008-market-for-crash-risk
title: "The Market for Crash Risk"
field: options-vol
type: source
date: 2026-12-24
summary: "Crash-averse investors pay put writers."
labels: ["Research Paper", "Relevance: High"]
topics: ["tail-risk"]
sources: ["raw/papers/option-writing/bates-2008-market-for-crash-risk.pdf"]
related: [options-vol/tail-risk-skew]
---

- **Authors:** David S. Bates
- **Year:** 2008 (Journal of Economic Dynamics and Control)
- **Link:** [https://www.nber.org/papers/w8557](https://www.nber.org/papers/w8557)

## Testable Hypothesis

Put writers earn a premium for insuring crash-averse investors.

## Relevance to Personal Trading

High: the core of SPX put writing.

## Notable Citations to Follow Up

- Bakshi and Kapadia (2001)
"""

REVIEW = """---
path: synthesis/option-writing-paper-review
title: "Option-Writing Papers: Relevance & Citation Review"
type: synthesis
date: 2026-12-24
---

| Paper | Relevance | Summary Rationale | Citations Surfaced |
|---|---|---|---|
| [[options-vol/bates-2008-market-for-crash-risk|The Market for Crash Risk]] | High | Why put writers earn high Sharpe ratios. | 3 |
"""

CANDIDATES = """# Candidates

| Title (best guess) | Authors / Year | Why it looks worth getting | Tags | Surfaced by | Doc ID Source | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Delta-Hedged Gains and the Negative Market Volatility Risk Premium | Bakshi, Gurdip, and Nikunj Kapadia (2001) | Directly measures the VRP | vrp | [bates-2008] | | |
| Puts | Calls: a tale | Someone (2010) | has a bar in its title | | | | |
"""


@pytest.fixture
def wiki(tmp_path):
    root = tmp_path / "wiki-root"
    (root / "wiki" / "options-vol").mkdir(parents=True)
    (root / "wiki" / "synthesis").mkdir(parents=True)
    (root / "wiki" / "options-vol" / "tail-risk-skew.md").write_text(
        "---\ntitle: \"Tail Risk\"\ndate: 2026-01-01\n---\n\n## Overview\nSkew.\n", encoding="utf-8")
    (root / "wiki" / "options-vol" / "bates-2008-market-for-crash-risk.md").write_text(OLD_PAGE, encoding="utf-8")
    (root / "wiki" / "synthesis" / "option-writing-paper-review.md").write_text(REVIEW, encoding="utf-8")
    pdfs = root / "raw" / "papers" / "option-writing"
    pdfs.mkdir(parents=True)
    (pdfs / "bates-2008-market-for-crash-risk.pdf").write_bytes(b"%PDF-1.4 fake")
    (root / "raw" / "papers" / "A Five-Factor Model - Fama, French (2014).pdf").write_bytes(b"%PDF-1.4 fake")
    home = tmp_path / "home"
    cands = home / "projects" / "paper-library" / "candidates"
    cands.mkdir(parents=True)
    (cands / "vrp-option-writing.md").write_text(CANDIDATES, encoding="utf-8")
    return root, home


def tools_for(lib, home, **settings):
    s = SimpleNamespace(home=home, project=None, quant_data_dir=None, qlib_python=None, **settings)
    return {t.name: t for t in make_tools(lib, s)}


def test_wiki_keeps_fields_it_does_not_manage(tmp_path):
    store = WikiStore(tmp_path)
    (tmp_path / "wiki").mkdir()
    store.write_page(path="a/b", title="B", body="## Overview\nx", extra={"paper_status": "scored", "paper_runs": ["r1", "r2"]})
    store.write_page(path="a/b", title="B2", body="## Overview\ny")              # a plain update keeps them
    meta, body = parse_frontmatter((tmp_path / "wiki" / "a" / "b.md").read_text(encoding="utf-8"))
    assert meta["paper_status"] == "scored" and meta["paper_runs"] == ["r1", "r2"] and meta["title"] == "B2"
    store.set_fields("a/b", {"paper_status": "tested", "paper_runs": None})       # None removes a key
    meta, body2 = parse_frontmatter((tmp_path / "wiki" / "a" / "b.md").read_text(encoding="utf-8"))
    assert meta["paper_status"] == "tested" and "paper_runs" not in meta and body2.strip() == body.strip()


def test_score_total_and_rubric():
    assert scoring.total({k: 5 for k in scoring.KEYS}) == 100 and scoring.total({k: 1 for k in scoring.KEYS}) == 0
    assert sum(w for _, w, *_ in scoring.RUBRIC) == 100
    assert scoring.check({"relevance": 6}) and scoring.check({k: 3 for k in scoring.KEYS}) is None
    assert later("tested", "summarized") == "tested" and later("fetched", "summarized") == "summarized"


def test_candidate_rows_with_a_bar_in_the_title():
    rows = parse_candidates(CANDIDATES)
    assert rows[0]["authors"].startswith("Bakshi") and rows[0]["year"] == "2001"
    assert rows[1]["title"] == "Puts | Calls: a tale" and rows[1]["year"] == "2010"


def test_import_then_score_save_and_test(wiki, monkeypatch):
    root, home = wiki
    lib = Library(WikiStore(root), home)
    papers = {p.slug: p for p in lib.papers()}
    assert papers["bates-2008-market-for-crash-risk"].relevance == "High"
    assert papers["a-five-factor-model-fama-french-2014"].status == "fetched"          # a PDF with no page yet
    assert migrate(lib, home / "projects" / "paper-library" / "candidates", dry_run=True)["fields_set"] > 0
    rep = migrate(lib, home / "projects" / "paper-library" / "candidates")
    assert rep["candidates_added"] == 2 and Path(rep["backup"]).is_file()
    page = (root / "wiki" / "options-vol" / "bates-2008-market-for-crash-risk.md").read_text(encoding="utf-8")
    meta, body = parse_frontmatter(page)
    assert meta["paper_status"] == "summarized" and meta["paper_authors"] == "David S. Bates" and meta["paper_year"] == "2008"
    assert meta["paper_note"].startswith("Why put writers") and "## Testable Hypothesis" in body   # body untouched
    review = (root / "wiki" / "synthesis" / "option-writing-paper-review.md").read_text(encoding="utf-8")
    assert "[[options-vol/bates-2008-market-for-crash-risk|The Market for Crash Risk]]" in review
    assert migrate(lib, home / "projects" / "paper-library" / "candidates")["fields_set"] == 0     # runs once

    t = tools_for(lib, home, provider="deepseek", model="deepseek-v4-pro")
    assert "Error" in t["paper_score"].invoke({"slug": "bates-2008-market-for-crash-risk", "relevance": 9, "evidence": 4,
                                               "replicable": 4, "risk": 4, "novelty": 3, "why": {},
                                               "for_research": "x"})
    out = t["paper_score"].invoke({"slug": "bates-2008-market-for-crash-risk", "relevance": 5, "evidence": 4,
                                   "replicable": 4, "risk": 4, "novelty": 3, "why": {"relevance": "SPX puts"},
                                   "for_research": "Informs B1: test the panic add with a crash-aversion filter."})
    assert out.startswith("bates-2008-market-for-crash-risk: 80/100 (High)") and "How It Can Help Our Research" in out
    meta, body = parse_frontmatter((root / "wiki" / "options-vol" / "bates-2008-market-for-crash-risk.md").read_text(encoding="utf-8"))
    assert meta["paper_score"] == "80" and "relevance 5" in meta["paper_scores"] and meta["labels"] == ["Research Paper", "Relevance: High"]
    assert "## Score\n**80/100**" in body and body.index("## Score") < body.index("## Notable Citations")
    assert body.index("## Tests and Verdict") < body.index("## Notable Citations")   # added to an old page
    assert "## How It Can Help Our Research\nInforms B1" in body
    assert meta["paper_scored_by"] == "deepseek/deepseek-v4-pro" and "(High relevance) · scored by deepseek/deepseek-v4-pro" in body

    saved = t["paper_save"].invoke({
        "slug": "bates-2008-market-for-crash-risk", "area": "options-vol", "title": "The Market for Crash Risk",
        "summary": "Why index puts are expensive.", "overview": "Crash-averse investors buy puts.",
        "claim": "Selling OTM SPX puts earns a premium.", "method": "Equilibrium model, 1988-1993.",
        "results": "Puts overpriced by x.", "trading": "Test on spx_chain.",
        "citations": [{"title": "Expected Option Returns", "authors": "Coval, Shumway", "year": 2001, "why": "straddles"}],
        "related": ["options-vol/tail-risk-skew", "options-vol/nope"]})
    assert "1 citations added" in saved and "options-vol/nope" in saved
    meta, body = parse_frontmatter((root / "wiki" / "options-vol" / "bates-2008-market-for-crash-risk.md").read_text(encoding="utf-8"))
    assert meta["paper_score"] == "80" and meta["paper_status"] == "scored"               # a re-save keeps the stage
    assert "## Testable Claim\nSelling OTM SPX puts" in body and "- [[options-vol/tail-risk-skew|Tail Risk]]" in body and "| relevance | 30% | 5/5 | SPX puts |" in body
    assert meta["paper_written_by"] == "deepseek/deepseek-v4-pro" and "- **Written by:** deepseek/deepseek-v4-pro" in body
    assert meta["paper_scored_by"] == "deepseek/deepseek-v4-pro"                            # a re-save keeps who scored
    assert list((home / "papers" / "history").rglob("*.md"))                                 # the old page was backed up
    assert lib.index.candidates(query="expected option returns")

    from sophie_code.quant import runner

    monkeypatch.setattr(runner, "run_spec", lambda home_, spec, project=None: {"run_id": "abc123", "spec": spec,
                                                                                "engine": "options", "data": "spx", "metrics": {}})
    monkeypatch.setattr(runner, "format_run", lambda run, home_=None: f"run {run['run_id']}")
    out = t["paper_test"].invoke({"slug": "bates-2008-market-for-crash-risk", "spec": {"name": "puts"}, "claim": "premium"})
    assert "linked to options-vol/bates-2008-market-for-crash-risk" in out
    t["paper_verdict"].invoke({"slug": "bates-2008-market-for-crash-risk", "verdict": "holds before 2018 (run abc123)", "holds": "partly"})
    p = lib.get("bates-2008-market-for-crash-risk")
    assert p.runs == ["abc123"] and p.status == "verdict" and p.holds == "partly"
    assert p.verdict_by == p.written_by == "deepseek/deepseek-v4-pro"
    assert lib.index.events("bates-2008-market-for-crash-risk")[0]["detail"] == "partly by deepseek/deepseek-v4-pro"
    assert [e["kind"] for e in lib.index.events("bates-2008-market-for-crash-risk")][:3] == ["verdict", "tested", "summarized"]
    out = t["paper_save"].invoke({
        "slug": "fama-french-2014-five-factor-model", "area": "factor-investing", "title": "A Five-Factor Asset Pricing Model",
        "summary": "Five factors.", "overview": "o", "claim": "c", "method": "m", "results": "r", "trading": "t",
        "pdf": "raw/papers/A Five-Factor Model - Fama, French (2014).pdf"})
    assert out.startswith("saved factor-investing/fama-french-2014-five-factor-model")
    slugs = {p.slug: p for p in lib.papers()}
    assert "a-five-factor-model-fama-french-2014" not in slugs                       # no longer a page-less PDF
    assert slugs["fama-french-2014-five-factor-model"].pdf == "raw/papers/A Five-Factor Model - Fama, French (2014).pdf"
    assert t["paper_save"].invoke({"slug": "x", "area": "a", "title": "X", "summary": "s", "overview": "o", "claim": "c",
                                   "method": "m", "results": "r", "trading": "t", "pdf": "raw/nope.pdf"}).startswith("Error")
    status = t["papers_status"].invoke({})
    assert "verdict 1" in status and "summarized 1" in status and "backlog" in status
    assert "bates-2008" in t["paper_list"].invoke({"min_score": 50})


def test_download_refuses_pages_and_never_overwrites(tmp_path):
    from sophie_code.tools.web import DownloadError, download

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"%PDF-1.7 real enough" if self.path == "/p.pdf" else b"<html>landing page</html>"
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf" if self.path == "/p.pdf" else "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        got = download(base + "/p.pdf", tmp_path / "a" / "p.pdf")
        assert got["bytes"] == 20 and (tmp_path / "a" / "p.pdf").read_bytes().startswith(b"%PDF")
        with pytest.raises(DownloadError, match="already exists"):
            download(base + "/p.pdf", tmp_path / "a" / "p.pdf")
        with pytest.raises(DownloadError, match="landing page"):
            download(base + "/x", tmp_path / "a" / "x.pdf")
        assert not (tmp_path / "a" / "x.pdf").exists() and not list((tmp_path / "a").glob("*.part"))
    finally:
        srv.shutdown()


def test_online_search_reports_a_source_that_is_down(monkeypatch):
    import httpx

    from sophie_paper_research import search

    def fake_get(url, **kw):
        if "semanticscholar" in url:
            raise httpx.ConnectError("down")
        feed = ("<feed xmlns='http://www.w3.org/2005/Atom'><entry><id>http://arxiv.org/abs/1</id><title>Deep Hedging</title>"
                "<published>2018-02-08</published><author><name>H. Buehler</name></author><summary>s</summary>"
                "<link title='pdf' href='http://arxiv.org/pdf/1'/></entry></feed>")
        return httpx.Response(200, text=feed, request=httpx.Request("GET", url))

    monkeypatch.setattr(search.httpx, "get", fake_get)
    found, problems = search.online("deep hedging")
    assert found[0]["title"] == "Deep Hedging" and found[0]["pdf_url"] == "http://arxiv.org/pdf/1"
    assert problems and problems[0].startswith("Semantic Scholar")


def test_plugin_loads_with_a_wiki_and_the_viewer_tab(wiki):
    from sophie_code.extensions.viewer import nav_with_tabs
    from sophie_paper_research import plugin, viewer

    root, home = wiki
    ctx = SimpleNamespace(settings=SimpleNamespace(home=home, wiki_dir=str(root), project=None), cwd=root, llm=None)
    p = plugin.load(ctx)
    assert p.name == "papers" and {"paper_fetch", "paper_save", "papers_import", "paper_facts"} <= set(p.ask_before)
    assert p.commands[0].name == "/papers" and "relevance" in p.prompt and "30%" in p.prompt
    assert "paper_facts" in p.prompt and "paper's own market and period" in p.prompt
    from sophie_code.extensions import wiki as wiki_mod

    assert "paper_save" in wiki_mod.OWNED_PAGES["paper_"]   # the wiki tool refuses paper pages
    wiki_mod.OWNED_PAGES.pop("paper_")
    assert plugin.load(SimpleNamespace(settings=SimpleNamespace(home=home, wiki_dir=str(root / "nope")), cwd=home)) is None

    store = WikiStore(root)
    code, data = viewer.api("/api/papers", {}, home, store)
    assert code == 200 and {x["slug"] for x in data["papers"]} >= {"bates-2008-market-for-crash-risk"}
    assert "chinese-a-share" in data["areas"]
    code, one = viewer.api("/api/papers/one", {"slug": ["bates-2008-market-for-crash-risk"]}, home, store)
    assert code == 200 and "Testable Hypothesis" in one["body"]
    assert viewer.api("/api/papers/one", {"slug": ["nope"]}, home, store)[0] == 404
    assert viewer.api("/api/papers", {}, home, None)[0] == 404
    tab = viewer.tab()
    html = nav_with_tabs('<nav class="tabs"><a href="/">Wiki</a></nav>', [tab])
    assert '<a href="/papers">Papers</a></nav>' in html and nav_with_tabs(html, [tab]) == html
    from sophie_code.extensions.viewer import tab_html   # SOPHIE's kit draws the header and renders pages

    page = tab_html(tab.name, tab.body(), active=tab.path)
    assert tab.shared_header and "<header>" not in viewer.BODY and page.count("<header>") == 1
    assert "function md(" not in viewer.BODY and "mdRender(" in viewer.BODY and "stageStrip(" in viewer.BODY


def test_papers_command_numbered(wiki):
    from sophie_paper_research import plugin

    root, home = wiki
    ctx = SimpleNamespace(settings=SimpleNamespace(home=home, wiki_dir=str(root), project=None), cwd=root, llm=None)
    cmd = plugin.load(ctx).commands[0]
    out = []
    app = SimpleNamespace(info=lambda t, *a: out.append(t), markdown=out.append, submit=lambda *a, **k: out.append("submitted"))
    cmd.run(app, "")
    assert out[-1].startswith(" 1  ") and app.pick_command == "/papers" and len(app.papers_listing) == 2
    cmd.run(app, "1")
    assert "stage" in out[-1]
    cmd.run(app, "next")
    assert out[-1].startswith("**Papers: 2**")
    cmd.run(app, "no-such-words")
    assert out[-1] == "no papers match" and app.pick_command is None
    json.dumps(app.papers_listing)


def test_cli_status_list_and_dry_run_import(wiki, capsys):
    from sophie_paper_research.cli import main

    root, home = wiki
    base = ["--wiki", str(root), "--home", str(home)]
    assert main(base + ["status"]) == 0 and "**Papers: 2**" in capsys.readouterr().out
    main(base + ["import"])
    out = capsys.readouterr().out
    assert '"fields_set"' in out and "dry run" in out and not (home / "papers" / "history").exists()
    main(base + ["list"])
    assert "bates-2008-market-for-crash-risk" in capsys.readouterr().out
    main(base + ["find", "crash risk", "--offline"])
    assert "In the library" in capsys.readouterr().out


def test_facts_one_time_use(wiki, monkeypatch):
    """paper_facts: a temporary notebook per call, asked from that source and left for the cap to clear;
    nothing of NotebookLM is saved; paper_score writes how the paper can help our research."""
    from sophie_code.extensions import notebooklm as nlm

    root, home = wiki
    lib = Library(WikiStore(root), home)
    calls, answer = [], [(True, "### 1. Claim\nPuts are overpriced [1].\n\n---\n\n\U0001f50d Would you like to dig in?")]
    monkeypatch.setattr(nlm, "available", lambda: True, raising=False)
    monkeypatch.setattr(nlm, "ready", lambda: (True, ""), raising=False)
    monkeypatch.setattr(nlm, "create", lambda title: (calls.append(("create", title)), (True, "nb-1"))[1], raising=False)
    monkeypatch.setattr(nlm, "add_file", lambda nb, path, title="", wait=600: (calls.append(("add", nb, Path(path).name)),
                                                                                (True, "src-1"))[1], raising=False)
    monkeypatch.setattr(nlm, "ask", lambda q, nb, sources=(), new=False: (calls.append(("ask", nb, list(sources))), answer[0])[1],
                        raising=False)
    monkeypatch.setattr(nlm, "delete_notebook", lambda nb: (calls.append(("delete", nb)), (True, ""))[1], raising=False)
    from sophie_paper_research import pdfcheck

    monkeypatch.setattr(pdfcheck, "first_pages", lambda path, pages=2: "The Market for Crash Risk. Bates. " + "crash " * 80)
    t = tools_for(lib, home)
    slug = "bates-2008-market-for-crash-risk"
    out = t["paper_facts"].invoke({"slug": slug})
    assert calls == [("create", f"SOPHIE temp: {slug}"), ("add", "nb-1", f"{slug}.pdf"), ("ask", "nb-1", ["src-1"])]
    assert "Puts are overpriced [1]." in out and "Would you like" not in out and "not saved anywhere" in out
    assert "SOPHIE's datasets" in out and "for_research" in out
    assert not (home / "papers" / "facts").exists() and not (home / "papers" / "notebooklm.json").exists()
    answer[0] = (False, "boom")
    calls.clear()
    assert "Error asking NotebookLM" in t["paper_facts"].invoke({"slug": slug}) and ("delete", "nb-1") not in calls
    monkeypatch.setattr(nlm, "ready", lambda: (False, "not signed in"), raising=False)
    assert "paper_read" in t["paper_facts"].invoke({"slug": slug})
    assert "no PDF" in t["paper_facts"].invoke({"slug": "nope"})
    assert t["paper_score"].invoke({"slug": slug, "relevance": 5, "evidence": 3, "replicable": 3, "risk": 3, "novelty": 4,
                                    "why": {}, "for_research": " "}).startswith("Error")


def test_pdf_check_fetch_replace_and_facts_refusal(wiki, monkeypatch):
    """A PDF is checked before it goes into raw/ and before NotebookLM: glyph codes or the wrong paper are refused;
    replace=True moves the old file to raw/papers/_replaced/ (kept, logged, not listed as a paper)."""
    from sophie_code.extensions import notebooklm as nlm

    from sophie_paper_research import pdfcheck

    root, home = wiki
    lib = Library(WikiStore(root), home)
    slug = "bates-2008-market-for-crash-risk"
    good = "The Market for Crash Risk. David S. Bates. Abstract: crash-averse investors " + "options " * 60
    texts = {"now": "/G31/G25/G28 " * 40}
    monkeypatch.setattr(pdfcheck, "first_pages", lambda path, pages=2: texts["now"])
    assert "unreadable" in pdfcheck.check(Path("x.pdf"), "The Market for Crash Risk", "David S. Bates").problem
    texts["now"] = "School Choice in Chicago Public Schools. Cullen, Jacob, Levitt. " + "students " * 80
    assert "different paper" in pdfcheck.check(Path("x.pdf"), "The Market for Crash Risk", "David S. Bates").problem
    texts["now"] = good
    assert pdfcheck.check(Path("x.pdf"), "The Market for Crash Risk", "David S. Bates").ok
    texts["now"] = "Bates"
    c = pdfcheck.check(Path("x.pdf"), "The Market for Crash Risk", "David S. Bates")
    assert c.ok and "scanned" in c.note

    # paper_facts refuses a bad PDF before any NotebookLM call
    calls = []
    monkeypatch.setattr(nlm, "ready", lambda: (True, ""), raising=False)
    monkeypatch.setattr(nlm, "create", lambda title: (calls.append(title), (True, "nb"))[1], raising=False)
    t = tools_for(lib, home)
    texts["now"] = "/G31/G25 " * 40
    out = t["paper_facts"].invoke({"slug": slug})
    assert out.startswith("Not sent to NotebookLM") and "replace=True" in out and not calls

    # paper_fetch: refuses to overwrite, replace=True keeps the old file in _replaced/, a bad download is not kept
    from sophie_code.tools import web

    def fake_download(url, dest, **kw):
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"%PDF-1.4 new")
        return {"path": str(dest), "bytes": 12, "url": url}

    monkeypatch.setattr(web, "download", fake_download)
    assert "already exists" in t["paper_fetch"].invoke({"url": "https://x/p.pdf", "slug": slug, "area": "options-vol"})
    texts["now"] = "School Choice in Chicago. Cullen, Levitt. " + "students " * 80
    out = t["paper_fetch"].invoke({"url": "https://x/p.pdf", "slug": slug, "area": "options-vol", "replace": True})
    assert out.startswith("Error: not saved") and not (home / "papers" / "incoming" / f"{slug}.pdf").exists()
    texts["now"] = good
    out = t["paper_fetch"].invoke({"url": "https://x/p.pdf", "slug": slug, "area": "options-vol", "replace": True})
    assert "_replaced/" in out
    pdf = root / "raw" / "papers" / "option-writing" / f"{slug}.pdf"
    assert pdf.read_bytes() == b"%PDF-1.4 new" and len(list((root / "raw" / "papers" / "_replaced").glob("*.pdf"))) == 1
    assert "replaced" in [e["kind"] for e in lib.index.events(slug)]
    assert not [p for p in lib.papers() if "_replaced" in (p.pdf or "")]    # the old file is not listed as a paper


def test_cli_paper_commands_local_pdf_and_by(wiki, tmp_path, capsys, monkeypatch):
    """Outside SOPHIE (Claude Code): paper-fetch copies a PDF from this machine (checked, never moved), and
    paper-score --by labels the page with whoever did the work."""
    from sophie_paper_research import pdfcheck
    from sophie_paper_research.cli import main

    root, home = wiki
    base = ["--wiki", str(root), "--home", str(home)]
    monkeypatch.setattr(pdfcheck, "first_pages", lambda path, pages=2: "Event-Day Options. Jonathan H. Wright. " + "options " * 60)
    src = tmp_path / "w28306.pdf"
    src.write_bytes(b"%PDF-1.4 event day")
    assert main(base + ["paper-fetch", str(src), "wright-2020-event-day-options", "options-vol"]) == 0
    assert "saved raw/papers/option-writing/wright-2020-event-day-options.pdf" in capsys.readouterr().out
    assert src.is_file() and (root / "raw/papers/option-writing/wright-2020-event-day-options.pdf").read_bytes() == src.read_bytes()
    (tmp_path / "notpdf.pdf").write_text("hello")
    assert main(base + ["paper-fetch", str(tmp_path / "notpdf.pdf"), "x-2020-y", "options-vol"]) == 1
    assert "not a PDF" in capsys.readouterr().out

    args = tmp_path / "score.json"
    args.write_text(json.dumps({"slug": "bates-2008-market-for-crash-risk", "relevance": 5, "evidence": 4, "replicable": 4,
                                "risk": 4, "novelty": 3, "why": {}, "for_research": "Informs B1."}), encoding="utf-8")
    assert main(base + ["paper-score", str(args), "--by", "anthropic/claude-opus-5-5"]) == 0
    p = Library(WikiStore(root), home).get("bates-2008-market-for-crash-risk")
    assert p.scored_by == "anthropic/claude-opus-5-5" and p.score == 80


def test_pdfs_filed_in_topic_folders_like_books(wiki, tmp_path, capsys, monkeypatch):
    """Like raw/books/: a PDF is filed as raw/papers/<topic>/<Title - Authors (Year)>.pdf; the old file is kept in
    _replaced/ (raw/ is append-only), the page points at the new one, and the old one is not listed as a paper."""
    from sophie_paper_research import pdfcheck
    from sophie_paper_research.cli import main
    from sophie_paper_research.library import pdf_name

    assert pdf_name("Option Writing: Using VIX to Improve Returns", "Burton G. Malkiel, Alex Rinaudo, Atanu Saha",
                    "2018") == "Option Writing - Using VIX to Improve Returns - Malkiel et al (2018).pdf"
    assert pdf_name("Return and Risk", "Robert E. Whaley", "2002") == "Return and Risk - Whaley (2002).pdf"
    assert pdf_name("PUT factsheet", "Cboe Global Indices", "2026") == "PUT factsheet - Cboe Global Indices (2026).pdf"
    root, home = wiki
    lib = Library(WikiStore(root), home)
    t = tools_for(lib, home)
    slug = "bates-2008-market-for-crash-risk"
    assert "Error: topic is one of" in t["paper_organize"].invoke({"slug": slug, "topic": "nonsense"})
    out = t["paper_organize"].invoke({"slug": slug, "topic": "skew-and-tail-risk"})
    want = "raw/papers/skew-and-tail-risk/The Market for Crash Risk - Bates (2008).pdf"
    p = lib.get(slug)
    assert want in out and p.pdf == want and p.topic == "skew-and-tail-risk" and (root / want).is_file()
    assert (root / "raw/papers/_replaced/bates-2008-market-for-crash-risk.pdf").is_file()
    assert not (root / "raw/papers/option-writing/bates-2008-market-for-crash-risk.pdf").exists()
    page = (root / "wiki/options-vol/bates-2008-market-for-crash-risk.md").read_text(encoding="utf-8")
    meta, body = parse_frontmatter(page)
    assert meta["paper_pdf"] == want and meta["paper_topic"] == "skew-and-tail-risk" and want in meta["sources"]
    assert not any(q.pdf.startswith("raw/papers/_replaced") for q in lib.papers())
    assert "already filed" in t["paper_organize"].invoke({"slug": slug, "topic": "skew-and-tail-risk"})

    # CLI: dry run by default, then --yes
    mapping = tmp_path / "topics.json"
    mapping.write_text(json.dumps({slug: "option-returns-and-pricing"}), encoding="utf-8")
    base = ["--wiki", str(root), "--home", str(home)]
    assert main(base + ["paper-organize", str(mapping)]) == 0
    assert "dry run" in capsys.readouterr().out and lib.get(slug).topic == "skew-and-tail-risk"
    assert main(base + ["paper-organize", str(mapping), "--yes"]) == 0
    assert lib.get(slug).pdf == "raw/papers/option-returns-and-pricing/The Market for Crash Risk - Bates (2008).pdf"

    # paper_save(topic=...) files a freshly fetched PDF
    monkeypatch.setattr(pdfcheck, "first_pages", lambda path, pages=2: "Event-Day Options. Jonathan H. Wright. " + "x " * 60)
    src = tmp_path / "w.pdf"
    src.write_bytes(b"%PDF-1.4 w")
    assert "saved" in t["paper_fetch"].invoke({"url": str(src), "slug": "wright-2020-event-day-options", "area": "options-vol"})
    out = t["paper_save"].invoke({"slug": "wright-2020-event-day-options", "area": "options-vol", "title": "Event-Day Options",
                                  "authors": "Jonathan H. Wright", "year": "2020", "summary": "s", "overview": "o",
                                  "claim": "c", "method": "m", "results": "r", "trading": "t",
                                  "topic": "skew-and-tail-risk"})
    assert "PDF filed as raw/papers/skew-and-tail-risk/Event-Day Options - Wright (2020).pdf" in out
    assert "- **PDF:** `raw/papers/skew-and-tail-risk/Event-Day Options - Wright (2020).pdf`" in (
        root / "wiki/options-vol/wright-2020-event-day-options.md").read_text(encoding="utf-8")
