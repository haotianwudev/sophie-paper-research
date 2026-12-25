"""A paper's facts, cited, from its PDF through Google NotebookLM: what scoring and page writing stand on.

Scoring from a page alone proved too kind (Bondarenko 2014: 94 from its page, 70 from the paper's own facts),
so the model scores from these. NotebookLM reads the whole PDF for free and answers only from it, with a
citation per fact; SOPHIE's model then spends its tokens on judging, not reading.

    notebooks  one per field ("Paper library: <field>"), its id in SOPHIE_HOME/papers/notebooklm.json
    sources    PDF (raw/ path, which never changes) -> "<notebook id>/<source id>", same file
    facts      SOPHIE_HOME/papers/facts/<pdf stem>.md (kept: asked once per paper unless refreshed)

It uses SOPHIE's NotebookLM kit (`sophie_code.extensions.notebooklm`: create, add_file, ask; sophie-code >=
0.28.12), so the CLI, its sign-in and its errors are handled in one place.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from sophie_paper_research.library import Library, slugify

PROMPT = """Answer only from this paper, with a citation for every fact. If the paper does not say, write "not stated". Use these headings:

1. Claim: the paper's main claim, with its key numbers (returns, Sharpe, premia, t-stats).
2. Data: instruments, market, exchange, data source, sample period, frequency, number of observations.
3. Method: how returns or premia are measured; the model or test used.
4. Out of sample: is there a holdout, a subperiod split or a later-data check? What did it show?
5. Costs and frictions: bid-ask, commissions, margin, slippage; are results before or after costs?
6. Risk: drawdowns, crashes, skewness, worst periods, tail events, and their numbers.
7. Robustness: other markets, strikes, maturities or periods tested; anything that weakens the result.
8. Replication: what data and steps someone needs to reproduce the main result; anything hard to get.
9. Limits: weaknesses the paper admits."""

NEXT = ("Next: paper_score from these facts, not from the page alone (replicable = with the data SOPHIE has, "
        "for the paper's market and period); paper_save first if the paper has no page yet.")


def notebook_title(area: str) -> str:
    return f"Paper library: {area}"


class Facts:
    def __init__(self, lib: Library):
        self.lib = lib
        self.dir = lib.home / "papers" / "facts"
        self.state_file = lib.home / "papers" / "notebooklm.json"

    # ---- state
    def state(self) -> dict:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return {"notebooks": dict(data.get("notebooks") or {}), "sources": dict(data.get("sources") or {})}

    def _save(self, state: dict) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(self.state_file)

    def notebook(self, area: str) -> str:
        return self.state()["notebooks"].get(area, "")

    def set_notebook(self, area: str, notebook_id: str) -> None:
        s = self.state()
        s["notebooks"][area] = notebook_id
        self._save(s)

    def source(self, pdf: str) -> str:
        """'<notebook id>/<source id>' of an uploaded PDF, or ''."""
        return self.state()["sources"].get(pdf, "")

    def set_source(self, pdf: str, notebook_id: str, source_id: str) -> None:
        s = self.state()
        s["sources"][pdf] = f"{notebook_id}/{source_id}"
        self._save(s)

    # ---- the facts
    def path(self, pdf: str) -> Path:
        return self.dir / f"{slugify(Path(pdf).stem)}.md"

    def saved(self, pdf: str) -> str:
        f = self.path(pdf)
        return f.read_text(encoding="utf-8") if pdf and f.is_file() else ""

    def save(self, pdf: str, title: str, source: str, answer: str) -> Path:
        f = self.path(pdf)
        f.parent.mkdir(parents=True, exist_ok=True)
        head = (f"# Facts: {title}\n\nFrom `{pdf}` by NotebookLM (source `{source}`), {date.today().isoformat()}. "
                "Citation marks [n] point into that source.\n\n")
        f.write_text(head + clean(answer) + "\n", encoding="utf-8")
        return f


def clean(answer: str) -> str:
    """The answer without NotebookLM's closing offer ("Would you like to ...?")."""
    parts = re.split(r"\n\s*\n", answer.strip())
    while parts and parts[-1].strip().endswith("?") and len(parts[-1]) < 600:
        parts.pop()
    return "\n\n".join(parts).rstrip("- \n")
