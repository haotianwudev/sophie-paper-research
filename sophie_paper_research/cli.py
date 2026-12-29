"""`sophie-papers`: the paper library from a terminal, without SOPHIE's UI (it reads SOPHIE's settings).

    sophie-papers status                 stages, what next, the backlog
    sophie-papers list [--stage S] [--area A] [--min-score N]
    sophie-papers show <slug>            a paper's card and history
    sophie-papers find "<query>"         library, backlog, Semantic Scholar, arXiv
    sophie-papers candidates [words] [--topic T]
    sophie-papers import [--yes]         bring a hand-made library under the plugin (dry run without --yes)
    sophie-papers paper-fetch <link or file.pdf> <slug> <area> [--replace]   a PDF into raw/papers/ (checked)
    sophie-papers paper-facts <slug>                  NotebookLM reads the paper's PDF once, prints its facts
    sophie-papers paper-read <slug> [--pages 1-6]     the PDF's text, to check a number
    sophie-papers paper-organize <mapping.json> [--yes]   file PDFs as raw/papers/<topic>/<Title - Authors (Year)>.pdf
    sophie-papers paper-save|paper-score|paper-verdict <args.json> --by provider/model
                                                      the tool with these arguments, labelled with who did it
    sophie-papers book-list [words] [--label L] [--unread]
    sophie-papers book-facts <raw/books/...> [--kind options|quant]   NotebookLM reads the book once
    sophie-papers book-find <raw/books/...> "<words>"  check a fact: page, chapter and passage
    sophie-papers book-save <args.json> [--by M]      write a book page (the book_save arguments as JSON)
    sophie-papers book-score <args.json> [--by M]     score it (the book_score arguments as JSON)
    sophie-papers repo-list [words] [--category C] [--status S]
    sophie-papers repo-save <args.json> [--by M]      write a GitHub repo page (the repo_save arguments as JSON)
    sophie-papers repo-score <args.json> [--by M]     score it (the repo_score arguments as JSON)
    sophie-papers media-list [words] [--type T] [--status S]
    sophie-papers media-save <args.json> [--by M]     write a quant media page (the media_save arguments as JSON)
    sophie-papers media-score <args.json> [--by M]    score it (the media_score arguments as JSON)

The wiki is SOPHIE_WIKI_DIR (or --wiki), the data folder SOPHIE_HOME (or --home), as in SOPHIE's .env.
Reading, scoring and writing papers is SOPHIE's job: ask her ("/papers", "score the unscored papers"). The book-*
commands let another agent (Claude Code's book-research skill) run the book workflow without SOPHIE: --by names
the model that wrote or scored the page (default: SOPHIE's model).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def open_library(wiki: str | None, home: str | None):
    from sophie_code.config import DEFAULT_HOME, Settings, init_home
    from sophie_code.extensions.wiki import WikiStore, resolve_wiki_root

    init_home(Path(home).expanduser() if home else DEFAULT_HOME)   # loads SOPHIE's .env
    s = Settings()
    root = resolve_wiki_root(wiki or s.wiki_dir, Path.cwd())
    if root is None:
        sys.exit("no wiki: set SOPHIE_WIKI_DIR in SOPHIE's .env, pass --wiki, or run inside a wiki folder")
    from sophie_paper_research.library import Library

    return Library(WikiStore(root), Path(home).expanduser() if home else s.home), s


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sophie-papers", description=__doc__.split("\n\n")[0])
    ap.add_argument("--wiki", help="the wiki root (default: SOPHIE_WIKI_DIR)")
    ap.add_argument("--home", help="SOPHIE's data folder (default: SOPHIE_HOME or ~/sophie-code-cache)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    ls = sub.add_parser("list")
    ls.add_argument("--stage", default="")
    ls.add_argument("--area", default="")
    ls.add_argument("--min-score", type=int, default=0)
    ls.add_argument("--limit", type=int, default=50)
    sh = sub.add_parser("show")
    sh.add_argument("slug")
    fd = sub.add_parser("find")
    fd.add_argument("query")
    fd.add_argument("--offline", action="store_true", help="library and backlog only")
    cd = sub.add_parser("candidates")
    cd.add_argument("words", nargs="*")
    cd.add_argument("--topic", default="")
    cd.add_argument("--limit", type=int, default=30)
    im = sub.add_parser("import")
    im.add_argument("--yes", action="store_true", help="really import (backs the wiki up first)")
    bl = sub.add_parser("book-list")
    bl.add_argument("words", nargs="*")
    bl.add_argument("--label", default="")
    bl.add_argument("--unread", action="store_true", help="files in raw/books/ with no page yet")
    bf = sub.add_parser("book-facts")
    bf.add_argument("file")
    bf.add_argument("--kind", default="options", help="options (default) or quant")
    bn = sub.add_parser("book-find")
    bn.add_argument("file")
    bn.add_argument("words")
    bn.add_argument("--limit", type=int, default=8)
    for name in ("book-save", "book-score"):
        b = sub.add_parser(name)
        b.add_argument("args", help="a JSON file with the tool's arguments")
        b.add_argument("--by", default="", help="provider/model that wrote or scored it")
    rl = sub.add_parser("repo-list")
    rl.add_argument("words", nargs="*")
    rl.add_argument("--category", default="")
    rl.add_argument("--status", default="")
    for name in ("repo-save", "repo-score"):
        b = sub.add_parser(name)
        b.add_argument("args", help="a JSON file with the tool's arguments")
        b.add_argument("--by", default="", help="provider/model that wrote or scored it")
    ml = sub.add_parser("media-list")
    ml.add_argument("words", nargs="*")
    ml.add_argument("--type", default="", dest="media_type")
    ml.add_argument("--status", default="")
    for name in ("media-save", "media-score"):
        b = sub.add_parser(name)
        b.add_argument("args", help="a JSON file with the tool's arguments")
        b.add_argument("--by", default="", help="provider/model that wrote or scored it")
    pf = sub.add_parser("paper-fetch", help="a PDF (link or file on this machine) into raw/papers/")
    pf.add_argument("url")
    pf.add_argument("slug")
    pf.add_argument("area")
    pf.add_argument("--replace", action="store_true")
    pa = sub.add_parser("paper-facts", help="NotebookLM reads the paper's PDF once and answers the fact questions")
    pa.add_argument("slug")
    pr = sub.add_parser("paper-read", help="the paper's PDF text, in page ranges")
    pr.add_argument("slug")
    pr.add_argument("--pages", default="")
    pr.add_argument("--max-chars", type=int, default=30000)
    po = sub.add_parser("paper-organize", help="file PDFs in topic folders: a JSON {slug: topic} (dry run without --yes)")
    po.add_argument("mapping")
    po.add_argument("--yes", action="store_true")
    for name in ("paper-save", "paper-score", "paper-verdict"):
        b = sub.add_parser(name)
        b.add_argument("args", help="a JSON file with the tool's arguments")
        b.add_argument("--by", default="", help="provider/model that wrote, scored or judged it")
    a = ap.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    lib, settings = open_library(a.wiki, a.home)
    from sophie_paper_research.tools import card, make_tools

    tools = {t.name: t for t in make_tools(lib, settings, getattr(a, "by", "") or "")}
    if a.cmd.startswith("paper-"):
        if a.cmd == "paper-fetch":
            out = tools["paper_fetch"].invoke({"url": a.url, "slug": a.slug, "area": a.area, "replace": a.replace})
        elif a.cmd == "paper-facts":
            out = tools["paper_facts"].invoke({"slug": a.slug})
        elif a.cmd == "paper-organize":
            from sophie_paper_research.library import TOPICS, pdf_name

            mapping = json.loads(Path(a.mapping).read_text(encoding="utf-8"))
            lines = []
            for slug, topic in mapping.items():
                p = lib.get(slug)
                if p is None or not p.path:
                    lines.append(f"{slug}: no page")
                elif topic not in TOPICS:
                    lines.append(f"{slug}: unknown topic {topic}")
                elif not a.yes:
                    lines.append(f"{slug}: {p.pdf or 'no PDF'} -> raw/papers/{topic}/{pdf_name(p.title, p.authors, p.year)}")
                else:
                    lines.append(tools["paper_organize"].invoke({"slug": slug, "topic": topic}))
            out = "\n".join(lines) + ("" if a.yes else "\n(dry run: add --yes to file them)")
        elif a.cmd == "paper-read":
            out = tools["paper_read"].invoke({"slug": a.slug, "pages": a.pages, "max_chars": a.max_chars})
        else:
            out = tools[a.cmd.replace("-", "_")].invoke(json.loads(Path(a.args).read_text(encoding="utf-8")))
        print(out)
        return 1 if out.startswith("Error") else 0
    if a.cmd.startswith("book-"):
        from sophie_paper_research.book_tools import make_book_tools
        from sophie_paper_research.tools import model_name

        books = {t.name: t for t in make_book_tools(lib, settings, getattr(a, "by", "") or model_name(settings))}
        if a.cmd == "book-list":
            out = books["book_list"].invoke({"query": " ".join(a.words), "label": a.label, "unread": a.unread})
        elif a.cmd == "book-find":
            out = books["book_find"].invoke({"file": a.file, "words": a.words, "limit": a.limit})
        elif a.cmd == "book-facts":
            out = books["book_facts"].invoke({"file": a.file, "kind": a.kind})
        else:
            args = json.loads(Path(a.args).read_text(encoding="utf-8"))
            out = books[a.cmd.replace("-", "_")].invoke(args)
        print(out)
        return 1 if out.startswith("Error") else 0
    if a.cmd.startswith("repo-"):
        from sophie_paper_research.repo_tools import make_repo_tools
        from sophie_paper_research.tools import model_name

        rtools = {t.name: t for t in make_repo_tools(lib, settings, getattr(a, "by", "") or model_name(settings))}
        if a.cmd == "repo-list":
            out = rtools["repo_list"].invoke({"query": " ".join(a.words), "category": a.category, "status": a.status})
        else:
            args = json.loads(Path(a.args).read_text(encoding="utf-8"))
            out = rtools[a.cmd.replace("-", "_")].invoke(args)
        print(out)
        return 1 if out.startswith("Error") else 0
    if a.cmd.startswith("media-"):
        from sophie_paper_research.media_tools import make_media_tools
        from sophie_paper_research.tools import model_name

        mtools = {t.name: t for t in make_media_tools(lib, settings, getattr(a, "by", "") or model_name(settings))}
        if a.cmd == "media-list":
            out = mtools["media_list"].invoke({"query": " ".join(a.words), "media_type": a.media_type, "status": a.status})
        else:
            args = json.loads(Path(a.args).read_text(encoding="utf-8"))
            out = mtools[a.cmd.replace("-", "_")].invoke(args)
        print(out)
        return 1 if out.startswith("Error") else 0
    if a.cmd == "status":
        out = tools["papers_status"].invoke({})
    elif a.cmd == "list":
        out = tools["paper_list"].invoke({"stage": a.stage, "area": a.area, "min_score": a.min_score, "limit": a.limit})
    elif a.cmd == "show":
        p = lib.get(a.slug)
        out = card(p, lib.index.events(p.slug, 20)) if p else f"no paper {a.slug}"
    elif a.cmd == "find":
        out = tools["paper_find"].invoke({"query": a.query, "online": not a.offline})
    elif a.cmd == "candidates":
        out = tools["paper_candidates"].invoke({"query": " ".join(a.words), "topic": a.topic, "limit": a.limit})
    else:
        from sophie_paper_research.migrate import migrate
        from sophie_paper_research.tools import candidates_dir

        out = json.dumps(migrate(lib, candidates_dir(lib.home), dry_run=not a.yes), indent=1)
        if not a.yes:
            out += "\n(dry run: add --yes to import)"
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
