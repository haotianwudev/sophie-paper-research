"""The GitHub repo tools: list, save, and score open-source repositories referenced in research notes, and keep
`synthesis/github-repos-review` current."""

from __future__ import annotations

from langchain_core.tools import tool

from sophie_paper_research import repos as rp
from sophie_paper_research import score as scoring
from sophie_paper_research.library import Library, check_url, slugify

ASK_BEFORE = ["repo_save"]


def write_review(lib: rp.RepoLibrary, batch: bool = False) -> str:
    items = lib.repos()
    path = rp.REVIEW_PAGE
    existing = lib.store.get_page(path)
    lib.store.write_page(
        path=path,
        title=existing.title if existing else "GitHub open-source repos: ranked",
        page_type="synthesis",
        body=rp.review_body(items),
        summary="Every open-source GitHub repository with a page, ranked by score and grouped by category.",
        labels=[rp.REPO_LABEL],
        topics=["github repos", "open source", "repo review"],
        related=[r.path for r in items][:60],
        log_action="update",
        log_note=f"Rewrote {path} from the GitHub repo pages",
        batch=batch,
    )
    return path


def repo_card(r: rp.Repo) -> str:
    return (
        f"**{r.title}** — {r.category or '?'} · {r.status or '?'} · {r.path} · "
        f"score {r.score if r.score is not None else '—'}"
        + (f" · {r.url}" if r.url else "")
    )


def make_repo_tools(lib: Library, settings, model: str) -> list:
    store = lib.store
    repos = rp.RepoLibrary(store)

    def rewrite(r: rp.Repo, body: str, note: str) -> None:
        page = store.get_page(r.path)
        store.write_page(
            path=r.path,
            title=page.title,
            body=body,
            page_type="source",
            summary=str(page.raw_frontmatter.get("summary") or ""),
            labels=[rp.REPO_LABEL] + ([f"Relevance: {r.relevance}"] if r.relevance else []),
            topics=page.topics or None,
            related=page.related or None,
            sources=page.sources or None,
            extra=rp.fields(r),
            log_note=note,
        )

    @tool
    def repo_list(query: str = "", category: str = "", status: str = "") -> str:
        """List open-source GitHub repo pages (sorted by score), optionally filtered by words, category, or status."""
        rs = [
            r
            for r in repos.repos()
            if (not category or r.category == category)
            and (not status or r.status == status)
            and all(w in f"{r.title} {r.url} {r.slug} {r.summary}".lower() for w in query.lower().split())
        ]
        rs.sort(key=lambda r: (r.score is None, -(r.score or 0), r.title))
        return "\n".join(repo_card(r) for r in rs) or "no repo pages match"

    @tool
    def repo_save(
        slug: str,
        area: str,
        title: str,
        url: str,
        summary: str,
        category: str,
        status: str,
        what_it_does: str,
        evidence: str,
        limits: str,
        stars: str = "",
        license: str = "",
        sources: list[str] | None = None,
        related: list[str] | None = None,
    ) -> str:
        """Write (or rewrite) a GitHub repository's page. slug: <owner>-<repo> or short name.
        category: framework | data-source | risk-model | agent-skills | reference-code | infrastructure.
        status: in-use | tried | screened | open | reference | rejected.
        On a rewrite, stars, license, sources and related left out stay as they are (related=[] clears the links).
        The score is kept and written by repo_score."""
        slug = slugify(slug)
        if err := rp.check_category(category):
            return f"Error: {err}"
        if err := rp.check_status(status) or check_url(url):
            return f"Error: {err}"
        old = repos.get(slug)
        path = old.path if old else f"{area.strip()}/{slug}"
        if old:
            lib.backup(path)
        elif err := lib.taken(path):
            return f"Error: {err}"
        r = old or rp.Repo(slug=slug, path=path, title=title, area=area.strip())
        r.title, r.url, r.category, r.status = title, url.strip(), category, status
        r.stars, r.license = str(stars or r.stars), license or r.license
        r.summary, r.written_by = summary, model
        pages_now = store.load_pages()
        page = store.get_page(path) if old else None
        review = rp.REVIEW_PAGE
        rel_paths = [x.strip().removesuffix(".md") for x in ((page.related if page else []) if related is None else related)]
        keep = [x for x in rel_paths if x in pages_now]
        dropped = [x for x in rel_paths if x not in pages_now]
        links = list(dict.fromkeys(keep + ([review] if review in pages_now else [])))
        from sophie_paper_research import pages as tpl

        score_text = tpl.section(page.body, "Score") if page else "Not scored yet."
        research = tpl.section(page.body, rp.RESEARCH_SECTION) if page else ""
        text = rp.body(
            r,
            {
                "What It Does": what_it_does,
                "Evidence and Trial Notes": evidence,
                "Limits and Risks": limits,
            },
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
            labels=[rp.REPO_LABEL] + ([f"Relevance: {r.relevance}"] if r.relevance else []),
            topics=[category, status, "github"],
            related=links,
            sources=sources or (page.sources if page else None) or ([url.strip()] if url.strip() else None),
            extra=rp.fields(r),
            log_action="update" if old else "ingest",
            log_note=f"GitHub repo page {path} by {model}",
        )
        lib.index.event(f"repo:{slug}", "repo saved", f"{'rewritten' if old else 'new page'} by {model}")
        write_review(repos)
        return (
            f"saved {path}; repo review updated."
            + (f" Not linked (no such page): {', '.join(dropped)}." if dropped else "")
            + ("" if r.score is not None else " Next: repo_score.")
        )

    @tool
    def repo_score(
        slug: str,
        relevance: int,
        evidence: int,
        replicable: int,
        risk: int,
        novelty: int,
        why: dict,
        for_research: str,
    ) -> str:
        """Score a GitHub repo page with the paper rubric, each criterion 1-5 with a reason in `why`.
        replicable: can it be installed, run cleanly, and integrated with SOPHIE's data/engines."""
        r = repos.get(slug)
        if r is None:
            return f"no repo page {slug}: repo_save it first"
        s = {"relevance": relevance, "evidence": evidence, "replicable": replicable, "risk": risk, "novelty": novelty}
        if err := scoring.check(s):
            return f"Error: {err}"
        if not for_research.strip():
            return "Error: for_research is needed (or 'No direct use')."
        r.scores, r.score = s, scoring.total(s)
        r.relevance, r.scored_by = scoring.relevance_grade(r.score), model
        from sophie_paper_research import pages as tpl

        page = store.get_page(r.path)
        text = tpl.replace_section(page.body, "Score", rp.score_section(r, why))
        if not tpl.section_present(text, rp.RESEARCH_SECTION):
            if "## Related Reading" in text:
                text = text.replace("## Related Reading", f"## {rp.RESEARCH_SECTION}\n_\n\n## Related Reading", 1)
            else:
                text += f"\n## {rp.RESEARCH_SECTION}\n_\n"
        text = tpl.replace_section(text, rp.RESEARCH_SECTION, for_research)
        rewrite(r, text, f"Scored repo {r.path}: {r.score}")
        lib.index.add_score(f"repo:{r.slug}", r.score, s, why or {})
        lib.index.event(f"repo:{r.slug}", "repo scored", f"{r.score} by {model}")
        write_review(repos)
        return f"{r.slug}: {r.score}/100 ({r.relevance}); '{rp.RESEARCH_SECTION}' written; repo review re-ranked."

    return [repo_list, repo_save, repo_score]
