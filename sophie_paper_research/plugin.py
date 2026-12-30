"""SOPHIE plugin entry point (`sophie_code.plugins` group): on whenever a wiki is configured."""

from __future__ import annotations

from sophie_paper_research import score as scoring
from sophie_paper_research.library import STAGES, Library
from sophie_paper_research.book_tools import ASK_BEFORE as BOOK_ASK_BEFORE
from sophie_paper_research.book_tools import make_book_tools
from sophie_paper_research.repo_tools import ASK_BEFORE as REPO_ASK_BEFORE
from sophie_paper_research.repo_tools import make_repo_tools
from sophie_paper_research.media_tools import ASK_BEFORE as MEDIA_ASK_BEFORE
from sophie_paper_research.media_tools import make_media_tools
from sophie_paper_research.tools import ASK_BEFORE, board, card, make_tools, model_name

PROMPT = """## Paper research (the paper_* tools)
The wiki is the paper library: each paper is a `source` page (`wiki/<field>/<slug>.md`, slug
`<first-author>[-<co-author>]-<year>-<short-title>`) with its PDF in `raw/papers/`. Its stage, score, runs
and verdict live in the page's `paper_*` fields, written only by these tools; never edit those fields, the
Score or Tests sections, or a `*-paper-review` page by hand.

Stages: {stages}.

**Where are we / what next:** `papers_status` (counts, next steps, backlog, recent activity); `paper_list`.
**Add a paper:** `paper_find` (library, backlog, Semantic Scholar + arXiv) → `paper_fetch` the PDF →
`paper_facts` (or `paper_read` it in page ranges) → `paper_save` → `paper_score`.
**Topic folder:** give `paper_save` a `topic` (put-writing, covered-calls, collars-and-hedging, variance-risk-premium,
vix-and-volatility, skew-and-tail-risk, 0dte-and-short-dated, option-returns-and-pricing, index-documents,
performance-measurement, factor-investing, portfolio-optimization, market-making, machine-learning, chinese-a-share): the PDF is filed
as raw/papers/<topic>/<Title - Authors (Year)>.pdf, like raw/books/. `paper_organize` does it for an existing page.
**Regenerate an old page:** `wiki_read` the old page, `paper_read` the PDF, then `paper_save` in the template;
keep every fact and number of the old page that the paper supports, drop padding and repetition.
**Facts first:** `paper_facts` has NotebookLM read the whole PDF and return its facts, each cited (claim and
numbers, data, out-of-sample, costs, risk, replication, limits). NotebookLM is used once: nothing of it is kept, so
use the facts in the same turn. Score and write pages from them, not from an old page alone.
**What it means for us:** every `paper_score` writes `for_research`, how the paper can help our research (which
study or rule it informs, what to test next, what data or feature to add): the page's "How It Can Help Our Research".
**In a research project** papers and books are step 2 of the nine research steps (`research/rules` in your own wiki): each one read gets a
row in the project's plan page (data, method, workflow, validation, result, weak points), and `paper_test` serves step 5.
**Score** each criterion 1-5 with a reason ({rubric_weights}); be strict, most papers are not a 5:
{rubric}
**Strategy ideas:** `paper_ideas` → draft a spec with `backtest_guide` → `paper_test` (the run is linked to
the paper) → compare with the paper's own numbers → `paper_verdict` (yes / partly / no).
**Backlog:** `paper_candidates` before searching online; `paper_candidate` to add or close one.
Report numbers from the paper or a run exactly; never invent a result, a page or a citation.

## Books (the book_* tools)
Books under `raw/books/` get a `source` page too (label "Book", `book_*` fields written only by these tools), but
**not a summary**: only what helps the research and the strategy: the research angles and when each applies, the
parameters with their numbers, the evidence behind them, and the references (papers join the backlog). A book
carries several research labels. `book_list(unread=True)` → `book_facts(file)` (NotebookLM, once) →
`book_save` → `book_score` (the paper rubric; replicable = its rules are testable with our data). The ranking is
`synthesis/option-writing-book-review`, written by code.
"""

