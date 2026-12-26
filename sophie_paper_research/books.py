"""The book library: the books under the wiki's `raw/books/` that bear on our research, each with a `source` page. The
scope is quant strategy research in general (options and volatility first; factors, stat arb, trend, portfolio
construction, risk, ML, microstructure too).

Papers make one claim; a book covers many parts of the research at once (strikes, expirations, management,
sizing, tail risk...), so a book carries several **research labels** (`book_labels`, from `LABELS`) and the
Books tab filters by them. A book page is **not a summary of the book**: it holds only what can help the
research and the strategy (research angles and when they apply, parameters with their numbers, references). Otherwise a book follows the paper workflow, sharing its rubric and NotebookLM use:

    facts   book_facts: NotebookLM reads the whole book once (a temporary notebook) and answers `PROMPT`
    page    wiki/<field>/<slug>.md, type source, label "Book", flat book_* frontmatter written only by these tools
    score   the paper rubric (score.py), "replicable" read as: are its rules testable with SOPHIE's data
    review  synthesis/option-writing-book-review (per field), written by code from the pages
    refs    the papers a book cites join the paper backlog (candidates), surfaced_by the book

The page is the truth; there is no separate index (a few dozen books, read from the pages each time).
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from sophie_paper_research import score as scoring

BOOK_LABEL = "Book"
STAGES = ("listed", "summarized", "scored")
REVIEW_PAGES = {"options-vol": "synthesis/option-writing-book-review"}
TEMP_TITLE = "SOPHIE temp: book {slug}"
TEXT_SUFFIXES = (".pdf", ".txt", ".md")   # what NotebookLM takes as is; .epub is turned into text first

# The research labels a book can carry (several each). Keys are what the page stores; values say what fits.
LABELS = {
    "option-writing": "selling options for premium in general",
    "put-writing": "cash-secured or naked short puts",
    "covered-calls": "covered calls, buy-writes, call overwriting",
    "spreads-condors": "credit spreads, iron condors, strangles, defined-risk short premium",
    "strike-selection": "how to pick the short strike (delta, distance, premium)",
    "expiration-choice": "which days to expiry to sell, weeklies vs monthlies",
    "entry-timing": "when to sell: IV level or rank, VIX, skew, term structure, technical signals",
    "trade-management": "profit taking, buying back, stops, what to do when tested",
    "rolling": "rolling down, out or up, and its costs",
    "position-sizing": "size, margin, leverage, number of positions, Kelly",
    "tail-risk": "crashes, blowups, worst cases, hedges and wings",
    "volatility-risk-premium": "implied above realized, why selling volatility pays",
    "vix-term-structure": "VIX, VIX futures, term structure, variance products",
    "volatility-surface": "skew, smile, surface models and their dynamics",
    "greeks-hedging": "delta, gamma, vega, theta; dynamic hedging",
    "pricing-models": "Black-Scholes, binomial, stochastic vol, pricing theory",
    "backtesting-systems": "systematic rules, optimisation, backtests",
    "psychology-discipline": "trader psychology, discipline, plans",
    "earnings-events": "event and earnings volatility",
    "long-volatility": "buying options or volatility: straddles, tail hedges, long VIX",
    "directional-options": "options as directional trades: calls, puts, debit spreads, timing",
    "hedging-protection": "protecting a portfolio: puts, collars, overlays, their cost",
    # beyond options: quant strategy research in general (the user's scope, 2026-12-25)
    "factor-investing": "cross-sectional factors and premia: value, momentum, quality, low risk",
    "portfolio-construction": "optimisation, risk models, allocation, rebalancing",
    "risk-management": "drawdown control, risk limits, stops, regime risk",
    "statistical-arbitrage": "pairs, mean reversion, short-horizon signals",
    "trend-momentum": "time-series momentum, trend following, breakouts",
    "market-microstructure": "order book, execution, transaction costs, market impact",
    "machine-learning": "ML and statistical learning for signals, sizing or regimes",
    "macro-regimes": "macro cycles, rates, regimes and their effect on strategies",
    "technical-analysis": "chart patterns and indicators as testable signals",
    "behavioral-finance": "investor biases and sentiment as a source of returns",
}

PROMPT = """Answer only from this book, with a citation for every fact. If the book does not say, write "not stated". Use these headings:

Give the chapter (number and title) with every fact, not only the citation number.

