"""The viewer's Media tab (`sophie_code.viewer_tabs` entry point): quant websites, blogs, YouTube channels,
Bilibili tracks, podcasts, and newsletters with a page, by score, type and status. Read-only."""

from __future__ import annotations

from sophie_paper_research import media as md
from sophie_paper_research import score as scoring
from sophie_paper_research.library import PaperIndex


def api(route: str, qs: dict, home, store) -> tuple[int, object]:
    if store is None or home is None:
        return 404, {"error": "the Media tab needs a wiki (SOPHIE_WIKI_DIR)"}
    mlib = md.MediaLibrary(store)
    one = lambda k: (qs.get(k) or [""])[0]  # noqa: E731
    if route == "/api/media":
        items = [m.row() for m in mlib.items()]
        used_types = {m["media_type"] for m in items if m["media_type"]}
        used_statuses = [s for s in md.STATUSES if any(m["status"] == s for m in items)]
        return 200, {
            "media": items,
            "types": {k: v for k, v in md.MEDIA_TYPES.items() if k in used_types},
            "statuses": used_statuses,
            "review": md.REVIEW_PAGE,
            "rubric": [{"key": k, "weight": w, "high": hi, "low": lo} for k, w, hi, lo in scoring.RUBRIC],
        }
    if route == "/api/media/one":
        m = mlib.get(one("slug"))
        if m is None:
            return 404, {"error": "no such media source"}
        page = store.get_page(m.path)
        index = PaperIndex(home)
        return 200, {
            "item": m.row(),
            "body": page.body if page else "",
            "events": index.events(f"media:{m.slug}", 40),
            "scores": index.score_history(f"media:{m.slug}"),
        }
    return 404, {"error": "unknown media route"}


