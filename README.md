# sophie-paper-research

Paper research for [SOPHIE](https://github.com/haotianwudev/sophie-code), the terminal research agent:
find, fetch, read, summarize, score and backtest research papers, with the library kept in an LLM Wiki
(a `wiki/` of Markdown pages plus `raw/` sources).

It is a SOPHIE plugin in its own repo. SOPHIE finds it through two entry points:
`sophie_code.plugins` (14 `paper_*` tools, a prompt section, `/papers`) and `sophie_code.viewer_tabs`
(the viewer's **Papers** tab). It also has a small command line, `sophie-papers`.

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
```

It reads SOPHIE's settings (`SOPHIE_WIKI_DIR`, `SOPHIE_HOME`; or `--wiki`, `--home`). Reading, writing
and scoring papers is done by SOPHIE with the tools.

## The model

| What | Where | Written by |
|---|---|---|
| a paper | a `source` page `wiki/<field>/<slug>.md` in the house template | `paper_save` (SOPHIE writes the prose) |
| its state | flat `paper_*` frontmatter on that page (`paper_status`, `paper_score`, `paper_scores`, `paper_runs`, `paper_verdict`, …) | the tools only |
| its PDF | `raw/papers/<folder>/<slug>.pdf` (append-only) | `paper_fetch` |
| index, history, backlog | `SOPHIE_HOME/papers/papers.sqlite`: `papers` (rebuilt from the pages), `events`, `scores`, `tests`, `candidates` | the tools |
| a field's ranking | `synthesis/<field>-paper-review` (options-vol: `synthesis/option-writing-paper-review`) | code, from the index |
| page backups | `SOPHIE_HOME/papers/history/` (before every rewrite; a tarball before an import) | the tools |
| a paper's facts | `SOPHIE_HOME/papers/facts/<pdf stem>.md`: NotebookLM's cited answer to a fixed nine-part question | `paper_facts` |
| NotebookLM state | `SOPHIE_HOME/papers/notebooklm.json`: one notebook per field, each uploaded PDF's source id | `paper_facts` |

Paper pages belong to the plugin: it claims the `paper_` prefix in SOPHIE's `wiki.OWNED_PAGES`, so the
generic `wiki_write_page` refuses them and names `paper_save` (SOPHIE ≥ 0.27.3). `paper_save(pdf=...)`
attaches a PDF already in `raw/` under another name; raw files are never renamed.

The page is the truth for a paper's current state; the database keeps what pages cannot: history,
tests and the backlog. `sync()` rebuilds the index from the pages at any time.

Stages: candidate → fetched → read → summarized → scored → tested → verdict (never moves back).

## Tools (* asks first)

`papers_status`, `paper_list`, `paper_find` (library + backlog + Semantic Scholar + arXiv), `paper_fetch`*,
`paper_read`, `paper_facts`*, `paper_save`*, `paper_score`, `paper_ideas`, `paper_test`, `paper_verdict`,
`paper_candidates`, `paper_candidate`, `papers_import`*.

## Facts from NotebookLM

`paper_facts(slug)` has Google NotebookLM read the whole PDF and answer a fixed nine-part question (claim and
numbers, data, method, out of sample, costs, risk, robustness, replication, limits) from that paper only, each
fact cited. The model scores and writes pages from those facts: scored from its page alone, Bondarenko 2014 got 94;
from its facts, 70. Each field has one notebook ("Paper library: <field>"); the first is made only after the
user says so (`notebook="new"`, or the full id of an existing one). A PDF is uploaded once and its facts are
saved, so asking again costs nothing (`refresh=True` asks NotebookLM again). It uses SOPHIE's NotebookLM kit
(`sophie_code.extensions.notebooklm`: `create`, `add_file`, `ask`; sophie-code >= 0.28.12) and needs the
`notebooklm` CLI, signed in. It checks that first (`ready()`, sophie-code >= 0.28.19): when NotebookLM can't be used
(not signed in, or the CLI fails to start, e.g. Windows 0xC0000142) it says why and to use `paper_read`, instead of
asking for a notebook. A PDF still unsorted (at the root of `raw/papers/`) needs `area=` (its wiki field):
`unsorted` is a staging bucket and never gets a notebook.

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