0. Coverage: how much of the book is about selling or writing options (short puts, covered calls, short strangles or straddles, credit spreads, iron condors, index options)? none / a little / a lot; name the chapters.
1. Thesis: the book's main argument about selling options or volatility, with any numbers it gives.
2. Strikes: how it picks the strike (delta, distance, % OTM, premium) for short options.
3. Expiration: which days to expiry it sells and why.
4. Entry timing: VIX or implied-vol level, IV rank, skew, term structure, technical signals (RSI, trend), selling after selloffs.
5. Management: taking profits early (% of credit), buying back cheap options, stop losses, what to do when the short strike is tested or at the money.
6. Rolling: when and how (down, out, up), and what the book thinks of rolling.
7. Sizing: position size, margin, leverage, number of positions, spreading across expirations.
8. Tail risk: crashes, worst cases or blowups it describes (with numbers), hedges and protective wings.
9. Calls versus puts: any asymmetry; covered calls versus cash-secured or naked puts.
10. Evidence: backtests, data, periods and their numbers; or only examples and opinion.
11. References: papers, books and studies it cites on option selling, the volatility risk premium or volatility (author, year, title).
12. Research angles: questions or ideas the book suggests testing, and the conditions (market regime, IV or VIX level, events, time of year) where each one is meant to apply."""

def prompt_items(prompt: str = "") -> tuple[str, list[str]]:
    """A book prompt (default PROMPT) as its instruction head and its numbered questions (0-12)."""
    head, _, items = (prompt or PROMPT).partition("\n\n0. ")
    return head, ("0. " + items).split("\n")


def prompt_parts(n: int, prompt: str = "") -> list[str]:
    """PROMPT split into n questions of consecutive parts, each with the instruction head, for a book whose full
    answer is too large for NotebookLM (n=2: parts 0-6 and 7-12)."""
    head, items = prompt_items(prompt)
    if n == 2:
        k = next(i for i, x in enumerate(items) if x.startswith("7. "))
        groups = [items[:k], items[k:]]
    else:
        size = -(-len(items) // n)
        groups = [items[i:i + size] for i in range(0, len(items), size)]
    return [head + "\n\n" + "\n".join(g) for g in groups if g]


def prompt_halves() -> list[str]:
    return prompt_parts(2)


QUANT_PROMPT = """Answer only from this book, with a citation for every fact. If the book does not say, write "not stated". Use these headings:

Give the chapter (number and title) with every fact, not only the citation number.