BODY = r"""<div class="layout">
  <aside>
    <div class="label">Quant Media</div>
    <input id="q" class="input" placeholder="search site, channel…" style="width:100%;margin-bottom:8px">
    <select id="mtype" class="input" style="width:100%;margin-bottom:8px"><option value="">all types</option></select>
    <select id="status" class="input" style="width:100%;margin-bottom:10px"><option value="">all statuses</option></select>
    <div id="list" class="muted">Loading…</div>
  </aside>
  <main id="detail"><div class="card muted">Loading quant media…</div></main>
</div>
<script>
__COMMON_JS__
let DATA = null;
const scoreOf = m => m.score == null ? "—" : m.score;
const md = text => mdRender(text, {wikilink: (path, t) => {
  const slug = path.split("/").pop(), label = t || path;
  if (DATA && DATA.media.some(m => m.slug === slug)) return `<a class="link" href="/media?slug=${encodeURIComponent(slug)}">${label}</a>`;
  return `<a class="link" href="/?page=${encodeURIComponent(path)}">${label}</a>`; }});
const chip = x => `<span class="pill info">${esc(x)}</span>`;
const statusChip = s => `<span class="pill ${s === 'rejected' ? 'warn' : 'info'}">${esc(s)}</span>`;
function filtered() {
  const q = document.getElementById("q").value.toLowerCase().split(/\s+/).filter(Boolean);
  const t = document.getElementById("mtype").value;
  const s = document.getElementById("status").value;
  return DATA.media.filter(m => (!t || m.media_type === t) && (!s || m.status === s) &&
    q.every(w => `${m.title} ${m.url} ${m.slug} ${m.summary} ${m.language}`.toLowerCase().includes(w)))
    .sort((x, y) => (x.score == null) - (y.score == null) || (y.score || 0) - (x.score || 0) || x.title.localeCompare(y.title));
}
function drawList() {
  const ms = filtered(), el = document.getElementById("list");
  el.innerHTML = ms.length ? ms.map(m => `<button class="item" data-slug="${esc(m.slug)}"><span class="t">${esc(m.title)}</span>` +
    `<span class="m">${esc(m.media_type || "?")} · ${esc(m.language || "en")} · score ${scoreOf(m)}</span></button>`).join("")
    : `<div class="muted">No sources match.</div>`;
  el.querySelectorAll(".item").forEach(x => x.onclick = () => show(x.dataset.slug));
}
function overview() {
  const ms = DATA.media, kpi = (label, val) => `<div class="kpi"><b>${val}</b><span>${label}</span></div>`;
  const counts = Object.keys(DATA.types).map(k => [k, ms.filter(m => m.media_type === k).length]).sort((a, b) => b[1] - a[1]);
  const best = ms.filter(m => m.score != null).sort((a, b) => b.score - a.score).slice(0, 12);
  document.getElementById("detail").innerHTML =
    `<div class="card"><div class="head"><strong style="font-size:17px">Quant Media & Sources</strong><span class="muted">${ms.length} websites, channels & podcasts tracked</span></div>` +
    `<div class="kpis">${kpi("sources", ms.length)}${kpi("scored", ms.filter(m => m.score != null).length)}${kpi("recommended", ms.filter(m => m.status === "recommended").length)}${kpi("active", ms.filter(m => m.status === "active").length)}</div>` +
    `<div class="muted" style="margin-top:8px">Ranking: <a class="link" href="/?page=${encodeURIComponent(DATA.review)}">${esc(DATA.review)}</a></div></div>` +
    `<div class="card" style="margin-top:12px"><div class="label">Types</div>` +
      counts.map(([k, n]) => `<div><a href="#" class="link tlink" data-t="${esc(k)}">${esc(k)}</a> ${n} <span class="muted">— ${esc(DATA.types[k])}</span></div>`).join("") + `</div>` +
    `<div class="card" style="margin-top:12px"><div class="label">Top scored</div>` +
    (best.length ? `<table><thead><tr><th>source</th><th>type</th><th>lang</th><th>score</th></tr></thead><tbody>` +
      best.map(m => `<tr><td><a href="#" class="link pick" data-slug="${esc(m.slug)}">${esc(m.title)}</a></td><td>${chip(m.media_type)}</td><td>${esc(m.language)}</td><td class="num">${m.score}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="muted">Nothing scored yet (media_score).</div>`) + `</div>`;
  document.querySelectorAll("#detail .pick").forEach(a => a.onclick = e => { e.preventDefault(); show(a.dataset.slug); });
  document.querySelectorAll("#detail .tlink").forEach(a => a.onclick = e => { e.preventDefault(); document.getElementById("mtype").value = a.dataset.t; drawList(); });
}
async function show(slug) {
  document.querySelectorAll("#list .item").forEach(x => x.classList.toggle("active", x.dataset.slug === slug));
  history.replaceState(null, "", "/media?slug=" + encodeURIComponent(slug));
  const res = await fetch(`/api/media/one?slug=${encodeURIComponent(slug)}`).then(x => x.json());
  const el = document.getElementById("detail");
  if (res.error) { el.innerHTML = `<div class="card err">${esc(res.error)}</div>`; return; }
  const m = res.item;
  const hist = res.scores.length > 1 ? `<div class="muted" style="margin-top:6px">score history: ${res.scores.map(s => `${s.total} (${esc(s.ts.slice(0, 10))})`).join(" → ")}</div>` : "";
  el.innerHTML = `<div class="card"><div class="head"><strong style="font-size:16px">${esc(m.title)}</strong>` +
    `<span class="end"><span class="kpi" style="min-width:auto;padding:6px 12px"><b>${scoreOf(m)}</b><span>score</span></span></span></div>` +
    `<div class="muted" style="margin-top:4px">${m.url ? `<a class="link" target="_blank" rel="noopener" href="${esc(m.url)}">${esc(m.url)}</a> · ` : ""}${esc(m.area)} · ${esc(m.language || "en")}</div>` +
    `<div style="margin-top:10px">${chip(m.media_type)} ${statusChip(m.status)}</div>${hist}</div>` +
    `<div class="card" style="margin-top:12px;font-size:13.5px;line-height:1.6">${md(res.body)}</div>` +
    `<div class="card" style="margin-top:12px"><div class="label">History</div>${res.events.map(e => `<div>${esc(e.ts.slice(0, 16).replace("T", " "))} ${esc(e.kind)} <span class="muted">${esc(e.detail)}</span></div>`).join("") || '<span class="muted">nothing recorded yet</span>'}</div>`;
}
async function init() {
  DATA = await fetch("/api/media").then(r => r.json());
  if (DATA.error) { document.getElementById("detail").innerHTML = `<div class="card err">${esc(DATA.error)}</div>`; document.getElementById("list").textContent = ""; return; }
  document.getElementById("mtype").innerHTML += Object.keys(DATA.types).map(k => `<option>${esc(k)}</option>`).join("");
  document.getElementById("status").innerHTML += DATA.statuses.map(k => `<option>${esc(k)}</option>`).join("");
  ["q", "mtype", "status"].forEach(id => document.getElementById(id).oninput = drawList);
  drawList();
  const want = new URLSearchParams(location.search).get("slug");
  if (want) show(want); else overview();
}
init();
</script>
"""


def tab():
    from sophie_code.extensions.viewer import ViewerTab

    return ViewerTab(name="Media", path="/media", body=lambda: BODY, api_prefix="/api/media", api=api,
                     shared_header=True)
