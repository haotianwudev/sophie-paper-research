"""The quant media tools: list, save, and score websites, YouTube channels, Bilibili tracks, podcasts, and
newsletters, keeping `synthesis/quant-media-review` current."""

from __future__ import annotations

from langchain_core.tools import tool

from sophie_paper_research import media as md
from sophie_paper_research import score as scoring
from sophie_paper_research.library import Library, check_url, slugify

ASK_BEFORE = ["media_save"]


def write_review(lib: md.MediaLibrary, batch: bool = False) -> str:
    items = lib.items()
    path = md.REVIEW_PAGE
    existing = lib.store.get_page(path)
    lib.store.write_page(
        path=path,
        title=existing.title if existing else "Quant media & sources: ranked",
        page_type="synthesis",
        body=md.review_body(items),
        summary="Every quant website, YouTube channel, Bilibili track, podcast, and newsletter with a page, ranked by score.",
        labels=[md.MEDIA_LABEL],
        topics=["media review", "websites", "youtube", "bilibili", "podcasts"],
        related=[m.path for m in items][:60],
        log_action="update",
        log_note=f"Rewrote {path} from the media pages",
        batch=batch,
    )
    return path


def media_card(m: md.Media) -> str:
    return (
        f"**{m.title}** — {m.media_type or '?'} · {m.language} · {m.status or '?'} · {m.path} · "
        f"score {m.score if m.score is not None else '—'}"
        + (f" · {m.url}" if m.url else "")
    )


def make_media_tools(lib: Library, settings, model: str) -> list:
    store = lib.store
    mlib = md.MediaLibrary(store)

    def rewrite(m: md.Media, body: str, note: str) -> None:
        page = store.get_page(m.path)
        store.write_page(
            path=m.path,
            title=page.title,
            body=body,
            page_type="source",
            summary=str(page.raw_frontmatter.get("summary") or ""),
            labels=[md.MEDIA_LABEL] + ([f"Relevance: {m.relevance}"] if m.relevance else []),
            topics=page.topics or None,
            related=page.related or None,
            sources=page.sources or None,
            extra=md.fields(m),
            log_note=note,
        )

    @tool
    def media_list(query: str = "", media_type: str = "", status: str = "") -> str:
        """List quant media pages (sorted by score), optionally filtered by words, media_type, or status."""
        ms = [
            m
            for m in mlib.items()
            if (not media_type or m.media_type == media_type)
            and (not status or m.status == status)
            and all(w in f"{m.title} {m.url} {m.slug} {m.summary} {m.language}".lower() for w in query.lower().split())
        ]
        ms.sort(key=lambda m: (m.score is None, -(m.score or 0), m.title))
        return "\n".join(media_card(m) for m in ms) or "no media pages match"

    @tool
    def media_save(
        slug: str,
        area: str,
        title: str,
        media_type: str,
        status: str,
        summary: str,
        covers: str,
        strengths: str,
        limits: str,
        url: str = "",
        language: str = "",
        sources: list[str] | None = None,
        related: list[str] | None = None,
    ) -> str:
        """Write (or rewrite) a quant media/source page.
        media_type: website | youtube | bilibili | podcast | newsletter.
        status: active | recommended | occasional | archived | rejected.
        language: en (default) | zh | bilingual. On a rewrite, url, language, sources and related left out stay as
        they are (related=[] clears the links). The score is kept and written by media_score."""
        slug = slugify(slug)
        if err := md.check_type(media_type):
            return f"Error: {err}"
        if err := md.check_status(status) or check_url(url):
            return f"Error: {err}"
        old = mlib.get(slug)
        path = old.path if old else f"{area.strip()}/{slug}"
        if old:
            lib.backup(path)
        elif err := lib.taken(path):
            return f"Error: {err}"
        m = old or md.Media(slug=slug, path=path, title=title, area=area.strip())
        m.title, m.media_type, m.status, m.url = title, media_type, status, url.strip() or m.url
        m.language, m.summary, m.written_by = language or m.language, summary, model
        pages_now = store.load_pages()
        page = store.get_page(path) if old else None
        review = md.REVIEW_PAGE
        rel_paths = [x.strip().removesuffix(".md") for x in ((page.related if page else []) if related is None else related)]
        keep = [x for x in rel_paths if x in pages_now]
        dropped = [x for x in rel_paths if x not in pages_now]
        links = list(dict.fromkeys(keep + ([review] if review in pages_now else [])))
        from sophie_paper_research import pages as tpl

        score_text = tpl.section(page.body, "Score") if page else "Not scored yet."
        research = tpl.section(page.body, md.RESEARCH_SECTION) if page else ""
        text = md.body(
            m,
            {"What It Covers": covers, "Signal and Strengths": strengths, "Bias and Limits": limits},
            links,
            {x: pages_now[x].title for x in links if x in pages_now},
            score_text or "Not scored yet.",
            research,
        )
        store.write_page(
            path=path,
            title=title,
            body=text,
            page_type="source",
            summary=summary,
            labels=[md.MEDIA_LABEL] + ([f"Relevance: {m.relevance}"] if m.relevance else []),
            topics=[media_type, status, m.language, "media"],
            related=links,
            sources=sources or (page.sources if page else None) or ([m.url] if m.url else None),
            extra=md.fields(m),
            log_action="update" if old else "ingest",
            log_note=f"Media page {path} by {model}",
        )
        lib.index.event(f"media:{slug}", "media saved", f"{'rewritten' if old else 'new page'} by {model}")
        write_review(mlib)
        return (
            f"saved {path}; media review updated."
            + (f" Not linked (no such page): {', '.join(dropped)}." if dropped else "")
            + ("" if m.score is not None else " Next: media_score.")
        )

    @tool
    def media_score(
        slug: str,
        relevance: int,
        evidence: int,
        replicable: int,
        risk: int,
        novelty: int,
        why: dict,
        for_research: str,
    ) -> str:
        """Score a quant media/source page with the paper rubric, each criterion 1-5 with a reason in `why`.
        replicable: yields concrete, testable ideas or data/methodology references we can verify ourselves."""
        m = mlib.get(slug)
        if m is None:
            return f"no media page {slug}: media_save it first"
        s = {"relevance": relevance, "evidence": evidence, "replicable": replicable, "risk": risk, "novelty": novelty}
        if err := scoring.check(s):
            return f"Error: {err}"
        if not for_research.strip():
            return "Error: for_research is needed (or 'No direct use')."
        m.scores, m.score = s, scoring.total(s)
        m.relevance, m.scored_by = scoring.relevance_grade(m.score), model
        from sophie_paper_research import pages as tpl

        page = store.get_page(m.path)
        text = tpl.replace_section(page.body, "Score", md.score_section(m, why))
        if not tpl.section_present(text, md.RESEARCH_SECTION):
            if "## Related Reading" in text:
                text = text.replace("## Related Reading", f"## {md.RESEARCH_SECTION}\n_\n\n## Related Reading", 1)
            else:
                text += f"\n## {md.RESEARCH_SECTION}\n_\n"
        text = tpl.replace_section(text, md.RESEARCH_SECTION, for_research)
        rewrite(m, text, f"Scored media {m.path}: {m.score}")
        lib.index.add_score(f"media:{m.slug}", m.score, s, why or {})
        lib.index.event(f"media:{m.slug}", "media scored", f"{m.score} by {model}")
        write_review(mlib)
        return f"{m.slug}: {m.score}/100 ({m.relevance}); '{md.RESEARCH_SECTION}' written; media review re-ranked."

    return [media_list, media_save, media_score]
