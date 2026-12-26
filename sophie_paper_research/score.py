"""How a paper is scored. The model rates each criterion 1-5 with a reason; the total is computed here.

The weights put what matters for acting on a paper first: does it bear on what the user trades, is the
evidence any good, and can SOPHIE test it with data she has. Novelty matters least: a well-known result
that holds is worth more than a new one that doesn't.
"""

from __future__ import annotations

# (key, weight in %, what a 5 means, what a 1 means)
RUBRIC = (
    ("relevance", 30, "directly about a strategy the user trades or researches (quant strategy research on any market: option writing, volatility, factors, systematic trading)",
     "unrelated to the user's markets and horizons"),
    ("evidence", 25, "long sample, a real holdout or several markets, results after costs, significance "
     "reported, robust to choices", "short sample, in-sample only, before costs, fragile"),
    ("replicable", 20, "reproducible now with SOPHIE's datasets and engines for the paper's own market and period "
     "(say which); 3 = the idea is testable on our data but for another market or period, or needs custom code",
     "needs data or tools we do not have"),
    ("risk", 15, "drawdowns, tail losses, costs and capacity measured with numbers, and when it fails",
     "risk not discussed"),
    ("novelty", 10, "a new, non-obvious idea or result", "restates well-known results"),
)
KEYS = tuple(k for k, *_ in RUBRIC)


def total(scores: dict) -> int:
    """0-100: each criterion's 1-5 mapped to 0-1, weighted."""
    return round(sum(w * (scores[k] - 1) / 4 for k, w, *_ in RUBRIC))


def relevance_grade(t: int) -> str:
    return "High" if t >= 70 else "Medium" if t >= 45 else "Low"


def check(scores: dict) -> str | None:
    """An error message, or None when every criterion is a whole number from 1 to 5."""
    missing = [k for k in KEYS if k not in scores]
    if missing:
        return f"missing: {', '.join(missing)}"
    bad = [k for k in KEYS if not isinstance(scores[k], int) or not 1 <= scores[k] <= 5]
    return f"each score is a whole number 1-5 (check {', '.join(bad)})" if bad else None


def as_list(scores: dict) -> list[str]:
    """The frontmatter form: ["relevance 5", ...] (the wiki's frontmatter has no maps)."""
    return [f"{k} {scores[k]}" for k in KEYS if k in scores]


def rubric_text() -> str:
    return "\n".join(f"- **{k}** ({w}%): 5 = {hi}; 1 = {lo}" for k, w, hi, lo in RUBRIC)
