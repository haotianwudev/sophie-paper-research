"""The GitHub open-source repo library: open-source repositories referenced in our research notes, each with a
`source` page (`wiki/<field>/<slug>.md`, label "GitHub Repo", flat `repo_*` frontmatter written only by these
tools).

A repo mirrors a book in the paper research plugin: it shares the rubric (`score.py`, replicable = can it be
installed/run cleanly and integrated with SOPHIE's data/engines), keeps history in the plugin's SQLite index
(`repo:<slug>`), and writes a single ranked synthesis page (`synthesis/github-repos-review`) from the repo pages.

    page    wiki/<field>/<slug>.md, type source, label "GitHub Repo", flat repo_* frontmatter
    score   the paper rubric (score.py), "replicable" read as: easy to install, run and integrate
    review  synthesis/github-repos-review, written by code from the repo pages
"""

from __future__ import annotations

from dataclasses import dataclass

from sophie_paper_research import score as scoring

REPO_LABEL = "GitHub Repo"
REVIEW_PAGE = "synthesis/github-repos-review"

CATEGORIES = {
    "framework": "backtesting engine, research framework, or data/ML platform",
    "data-source": "market data client, membership list, or endpoint recipes",
    "risk-model": "factor risk model, covariance estimator, or portfolio optimizer",
    "agent-skills": "AI research agent, workflow kit, or quant skill collection",
    "reference-code": "paper companion code or standalone strategy implementation",
    "infrastructure": "local LLM runner or supporting engineering tool",
}

STATUSES = ("in-use", "tried", "screened", "open", "reference", "rejected")

MODEL_SECTIONS = ("What It Does", "Evidence and Trial Notes", "Limits and Risks")
RESEARCH_SECTION = "How It Can Help Our Research"


@dataclass
class Repo:
    slug: str
    path: str
    title: str
    area: str
    status: str = "screened"       # in-use / tried / screened / open / reference / rejected
    url: str = ""
    category: str = ""             # one of CATEGORIES
    stars: str = ""
    license: str = ""
    score: int | None = None
    scores: dict | None = None
    relevance: str = ""
    note: str = ""
    summary: str = ""
    updated: str = ""
    written_by: str = ""
    scored_by: str = ""

    def __post_init__(self):
        if self.scores is None:
            self.scores = {}

    def row(self) -> dict:
        return {
            "slug": self.slug,
            "path": self.path,
            "title": self.title,
            "area": self.area,
            "status": self.status,
            "url": self.url,
            "category": self.category,
            "stars": self.stars,
            "license": self.license,
            "score": self.score,
            "scores": self.scores,
            "relevance": self.relevance,
            "note": self.note,
            "summary": self.summary,
            "updated": self.updated,
            "written_by": self.written_by,
            "scored_by": self.scored_by,
        }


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


def is_repo_page(page) -> bool:
    return bool(page.raw_frontmatter.get("repo_status"))


def from_page(page) -> Repo:
    m = page.raw_frontmatter
    return Repo(
        slug=page.path.rsplit("/", 1)[-1],
        path=page.path,
        title=page.title,
        area=page.category,
        status=str(m.get("repo_status") or "screened"),
        url=str(m.get("repo_url") or ""),
        category=str(m.get("repo_category") or ""),
        stars=str(m.get("repo_stars") or ""),
        license=str(m.get("repo_license") or ""),
        score=_int(m.get("repo_score")),
        scores=_scores(m.get("repo_scores")),
        relevance=str(m.get("repo_relevance") or ""),
        note=str(m.get("repo_note") or ""),
        summary=page.summary,
        updated=str(m.get("date") or ""),
        written_by=str(m.get("repo_written_by") or ""),
        scored_by=str(m.get("repo_scored_by") or ""),
    )


def fields(r: Repo) -> dict:
    f = {
        "repo_status": r.status,
        "repo_url": r.url,
        "repo_category": r.category,
        "repo_stars": r.stars,
        "repo_license": r.license,
        "repo_score": r.score,
        "repo_scores": scoring.as_list(r.scores) if r.scores else None,
        "repo_relevance": r.relevance,
        "repo_note": r.note,
        "repo_written_by": r.written_by,
        "repo_scored_by": r.scored_by,
    }
    return {k: (v if v not in ("", [], None) else None) for k, v in f.items()}