0. Coverage: which strategies or research methods the book covers (factors, trend, mean reversion, stat arb, options, portfolio construction, risk, execution, machine learning), and how deeply; name the chapters.
1. Thesis: the book's main claims about where returns come from, with the numbers it gives.
2. Signals: each signal or rule it defines, with its exact definition, lookbacks and thresholds.
3. Data and periods: markets, instruments, sample periods, frequencies, data sources.
4. Evidence: backtests or studies and their numbers (returns, Sharpe, drawdowns, t-stats); in-sample or out-of-sample.
5. Costs and capacity: transaction costs, slippage, turnover, capacity, and how results change after costs.
6. Risk: drawdowns, crashes, crowding, regime failures, with numbers; risk limits and stops it recommends.
7. Sizing and portfolio: position sizing, leverage, volatility targeting, Kelly, diversification, rebalancing.
8. Regimes: when each strategy works or fails (market regimes, volatility, rates, crises), with the evidence.
9. Implementation: practical steps, pitfalls, overfitting and backtest biases it warns about.
10. Options and volatility: anything on options, volatility or the volatility risk premium.
11. References: papers, books and studies it cites (author, year, title).
12. Research angles: questions or ideas the book suggests testing, and the conditions where each applies."""

KINDS = ("options", "quant")


def prompt_for(kind: str) -> str:
    return QUANT_PROMPT if kind == "quant" else PROMPT


NEXT = ("These facts are not saved anywhere: use them now. Check every number and chapter you will put on the page "
        "with book_find (NotebookLM's [n] marks are not chapters, and its chapters can be wrong). Next: book_save (sections from these facts, the research "
        "labels that fit, its references; extract what helps the research, do not summarize the book), then book_score from the facts (replicable = can its rules be tested with "
        "SOPHIE's data), with for_research: which study or rule it informs and what to test.")

# Not a summary of the book: only what helps the research and the strategy (the user's call, 2026-12-25).
MODEL_SECTIONS = ("Research Angles", "Parameters and Conditions", "Evidence and Limits")
RESEARCH_SECTION = "How It Can Help Our Research"


def review_page(area: str) -> str:
    return REVIEW_PAGES.get(area, f"synthesis/{area}-book-review")


@dataclass
class Book:
    slug: str
    path: str
    title: str
    area: str
    status: str = "summarized"
    authors: str = ""
    year: str = ""
    file: str = ""                 # wiki-relative "raw/books/..."
    labels: list = field(default_factory=list)
    coverage: str = ""             # none / a little / a lot: how much of the book is about writing options
    score: int | None = None
    scores: dict = field(default_factory=dict)
    relevance: str = ""
    note: str = ""
    summary: str = ""
    updated: str = ""
    written_by: str = ""
    scored_by: str = ""

    def row(self) -> dict:
        return {k: getattr(self, k) for k in ("slug", "path", "title", "area", "status", "authors", "year", "file",
                                             "coverage", "score", "relevance", "note", "summary", "updated",
                                             "written_by", "scored_by")} | {"labels": self.labels, "scores": self.scores}


def _int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _scores(v) -> dict:
    out = {}
    for item in v if isinstance(v, list) else []:
        name, _, num = str(item).rpartition(" ")
        if name and num.isdigit():
            out[name] = int(num)
    return out


def is_book_page(page) -> bool:
    return bool(page.raw_frontmatter.get("book_status"))


def from_page(page) -> Book:
    m = page.raw_frontmatter
    labels = m.get("book_labels")
    return Book(slug=page.path.rsplit("/", 1)[-1], path=page.path, title=page.title, area=page.category,
                status=str(m.get("book_status") or "summarized"), authors=str(m.get("book_authors") or ""),
                year=str(m.get("book_year") or ""), file=str(m.get("book_file") or ""),
                labels=[str(x) for x in labels] if isinstance(labels, list) else [],
                coverage=str(m.get("book_coverage") or ""), score=_int(m.get("book_score")),
                scores=_scores(m.get("book_scores")), relevance=str(m.get("book_relevance") or ""),
                note=str(m.get("book_note") or ""), summary=page.summary, updated=str(m.get("date") or ""),
                written_by=str(m.get("book_written_by") or ""), scored_by=str(m.get("book_scored_by") or ""))


def fields(b: Book) -> dict:
    f = {"book_status": b.status, "book_authors": b.authors, "book_year": b.year, "book_file": b.file,
         "book_labels": b.labels or None, "book_coverage": b.coverage, "book_score": b.score,
         "book_scores": scoring.as_list(b.scores) if b.scores else None, "book_relevance": b.relevance,
         "book_note": b.note, "book_written_by": b.written_by, "book_scored_by": b.scored_by}
    return {k: (v if v not in ("", [], None) else None) for k, v in f.items()}


def check_labels(labels: list[str]) -> str | None:
    bad = [x for x in labels if x not in LABELS]
    return (f"unknown labels {bad}; use these: " + ", ".join(LABELS)) if bad else None


class BookLibrary:
    """Books = the wiki's book pages (book_status set); raw/books/ is where their files are."""

    def __init__(self, store):
        self.store = store
        self.root = Path(store.root)
        self.raw = self.root / "raw" / "books"

    def books(self) -> list[Book]:
        return [from_page(p) for p in self.store.load_pages().values() if is_book_page(p)]

    def get(self, slug: str) -> Book | None:
        want = slug.strip().removesuffix(".md").rsplit("/", 1)[-1]
        return next((b for b in self.books() if b.slug == want), None)

    def unread(self, words: str = "") -> list[str]:
        """Files under raw/books/ with no book page yet (wiki-relative), matching all `words` when given."""
        have = {b.file for b in self.books()}
        terms = words.lower().split()
        out = []
        for f in sorted(self.raw.rglob("*")) if self.raw.is_dir() else []:
            rel = f.relative_to(self.root).as_posix()
            if f.is_file() and rel not in have and all(t in rel.lower() for t in terms):
                out.append(rel)
        return out


# ---- the file NotebookLM reads

class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "br", "div", "h1", "h2", "h3", "h4", "li", "tr"):
            self.parts.append("\n")


