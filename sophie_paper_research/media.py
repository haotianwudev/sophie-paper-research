"""The quant media & sources library: websites, blogs, YouTube channels, Bilibili channels/keywords, podcasts,
and newsletters worth tracking for quant research. Each has a `source` page (`wiki/<field>/<slug>.md`, label
"Media", flat `media_*` frontmatter written only by these tools).

Mirrors `repos.py` and `books.py`: shares the 0-100 rubric (`score.py`, replicable = produces concrete,
testable ideas or data/methodology references we can verify ourselves), logs history in `PaperIndex`
(`media:<slug>`), and writes a single ranked synthesis page (`synthesis/quant-media-review`) from the pages.
"""

from __future__ import annotations

from dataclasses import dataclass

from sophie_paper_research import score as scoring

MEDIA_LABEL = "Media"
REVIEW_PAGE = "synthesis/quant-media-review"

MEDIA_TYPES = {
    "website": "research blog, institutional library, dataset portal, or quant encyclopedia",
    "youtube": "YouTube channel or recurring video series",
    "bilibili": "Bilibili (B站) channel or curated topic/search track",
    "podcast": "long-form audio/video interview podcast",
    "newsletter": "recurring email newsletter or research digest",
}

STATUSES = ("active", "recommended", "occasional", "archived", "rejected")

MODEL_SECTIONS = ("What It Covers", "Signal and Strengths", "Bias and Limits")
RESEARCH_SECTION = "How It Can Help Our Research"


@dataclass
class Media:
    slug: str
    path: str
    title: str
    area: str
    status: str = "recommended"    # active / recommended / occasional / archived / rejected
    media_type: str = ""           # one of MEDIA_TYPES
    url: str = ""
    language: str = "en"           # en / zh / bilingual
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
            "media_type": self.media_type,
            "url": self.url,
            "language": self.language,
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


def is_media_page(page) -> bool:
    return bool(page.raw_frontmatter.get("media_status"))


def from_page(page) -> Media:
    m = page.raw_frontmatter
    return Media(
        slug=page.path.rsplit("/", 1)[-1],
        path=page.path,
        title=page.title,
        area=page.category,
        status=str(m.get("media_status") or "recommended"),
        media_type=str(m.get("media_type") or ""),
        url=str(m.get("media_url") or ""),
        language=str(m.get("media_language") or "en"),
        score=_int(m.get("media_score")),
        scores=_scores(m.get("media_scores")),
        relevance=str(m.get("media_relevance") or ""),
        note=str(m.get("media_note") or ""),
        summary=page.summary,
        updated=str(m.get("date") or ""),
        written_by=str(m.get("media_written_by") or ""),
        scored_by=str(m.get("media_scored_by") or ""),
    )


def fields(m: Media) -> dict:
    f = {
        "media_status": m.status,
        "media_type": m.media_type,
        "media_url": m.url,
        "media_language": m.language,
        "media_score": m.score,
        "media_scores": scoring.as_list(m.scores) if m.scores else None,
        "media_relevance": m.relevance,
        "media_note": m.note,
        "media_written_by": m.written_by,
        "media_scored_by": m.scored_by,
    }
    return {k: (v if v not in ("", [], None) else None) for k, v in f.items()}


def check_type(media_type: str) -> str | None:
    if media_type not in MEDIA_TYPES:
        return f"unknown media_type '{media_type}'; use one of: " + ", ".join(MEDIA_TYPES)
    return None


def check_status(status: str) -> str | None:
    if status not in STATUSES:
        return f"unknown status '{status}'; use one of: " + ", ".join(STATUSES)
    return None


class MediaLibrary:
    """Media = the wiki's quant media pages (media_status set)."""

    def __init__(self, store):
        self.store = store

    def items(self) -> list[Media]:
        return [from_page(p) for p in self.store.load_pages().values() if is_media_page(p)]

    def get(self, slug: str) -> Media | None:
        want = slug.strip().removesuffix(".md").rsplit("/", 1)[-1]
        return next((m for m in self.items() if m.slug == want), None)


def header(m: Media) -> str:
    lines = [
        f"- **URL:** {m.url}" if m.url else "- **URL:** not recorded",
        f"- **Type:** {m.media_type or 'not stated'}"
        + (f" ({MEDIA_TYPES[m.media_type]})" if m.media_type in MEDIA_TYPES else ""),
        f"- **Status:** {m.status or 'recommended'}",
        f"- **Language:** {m.language or 'en'}",
    ]
    if m.written_by:
        lines.append(f"- **Written by:** {m.written_by}")
    return "\n".join(lines)


def score_section(m: Media, why: dict | None = None) -> str:
    if not m.scores:
        return "Not scored yet."
    rows = ["| Criterion | Weight | Score | Why |", "|---|---:|---:|---|"]
    for k, w, *_ in scoring.RUBRIC:
        if k in m.scores:
            rows.append(f"| {k} | {w}% | {m.scores[k]}/5 | {(why or {}).get(k, '').replace('|', '/')} |")
    by = f" · scored by {m.scored_by}" if m.scored_by else ""
    return f"**{m.score}/100** ({m.relevance or scoring.relevance_grade(m.score or 0)} relevance){by}\n\n" + "\n".join(rows)


def body(m: Media, parts: dict, related: list[str], titles: dict, score_text: str, research: str = "") -> str:
    out = [header(m), ""]
    for name in MODEL_SECTIONS:
        out += [f"## {name}", (parts.get(name) or "").strip() or "_to do_", ""]
    out += ["## Score", score_text, ""]
    if research.strip():
        out += [f"## {RESEARCH_SECTION}", research.strip(), ""]
    out += ["## Related Reading"] + [f"- [[{x}|{titles[x]}]]" if titles.get(x) else f"- [[{x}]]" for x in related]
    return "\n".join(out) + "\n"


def review_body(items: list[Media]) -> str:
    ranked = sorted(items, key=lambda m: (m.score is None, -(m.score or 0), m.title))
    rows = ["| Source | Type | Lang | Status | Score | Why |", "|---|---|---|---|---:|---|"]
    for m in ranked:
        title = m.title.replace("|", "/")
        why = (m.note or m.summary).replace("|", "/").replace("\n", " ")
        rows.append(
            f"| [[{m.path}|{title}]] | {m.media_type or '—'} | {m.language or 'en'} | {m.status or '—'} | "
            f"{m.score if m.score is not None else '—'} | {why[:180]} |"
        )
    scored = sum(m.score is not None for m in items)
    by_type: dict[str, list[Media]] = {}
    for m in items:
        by_type.setdefault(m.media_type or "other", []).append(m)
    lines = [
        f"- **{t}** ({len(ms)}): "
        + ", ".join(f"[[{m.path}|{m.title.replace('|', '/')}]]" for m in sorted(ms, key=lambda x: -(x.score or 0)))
        for t, ms in sorted(by_type.items(), key=lambda kv: -len(kv[1]))
    ]
    return (
        f"## Overview\n\nEvery quant website, blog, YouTube channel, Bilibili track, podcast, and newsletter with a "
        f"page, ranked by score (0-100, the same rubric as papers, books, and repos; replicable = yields concrete, "
        f"testable ideas or data we can verify ourselves); {scored} of {len(items)} scored. Written by the paper "
        f"research plugin from the media pages: change a page (or score), not this table.\n\n"
        + "\n".join(rows)
        + "\n\n## By Type\n\n"
        + "\n".join(lines)
        + "\n"
    )