def check_category(category: str) -> str | None:
    if category not in CATEGORIES:
        return f"unknown category '{category}'; use one of: " + ", ".join(CATEGORIES)
    return None


def check_status(status: str) -> str | None:
    if status not in STATUSES:
        return f"unknown status '{status}'; use one of: " + ", ".join(STATUSES)
    return None


class RepoLibrary:
    """Repos = the wiki's GitHub repo pages (repo_status set)."""

    def __init__(self, store):
        self.store = store

    def repos(self) -> list[Repo]:
        return [from_page(p) for p in self.store.load_pages().values() if is_repo_page(p)]

    def get(self, slug: str) -> Repo | None:
        want = slug.strip().removesuffix(".md").rsplit("/", 1)[-1]
        return next((r for r in self.repos() if r.slug == want), None)


# ---- the page

def header(r: Repo) -> str:
    lines = [
        f"- **URL:** {r.url}" if r.url else "- **URL:** not recorded",
        f"- **Category:** {r.category or 'not stated'}"
        + (f" ({CATEGORIES[r.category]})" if r.category in CATEGORIES else ""),
        f"- **Status:** {r.status or 'screened'}",
        f"- **Stars (at check):** {r.stars}" if r.stars else "- **Stars (at check):** not recorded",
        f"- **License:** {r.license}" if r.license else "- **License:** not recorded",
    ]
    if r.written_by:
        lines.append(f"- **Written by:** {r.written_by}")
    return "\n".join(lines)


def score_section(r: Repo, why: dict | None = None) -> str:
    if not r.scores:
        return "Not scored yet."
    rows = ["| Criterion | Weight | Score | Why |", "|---|---:|---:|---|"]
    for k, w, *_ in scoring.RUBRIC:
        if k in r.scores:
            rows.append(f"| {k} | {w}% | {r.scores[k]}/5 | {(why or {}).get(k, '').replace('|', '/')} |")
    by = f" · scored by {r.scored_by}" if r.scored_by else ""
    return f"**{r.score}/100** ({r.relevance or scoring.relevance_grade(r.score or 0)} relevance){by}\n\n" + "\n".join(rows)


def body(r: Repo, parts: dict, related: list[str], titles: dict, score_text: str, research: str = "") -> str:
    out = [header(r), ""]
    for name in MODEL_SECTIONS:
        out += [f"## {name}", (parts.get(name) or "").strip() or "_to do_", ""]
    out += ["## Score", score_text, ""]
    if research.strip():
        out += [f"## {RESEARCH_SECTION}", research.strip(), ""]
    out += ["## Related Reading"] + [f"- [[{x}|{titles[x]}]]" if titles.get(x) else f"- [[{x}]]" for x in related]
    return "\n".join(out) + "\n"


def review_body(repos: list[Repo]) -> str:
    ranked = sorted(repos, key=lambda r: (r.score is None, -(r.score or 0), r.title))
    rows = ["| Repo | Category | Status | Score | Why |", "|---|---|---|---:|---|"]
    for r in ranked:
        title = r.title.replace("|", "/")
        why = (r.note or r.summary).replace("|", "/").replace("\n", " ")
        rows.append(
            f"| [[{r.path}|{title}]] | {r.category or '—'} | {r.status or '—'} | "
            f"{r.score if r.score is not None else '—'} | {why[:180]} |"
        )
    scored = sum(r.score is not None for r in repos)
    by_cat: dict[str, list[Repo]] = {}
    for r in repos:
        by_cat.setdefault(r.category or "uncategorized", []).append(r)
    cat_lines = [
        f"- **{cat}** ({len(rs)}): "
        + ", ".join(f"[[{r.path}|{r.title.replace('|', '/')}]]" for r in sorted(rs, key=lambda x: -(x.score or 0)))
        for cat, rs in sorted(by_cat.items(), key=lambda kv: -len(kv[1]))
    ]
    return (
        f"## Overview\n\nEvery open-source GitHub repository with a page, ranked by its score (0-100, the same "
        f"rubric as papers and books; replicable = can be installed, run and integrated with SOPHIE's data/engines); "
        f"{scored} of {len(repos)} scored. Written by the paper research plugin from the repo pages: change a repo's "
        f"page (or score), not this table.\n\n"
        + "\n".join(rows)
        + "\n\n## By Category\n\n"
        + "\n".join(cat_lines)
        + "\n"
    )