def epub_text(path: Path) -> str:
    """An epub's text in reading order (its OPF spine; file order when the spine cannot be read)."""
    z = zipfile.ZipFile(path)
    names = [n for n in z.namelist() if re.search(r"\.x?html?$", n, re.I)]
    try:
        container = z.read("META-INF/container.xml").decode("utf-8", "replace")
        opf = re.search(r'full-path="([^"]+)"', container).group(1)
        base = opf.rsplit("/", 1)[0] + "/" if "/" in opf else ""
        text = z.read(opf).decode("utf-8", "replace")
        hrefs = dict(re.findall(r'<item\b[^>]*?id="([^"]+)"[^>]*?href="([^"]+)"', text))
        hrefs |= {i: h for h, i in re.findall(r'<item\b[^>]*?href="([^"]+)"[^>]*?id="([^"]+)"', text)}
        order = [base + hrefs[i] for i in re.findall(r'<itemref\b[^>]*?idref="([^"]+)"', text) if i in hrefs]
        names = [n for n in order if n in z.namelist()] or names
    except (KeyError, AttributeError):
        pass
    out = []
    for n in names:
        p = _Text()
        p.feed(z.read(n).decode("utf-8", "replace"))
        out.append("".join(p.parts))
    return re.sub(r"\n\s*\n+", "\n\n", "\n".join(out)).strip()


def readable(path: Path, tmp_dir: Path) -> tuple[Path | None, str]:
    """(a file NotebookLM can take, "") or (None, why not). An epub becomes a .txt in tmp_dir; .mobi is refused
    with the way out (an epub or PDF copy, or a text export)."""
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        return path, ""
    if suffix == ".epub":
        text = epub_text(path)
        if len(text.split()) < 1000:
            return None, f"{path.name}: the epub has almost no text ({len(text.split())} words)"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        out = tmp_dir / (path.stem[:80] + ".txt")
        out.write_text(text, encoding="utf-8")
        return out, ""
    return None, (f"{path.name}: NotebookLM does not read {suffix} files. Use an epub or PDF copy of the book if "
                  "raw/books/ has one, or a text export (e.g. calibre's ebook-convert) saved as .txt.")


# ---- checking a fact in the book itself

CHAPTER = re.compile(r"^\s*(chapter\s+\w+[^\n]{0,60}|part\s+[ivx\d]+[^\n]{0,50}|appendix[^\n]{0,50})", re.I)


def sections(path: Path) -> list[tuple[str, str]]:
    """The book as (where, text) pieces: PDF pages ("p. 14 · Chapter 2"), epub documents in reading order. The
    chapter is the last chapter heading that opened a page (a table of contents does not count: its page lists
    several)."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        out, chapter = [], ""
        for i, page in enumerate(PdfReader(str(path)).pages, 1):
            text = page.extract_text() or ""
            m = CHAPTER.search(text[:300])
            toc = m and (re.search(r"\.{4,}|…{2,}", m.group(1)) or len(re.findall(r"chapter\s+\d+", text, re.I)) > 2)
            if m and not toc:   # a contents page (dot leaders, several chapters) does not open a chapter
                chapter = re.sub(r"\s+", " ", m.group(1)).strip()
            out.append((f"p. {i}" + (f" · {chapter}" if chapter else ""), text))
        return out
    if suffix == ".epub":
        text = epub_text(path)
        parts = re.split(r"(?im)^(?=\s*chapter\s+\w+)", text)
        return [(f"section {i}: {clip_line(t)}", t) for i, t in enumerate(parts, 1) if t.strip()]
    text = path.read_text(encoding="utf-8", errors="replace")
    parts = re.split(r"(?im)^(?=\s*chapter\s+\w+)", text)
    return [(f"section {i}: {clip_line(t)}", t) for i, t in enumerate(parts, 1) if t.strip()]


def clip_line(text: str, n: int = 60) -> str:
    line = next((x.strip() for x in text.splitlines() if x.strip()), "")
    return line[:n]


WINDOW, OVERLAP = 4000, 600


def windows(pieces: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Long pieces (an epub that comes out as one section) cut into overlapping windows, so a search finds every
    place and the words must stand near each other; the label says roughly where ("... · ~12% in")."""
    out = []
    for where, text in pieces:
        flat = re.sub(r"\s+", " ", text)
        if len(flat) <= WINDOW + OVERLAP:
            out.append((where, flat))
            continue
        for start in range(0, len(flat), WINDOW):
            out.append((f"{where} · ~{100 * start // len(flat)}% in", flat[max(0, start - OVERLAP):start + WINDOW]))
    return out


