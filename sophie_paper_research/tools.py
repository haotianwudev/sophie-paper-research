"""The paper research tools. The model reads, judges and writes the prose; these do the bookkeeping:
the page template, the paper_* fields, the index and its history, the review table, the backlog."""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.tools import tool

from sophie_paper_research import pages as tpl
from sophie_paper_research import score as scoring
from sophie_paper_research import search
from sophie_paper_research.facts import NEXT as FACTS_NEXT
from sophie_paper_research.facts import PROMPT as FACTS_PROMPT
from sophie_paper_research.facts import TEMP_TITLE, clean
from sophie_paper_research.library import STAGES, Library, Paper, later, slugify, stage_index
from sophie_paper_research.migrate import migrate, write_review

# The tools that write to the user's wiki or raw/ (ask/plan modes confirm them).
ASK_BEFORE = ["paper_fetch", "paper_save", "papers_import", "paper_facts", "paper_organize"]


def candidates_dir(home: Path) -> Path:
    return Path(home) / "projects" / "paper-library" / "candidates"


def fields(p: Paper) -> dict:
    """The paper_* frontmatter of a paper (None removes an empty key)."""
    f = {"paper_status": p.status, "paper_authors": p.authors, "paper_year": p.year, "paper_venue": p.venue,
         "paper_link": p.link, "paper_doi": p.doi, "paper_pdf": p.pdf, "paper_claim": p.claim,
         "paper_relevance": p.relevance, "paper_note": p.note, "paper_verdict": p.verdict, "paper_holds": p.holds,
         "paper_score": p.score, "paper_scores": scoring.as_list(p.scores) if p.scores else None,
         "paper_runs": p.runs or None, "paper_written_by": p.written_by, "paper_scored_by": p.scored_by,
         "paper_verdict_by": p.verdict_by, "paper_topic": p.topic}
    return {k: (v if v not in ("", [], None) else None) for k, v in f.items()}


def card(p: Paper, events: list[dict] | None = None) -> str:
    lines = [f"**{p.title}** — {p.authors or '?'} ({p.year or '?'})",
             f"stage {p.status} · score {p.score if p.score is not None else '—'} · relevance {p.relevance or '—'} · "
             f"page {p.path or 'none yet'} · PDF {p.pdf or 'none'}"]
    if p.claim:
        lines.append(f"claim: {p.claim}")
    if p.runs:
        lines.append(f"runs: {', '.join(p.runs)}")
    if p.verdict:
        lines.append(f"verdict ({p.holds or 'open'}): {p.verdict}")
    for e in events or []:
        lines.append(f"  {e['ts'][:16].replace('T', ' ')} {e['kind']} {e['detail']}")
    return "\n".join(lines)


def board(lib: Library, area: str = "") -> str:
    papers = [p for p in lib.sync() if not area or p.area == area]
    by = {s: [p for p in papers if p.status == s] for s in STAGES}
    lines = [f"**Papers{' in ' + area if area else ''}: {len(papers)}** · "
             + " · ".join(f"{s} {len(by[s])}" for s in STAGES if by[s])]
    areas = {}
    for p in papers:
        areas[p.area] = areas.get(p.area, 0) + 1
    if not area and len(areas) > 1:
        lines.append("by area: " + ", ".join(f"{a} {n}" for a, n in sorted(areas.items(), key=lambda x: -x[1])))
    todo = []
    no_page = [p for p in papers if not p.path]
    unscored = [p for p in papers if p.path and p.score is None]
    untested = sorted([p for p in papers if p.status == "scored"], key=lambda p: -(p.score or 0))
    no_pdf = [p for p in papers if p.path and not p.pdf]
    if unscored:
        todo.append(f"score {len(unscored)} summarized papers (paper_score), e.g. {unscored[0].slug}")
    if untested:
        todo.append(f"test the best scored ideas (paper_ideas): {', '.join(p.slug for p in untested[:3])}")
    if no_page:
        todo.append(f"summarize {len(no_page)} PDFs that have no page yet (paper_read, then paper_save), "
                    f"e.g. {no_page[0].pdf}")
    if no_pdf:
        todo.append(f"find PDFs for {len(no_pdf)} pages (paper_find, paper_fetch), e.g. {no_pdf[0].slug}")
    topics = lib.index.candidate_topics()
    if topics:
        todo.append(f"backlog: {sum(topics.values())} open candidates ("
                    + ", ".join(f"{t} {n}" for t, n in list(topics.items())[:4]) + ")")
    lines += ["next:"] + [f"- {t}" for t in todo] if todo else []
    ev = lib.index.events(limit=6)
    if ev:
        lines.append("recent: " + "; ".join(f"{e['ts'][5:16].replace('T', ' ')} {e['slug']} {e['kind']}" for e in ev))
    return "\n".join(lines)


