import { MARKET, evaluate, rank, shock, slip } from "./model.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
};
const svg = (tag, props = {}, text) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props)) k.startsWith("on") ? node.addEventListener(k.slice(2), v) : node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
};
const eur = (n) => `€${Math.round(n).toLocaleString("en-GB")}`;
const one = (n) => n.toLocaleString("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).replace("-", "\u2212");
const clean = (s) => s.replace(/\*\*|__|`/g, "").replace(/^\s*[-#>]+\s*/, "").replace(/^\||\|$/g, "").replace(/\s*\|\s*/g, ": ").trim();

const VERDICT = {
  met: "Met", shortfall: "Falls short", contradicted: "Taken back", excluded: "Excluded", option: "Paid option", silent: "Not answered", needs_review: "For a person",
};
const label = (f) => (f.outdated && f.verdict === "shortfall" ? "Old revision" : VERDICT[f.verdict]);

const data = await (await fetch("data.json")).json();

/* ---------- tabs ---------- */
const tabs = [["tab-bids", "bids"], ["tab-sites", "sites"]];
function show(index, focus) {
  tabs.forEach(([tab, panel], i) => {
    $(tab).setAttribute("aria-selected", i === index);
    $(tab).tabIndex = i === index ? 0 : -1;
    $(panel).hidden = i !== index;
  });
  if (focus) $(tabs[index][0]).focus();
  history.replaceState(null, "", index ? "#sites" : location.pathname + location.search);
}
tabs.forEach(([tab], i) => {
  $(tab).addEventListener("click", () => show(i));
  $(tab).addEventListener("keydown", (e) => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") show(1 - i, true); });
});

/* ---------- bid check ---------- */
let tender = data.tenders[0];
let chosen = null;
const decisions = new Map();

function summary(bid) {
  const gaps = Object.values(bid.findings).filter((f) => f.verdict !== "met");
  const options = gaps.reduce((sum, f) => sum + (f.option ?? 0), 0);
  const unpriced = gaps.filter((f) => f.verdict !== "option").length;
  return { gaps, options, unpriced, small: gaps.filter((f) => f.verdict === "contradicted").length, old: gaps.filter((f) => f.outdated).length };
}

function drawComparison() {
  const rows = tender.bids.map((bid) => ({ bid, ...summary(bid) }));
  const cheapest = rows.reduce((a, b) => (b.bid.price < a.bid.price ? b : a));
  const cleanest = rows.reduce((a, b) => (b.unpriced < a.unpriced ? b : a));
  const line = (name, value, hot, sub) => [el("dt", { class: sub ? "sub" : "" }, name), el("dd", { class: hot ? "hot" : "" }, value)];
  const offers = el("div", { class: "offers" }, ...rows.map((r) =>
    el("section", { class: "offer" },
      el("h3", {}, r.bid.supplier),
      el("p", { class: "sum" }, eur(r.bid.price), el("small", {}, " as quoted")),
      el("dl", {},
        ...line("Required items sold as options", r.options ? `+${eur(r.options)}` : "none", r.options),
        ...line("Gaps without a price", String(r.unpriced), r.unpriced === Math.max(...rows.map((x) => x.unpriced))),
        ...line("hidden in the annexes", String(r.small), false, true),
        ...line("answering an old revision", String(r.old), false, true)))));
  const text = cheapest === cleanest
    ? `${cheapest.bid.supplier} is cheapest and also has the fewest open gaps.`
    : `${cheapest.bid.supplier} looks cheapest by ${eur(rows.filter((r) => r !== cheapest).reduce((m, r) => Math.min(m, r.bid.price), Infinity) - cheapest.bid.price)}, but leaves ${cheapest.unpriced} requirements open. ${cleanest.bid.supplier} leaves ${cleanest.unpriced}. The prices are not comparable until those gaps are priced.`;
  $("comparison").replaceChildren(offers, el("p", { class: "takeaway" }, text));
}

function drawMatrix() {
  const head = el("tr", {}, el("th", { scope: "col" }, "Requirement in force"), ...tender.bids.map((b) => el("th", { scope: "col" }, b.supplier)));
  const body = tender.clauses.map((c) =>
    el("tr", {},
      el("th", { scope: "row" }, el("span", {}, c.no), c.title, c.source !== "Rev 0" ? el("em", {}, c.source) : null),
      ...tender.bids.map((bid, i) => {
        const f = bid.findings[c.no];
        const here = chosen?.no === c.no && chosen?.bid === i;
        return el("td", {}, el("button", {
          class: `cell ${f.verdict === "met" ? "" : "gap"}`, "aria-pressed": here, onclick: () => select(c.no, i, true),
          "aria-label": `${bid.supplier}, ${c.no} ${c.title}: ${label(f)}`,
        }, label(f)));
      })));
  $("matrix").replaceChildren(el("table", { class: "grid" }, el("thead", {}, head), el("tbody", {}, ...body)));
}

function select(no, bid, move) {
  chosen = { no, bid };
  drawMatrix();
  drawEvidence();
  if (move && matchMedia("(max-width: 940px)").matches) $("evidence").scrollIntoView({ behavior: "smooth" });
}

function drawEvidence() {
  const clause = tender.clauses.find((c) => c.no === chosen.no);
  const bid = tender.bids[chosen.bid];
  const f = bid.findings[chosen.no];
  const key = `${tender.id}/${chosen.bid}/${chosen.no}`;
  const decide = (value) => { decisions.get(key) === value ? decisions.delete(key) : decisions.set(key, value); drawEvidence(); };
  $("evidence").replaceChildren(...[
    el("h3", {}, `${clause.no} ${clause.title}: ${label(f).toLowerCase()}`),
    el("p", { class: "who" }, bid.supplier),
    f.reason ? el("p", { class: "finding" }, f.reason) : null,
    el("h4", {}, clause.history.length ? `The requirement, as changed by ${clause.source}` : `The requirement, ${clause.source}`),
    el("blockquote", {}, ...clause.history.map(([, text]) => el("del", {}, text)), clause.text),
    f.passage ? el("h4", {}, f.verdict === "contradicted" ? "What the offer promises" : "What the offer says") : null,
    f.passage ? el("blockquote", {}, clean(f.passage)) : null,
    f.against ? el("h4", {}, "What takes it back") : null,
    f.against ? el("blockquote", { class: "against" }, clean(f.against)) : null,
    f.option ? el("h4", {}, "Price of the option") : null,
    f.option ? el("blockquote", {}, eur(f.option)) : null,
    el("button", { class: "open", onclick: () => openQuote(bid, f) }, f.passage ? "Show in the full quote" : "Open the full quote"),
    f.verdict !== "met" ? el("div", { class: "decide" },
      el("button", { "aria-pressed": decisions.get(key) === "accept", onclick: () => decide("accept") }, "Accept finding"),
      el("button", { "aria-pressed": decisions.get(key) === "reject", onclick: () => decide("reject") }, "Reject finding"),
      el("small", {}, decisions.has(key)
        ? "Recorded for this visit only. In the service, a second person has to decide, and the decision is sealed in the audit log."
        : "The tool proposes. A person decides.")) : null,
  ].filter(Boolean));
}

// Finds a passage in the raw text, whatever markdown or line breaks sit between its words.
function locate(text, passage) {
  const any = (w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/['\u2019]/g, "['\u2019]").replace(/["\u201c\u201d]/g, '["\u201c\u201d]').replace(/[-\u2010-\u2013]/g, "[-\u2010-\u2013]");
  const words = passage.split(/[\s*_`|#>]+/).filter(Boolean).map(any);
  const gap = "[\\s*_`|#>]+";
  for (const part of [words, words.slice(0, 6), words.slice(-6)]) {
    const hit = part.length > 1 && new RegExp(part.join(gap), "i").exec(text);
    if (hit) return [hit.index, hit.index + hit[0].length];
  }
  return null;
}

function openQuote(bid, f) {
  const spans = [[f.passage, ""], [f.against, "against"]].filter(([t]) => t).map(([t, c]) => [locate(bid.text, t), c]).filter(([s]) => s);
  // Splits a stretch of the raw text into plain and highlighted parts.
  const paint = (from, to, node) => {
    const cuts = [from, to, ...spans.flatMap(([s]) => s)].filter((c) => c >= from && c <= to).sort((a, b) => a - b);
    for (let i = 0; i + 1 < cuts.length; i++) {
      const part = bid.text.slice(cuts[i], cuts[i + 1]).replace(/\*\*|`/g, "");
      if (!part) continue;
      const hit = spans.filter(([s]) => s[0] <= cuts[i] && cuts[i + 1] <= s[1]).pop();
      node.append(hit ? el("mark", { class: hit[1] }, part) : part);
    }
    return node;
  };
  const doc = el("div", { class: "doc" });
  let table = null, at = 0;
  for (const raw of bid.text.split("\n")) {
    const start = at, end = at + raw.length;
    at = end + 1;
    if (raw.trim().startsWith("|")) {
      if (/^[|\s:-]+$/.test(raw)) continue;
      if (!table) doc.append((table = el("table")));
      const row = el("tr"), bars = [...raw.matchAll(/\|/g)].map((m) => start + m.index);
      for (let i = 0; i + 1 < bars.length; i++) row.append(paint(bars[i] + 1, bars[i + 1], el("td")));
      table.append(row);
      continue;
    }
    table = null;
    if (!raw.trim() || /^\s*-+\s*$/.test(raw)) continue;
    const mark = /^\s*(#+\s*)/.exec(raw);
    doc.append(paint(start + (mark ? mark[0].length : 0), end, el(mark ? "h5" : "p")));
  }
  const box = el("dialog", { "aria-label": `Quote from ${bid.supplier}` },
    el("header", {}, el("b", {}, `Quote from ${bid.supplier}`), el("button", { class: "open", style: "margin:0", onclick: () => box.close() }, "Close")), doc);
  box.addEventListener("close", () => box.remove());
  box.addEventListener("click", (e) => { if (e.target === box) box.close(); });
  document.body.append(box);
  box.showModal();
  (box.querySelector("mark.against") ?? box.querySelector("mark"))?.scrollIntoView({ block: "center" });
}

function openTender(id) {
  tender = data.tenders.find((t) => t.id === id);
  drawComparison();
  // Start on the finding a reader is most likely to have missed.
  const cheapest = tender.bids.reduce((best, b, i) => (b.price < tender.bids[best].price ? i : best), 0);
  const order = [cheapest, 0, 1, 2].flatMap((i) => tender.clauses.map((c) => [c.no, i]));
  const [no, bid] = order.find(([n, i]) => tender.bids[i].findings[n].verdict === "contradicted") ?? order[0];
  select(no, bid, false);
}
$("tender").append(...data.tenders.map((t) => el("option", { value: t.id }, t.name)));
$("tender").addEventListener("change", (e) => openTender(e.target.value));

/* ---------- site screen ---------- */
const COLOURS = ["#008a6b", "#d97706", "#4f6bd8", "#a0509c", "#7b8783"];
const sites = data.sites.map((s) => s.model);
const base = rank(sites);
const leader = base[0].site;
const colour = Object.fromEntries(base.map((r, i) => [r.site.name, COLOURS[i]]));
const delayed = (months) => sites.map((s) => (s === leader ? slip(s, months) : s));
const text = (n) => `USD ${one(n)}m`;

function drawSites() {
  const months = Number($("slip").value), bp = Number($("bp").value);
  $("slip-out").textContent = months ? `${months} months` : "on time";
  $("bp-out").textContent = bp ? `${bp > 0 ? "+" : "\u2212"}${(Math.abs(bp) / 100).toFixed(2)} points` : "none";
  const market = shock(MARKET, bp), now = rank(delayed(months), market);
  const mine = now.find((r) => r.site.name === leader.name);
  const onTime = evaluate(leader, market).npv;
  const kept = evaluate({ ...slip(leader, months), longstop_months: 1e9 }, market).npv;
  let words = `${now[0].site.name} leads with ${text(now[0].npv)}.`;
  if (months) {
    const total = Math.round((onTime - mine.npv) * 10) / 10, late = Math.round((onTime - kept) * 10) / 10;
    words += ` The delay costs ${leader.name} ${text(total)}`;
    words += mine.anchor_kept ? ", all of it from late revenue." : `: ${text(late)} from late revenue and ${text(total - late)} because the anchor tenant's deadline in month ${leader.longstop_months} passes.`;
    const rented = evaluate(slip(leader, months), market, true).npv;
    words += rented > mine.npv
      ? ` Renting generators until the grid arrives brings it back to ${text(rented)}.`
      : " Renting generators until the grid arrives would cost more than waiting.";
  }
  $("verdict").textContent = words;
  drawRanking(now);
  drawMap(months, bp);
}

function drawRanking(now) {
  const W = 560, row = 44, left = 104, right = 62;
  const values = now.map((r) => r.npv);
  const lo = Math.min(0, ...values), hi = Math.max(10, ...values);
  const x = (v) => left + ((v - lo) / (hi - lo)) * (W - left - right);
  const root = svg("svg", { viewBox: `0 0 ${W} ${row * now.length + 8}`, role: "img", "aria-label": now.map((r) => `${r.site.name} ${text(r.npv)}`).join(", ") });
  now.forEach((r, i) => {
    const y = i * row + 8, a = x(Math.min(0, r.npv)), b = x(Math.max(0, r.npv));
    root.append(
      svg("text", { x: left - 12, y: y + 18, "text-anchor": "end", "font-size": 15 }, r.site.name),
      svg("rect", { class: "bar", x: a, y, width: Math.max(b - a, 2), height: 26, rx: 3, fill: colour[r.site.name] }),
      svg("text", { x: r.npv < 0 ? x(0) + 8 : b + 8, y: y + 18, "font-size": 15, "font-weight": 600 }, one(r.npv)));
  });
  root.append(svg("line", { x1: x(0), x2: x(0), y1: 2, y2: row * now.length + 2, stroke: "#17211f", "stroke-width": 1 }));
  $("ranking").replaceChildren(root);
}

const MONTHS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], POINTS = [400, 300, 200, 100, 0, -100];
const winners = POINTS.map((bp) => MONTHS.map((m) => rank(delayed(m), shock(MARKET, bp))[0].site.name));

function drawMap(months, bp) {
  const W = 560, left = 74, top = 6, cw = (W - left - 6) / MONTHS.length, ch = 34, bottom = top + ch * POINTS.length;
  const root = svg("svg", { viewBox: `0 0 ${W} ${bottom + 46}`, role: "group", "aria-label": "Leading site for each delay and rate change" });
  POINTS.forEach((p, j) => {
    root.append(svg("text", { x: left - 10, y: top + j * ch + 22, "text-anchor": "end", "font-size": 13, class: "soft" }, `${p > 0 ? "+" : p < 0 ? "\u2212" : ""}${Math.abs(p) / 100} pts`));
    MONTHS.forEach((m, i) => {
      const cell = svg("rect", {
        x: left + i * cw + 1, y: top + j * ch + 1, width: cw - 2, height: ch - 2, rx: 2, fill: colour[winners[j][i]], style: "cursor:pointer",
        onclick: () => { $("slip").value = m; $("bp").value = p; drawSites(); },
      });
      cell.append(svg("title", {}, `${m} months late, ${p / 100} points: ${winners[j][i]} leads`));
      root.append(cell);
    });
  });
  MONTHS.filter((m) => m % 3 === 0).forEach((m) => root.append(svg("text", { x: left + (m + 0.5) * cw, y: bottom + 18, "text-anchor": "middle", "font-size": 13, class: "soft" }, m)));
  root.append(svg("text", { x: left + (W - left) / 2, y: bottom + 38, "text-anchor": "middle", "font-size": 13, class: "soft" }, `Months of grid delay at ${leader.name}`));
  const cy = top + ((400 - bp) / 100 + 0.5) * ch, cx = left + (months + 0.5) * cw;
  root.append(svg("circle", { cx, cy, r: 9, fill: "none", stroke: "#fff", "stroke-width": 5 }), svg("circle", { cx, cy, r: 9, fill: "none", stroke: "#17211f", "stroke-width": 2.5 }));
  const present = [...new Set(winners.flat())];
  $("map").replaceChildren(root, el("ul", { class: "key" }, ...present.map((n) => el("li", {}, el("i", { style: `background:${colour[n]}` }), n))));
}

const NAMES = { grid_months: "Grid date, months", power_usd_mwh: "Energy price, USD per MWh", capex_per_mw: "Construction, USD m per MW", rent_usd_kw_month: "Rent, USD per kW per month" };
function table(head, rows) {
  return el("div", { class: "scroll" }, el("table", { class: "table" }, el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { scope: "col" }, h)))),
    el("tbody", {}, ...rows.map((r) => el("tr", {}, ...r.map((c) => el("td", { class: typeof c === "number" ? "num" : "" }, String(c))))))));
}
$("flips").append(table(["Assumption", "Base case", "First place changes at", "Worst case in the file", "Then the leader is"],
  data.case.decisive_assumptions.map((d) => [d.assumption[0].toUpperCase() + d.assumption.slice(1), d.base, d.ranking_changes_at, d.file_allows, d.new_leader])));
$("conflicts").append(table(["Site", "Input", "Used", "Worst case", "The words behind it"],
  data.case.evidence_conflicts.map((c) => [c.site, NAMES[c.input] ?? c.input, c.value, c.worst_in_file, `\u201c${clean(c.passage)}\u201d`])));
let list = null;
for (const raw of data.brief.split("\n")) {
  const line = raw.trim();
  if (!line) continue;
  if (line.startsWith("- ")) { if (!list) $("brief").append((list = el("ul"))); list.append(el("li", {}, clean(line.slice(2)))); continue; }
  list = null;
  $("brief").append(el(line.startsWith("#") ? "h3" : "p", {}, clean(line)));
}
$("leader-name").textContent = leader.name;
$("slip").addEventListener("input", drawSites);
$("bp").addEventListener("input", drawSites);

const r = data.results;
$("score").textContent = `On ${r.quotes} quotes it had not seen, the tool found ${r.caught} of ${r.gaps} gaps with ${r.false_alarms} false alarm${r.false_alarms === 1 ? "" : "s"}, at about $${r.cost_per_quote_usd.toFixed(3)} a quote.`;
openTender(data.tenders[0].id);
drawSites();
if (location.hash === "#sites") show(1);
