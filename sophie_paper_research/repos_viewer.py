"""The viewer's Repos tab (`sophie_code.viewer_tabs` entry point): open-source GitHub repositories with a page,
by score, category and status; each repo's page, score and history. Read-only."""

from __future__ import annotations

from sophie_paper_research import repos as rp
from sophie_paper_research import score as scoring
from sophie_paper_research.library import PaperIndex


def api(route: str, qs: dict, home, store) -> tuple[int, object]:
    if store is None or home is None:
        return 404, {"error": "the Repos tab needs a wiki (SOPHIE_WIKI_DIR)"}
    lib = rp.RepoLibrary(store)
    one = lambda k: (qs.get(k) or [""])[0]  # noqa: E731
    if route == "/api/repos":
        items = [r.row() for r in lib.repos()]
        used_cats = {r["category"] for r in items if r["category"]}
        used_statuses = [s for s in rp.STATUSES if any(r["status"] == s for r in items)]
        return 200, {
            "repos": items,
            "categories": {k: v for k, v in rp.CATEGORIES.items() if k in used_cats},
            "statuses": used_statuses,
            "review": rp.REVIEW_PAGE,
            "rubric": [{"key": k, "weight": w, "high": hi, "low": lo} for k, w, hi, lo in scoring.RUBRIC],
        }
    if route == "/api/repos/one":
        r = lib.get(one("slug"))
        if r is None:
            return 404, {"error": "no such repo"}
        page = store.get_page(r.path)
        index = PaperIndex(home)
        return 200, {
            "repo": r.row(),
            "body": page.body if page else "",
            "events": index.events(f"repo:{r.slug}", 40),
            "scores": index.score_history(f"repo:{r.slug}"),
        }
    return 404, {"error": "unknown repos route"}


