"""The book tools: find a book in raw/books/, have NotebookLM pull out what bears on the research, write the
page (research insights, not a summary), score it, and keep the field's book review current."""

from __future__ import annotations

import tempfile
from pathlib import Path

from langchain_core.tools import tool

from sophie_paper_research import books as bk
from sophie_paper_research import score as scoring
from sophie_paper_research.facts import clean
from sophie_paper_research.library import Library, later, slugify

ASK_BEFORE = ["book_facts", "book_save"]


def too_large(answer: str) -> bool:
    return "toolarge" in answer.lower().replace(" ", "")


def ask_split(nlm, nb: str, sid: str, prompt: str = "") -> tuple[bool, str]:
    """Ask the book question; when NotebookLM refuses the answer as too large (a long book), ask it in 2, then 4,
    then 13 parts (one per question), keeping every part that comes back. A part that still fails says so."""
    prompt = prompt or bk.PROMPT
    ok, answer = nlm.ask(prompt, nb, sources=[sid], timeout=420)
    if ok or not too_large(answer):
        return ok, answer
    n_items = len(bk.prompt_items(prompt)[1])
    for n in (2, 4, n_items):
        parts = [nlm.ask(q, nb, sources=[sid], timeout=420) for q in bk.prompt_parts(n, prompt)]
        if not any(not o and too_large(a) for o, a in parts) or n == n_items:
            break
    if not any(o for o, _ in parts):
        return False, parts[0][1]
    return True, "\n\n".join(a if o else f"(this part failed: {a[:200]})" for o, a in parts)


def write_review(books: bk.BookLibrary, area: str, batch: bool = False) -> str:
    items = [b for b in books.books() if b.area == area]
    path = bk.review_page(area)
    existing = books.store.get_page(path)
    books.store.write_page(path=path, title=existing.title if existing else f"{area} books: ranked", page_type="synthesis",
                           body=bk.review_body(area, items),
                           summary=f"Every {area} book with a page, ranked by score, with its research labels.",
                           labels=[bk.BOOK_LABEL], topics=["book review", area], related=[b.path for b in items][:60],
                           log_action="update", log_note=f"Rewrote {path} from the book pages", batch=batch)
    return path


def book_card(b: bk.Book) -> str:
    return (f"**{b.title}** — {b.authors or '?'} ({b.year or '?'}) · {b.path} · score "
            f"{b.score if b.score is not None else '—'} · coverage {b.coverage or '?'} · labels {', '.join(b.labels) or '—'}")