CATALOGUE_PROMPT = """## GitHub repos (the repo_* tools)
Open-source GitHub repositories referenced in our notes get a `source` page too (label "GitHub Repo", `repo_*`
fields written only by these tools), with a category (`framework`, `data-source`, `risk-model`, `agent-skills`,
`reference-code`, `infrastructure`) and status (`in-use`, `tried`, `screened`, `open`, `reference`, `rejected`).
`repo_list` → `repo_save` → `repo_score` (the paper rubric; replicable = easy to install, run and integrate with
SOPHIE's data/engines). The ranking is `synthesis/github-repos-review`, written by code.

## Quant media (the media_* tools)
Websites, blogs, YouTube channels, Bilibili tracks, podcasts, and newsletters worth tracking get a `source` page
too (label "Media", `media_*` fields written only by these tools), with a type (`website`, `youtube`, `bilibili`,
`podcast`, `newsletter`) and status (`active`, `recommended`, `occasional`, `archived`, `rejected`).
`media_list` → `media_save` → `media_score`. The ranking is `synthesis/quant-media-review`, written by code.
"""


def prompt() -> str:
    weights = ", ".join(f"{k} {w}%" for k, w, *_ in scoring.RUBRIC)
    return PROMPT.format(stages=" → ".join(STAGES), rubric=scoring.rubric_text(), rubric_weights=weights)


def _command(lib: Library):
    from sophie_code.extensions.plugins import list_command

    def rows(arg):
        papers = lib.sync()
        if arg in STAGES:
            papers = [p for p in papers if p.status == arg]
        elif arg:
            papers = [p for p in papers if arg.lower() in f"{p.title} {p.slug} {p.area}".lower()]
        papers.sort(key=lambda p: (p.score is None, -(p.score or 0), p.path is None, p.title))
        return [(p.slug, f"{p.title[:70]} · {p.year or '?'} · {p.status} · {p.score if p.score is not None else '—'}")
                for p in papers]

    def card_of(slug):
        p = lib.get(slug)
        return card(p, lib.index.events(p.slug, 8)) if p else f"no paper {slug}"

    def board_(app):
        app.markdown(board(lib))

    def import_(app):
        app.submit("Import the paper library: run papers_import with dry_run=True, show me the counts, "
                   "and run it for real if I agree.", shown="/papers import")

    return list_command("/papers", "[n | next | all | <stage> | <words> | import]",
                        "the paper library: numbered by score; a paper's card; what to do next",
                        rows=rows, card=card_of, hint="type a number for a paper's card · /papers next · /papers <stage>",
                        empty="no papers match", actions={"next": board_, "status": board_, "import": import_})


def _library(ctx) -> Library | None:
    """The wiki's paper library, or None without a wiki. wiki_write_page then refuses its pages and names the tool that owns them."""
    from sophie_code.extensions import wiki
    from sophie_code.extensions.wiki import WikiStore, resolve_wiki_root

    root = resolve_wiki_root(getattr(ctx.settings, "wiki_dir", None), ctx.cwd)
    if root is None:
        return None
    wiki.OWNED_PAGES["paper_"] = "paper_save (and paper_score / paper_verdict for the code-written sections)"
    wiki.OWNED_PAGES["book_"] = "book_save (and book_score for the Score section)"
    wiki.OWNED_PAGES["repo_"] = "repo_save (and repo_score for the Score section)"
    wiki.OWNED_PAGES["media_"] = "media_save (and media_score for the Score section)"
    return Library(WikiStore(root), ctx.settings.home)


def load(ctx):
    from sophie_code.extensions import plugins

    plugins.require_api(1, "sophie-paper-research")
    lib = _library(ctx)
    if lib is None:
        return None
    return plugins.Plugin(name="papers", tools=make_tools(lib, ctx.settings) + make_book_tools(lib, ctx.settings, model_name(ctx.settings)),
                          ask_before=list(ASK_BEFORE) + BOOK_ASK_BEFORE, prompt=prompt(), commands=[_command(lib)])


def load_catalogue(ctx):
    """The GitHub repo and media lists, on their own: papers and books are step 2 of every research project, these are not,
    so a project with an area leaves them out (Plugin.kinds; `/project tools catalogue` loads them there)."""
    from sophie_code.extensions import plugins

    plugins.require_api(4, "sophie-paper-research's catalogue")
    lib = _library(ctx)
    if lib is None:
        return None
    model = model_name(ctx.settings)
    return plugins.Plugin(name="catalogue", tools=make_repo_tools(lib, ctx.settings, model) + make_media_tools(lib, ctx.settings, model),
                          ask_before=REPO_ASK_BEFORE + MEDIA_ASK_BEFORE, prompt=CATALOGUE_PROMPT, kinds=("library",))