BODY = r"""<div class="layout">
  <aside>
    <div class="label">GitHub Repos</div>
    <input id="q" class="input" placeholder="search repo, url…" style="width:100%;margin-bottom:8px">
    <select id="cat" class="input" style="width:100%;margin-bottom:8px"><option value="">all categories</option></select>
    <select id="status" class="input" style="width:100%;margin-bottom:10px"><option value="">all statuses</option></select>
    <div id="list" class="muted">Loading…</div>
  </aside>
  <main id="detail"><div class="card muted">Loading the repos…</div></main>
</div>
<script>
__COMMON_JS__
let DATA = null;
const scoreOf = r => r.score == null ? "—" : r.score;
const md = text => mdRender(text, {wikilink: (path, t) => {
  const slug = path.split("/").pop(), label = t || path;
  if (DATA && DATA.repos.some(r => r.slug === slug)) return `<a class="link" href="/repos?slug=${encodeURIComponent(slug)}">${label}</a>`;
  return `<a class="link" href="/?page=${encodeURIComponent(path)}">${label}</a>`; }});
const chip = x => `<span class="pill info">${esc(x)}</span>`;
const statusChip = s => `<span class="pill ${s === 'rejected' ? 'warn' : 'info'}">${esc(s)}</span>`;
function filtered() {
  const q = document.getElementById("q").value.toLowerCase().split(/\s+/).filter(Boolean);
  const c = document.getElementById("cat").value;
  const s = document.getElementById("status").value;
  return DATA.repos.filter(r => (!c || r.category === c) && (!s || r.status === s) &&
    q.every(w => `${r.title} ${r.url} ${r.slug} ${r.summary}`.toLowerCase().includes(w)))
    .sort((x, y) => (x.score == null) - (y.score == null) || (y.score || 0) - (x.score || 0) || x.title.localeCompare(y.title));
}
function drawList() {
  const rs = filtered(), el = document.getElementById("list");
  el.innerHTML = rs.length ? rs.map(r => `<button class="item" data-slug="${esc(r.slug)}"><span class="t">${esc(r.title)}</span>` +
    `<span class="m">${esc(r.category || "?")} · ${esc(r.status || "?")} · score ${scoreOf(r)}</span></button>`).join("")
    : `<div class="muted">No repos match.</div>`;
  el.querySelectorAll(".item").forEach(x => x.onclick = () => show(x.dataset.slug));
}
function overview() {
  const rs = DATA.repos, kpi = (label, val) => `<div class="kpi"><b>${val}</b><span>${label}</span></div>`;
  const counts = Object.keys(DATA.categories).map(k => [k, rs.filter(r => r.category === k).length]).sort((a, b) => b[1] - a[1]);
  const best = rs.filter(r => r.score != null).sort((a, b) => b.score - a.score).slice(0, 12);
  document.getElementById("detail").innerHTML =
    `<div class="card"><div class="head"><strong style="font-size:17px">GitHub Repo Library</strong><span class="muted">${rs.length} open-source repos tracked</span></div>` +
    `<div class="kpis">${kpi("repos", rs.length)}${kpi("scored", rs.filter(r => r.score != null).length)}${kpi("in use", rs.filter(r => r.status === "in-use").length)}${kpi("tried", rs.filter(r => r.status === "tried").length)}</div>` +
    `<div class="muted" style="margin-top:8px">Ranking: <a class="link" href="/?page=${encodeURIComponent(DATA.review)}">${esc(DATA.review)}</a></div></div>` +
    `<div class="card" style="margin-top:12px"><div class="label">Categories</div>` +
      counts.map(([k, n]) => `<div><a href="#" class="link catlink" data-c="${esc(k)}">${esc(k)}</a> ${n} <span class="muted">— ${esc(DATA.categories[k])}</span></div>`).join("") + `</div>` +
    `<div class="card" style="margin-top:12px"><div class="label">Top scored</div>` +
    (best.length ? `<table><thead><tr><th>repo</th><th>category</th><th>status</th><th>score</th></tr></thead><tbody>` +
      best.map(r => `<tr><td><a href="#" class="link pick" data-slug="${esc(r.slug)}">${esc(r.title)}</a></td><td>${chip(r.category)}</td><td>${statusChip(r.status)}</td><td class="num">${r.score}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="muted">Nothing scored yet (repo_score).</div>`) + `</div>`;
  document.querySelectorAll("#detail .pick").forEach(a => a.onclick = e => { e.preventDefault(); show(a.dataset.slug); });
  document.querySelectorAll("#detail .catlink").forEach(a => a.onclick = e => { e.preventDefault(); document.getElementById("cat").value = a.dataset.c; drawList(); });
}
async function show(slug) {
  document.querySelectorAll("#list .item").forEach(x => x.classList.toggle("active", x.dataset.slug === slug));
  history.replaceState(null, "", "/repos?slug=" + encodeURIComponent(slug));
  const res = await fetch(`/api/repos/one?slug=${encodeURIComponent(slug)}`).then(x => x.json());
  const el = document.getElementById("detail");
  if (res.error) { el.innerHTML = `<div class="card err">${esc(res.error)}</div>`; return; }
  const r = res.repo;
  const hist = res.scores.length > 1 ? `<div class="muted" style="margin-top:6px">score history: ${res.scores.map(s => `${s.total} (${esc(s.ts.slice(0, 10))})`).join(" → ")}</div>` : "";
  el.innerHTML = `<div class="card"><div class="head"><strong style="font-size:16px">${esc(r.title)}</strong>` +
    `<span class="end"><span class="kpi" style="min-width:auto;padding:6px 12px"><b>${scoreOf(r)}</b><span>score</span></span></span></div>` +
    `<div class="muted" style="margin-top:4px">${r.url ? `<a class="link" target="_blank" rel="noopener" href="${esc(r.url)}">${esc(r.url)}</a> · ` : ""}${esc(r.area)}${r.stars ? ` · ${esc(r.stars)} stars` : ""}${r.license ? ` · ${esc(r.license)}` : ""}</div>` +
    `<div style="margin-top:10px">${chip(r.category)} ${statusChip(r.status)}</div>${hist}</div>` +
    `<div class="card" style="margin-top:12px;font-size:13.5px;line-height:1.6">${md(res.body)}</div>` +
    `<div class="card" style="margin-top:12px"><div class="label">History</div>${res.events.map(e => `<div>${esc(e.ts.slice(0, 16).replace("T", " "))} ${esc(e.kind)} <span class="muted">${esc(e.detail)}</span></div>`).join("") || '<span class="muted">nothing recorded yet</span>'}</div>`;
}
async function init() {
  DATA = await fetch("/api/repos").then(r => r.json());
  if (DATA.error) { document.getElementById("detail").innerHTML = `<div class="card err">${esc(DATA.error)}</div>`; document.getElementById("list").textContent = ""; return; }
  document.getElementById("cat").innerHTML += Object.keys(DATA.categories).map(k => `<option>${esc(k)}</option>`).join("");
  document.getElementById("status").innerHTML += DATA.statuses.map(k => `<option>${esc(k)}</option>`).join("");
  ["q", "cat", "status"].forEach(id => document.getElementById(id).oninput = drawList);
  drawList();
  const want = new URLSearchParams(location.search).get("slug");
  if (want) show(want); else overview();
}
init();
</script>
"""


def tab():
    from sophie_code.extensions.viewer import ViewerTab

    return ViewerTab(name="Repos", path="/repos", body=lambda: BODY, api_prefix="/api/repos", api=api,
                     shared_header=True)