def find(path: Path, words: str, limit: int = 8, around: int = 160) -> list[dict]:
    """Where the book says something: every piece holding all the words (case ignored; a phrase in quotes must
    appear as written), with its page and chapter and a passage around the first word."""
    phrases = re.findall(r'"([^"]+)"', words)
    terms = [t.lower() for t in phrases + re.sub(r'"[^"]+"', " ", words).split()]
    hits, seen = [], set()
    for where, flat in windows(sections(path)):
        low = flat.lower()
        if terms and all(t in low for t in terms):
            k = low.find(terms[0])
            passage = flat[max(0, k - around):k + len(terms[0]) + around].strip()
            key = flat[max(0, k - 60):k + len(terms[0]) + 60]
            if key in seen:
                continue   # the same place, seen again through a window's overlap
            seen.add(key)
            hits.append({"where": where, "passage": passage})
            if len(hits) >= limit:
                break
    return hits


# ---- the page

def header(b: Book) -> str:
    lines = [f"- **Authors:** {b.authors or 'not known'}", f"- **Year:** {b.year or 'not known'}",
             f"- **File:** `{b.file}`" if b.file else "- **File:** not in raw/books/",
             f"- **Research labels:** {', '.join(b.labels) or 'none yet'}",
             f"- **Option-writing coverage:** {b.coverage or 'not stated'}"]
    return "\n".join(lines + ([f"- **Written by:** {b.written_by}"] if b.written_by else []))


def score_section(b: Book, why: dict | None = None) -> str:
    if not b.scores:
        return "Not scored yet."
    rows = ["| Criterion | Weight | Score | Why |", "|---|---:|---:|---|"]
    for k, w, *_ in scoring.RUBRIC:
        if k in b.scores:
            rows.append(f"| {k} | {w}% | {b.scores[k]}/5 | {(why or {}).get(k, '').replace('|', '/')} |")
    by = f" · scored by {b.scored_by}" if b.scored_by else ""
    return f"**{b.score}/100** ({b.relevance or scoring.relevance_grade(b.score or 0)} relevance){by}\n\n" + "\n".join(rows)


def body(b: Book, parts: dict, references: list[dict], related: list[str], titles: dict, score_text: str,
         research: str = "") -> str:
    out = [header(b), ""]
    for name in MODEL_SECTIONS:
        out += [f"## {name}", (parts.get(name) or "").strip() or "_to do_", ""]
    out += ["## Score", score_text, ""]
    if research.strip():
        out += [f"## {RESEARCH_SECTION}", research.strip(), ""]
    out.append("## References to Follow Up")
    for c in references:
        who = ", ".join(x for x in (c.get("authors", ""), str(c.get("year", ""))) if x)
        out.append(f"- **{c.get('title', '').strip()}**" + (f" ({who})" if who else "")
                   + (f" — {c['why'].strip()}" if c.get("why") else ""))
    if not references:
        out.append("None noted.")
    out += ["", "## Related Reading"] + [f"- [[{r}|{titles[r]}]]" if titles.get(r) else f"- [[{r}]]" for r in related]
    return "\n".join(out) + "\n"


def review_body(area: str, books: list[Book]) -> str:
    ranked = sorted(books, key=lambda b: (b.score is None, -(b.score or 0), b.title))
    rows = ["| Book | Year | Score | Coverage | Research labels | Why |", "|---|---|---:|---|---|---|"]
    for b in ranked:
        title = b.title.replace("|", "/")
        why = (b.note or b.summary).replace("|", "/").replace("\n", " ")
        rows.append(f"| [[{b.path}|{title}]] | {b.year} | {b.score if b.score is not None else '—'} | "
                    f"{b.coverage or '—'} | {', '.join(b.labels)} | {why[:180]} |")
    scored = sum(b.score is not None for b in books)
    by_label = {}
    for b in books:
        for x in b.labels:
            by_label.setdefault(x, []).append(b)
    lines = [f"- **{x}** ({len(bs)}): " + ", ".join(f"[[{b.path}|{b.title.replace('|', '/')}]]" for b in
                                                     sorted(bs, key=lambda b: -(b.score or 0)))
             for x, bs in sorted(by_label.items(), key=lambda kv: -len(kv[1]))]
    return (f"## Overview\n\nEvery book in `{area}` with a page, ranked by its score (0-100, the same rubric as the "
            f"papers; replicable = its rules can be tested with SOPHIE's data); {scored} of {len(books)} scored. "
            "Written by the paper research plugin from the books' own pages: change a book's page (or score), not "
            "this table.\n\n" + "\n".join(rows) + "\n\n## By Research Label\n\n" + "\n".join(lines) + "\n")
