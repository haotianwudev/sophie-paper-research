"""A paper's facts, cited, from its PDF through Google NotebookLM: what scoring and page writing stand on.

NotebookLM is used once and nothing of it is kept (the user's call, 2026-12-25): a temporary notebook gets the
PDF and answers the fixed question from that source; it is left in the account, and SOPHIE's oldest
notebooks are cleared when the account reaches its cap (the core's create()). No notebook or source ids, no saved
facts: the answer is used in the same turn (paper_score, paper_save) and what matters ends up on the page.

Scoring from a page alone proved too kind (Bondarenko 2014: 94 from its page, 70 from the paper's own facts),
so the model scores from these. NotebookLM reads the whole PDF for free and answers only from it, with a
citation per fact; SOPHIE's model then spends its tokens on judging, not reading.


It uses SOPHIE's NotebookLM kit (`sophie_code.extensions.notebooklm`: create, add_file, ask), so the CLI, its sign-in and its errors are handled in one place.
"""

from __future__ import annotations

import re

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

NEXT = ("These facts are not saved anywhere: use them now. Next: paper_save first if the paper has no page yet; then "
        "paper_score from these facts, not from the page alone (replicable = with the data SOPHIE has, for the "
        "paper's market and period), with for_research: how the paper can help our research.")
TEMP_TITLE = "SOPHIE temp: {slug}"


def clean(answer: str) -> str:
    """The answer without NotebookLM's closing offer ("Would you like to ...?")."""
    parts = re.split(r"\n\s*\n", answer.strip())
    while parts and parts[-1].strip().endswith("?") and len(parts[-1]) < 600:
        parts.pop()
    return "\n\n".join(parts).rstrip("- \n")