def datasets_text(settings, detail: bool = False) -> str:
    """SOPHIE's datasets: names, or (detail) one line each with what it covers, so the model judges
    `replicable` without going to look."""
    try:
        from sophie_code.quant import datasets
        from sophie_code.quant.home import QuantHome

        ds = datasets.list_datasets(QuantHome.from_settings(settings))
    except Exception:  # noqa: BLE001 - no quant extra
        return "unknown (quant extra not installed)"
    if not ds:
        return "none registered"
    if not detail:
        return ", ".join(d.name for d in ds)
    from sophie_code.core.text import clip

    return "\n" + "\n".join(f"- {d.name}: {clip(d.description or '', 140)}" for d in ds)


def model_name(settings) -> str:
    """The model SOPHIE runs on, as provider/model (the agent is rebuilt on /model, so this is current)."""
    provider, model = getattr(settings, "provider", "") or "", getattr(settings, "model", "") or ""
    return f"{provider}/{model}" if provider and model else (model or provider or "unknown")


def make_tools(lib: Library, settings, by: str = "") -> list:
    store = lib.store
    model = by or model_name(settings)   # by: who does the work outside SOPHIE (the sophie-papers CLI)

    def get(slug: str) -> Paper | None:
        return lib.get(slug)

    def rewrite(p: Paper, body: str | None = None, note: str = "") -> None:
        """Write a paper's page with its current fields (labels keep one `Relevance:` label)."""
        page = store.get_page(p.path)
        body = page.body if body is None else body
        if not tpl.section_present(body, "Tests and Verdict"):   # a page written before the template
            tests, runs = runs_of(p)
            body = tpl.replace_section(body, "Tests and Verdict", tpl.tests_section(p, tests, runs))
        labels = [x for x in page.labels if not x.lower().startswith("relevance:")]
        labels = (labels or ["Research Paper"]) + ([f"Relevance: {p.relevance}"] if p.relevance else [])
        store.write_page(path=p.path, title=page.title, body=body,
                         page_type=page.page_type or "source", summary=str(page.raw_frontmatter.get("summary") or ""),
                         labels=labels, topics=page.topics or None, related=page.related or None,
                         sources=([p.pdf] + [s for s in page.sources if not s.startswith("raw/papers/")]) if p.pdf
                         else (page.sources or None), extra=fields(p),
                         log_note=note or f"Updated paper {p.path}")

    def file_pdf(p: Paper, topic: str) -> str:
        """Copy the paper's PDF to raw/papers/<topic>/<Title - Authors (Year)>.pdf and point p at it; the old file
        moves to raw/papers/_replaced/ (kept, never deleted) unless another page uses it. Returns a note, or
        'Error: ...'."""
        import shutil
        from datetime import datetime

        from sophie_paper_research.library import TOPICS

        topic = topic.strip()
        if topic not in TOPICS:
            return f"Error: topic is one of: {', '.join(TOPICS)}"
        if not p.pdf or not (lib.root / p.pdf).is_file():
            p.topic = topic
            return "no PDF yet: the topic is kept for when it comes"
        dest = lib.organized_pdf(topic, p.title, p.authors, p.year)
        rel = dest.relative_to(lib.root).as_posix()
        if rel == p.pdf:
            p.topic = topic
            return f"already filed as {rel}"
        src = lib.root / p.pdf
        n = 2
        while dest.exists() and dest.read_bytes() != src.read_bytes():
            dest = dest.with_name(f"{dest.stem.rsplit(' (copy ', 1)[0]} (copy {n}).pdf")
            n += 1
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            shutil.copy2(src, dest)
        old, rel = p.pdf, dest.relative_to(lib.root).as_posix()
        others = [q for q in lib.papers() if q.pdf == old and q.slug != p.slug and q.path]
        moved = ""
        if not others and old.startswith("raw/papers/"):
            keep = lib.root / "raw" / "papers" / "_replaced" / src.name
            keep.parent.mkdir(parents=True, exist_ok=True)
            if keep.exists():
                keep = keep.with_name(f"{src.stem}-{datetime.now():%Y%m%d-%H%M%S}.pdf")
            shutil.move(str(src), str(keep))
            moved = f"; the old file is kept in {keep.relative_to(lib.root).as_posix()}"
        p.pdf, p.topic = rel, topic
        lib.index.event(p.slug, "organized", f"{old} -> {rel}")
        return f"filed as {rel}{moved}"

    def runs_of(p: Paper) -> tuple[list[dict], dict]:
        tests = lib.index.tests(p.slug)
        runs = {}
        try:
            from sophie_code.quant.home import QuantHome
            from sophie_code.quant.store import RunStore

            rs = RunStore(QuantHome.from_settings(settings))
            runs = {t["run_id"]: rs.get(t["run_id"]) for t in tests}
        except Exception:  # noqa: BLE001 - no quant extra: list the run ids without metrics
            pass
        return tests, runs

    @tool
    def papers_status(area: str = "") -> str:
        """The paper library at a glance: how many papers at each stage (candidate, fetched, read, summarized,
        scored, tested, verdict), by area, what to do next, the backlog and recent activity. Start here."""
        return board(lib, area.strip())

    @tool
    def paper_list(stage: str = "", area: str = "", min_score: int = 0, query: str = "", limit: int = 30) -> str:
        """Papers in the library, best score first: slug, year, stage, score, title. Filter by stage, area
        (wiki field, e.g. options-vol), min_score, or words in the title/authors."""
        ps = [p for p in lib.sync() if (not stage or p.status == stage) and (not area or p.area == area)
              and (p.score or 0) >= min_score
              and all(w in f"{p.title} {p.authors} {p.slug}".lower() for w in query.lower().split())]
        ps.sort(key=lambda p: (p.score is None, -(p.score or 0), p.title))
        rows = [f"- {p.slug} · {p.year or '?'} · {p.status} · {p.score if p.score is not None else '—'} · {p.title}"
                for p in ps[:limit]]
        return "\n".join(rows + ([f"({len(ps) - limit} more)"] if len(ps) > limit else [])) or "no papers match"

    @tool
    def paper_find(query: str, online: bool = True, limit: int = 5) -> str:
        """Look for a paper everywhere before adding it: the library (is there a page already?), the
        candidates backlog (is it queued?), and online (Semantic Scholar + arXiv: authors, year, DOI, an open
        PDF link). For SSRN or journal papers not found online, use web_search."""
        words = [w for w in query.lower().split() if len(w) > 2]
        mine = [p for p in lib.papers() if words and sum(w in f"{p.title} {p.authors}".lower() for w in words) >= max(1, len(words) // 2)]
        out = ["**In the library:**"] + ([f"- {p.slug} ({p.status}, page {p.path or 'none'})" for p in mine[:8]] or ["- none"])
        cands = lib.index.candidates(query=" ".join(words[:4]), status="", limit=8)
        out += ["**In the backlog:**"] + ([f"- #{c['id']} [{c['status']}] {c['title']} — {c['authors']} {c['year']} ({c['topic']})"
                                         for c in cands] or ["- none"])
        if online:
            found, problems = search.online(query, limit)
            out += ["**Online:**"] + ([search.fmt(r) for r in found] or ["- nothing found"])
            out += [f"(unavailable: {x})" for x in problems]
        return "\n".join(out)

    @tool
    def paper_fetch(url: str, slug: str, area: str, replace: bool = False) -> str:
        """Download a paper's PDF into the wiki's raw/papers/<folder>/<slug>.pdf (url may also be a PDF file on this
        machine, e.g. one the user downloaded: it is copied, never moved). slug =
        <first-author>[-<co-author>]-<year>-<short-title>, lowercase kebab-case; area = the wiki field the paper
        belongs to (options-vol, factor-investing, ...). The link must be the PDF itself, not a landing page. The
        file is checked before it goes into raw/: readable text, and the paper's title or an author on its first
        pages; a failing download is not kept. raw/ is append-only: an existing file is kept unless replace=True,
        for a PDF found to be wrong or unreadable: the old file moves to raw/papers/_replaced/ (never deleted)
        and the swap is logged."""
        import shutil
        from datetime import datetime

        from sophie_code.tools.web import DownloadError, download

        from sophie_paper_research import pdfcheck

        slug = slugify(slug)
        dest = lib.pdf_target(area.strip(), slug)
        if dest.exists() and not replace:
            return (f"Error: {dest.name} already exists in raw/ (append-only). If that file is the wrong paper or "
                    "unreadable, call again with replace=True: it is moved to raw/papers/_replaced/, not deleted.")
        incoming = lib.home / "papers" / "incoming" / f"{slug}.pdf"
        incoming.unlink(missing_ok=True)
        local = Path(url.strip().strip('"')).expanduser() if not url.startswith(("http://", "https://")) else None
        if local is not None:
            if not local.is_file():
                return f"Error: no file {local} (give the PDF's link, or a PDF file on this machine)"
            if local.read_bytes()[:4] != b"%PDF":
                return f"Error: {local.name} is not a PDF"
            incoming.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(local, incoming)
            got = {"bytes": incoming.stat().st_size}
        else:
            try:
                got = download(url, incoming)
            except DownloadError as exc:
                return f"Error: {exc}"
        p = get(slug)
        c = pdfcheck.check(incoming, p.title if p and p.path else "", p.authors if p else "")
        if not c.ok:
            incoming.unlink(missing_ok=True)
            return f"Error: not saved: {c.problem}. Look for another copy of the paper."
        moved = ""
        if dest.exists():
            old = lib.root / "raw" / "papers" / "_replaced" / f"{slug}-{datetime.now():%Y%m%d-%H%M%S}.pdf"
            old.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(old))
            moved = old.relative_to(lib.root).as_posix()
            lib.index.event(slug, "replaced", f"old PDF moved to {moved}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(incoming), str(dest))
        rel = dest.relative_to(lib.root).as_posix()
        lib.index.event(slug, "fetched", rel)
        if p and p.path:
            p.pdf, p.status = rel, later(p.status, "fetched")
            rewrite(p, note=f"PDF for {p.path} {'replaced' if moved else 'fetched'}")
        lib.sync()
        return (f"saved {rel} ({got['bytes']:,} bytes)" + (f"; the old file is in {moved}" if moved else "")
                + (f". Note: {c.note}" if c.note else "") + f". Next: paper_facts('{slug}').")

    @tool
    def paper_organize(slug: str, topic: str) -> str:
        """File a paper's PDF in its topic folder, like raw/books/: raw/papers/<topic>/<Title - Authors (Year)>.pdf
        (topic from library.TOPICS), and point its page at it. The old file moves to raw/papers/_replaced/
        (kept). For a paper that already has a page; paper_save(topic=...) does the same when writing one."""
        import re

        p = get(slug)
        if p is None or not p.path:
            return f"no page for {slug} (paper_save it with topic=...)"
        before = p.pdf
        note = file_pdf(p, topic)
        if note.startswith("Error"):
            return note
        page = store.get_page(p.path)
        body = page.body
        if before != p.pdf:
            body = re.sub(r"^- \*\*PDF:\*\* .*$", f"- **PDF:** `{p.pdf}`", body, count=1, flags=re.M)
        rewrite(p, body, note=f"Filed the PDF of {p.path} under {p.topic}")
        lib.sync()
        return f"{p.slug}: {note}"

    @tool
    def paper_read(slug: str, pages: str = "", max_chars: int = 30000) -> str:
        """Read a paper's PDF (from raw/) in page ranges, e.g. pages="1-6", then "7-14". With no pages it
        reads from the start up to max_chars and says how many pages there are. Read the paper before
        writing or regenerating its page."""
        from sophie_code.tools.documents import read

        p = get(slug)
        if p is None or not p.pdf:
            return f"no PDF for {slug} in raw/ (paper_find to look for one)"
        text = read(lib.root / p.pdf, pages=pages or None, max_chars=max_chars)
        if stage_index(p.status) < stage_index("read"):
            lib.index.event(p.slug, "read", pages or "start")
            if p.path:
                p.status = "read"
                rewrite(p, note=f"Read {p.path}")
        return text

    @tool
    def paper_save(slug: str, area: str, title: str, summary: str, overview: str, claim: str, method: str,
                   results: str, trading: str, authors: str = "", year: str = "", venue: str = "", link: str = "",
                   doi: str = "", citations: list[dict] | None = None, related: list[str] | None = None,
                   topics: list[str] | None = None, pdf: str = "", topic: str = "") -> str:
        """Write (or regenerate) a paper's page in the house template, after reading the paper.
        summary: one sentence. overview: 2-5 plain lines. claim: the testable claim, one paragraph a backtest
        could check. method: data, sample period, method. results: the key numbers, exactly as the paper
        gives them. trading: how it bears on what the user trades, and with which SOPHIE dataset it could be
        tested. citations: [{"title", "authors", "year", "why"}] worth following up (they join the backlog).
        related: wiki paths to link (concept pages, e.g. options-vol/variance-risk-premium). The score, tests
        and review table are kept and written by code. Regenerating an old page: read it first
        (wiki_read) and keep every fact and number it has that the paper supports. pdf: a PDF already in
        raw/ under another name (as papers_status / paper_list show it, e.g. "raw/papers/Some Title (2018).pdf")
        to attach to this page. topic: the paper's folder under raw/papers/ (library.TOPICS, e.g. put-writing,
        covered-calls, variance-risk-premium): its PDF is filed there as 'Title - Authors (Year).pdf', like
        raw/books/, and the staging copy moves to raw/papers/_replaced/."""
        slug = slugify(slug)
        old = get(slug)
        raw_pdf = pdf.strip().replace("\\", "/").lstrip("/")
        if raw_pdf and not (raw_pdf.startswith("raw/") and (lib.root / raw_pdf).is_file()):
            return f"Error: no file {raw_pdf} in the wiki's raw/ (give the path papers_status or paper_list shows)"
        path = old.path if old and old.path else f"{area.strip()}/{slug}"
        if old and old.path:
            lib.backup(old.path)
        p = old or Paper(slug=slug, path=path, title=title, area=area.strip())
        if not (old and old.path):
            p.area = area.strip()   # a PDF with no page yet takes the field it is saved under
        pdf = raw_pdf or p.pdf or (lib.pdf_target(p.area, slug).relative_to(lib.root).as_posix()
                                   if lib.pdf_target(p.area, slug).is_file() else "")
        p.path, p.title, p.pdf, p.claim = path, title, pdf, claim.strip()
        p.authors, p.year = authors or p.authors, str(year or p.year)
        p.venue, p.link, p.doi = venue or p.venue, link or p.link, doi or p.doi
        p.status = later(p.status if old else "fetched", "summarized")
        p.written_by = model
        filed = ""
        if (topic or p.topic) and p.pdf:
            filed = file_pdf(p, topic or p.topic)
            if filed.startswith("Error"):
                return filed
            pdf = p.pdf
        elif topic:
            p.topic = topic.strip()
        pages_now = store.load_pages()
        keep = [r.strip().removesuffix(".md") for r in (related or []) if r.strip().removesuffix(".md") in pages_now]
        dropped = [r for r in (related or []) if r.strip().removesuffix(".md") not in pages_now]
        from sophie_paper_research.library import review_page

        rel = list(dict.fromkeys(keep + ([review_page(p.area)] if review_page(p.area) in pages_now else [])))
        hist = lib.index.score_history(slug)
        tests, runs = runs_of(p)
        parts = {"Overview": overview, "Testable Claim": claim, "Method and Data": method, "Key Results": results,
                 "For Our Trading": trading}
        body = tpl.body(p, parts, citations or [], rel, why=hist[-1]["why"] if hist else None, tests=tests, runs=runs,
                        titles={r: pages_now[r].title for r in rel if r in pages_now})
        labels = ["Research Paper"] + ([f"Relevance: {p.relevance}"] if p.relevance else [])
        store.write_page(path=path, title=title, body=body, page_type="source", summary=summary, labels=labels,
                         topics=topics or [x for x in (p.area, p.year) if x], related=rel,
                         sources=[pdf] if pdf else None, extra=fields(p), log_action="ingest" if not old or not old.path else "update")
        added = sum(lib.index.add_candidate(title=c.get("title", ""), authors=c.get("authors", ""),
                                            year=str(c.get("year", "")), why=c.get("why", ""), topic=p.area,
                                            surfaced_by=slug) for c in citations or [])
        lib.index.close_candidate_by_title(title, slug)
        lib.index.event(slug, "summarized", ("regenerated" if old and old.path else "new page") + f" by {model}")
        write_review(lib, p.area, lib.sync())
        lint = store.lint()
        broken = [b for b in lint["broken_links"] if b.startswith(path)]
        return (f"saved {path} (stage {p.status}); {added} citations added to the backlog; review page updated."
                + (f" PDF {filed}." if filed else "")
                + (f" Not linked (no such page): {', '.join(dropped)}." if dropped else "")
                + (f" Broken links: {broken}" if broken else "")
                + (" Next: paper_score." if p.score is None else ""))

    def after_facts() -> str:
        return (f"\n{FACTS_NEXT}\nSOPHIE's datasets (all there is; no need to look further):"
                f"{datasets_text(settings, detail=True)}")

    @tool
    def paper_facts(slug: str) -> str:
        """The paper's facts, each cited, read from its PDF by Google NotebookLM: the claim and its numbers,
        data and sample, method, out-of-sample, costs, risk, robustness, what replication needs, admitted
        limits. Call it before paper_score (score from these facts, not from the page alone) and before writing
        a page. NotebookLM is used once: a temporary notebook gets the PDF and answers; nothing is saved (the
        notebook is left to be cleared at the account's cap), so use the facts in this turn."""
        try:
            from sophie_code.extensions import notebooklm as nlm

            nlm.ask  # noqa: B018 - SOPHIE's NotebookLM kit
        except (ImportError, AttributeError):
            return "paper_facts needs SOPHIE's NotebookLM kit (sophie-code 0.28.12 or later): update SOPHIE."
        p = get(slug)
        if p is None or not p.pdf:
            return f"no PDF for {slug} in raw/ (paper_find, paper_fetch first)"
        ready = getattr(nlm, "ready", None)
        ok, why = ready() if ready else (nlm.available(), "NotebookLM is not installed (the notebooklm CLI).")
        if not ok:
            return f"NotebookLM can't be used right now: {why}\nFor this paper, read the PDF with paper_read instead."
        from sophie_paper_research import pdfcheck

        c = pdfcheck.check(lib.root / p.pdf, p.title if p.path else "", p.authors)
        if not c.ok:
            return (f"Not sent to NotebookLM: {p.pdf}: {c.problem}. Find the right PDF (paper_find, web_search) and "
                    f"replace it: paper_fetch(url, '{p.slug}', '{p.area}', replace=True).")
        ok, nb = nlm.create(TEMP_TITLE.format(slug=p.slug))
        if not ok:
            return f"Error creating a temporary NotebookLM notebook: {nb}\nRead the PDF with paper_read instead."
        ok, sid = nlm.add_file(nb, lib.root / p.pdf, title=p.slug)
        if not ok:
            return f"Error uploading {p.pdf} to NotebookLM: {sid}\nRead the PDF with paper_read instead."
        ok, answer = nlm.ask(FACTS_PROMPT, nb, sources=[sid])
        if not ok:
            return f"Error asking NotebookLM: {answer}\nRead the PDF with paper_read instead."
        lib.index.event(p.slug, "facts", "NotebookLM, temporary notebook")
        return clean(answer) + (f"\n(PDF check: {c.note})" if c.note else "") + after_facts()

    @tool
    def paper_score(slug: str, relevance: int, evidence: int, replicable: int, risk: int, novelty: int,
                    why: dict, for_research: str) -> str:
        """Score a paper you have read, each criterion a whole number 1-5, with a short reason per criterion
        in `why` ({"relevance": "...", ...}). The 0-100 total is computed from the rubric in your
        instructions; it is stored on the page (Score section, paper_score) and in the score history, and the
        review table is re-ranked. Score again whenever you learn more (e.g. after a backtest).
        for_research: how this paper can help our research: which study or rule it informs (supports,
        contradicts, refines), what to test next and how, which data or feature it suggests we add; a few
        plain lines, concrete. "No direct use" when it has none. Written as the page's section "How It Can Help Our Research"."""
        p = get(slug)
        if p is None or not p.path:
            return f"no page for {slug}: paper_save it first"
        s = {"relevance": relevance, "evidence": evidence, "replicable": replicable, "risk": risk, "novelty": novelty}
        err = scoring.check(s)
        if err:
            return f"Error: {err}"
        if not for_research.strip():
            return "Error: for_research is needed: how this paper can help our research (or 'No direct use')."
        p.scores, p.score = s, scoring.total(s)
        p.relevance = scoring.relevance_grade(p.score)
        p.status = later(p.status, "scored")
        p.scored_by = model
        page = store.get_page(p.path)
        body = tpl.replace_section(page.body, "Score", tpl.score_section(p, why))
        body = tpl.replace_section(body, tpl.RESEARCH_SECTION, for_research)
        rewrite(p, body, note=f"Scored {p.path}: {p.score}")
        lib.index.add_score(p.slug, p.score, s, why or {})
        lib.index.event(p.slug, "scored", f"{p.score} by {model}")
        write_review(lib, p.area, lib.sync())
        return f"{p.slug}: {p.score}/100 ({p.relevance}); '{tpl.RESEARCH_SECTION}' written; review re-ranked."

    @tool
    def paper_ideas(limit: int = 5, area: str = "") -> str:
        """Strategy ideas from the library: the best scored papers not yet tested, with their testable claim
        and how they bear on our trading, plus the datasets SOPHIE has. Pick one, draft a spec with
        backtest_guide, and run it with paper_test so the result is linked to the paper."""
        ps = [p for p in lib.sync() if p.score is not None and stage_index(p.status) < stage_index("tested")
              and (not area or p.area == area)]
        ps.sort(key=lambda p: -(p.score + 5 * p.scores.get("replicable", 0)))
        if not ps:
            return "no scored, untested papers yet (paper_score some first)"
        out = [f"datasets: {datasets_text(settings)}"]
        for p in ps[:limit]:
            page = store.get_page(p.path)
            trading = tpl.section(page.body, "For Our Trading") or tpl.section(page.body, "Relevance to Personal Trading")
            claim = p.claim or tpl.section(page.body, "Testable Claim") or tpl.section(page.body, "Testable Hypothesis")
            out.append(f"\n**{p.slug}** ({p.score}/100, replicable {p.scores.get('replicable', '?')}/5)\n"
                       f"claim: {claim[:500]}\nfor us: {trading[:400]}")
        return "\n".join(out)

    @tool
    def paper_test(slug: str, spec: dict | str, claim: str = "") -> str:
        """Run a backtest that tests a paper's claim (same spec as `backtest`), and link the run to the paper:
        its page's Tests section, paper_runs, stage `tested`. claim = which claim of the paper this run
        checks. Then compare with the paper's own numbers and record paper_verdict."""
        p = get(slug)
        if p is None or not p.path:
            return f"no page for {slug}"
        try:
            from sophie_code.quant import runner
            from sophie_code.quant.home import QuantHome
            from sophie_code.quant.tools import EXPECTED
        except ImportError:
            return "backtests need the quant extra"
        home = QuantHome.from_settings(settings)
        try:
            run = runner.run_spec(home, spec, project=getattr(settings, "project", None))
        except EXPECTED as exc:
            return f"Error: {exc}"
        except RuntimeError as exc:
            return f"The engine failed: {exc}"
        spec_d = spec if isinstance(spec, dict) else json.loads(spec) if str(spec).strip().startswith("{") else {}
        lib.index.add_test(p.slug, run["run_id"], spec_d.get("name", "") or run.get("spec", {}).get("name", ""), claim)
        p.runs = list(dict.fromkeys(p.runs + [run["run_id"]]))
        p.status = later(p.status, "tested")
        tests, runs = runs_of(p)
        page = store.get_page(p.path)
        rewrite(p, tpl.replace_section(page.body, "Tests and Verdict", tpl.tests_section(p, tests, runs)),
                note=f"Tested {p.path}: run {run['run_id']}")
        lib.index.event(p.slug, "tested", run["run_id"])
        lib.sync()
        return runner.format_run(run, home) + f"\n\nlinked to {p.path}. Next: paper_verdict."

    @tool
    def paper_verdict(slug: str, verdict: str, holds: str) -> str:
        """After testing: does the paper's claim hold in SOPHIE's backtests? holds = yes | partly | no;
        verdict = one or two sentences comparing the paper's numbers with the run's (name the run ids)."""
        holds = holds.strip().lower()
        if holds not in ("yes", "partly", "no"):
            return "Error: holds is yes, partly or no"
        p = get(slug)
        if p is None or not p.path:
            return f"no page for {slug}"
        p.verdict, p.holds, p.status = verdict.strip(), holds, later(p.status, "verdict")
        p.verdict_by = model
        tests, runs = runs_of(p)
        page = store.get_page(p.path)
        rewrite(p, tpl.replace_section(page.body, "Tests and Verdict", tpl.tests_section(p, tests, runs)),
                note=f"Verdict on {p.path}: {holds}")
        lib.index.event(p.slug, "verdict", f"{holds} by {model}")
        write_review(lib, p.area, lib.sync())
        return f"{p.slug}: verdict recorded ({holds})."

    @tool
    def paper_candidates(query: str = "", topic: str = "", status: str = "open", limit: int = 20) -> str:
        """The backlog of papers worth getting (~1,200 from citations and the user's research docs): filter
        by words, topic (the backlog's topic names, listed when nothing matches) and status (open, got,
        skipped; "" for all). Check here before searching online."""
        rows = lib.index.candidates(query=query, topic=topic, status=status, limit=limit)
        if not rows:
            return "no candidates match; topics: " + ", ".join(f"{t} ({n})" for t, n in lib.index.candidate_topics().items())
        return "\n".join(f"- #{c['id']} [{c['status']}] {c['title']} — {c['authors']} {c['year']} ({c['topic']}): "
                         f"{c['why'][:160]}" for c in rows)

    @tool
    def paper_candidate(action: str, cid: int = 0, status: str = "", title: str = "", authors: str = "",
                        year: str = "", why: str = "", topic: str = "") -> str:
        """Change the backlog. action="add" with title (+authors, year, why, topic); action="set" with cid and
        status: got (when its page exists), skipped (not worth it, say why in your reply), or open."""
        if action == "add":
            ok = lib.index.add_candidate(title=title, authors=authors, year=year, why=why, topic=topic)
            return "added" if ok else "already in the backlog"
        if action == "set" and cid and status in ("got", "skipped", "open"):
            return "updated" if lib.index.set_candidate(cid, status) else f"no candidate #{cid}"
        return "Error: action is add (with title) or set (with cid and status got|skipped|open)"

    @tool
    def papers_import(dry_run: bool = True) -> str:
        """Bring the hand-made library under the plugin, once: each paper page gets its paper_* fields from
        what it already says (the body is not changed), the old Markdown backlog goes into the candidates
        table, and each field's review page is rewritten from the index. dry_run=True only counts; the real
        run backs the wiki up first."""
        rep = migrate(lib, candidates_dir(settings.home), dry_run=dry_run)
        return json.dumps(rep, indent=1)

    return [papers_status, paper_list, paper_find, paper_fetch, paper_organize, paper_read, paper_facts, paper_save, paper_score, paper_ideas,
            paper_test, paper_verdict, paper_candidates, paper_candidate, papers_import]
