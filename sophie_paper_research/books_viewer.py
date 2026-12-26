"""The viewer's Books tab (`sophie_code.viewer_tabs` entry point): the books with a page, by score and research
label; a book's page (research angles, parameters, evidence, references), score and history. Read-only."""

from __future__ import annotations

from sophie_paper_research import books as bk
from sophie_paper_research import score as scoring
from sophie_paper_research.library import PaperIndex


def api(route: str, qs: dict, home, store) -> tuple[int, object]:
    if store is None or home is None:
        return 404, {"error": "the Books tab needs a wiki (SOPHIE_WIKI_DIR)"}
    lib = bk.BookLibrary(store)
    one = lambda k: (qs.get(k) or [""])[0]  # noqa: E731
    if route == "/api/books":
        books = [b.row() for b in lib.books()]
        used = {x for b in books for x in b["labels"]}
        return 200, {"books": books, "labels": {k: v for k, v in bk.LABELS.items() if k in used},
                     "areas": sorted({b["area"] for b in books}), "unread": len(lib.unread()),
                     "review": sorted({bk.review_page(b["area"]) for b in books}),
                     "rubric": [{"key": k, "weight": w, "high": hi, "low": lo} for k, w, hi, lo in scoring.RUBRIC]}
    if route == "/api/books/one":
        b = lib.get(one("slug"))
        if b is None:
            return 404, {"error": "no such book"}
        page = store.get_page(b.path)
        index = PaperIndex(home)
        return 200, {"book": b.row(), "body": page.body if page else "", "events": index.events(f"book:{b.slug}", 40),
                     "scores": index.score_history(f"book:{b.slug}")}
    return 404, {"error": "unknown books route"}