def make_book_tools(lib: Library, settings, model: str) -> list:
    store = lib.store
    books = bk.BookLibrary(store)

    def rewrite(b: bk.Book, body: str, note: str) -> None:
        page = store.get_page(b.path)
        store.write_page(path=b.path, title=page.title, body=body, page_type="source",
                         summary=str(page.raw_frontmatter.get("summary") or ""),
                         labels=[bk.BOOK_LABEL] + ([f"Relevance: {b.relevance}"] if b.relevance else []),
                         topics=page.topics or None, related=page.related or None, sources=page.sources or None,
                         extra=bk.fields(b), log_note=note)

    @tool
    def book_list(query: str = "", label: str = "", unread: bool = False) -> str:
        """The books with a page (by score; filter by words or one research label), or, unread=True, the files in
        raw/books/ that have no page yet (matching the words), e.g. to find an option book to read next."""
        if unread:
            files = books.unread(query)
            return "\n".join(files[:80]) + (f"\n… {len(files) - 80} more" if len(files) > 80 else "") if files else "none"
        bs = [b for b in books.books() if (not label or label in b.labels)
              and all(w in f"{b.title} {b.authors} {b.slug}".lower() for w in query.lower().split())]
        bs.sort(key=lambda b: (b.score is None, -(b.score or 0), b.title))
        return "\n".join(book_card(b) for b in bs) or "no book pages match (book_list(unread=True) for the files)"

    @tool
    def book_facts(file: str, kind: str = "options") -> str:
        """What a book says that bears on our research, each fact cited, read from the whole book by Google
        NotebookLM: coverage, thesis, strikes, expirations, entry timing, management, rolling, sizing, tail risk,
        calls vs puts, evidence, references. file = the book under raw/books/ (as book_list(unread=True) shows it).
        PDF, epub (turned into text) and text files; not .mobi. NotebookLM is used once (a temporary notebook,
        nothing kept), so use the facts in this turn: book_save, then book_score. kind: "options" (the option and
        volatility questions) or "quant" (any other quant strategy book: signals, data, evidence, costs, risk,
        sizing, regimes, implementation)."""
        if kind not in bk.KINDS:
            return f"Error: kind is one of {', '.join(bk.KINDS)}"
        try:
            from sophie_code.extensions import notebooklm as nlm
        except ImportError:
            return "book_facts needs SOPHIE's NotebookLM kit: update SOPHIE."
        rel = file.strip().replace("\\", "/").lstrip("/")
        path = lib.root / rel
        if not (rel.startswith("raw/books/") and path.is_file()):
            return f"Error: no file {rel} under raw/books/ (book_list(unread=True) lists them)"
        ok, why = nlm.ready()
        if not ok:
            return f"NotebookLM can't be used right now: {why}"
        with tempfile.TemporaryDirectory() as tmp:
            up, why = bk.readable(path, Path(tmp))
            if up is None:
                return f"Not sent to NotebookLM: {why}"
            slug = slugify(path.stem, 60)
            ok, nb = nlm.create(bk.TEMP_TITLE.format(slug=slug))
            if not ok:
                return f"Error creating a temporary NotebookLM notebook: {nb}"
            ok, sid = nlm.add_file(nb, up, title=slug)
            if not ok:
                return f"Error uploading {rel} to NotebookLM: {sid}"
        ok, answer = ask_split(nlm, nb, sid, bk.prompt_for(kind))
        if not ok:
            return f"Error asking NotebookLM: {answer}"
        return clean(answer) + "\n\n" + bk.NEXT + "\nResearch labels (several may fit): " + \
            "; ".join(f"{k} ({v})" for k, v in bk.LABELS.items())

    @tool
    def book_find(file: str, words: str, limit: int = 8) -> str:
        """Check a fact in the book itself: the pages (PDF) or sections (epub, text) that hold all the words, with
        the chapter and the passage. Use it on every number and chapter before book_save: NotebookLM's citation
        marks are not chapters. A phrase in double quotes must appear as written, e.g. '"one week" 0.10'."""
        rel = file.strip().replace("\\", "/").lstrip("/")
        path = lib.root / rel
        if not (rel.startswith("raw/books/") and path.is_file()):
            return f"Error: no file {rel} under raw/books/"
        if path.suffix.lower() not in (".pdf", ".epub", ".txt", ".md"):
            return f"Error: book_find reads PDF, epub and text files, not {path.suffix}"
        hits = bk.find(path, words, limit=limit)
        return "\n".join(f"- {h['where']}: …{h['passage']}…" for h in hits) or f"not found: {words}"

    @tool
    def book_save(slug: str, area: str, title: str, file: str, summary: str, labels: list[str], coverage: str,
                  angles: str, parameters: str, evidence: str, authors: str = "", year: str = "",
                  references: list[dict] | None = None, related: list[str] | None = None) -> str:
        """Write (or rewrite) a book's page from its facts (book_facts). Not a summary of the book: only what helps
        the research and the strategy. slug: <author>-<short-title>. file: the book under raw/books/. summary: one
        sentence on what the book offers our research. labels: every research label the book has something on
        (book_facts lists them). coverage: none | a little | a lot (how much is about writing options).
        angles: the research angles the book offers: each idea or question worth testing, when (market regime, IV or
        VIX level, event) it is meant to apply, and which of our rules or studies it bears on; ### label headings,
        each point with its chapter.
        parameters: a Markdown table of every parameter the book gives (delta, % OTM, DTE, profit target, stop,
        roll trigger, size, IV or VIX threshold...): | parameter | value | when | chapter |.
        evidence: what the book's claims rest on (backtests, periods, examples, opinion) and its limits.
        references: [{"title", "authors", "year", "why"}] papers or books it cites worth getting (papers join the
        paper backlog). related: wiki paths to link. The score is kept and written by book_score."""
        slug = slugify(slug)
        rel = file.strip().replace("\\", "/").lstrip("/")
        if not (rel.startswith("raw/books/") and (lib.root / rel).is_file()):
            return f"Error: no file {rel} under raw/books/"
        if err := bk.check_labels(labels):
            return f"Error: {err}"
        if coverage not in ("none", "a little", "a lot"):
            return "Error: coverage is none, a little or a lot"
        old = books.get(slug)
        path = old.path if old else f"{area.strip()}/{slug}"
        if old:
            lib.backup(path)
        elif err := lib.taken(path):
            return f"Error: {err}"
        b = old or bk.Book(slug=slug, path=path, title=title, area=area.strip())
        b.title, b.file, b.labels, b.coverage = title, rel, list(dict.fromkeys(labels)), coverage
        b.authors, b.year, b.written_by = authors or b.authors, str(year or b.year), model
        b.status = "scored" if b.score is not None else "summarized"
        pages_now = store.load_pages()
        review = bk.review_page(b.area)
        rel_paths = [r.strip().removesuffix(".md") for r in (related or [])]
        keep = [r for r in rel_paths if r in pages_now]
        dropped = [r for r in rel_paths if r not in pages_now]
        links = list(dict.fromkeys(keep + ([review] if review in pages_now else [])))
        page = store.get_page(path) if old else None
        from sophie_paper_research import pages as tpl

        score_text = tpl.section(page.body, "Score") if page else "Not scored yet."
        research = tpl.section(page.body, bk.RESEARCH_SECTION) if page else ""
        text = bk.body(b, {"Research Angles": angles, "Parameters and Conditions": parameters, "Evidence and Limits": evidence},
                       references or [], links, {r: pages_now[r].title for r in links if r in pages_now},
                       score_text or "Not scored yet.", research)
        store.write_page(path=path, title=title, body=text, page_type="source", summary=summary,
                         labels=[bk.BOOK_LABEL] + ([f"Relevance: {b.relevance}"] if b.relevance else []),
                         topics=labels, related=links, sources=[rel], extra=bk.fields(b),
                         log_action="update" if old else "ingest", log_note=f"Book page {path} by {model}")
        added = sum(lib.index.add_candidate(title=c.get("title", ""), authors=c.get("authors", ""),
                                            year=str(c.get("year", "")), why=c.get("why", ""), topic=b.area,
                                            surfaced_by=f"book:{slug}") for c in references or [])
        lib.index.event(f"book:{slug}", "book saved", f"{'rewritten' if old else 'new page'} by {model}")
        write_review(books, b.area)
        return (f"saved {path}; {added} references added to the paper backlog; book review updated."
                + (f" Not linked (no such page): {', '.join(dropped)}." if dropped else "")
                + ("" if b.score is not None else " Next: book_score."))

    @tool
    def book_score(slug: str, relevance: int, evidence: int, replicable: int, risk: int, novelty: int, why: dict,
                   for_research: str) -> str:
        """Score a book from its facts with the paper rubric, each criterion 1-5 with a reason in `why`.
        replicable: can its rules be tested with SOPHIE's datasets and engines. evidence: a book of examples and
        opinion is a 1-2; real backtests over long periods score higher. for_research: how it can help our research
        (which study or rule it informs, what to test, what data to add); the page's "How It Can Help Our Research"."""
        b = books.get(slug)
        if b is None:
            return f"no book page {slug}: book_save it first"
        s = {"relevance": relevance, "evidence": evidence, "replicable": replicable, "risk": risk, "novelty": novelty}
        if err := scoring.check(s):
            return f"Error: {err}"
        if not for_research.strip():
            return "Error: for_research is needed (or 'No direct use')."
        b.scores, b.score = s, scoring.total(s)
        b.relevance, b.status, b.scored_by = scoring.relevance_grade(b.score), later("summarized", "scored"), model
        from sophie_paper_research import pages as tpl

        page = store.get_page(b.path)
        text = tpl.replace_section(page.body, "Score", bk.score_section(b, why))
        if not tpl.section_present(text, bk.RESEARCH_SECTION):   # its place: before the references
            text = text.replace("## References to Follow Up", f"## {bk.RESEARCH_SECTION}\n_\n\n## References to Follow Up", 1)
        text = tpl.replace_section(text, bk.RESEARCH_SECTION, for_research)
        rewrite(b, text, f"Scored book {b.path}: {b.score}")
        lib.index.add_score(f"book:{b.slug}", b.score, s, why or {})
        lib.index.event(f"book:{b.slug}", "book scored", f"{b.score} by {model}")
        write_review(books, b.area)
        return f"{b.slug}: {b.score}/100 ({b.relevance}); '{bk.RESEARCH_SECTION}' written; book review re-ranked."

    return [book_list, book_facts, book_find, book_save, book_score]
