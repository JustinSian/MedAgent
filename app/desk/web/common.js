const paths = {
  home: "M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-8H9v8H4a1 1 0 0 1-1-1z",
  bell: "M4 17h16c-2-2-2-4-2-7a6 6 0 0 0-12 0c0 3 0 5-2 7zM10 20q2 3 4 0M12 2v2",
  menu: "M3 6h18M3 12h18M3 18h18",
  play: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM10 8.5l5 3.5-5 3.5z",
  team: "M3 20v-2c0-3 3-5 6-5s6 2 6 5v2M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0zM16 4q5 3 0 6m1 4q4 1 4 5",
  approve: "M13 21H5V3h14v9M9 8h6m-6 4h3m2 6 2 2 6-6",
  unlock: "M4 10h16v11H4zM7 10V7a5 5 0 0 1 10 0v3m-5 5v2",
  exit: "M10 4H4v16h6m6-13 5 5-5 5m-6-5h11",
  list: "M5 5h15v16H5z M9 5V3h7v2M9 10h7m-7 5h7",
  book: "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  graph: "M3 3v18h18M8 16v-4m5 4V6m5 10V9",
  history: "M3 4v6h6 M3 10a9 9 0 1 1 .8 6M12 7v5l3 2",
  refresh: "M20 4v6h-6m-10 10v-6h6 M20 10a8 8 0 0 0-15-2M4 14a8 8 0 0 0 15 2",
  down: "M6 9l6 6 6-6",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0zM16 16l5 5",
  plus: "M5 12h14M12 5v14",
  file: "M5 3h10l4 4v14H5z M14 3v6h5M9 13h6M9 17h4",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  back: "m10 5-7 7 7 7m-7-7h18",
  right: "m9 5 7 7-7 7",
  close: "M6 6l12 12M6 18 18 6",
  flask: "M9 3h6M10 3v7L4 20q0 1 1 1h14q1 0 1-1l-6-10V3 M8 14h8",
  pill: "M5 10a5.657 5.657 0 0 0 8 8l6-6a5.657 5.657 0 0 0-8-8zM8 7l8 8",
  shield: "M12 3l8 3v6q0 6-8 10-8-4-8-10V6zM9 12l2 2 4-5",
  alert: "M10.3 4a2 2 0 0 1 3.4 0l8 14a2 2 0 0 1-1.7 3H4a2 2 0 0 1-1.7-3zM12 9v4m0 4v.1",
  trace: "M4 4h5v5H4zM15 15h5v5h-5zM4 15h5v5H4zM6.5 9v6m2.5-3h6q2.5 0 2.5 3",
  send: "M12 20V4m-7 7 7-7 7 7",
  external: "M13 4h7v7m0-7-9 9M9 5H4v15h15v-5",
  spark: "m10 3 2.5 7.5L20 13l-7.5 2.5L10 23l-2.5-7.5L1 13l6.5-2.5zM19 1v6m-3-3h6",
  return: "m9 4-6 6 6 6m-6-6h12q6 0 6 6v4",
  check: "m4 12 5 5L20 6",
  time: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM12 7v5l3 2",
  person: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0zM4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
  help: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM9 9a3 3 0 1 1 4 3q-1 .5-1 2m0 3v.1",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  copy: "M9 9h11v12H9z M5 16H3V3h12v2",
};
const ic = (name, size = 17) =>
  `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const $ = (s) => document.querySelector(s);
const esc = (x) =>
  String(x ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const dt = (ts, full = false) =>
  new Date(ts).toLocaleString("zh-CN", {
    ...(full ? { month: "2-digit", day: "2-digit" } : {}),
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const roles = { pharmacist: "药师", clerk: "店员" };
const states = { pending: "待复核", returned: "待补充", archived: "已归档", referred: "已转交" };
const levels = {
  blocker: "重点风险",
  warning: "需核实",
  normal: "常规",
  missing: "资料缺失",
  error: "预审中断",
};
const actions = {
  submit: "提交预审",
  ask: "助手查证",
  revise: "补充重审",
  return: "退回补充",
  refer: "记录转交",
  archive: "复核归档",
};
const tools = {
  bm25: "BM25 关键词检索",
  vector: "向量检索",
  fusion: "融合去重",
  rerank: "候选重排",
  search: "按描述查证",
  workflow: "综合查证",
  scan_mentions: "定位同方药名",
  check_refs: "比对说明书引文",
  request_manual: "标注待查事项",
  parse_rx: "识别药品与剂量",
  check_rules: "核查处方规则",
  plan_lookup: "选择说明书章节",
  lookup_sections: "检索参考依据",
  review_gate: "提交人工复核",
  review_error: "等待人工接管",
  rules: "核对规则",
  gaps: "检查资料",
  label: "检索章节",
  draft: "起草反馈",
  clarify: "范围提示",
  route_question: "识别问题",
  reader_plan: "确定查证范围",
  reader_collect: "检索本药说明书",
  reader_expand: "扩展至其他章节",
  reader_compare: "比对原句措辞",
  reader_verify: "核验出处",
};
function pill(level) {
  return `<span class="tag ${level}">${levels[level] || states[level] || "待确认"}</span>`;
}
const uid = () => Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
async function api(path, body) {
  const r = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "X-Med-Desk": "1" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const result = await r.json().catch(() => ({ detail: "服务异常，请稍后重试" }));
  if (!r.ok) {
    const err = Error(result.detail || "请求失败");
    err.status = r.status;
    throw err;
  }
  return result;
}
let timer;
function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (t.hidden = true), 3300);
}
function blank(text, ico = "file") {
  return `<div class="empty">${ic(ico, 28)}<p>${esc(text)}</p></div>`;
}
function modal(title, html, wide = false) {
  const d = $("#modal");
  d.className = wide ? "wide" : "";
  d.innerHTML = `<div class="dhead"><h2>${title}</h2><button class="icon" data-a="close" aria-label="关闭">${ic("close", 21)}</button></div><div class="dbody">${html}</div>`;
  if (!d.open) d.showModal();
}
function ref(h, expanded = false) {
  const link = h.url
    ? `<a target="_blank" rel="noopener noreferrer" href="${esc(h.url)}">原网页 ${ic("external", 13)}</a>`
    : "";
  return `<details class="ref" ${expanded ? "open" : ""}><summary>${ic("book", 16)}<span>${esc(h.name)}<small>${esc(h.section)}</small></span>${ic("down", 14)}</summary><p>${esc(h.text)}</p><footer>摘录 #${h.id} · ${esc(h.date || "教学样本")} <button class="text" data-a="read" data-v="${h.drug_id}/${h.id}">定位章节 ${ic("book", 14)}</button> ${link}</footer></details>`;
}
function retrieval(r) {
  if (!r?.engine) return "";
  const note =
    r.engine === "hybrid"
      ? "BM25 + 向量检索"
      : r.degraded
        ? "向量不可用 · 已使用 BM25"
        : "BM25 关键词检索";
  return `<div class="retrieval-info"><b>${note}</b><small>${r.candidates} 个候选 · 重排后保留 ${r.ranked.length} 条</small>
    ${r.ranked.length ? `<div class="rank-grid"><span>摘录</span><span>BM25</span><span>余弦</span><span>排序分</span>${r.ranked.map((v) => `<span>#${v.id}</span><span>${v.bm25.toFixed(2)}</span><span>${v.cosine?.toFixed(2) ?? "—"}</span><span>${v.score.toFixed(2)}</span>`).join("")}</div><small>排序分仅用于本轮排序。</small>` : ""}</div>`;
}
function trace(t) {
  return `<div class="trace"><div class="between"><code>${esc(t.id)}</code><small>共 ${Math.round(t.ms)} ms</small></div>${t.trace.map((x) => `<div class="step ${x.status}"><i>${ic(x.status === "ok" ? "check" : "alert", 12)}</i><div><strong>${esc(tools[x.tool] || x.tool)}</strong><small>${x.ms} ms</small><p>${esc(x.detail)}</p></div></div>`).join("")}</div>`;
}
export {
  ic,
  $,
  esc,
  dt,
  roles,
  states,
  levels,
  actions,
  tools,
  pill,
  uid,
  api,
  toast,
  blank,
  modal,
  ref,
  retrieval,
  trace,
};