BODY = r"""<div class="layout">
  <aside>
    <div class="label">Books</div>
    <input id="q" class="input" placeholder="search title, author…" style="width:100%;margin-bottom:8px">
    <select id="label" class="input" style="width:100%;margin-bottom:10px"><option value="">all research labels</option></select>
    <div id="list" class="muted">Loading…</div>
  </aside>
  <main id="detail"><div class="card muted">Loading the books…</div></main>
</div>
<script>
__COMMON_JS__
let DATA = null;
const scoreOf = b => b.score == null ? "—" : b.score;
// [[path|text]]: a book opens here, a paper in the Papers tab, any other page in the Wiki tab
const md = text => mdRender(text, {wikilink: (path, t) => {
  const slug = path.split("/").pop(), label = t || path;
  if (DATA && DATA.books.some(b => b.slug === slug)) return `<a class="link" href="/books?slug=${encodeURIComponent(slug)}">${label}</a>`;
  return `<a class="link" href="/?page=${encodeURIComponent(path)}">${label}</a>`; }});
const chip = x => `<span class="pill info" title="${esc((DATA.labels || {})[x] || "")}">${esc(x)}</span>`;
function filtered() {
  const q = document.getElementById("q").value.toLowerCase().split(/\s+/).filter(Boolean);
  const l = document.getElementById("label").value;
  return DATA.books.filter(b => (!l || b.labels.includes(l)) && q.every(w => `${b.title} ${b.authors} ${b.slug}`.toLowerCase().includes(w)))
    .sort((x, y) => (x.score == null) - (y.score == null) || (y.score || 0) - (x.score || 0) || x.title.localeCompare(y.title));
}
function drawList() {
  const bs = filtered(), el = document.getElementById("list");
  el.innerHTML = bs.length ? bs.map(b => `<button class="item" data-slug="${esc(b.slug)}"><span class="t">${esc(b.title)}</span>` +
    `<span class="m">${esc(b.authors || "?")} · score ${scoreOf(b)} · ${b.labels.length} labels</span></button>`).join("")
    : `<div class="muted">No books match.</div>`;
  el.querySelectorAll(".item").forEach(x => x.onclick = () => show(x.dataset.slug));
}
function overview() {
  const bs = DATA.books, kpi = (label, val) => `<div class="kpi"><b>${val}</b><span>${label}</span></div>`;
  const counts = Object.keys(DATA.labels).map(k => [k, bs.filter(b => b.labels.includes(k)).length]).sort((a, b) => b[1] - a[1]);
  const best = bs.filter(b => b.score != null).sort((a, b) => b.score - a.score).slice(0, 10);
  document.getElementById("detail").innerHTML =
    `<div class="card"><div class="head"><strong style="font-size:17px">Book library</strong><span class="muted">${bs.length} books with a page · ${DATA.unread} files in raw/books/ without one</span></div>` +
    `<div class="kpis">${kpi("books", bs.length)}${kpi("scored", bs.filter(b => b.score != null).length)}${kpi("a lot on writing", bs.filter(b => b.coverage === "a lot").length)}</div>` +
    `<div class="muted" style="margin-top:8px">A book page is not a summary: research angles and when they apply, parameters, evidence, references. ` +
    DATA.review.map(r => `Ranking: <a class="link" href="/?page=${encodeURIComponent(r)}">${esc(r)}</a>`).join(" · ") + `</div></div>` +
    `<div class="card" style="margin-top:12px"><div class="label">Research labels</div>` +
      counts.map(([k, n]) => `<a href="#" class="link lab" data-l="${esc(k)}">${esc(k)}</a> ${n} <span class="muted">— ${esc(DATA.labels[k])}</span>`).map(x => `<div>${x}</div>`).join("") + `</div>` +
    `<div class="card" style="margin-top:12px"><div class="label">Best scored</div>` +
    (best.length ? `<table><thead><tr><th>book</th><th>score</th><th>coverage</th><th>labels</th></tr></thead><tbody>` +
      best.map(b => `<tr><td><a href="#" class="link pick" data-slug="${esc(b.slug)}">${esc(b.title)}</a></td><td class="num">${b.score}</td><td>${esc(b.coverage)}</td><td>${b.labels.map(chip).join(" ")}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="muted">Nothing scored yet (book_score).</div>`) + `</div>`;
  document.querySelectorAll("#detail .pick").forEach(a => a.onclick = e => { e.preventDefault(); show(a.dataset.slug); });
  document.querySelectorAll("#detail .lab").forEach(a => a.onclick = e => { e.preventDefault(); document.getElementById("label").value = a.dataset.l; drawList(); });
}
async function show(slug) {
  document.querySelectorAll("#list .item").forEach(x => x.classList.toggle("active", x.dataset.slug === slug));
  history.replaceState(null, "", "/books?slug=" + encodeURIComponent(slug));
  const r = await fetch(`/api/books/one?slug=${encodeURIComponent(slug)}`).then(x => x.json());
  const el = document.getElementById("detail");
  if (r.error) { el.innerHTML = `<div class="card err">${esc(r.error)}</div>`; return; }
  const b = r.book;
  const hist = r.scores.length > 1 ? `<div class="muted" style="margin-top:6px">score history: ${r.scores.map(s => `${s.total} (${esc(s.ts.slice(0, 10))})`).join(" → ")}</div>` : "";
  el.innerHTML = `<div class="card"><div class="head"><strong style="font-size:16px">${esc(b.title)}</strong>` +
    `<span class="end"><span class="kpi" style="min-width:auto;padding:6px 12px"><b>${scoreOf(b)}</b><span>score</span></span></span></div>` +
    `<div class="muted" style="margin-top:4px">${esc(b.authors || "?")} · ${esc(b.year || "?")} · ${esc(b.area)} · <code>${esc(b.file)}</code> · writing coverage: ${esc(b.coverage || "?")}</div>` +
    `<div style="margin-top:10px">${b.labels.map(chip).join(" ")}</div>${hist}</div>` +
    `<div class="card" style="margin-top:12px;font-size:13.5px;line-height:1.6">${md(r.body)}</div>` +
    `<div class="card" style="margin-top:12px"><div class="label">History</div>${r.events.map(e => `<div>${esc(e.ts.slice(0, 16).replace("T", " "))} ${esc(e.kind)} <span class="muted">${esc(e.detail)}</span></div>`).join("") || '<span class="muted">nothing recorded yet</span>'}</div>`;
}
async function init() {
  DATA = await fetch("/api/books").then(r => r.json());
  if (DATA.error) { document.getElementById("detail").innerHTML = `<div class="card err">${esc(DATA.error)}</div>`; document.getElementById("list").textContent = ""; return; }
  document.getElementById("label").innerHTML += Object.keys(DATA.labels).map(k => `<option>${esc(k)}</option>`).join("");
  ["q", "label"].forEach(id => document.getElementById(id).oninput = drawList);
  drawList();
  const want = new URLSearchParams(location.search).get("slug");
  if (want) show(want); else overview();
}
init();
</script>
"""


def tab():
    from sophie_code.extensions.viewer import ViewerTab

    return ViewerTab(name="Books", path="/books", body=lambda: BODY, api_prefix="/api/books", api=api,
                     shared_header=True)
