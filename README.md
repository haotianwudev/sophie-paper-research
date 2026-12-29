# sophie-paper-research

Paper research for [SOPHIE](https://github.com/haotianwudev/sophie-code), the terminal research agent:
find, fetch, read, summarize, score and backtest research papers, with the library kept in an LLM Wiki
(a `wiki/` of Markdown pages plus `raw/` sources).

It is a SOPHIE plugin in its own repo. SOPHIE finds it through two entry points:
`sophie_code.plugins` (15 `paper_*`, 5 `book_*`, 3 `repo_*` and 3 `media_*` tools, prompt sections, `/papers`; the repo and media tools are a second plugin, `catalogue`, which a research project leaves out unless `/project tools catalogue`) and `sophie_code.viewer_tabs`
(the viewer's **Papers**, **Books**, **Repos** and **Media** tabs). It also has a small command line, `sophie-papers`.

## Install

**With SOPHIE** (the usual way): it is SOPHIE's `papers` extra, included in `all`. In the sophie-code repo:

```
uv sync --all-extras
```

SOPHIE turns it on whenever a wiki is configured (`SOPHIE_WIKI_DIR` in SOPHIE's `.env`). Then ask SOPHIE,
e.g. "where are we with the papers?", "add the paper on why puts are expensive", "score the unscored
papers", "which papers should we test?", or type `/papers`.

**On its own** (to develop or test): this repo pulls SOPHIE from GitHub as a dev dependency.

```
uv sync
uv run pytest
uv run sophie-papers status
```

## Command line

```
sophie-papers status                 stages, what to do next, the backlog
sophie-papers list [--stage S] [--area A] [--min-score N]
sophie-papers show <slug>            a paper's card and history
sophie-papers find "<query>"         library, backlog, Semantic Scholar, arXiv (--offline: no web)
sophie-papers candidates [words] [--topic T]
sophie-papers import [--yes]         bring a hand-made library under the plugin (dry run without --yes)
sophie-papers paper-fetch <link or file.pdf> <slug> <area> [--replace]  a PDF into raw/papers/ (checked; a file is copied)
sophie-papers paper-facts <slug>                 NotebookLM reads the paper once, prints its facts
sophie-papers paper-read <slug> [--pages 1-6]    the PDF text, to check a number
sophie-papers paper-save|paper-score|paper-verdict <args.json> [--by M]  the tool, labelled with who did it
sophie-papers paper-organize <mapping.json> [--yes]   file PDFs in topic folders ({slug: topic}; dry run without --yes)
sophie-papers book-list [words] [--label L] [--unread]
sophie-papers book-facts <raw/books/...>      NotebookLM reads the book once, prints its facts
sophie-papers book-find <raw/books/...> "<words>"  check a fact in the book: page, chapter, passage
sophie-papers book-save <args.json> [--by M]  write a book page (book_save's arguments as JSON)
sophie-papers book-score <args.json> [--by M] score it
```

The book-* commands let another agent run the book workflow without SOPHIE (Claude Code's `book-research`
skill does); `--by` names the model that wrote or scored the page.

It reads SOPHIE's settings (`SOPHIE_WIKI_DIR`, `SOPHIE_HOME`; or `--wiki`, `--home`). Reading, writing
and scoring papers is done by SOPHIE with the tools, or from outside SOPHIE (e.g. Claude Code) with the `paper-*`
commands: `--by` names the model that did the work, shown on the page like SOPHIE's own.

## The model

| What | Where | Written by |
|---|---|---|
| a paper | a `source` page `wiki/<field>/<slug>.md` in the house template | `paper_save` (SOPHIE writes the prose) |
| its state | flat `paper_*` frontmatter on that page (`paper_status`, `paper_score`, `paper_scores`, `paper_runs`, `paper_verdict`, …) | the tools only |
| its PDF | `raw/papers/<topic>/<Title - Authors (Year)>.pdf`, like `raw/books/` (append-only; `paper_fetch` stages it as `raw/papers/<folder>/<slug>.pdf`) | `paper_fetch`, then `paper_save(topic=...)` or `paper_organize` |
| index, history, backlog | `SOPHIE_HOME/papers/papers.sqlite`: `papers` (rebuilt from the pages), `events`, `scores`, `tests`, `candidates` | the tools |
| a field's ranking | `synthesis/<field>-paper-review` (options-vol: `synthesis/option-writing-paper-review`) | code, from the index |
| page backups | `SOPHIE_HOME/papers/history/` (before every rewrite; a tarball before an import) | the tools |

Paper pages belong to the plugin: it claims the `paper_` prefix in SOPHIE's `wiki.OWNED_PAGES`, so the
generic `wiki_write_page` refuses them and names `paper_save` (SOPHIE ≥ 0.27.3). `paper_save(pdf=...)`
attaches a PDF already in `raw/` under another name; raw files are never renamed.

The page is the truth for a paper's current state; the database keeps what pages cannot: history,
tests and the backlog. `sync()` rebuilds the index from the pages at any time.

Stages: candidate → fetched → read → summarized → scored → tested → verdict (never moves back).

**PDFs are filed like the books:** `raw/papers/<topic>/<Title - Authors (Year)>.pdf`, one folder per topic
(`library.TOPICS`: put-writing, covered-calls, collars-and-hedging, variance-risk-premium, vix-and-volatility,
skew-and-tail-risk, 0dte-and-short-dated, option-returns-and-pricing, index-documents, performance-measurement,
factor-investing, portfolio-optimization, market-making, machine-learning; each maps to a field). `paper_save(topic=...)`
files a newly fetched PDF there and `paper_organize` an existing one; the earlier file moves to `raw/papers/_replaced/`,
so nothing in `raw/` is lost. The topic is the page's `paper_topic`.

Every page says which model did the research: `paper_save`, `paper_score` and `paper_verdict` write the model SOPHIE runs on (`provider/model`, current after `/model`) into `paper_written_by`, `paper_scored_by` and `paper_verdict_by`, show it on the page ("Written by", "scored by", the verdict's "by"), and add it to the history event. A re-save keeps who scored; scoring again replaces it.

## Tools (* asks first)

Books: `book_list`, `book_facts`*, `book_find`, `book_save`*, `book_score` (see Books). Papers: `papers_status`, `paper_list`, `paper_find` (library + backlog + Semantic Scholar + arXiv), `paper_fetch`*,
`paper_read`, `paper_facts`*, `paper_save`*, `paper_score`, `paper_ideas`, `paper_test`, `paper_verdict`,
`paper_candidates`, `paper_candidate`, `papers_import`*.

## Repos and media

Open-source repositories (`repo_list`, `repo_save`*, `repo_score`) and quant websites, channels, podcasts and newsletters
(`media_list`, `media_save`*, `media_score`) get a scored page like the books, in flat `repo_*` / `media_*` frontmatter.
The rankings, `synthesis/github-repos-review` and `synthesis/quant-media-review`, are written by code. From another
agent: `sophie-papers repo-list|repo-save|repo-score` and `media-list|media-save|media-score`.
A save never replaces a page of another kind, and a rewrite keeps the links, sources and address it leaves out.

## Books

The books under the wiki's `raw/books/` that bear on the research (quant strategy research in general; options
first) get a page too, but **not a summary**: a book
page holds only what can help the research and the strategy (the user's call, 2026-12-25):

| Section | What goes in it |
|---|---|
| header | authors, year, the `raw/books/` file, **research labels** (several), option-writing coverage (none / a little / a lot) |
| Research Angles | each idea worth testing, *when* it is meant to apply (regime, IV or VIX level, event), the book's numbers and chapter, and which of our rules or studies it bears on; under `### <label>` headings |
| Parameters and Conditions | a table of every parameter the book gives: delta, % OTM, DTE, profit target, stop, roll trigger, size, IV/VIX thresholds |
| Evidence and Limits | what the claims rest on (backtests and their periods, or examples and opinion) |
| Score, How It Can Help Our Research | the paper rubric (replicable = its rules are testable with our data), written by `book_score` |
| References to Follow Up | papers and books it cites; papers join the paper backlog (`surfaced_by book:<slug>`) |

A book covers many parts of the research, so it carries several labels (`books.LABELS`: put-writing,
strike-selection, expiration-choice, entry-timing, trade-management, rolling, position-sizing, tail-risk,
volatility-surface, ..., and for the rest of quant strategy research factor-investing, portfolio-construction,
risk-management, statistical-arbitrage, trend-momentum, market-microstructure, machine-learning, macro-regimes, ...); the **Books** tab (`/books`, `/books?slug=<slug>`) filters by them. State is flat `book_*`
frontmatter (`book_status`, `book_labels`, `book_coverage`, `book_file`, `book_score`, `book_scores`,
`book_written_by`, ...), written only by the tools (`OWNED_PAGES["book_"]`). The ranking is
`synthesis/option-writing-book-review` (per field), written by code, with a by-label index.

Tools: `book_list` (pages; `unread=True`: files with no page), `book_facts`* (`kind="options"` or `"quant"`, the
question set; NotebookLM once: a temporary
notebook gets the book and answers `books.PROMPT`, 13 cited parts, asked in 2, 4, then 13 parts when the answer is too large for NotebookLM (Natenberg needed 4);
epub is turned into text first, .mobi is refused with the way out), `book_find` (check a fact in the book's own text: the page, chapter and passage; a long epub is searched in
overlapping windows),
`book_save`*, `book_score`.

**Check every number and chapter in the book before it goes on a page** (`book_find`). On the first book
(Wolfinger, *Writing Naked Puts*) NotebookLM's facts were right, but its `[n]` marks are passage numbers, not
chapters: six of the page's first chapter references were wrong until checked in the PDF, and one number was
rounded ("an extra 5 or 10 cents" became "$0.10"). The prompt now asks for the chapter of every fact, and
`book_facts` ends by saying to check.

## Facts from NotebookLM

`paper_facts(slug)` has Google NotebookLM read the whole PDF and answer a fixed nine-part question (claim and
numbers, data, method, out of sample, costs, risk, robustness, replication, limits) from that paper only, each
fact cited. The model scores and writes pages from those facts: scored from its page alone, Bondarenko 2014 got 94;
from its facts, 70. **NotebookLM is used once and nothing of it is kept:** a temporary notebook ("SOPHIE temp:
<slug>") gets the PDF and answers; no notebook or source ids, no saved facts. The notebook is left in the
account: when it reaches its cap, SOPHIE's oldest notebooks are deleted first (the core's `create()`). What matters ends up on the paper's page. It uses SOPHIE's NotebookLM kit
(`sophie_code.extensions.notebooklm`) and needs the `notebooklm` CLI, signed in; otherwise read the PDF with
`paper_read`.

## PDF checks

Before a PDF goes into `raw/` (`paper_fetch`) and before NotebookLM is asked about it (`paper_facts`), its first
pages are checked locally (`pdfcheck.py`): text and not font glyph codes (`/G31/G25...`), and the paper's title
words or an author's surname on them. A failing download is not kept; `paper_facts` refuses and says how to fix it.
A scanned PDF (little text) passes with a note. `raw/` stays append-only: a PDF found wrong or unreadable is swapped
with `paper_fetch(..., replace=True)`, which moves the old file to `raw/papers/_replaced/` (kept, logged, not listed).
The check came from SOPHIE's proposal: the file filed as Coval & Shumway 2001 had been another paper since August.

## How it can help our research

Every `paper_score` takes `for_research`: how the paper can help our research (which study or rule it informs,
what to test next, what data or feature to add), written as the page's "How It Can Help Our Research" section.

## Score

Five criteria, 1-5 each, weighted into 0-100 (`score.py` `RUBRIC`): relevance 30%, evidence 25%,
replicable 20%, risk 15%, novelty 10%. High ≥ 70, Medium ≥ 45, else Low. Replicable 5 means
reproducible with SOPHIE's data for the paper's own market and period (3: testable only on another market or
period, or with custom code); risk wants numbers on drawdowns, tail losses, costs and capacity.

## What it uses from SOPHIE

`sophie_code.extensions.wiki` (`WikiStore`, frontmatter kept by `write_page`), `sophie_code.tools.web.download`,
`sophie_code.tools.documents.read`, `sophie_code.quant` (for `paper_test`), `sophie_code.extensions.plugins`
and `sophie_code.extensions.viewer` (`ViewerTab`). From 0.3.0 it is on SOPHIE's plugin kit (sophie-code 0.28.0,
`PLUGIN_API` 1): `require_api`, `list_command` for `/papers`, the viewer's shared header (`shared_header=True`),
`mdRender` and `stageStrip`. On an older SOPHIE it refuses to load and says to update.

## Checked end to end

With SOPHIE on a local model (Qwen), headless, on the real library: regenerate + score an old page from
its PDF; find an open PDF online (Semantic Scholar rate-limited → web search), fetch, read, regenerate and
score; a new page for a PDF that had none (`pdf=`); `paper_ideas` → a short-SPX-put backtest with
`paper_test` (the run linked to the paper) → `paper_verdict` (partly); `/papers` run by SOPHIE herself.

## Release

Change, test (`uv run pytest`), bump `version` here, commit and push. Then in sophie-code:
`uv lock --upgrade-package sophie-paper-research` and commit the lock.

MIT licensed.
