import { ic, esc, dt, tools, modal, blank } from "./common.js";
const labels = { all: "全部入口", case: "处方问答", reader: "说明书查证", review: "处方预审" };
const outcomes = {
  ok: "完成",
  partial: "资料待核",
  clarify: "需澄清",
  fallback: "已降级",
  error: "执行异常",
};
const reasons = {
  busy: "推理服务繁忙",
  timeout: "推理超时",
  unavailable: "模型服务不可用",
  cooldown: "冷却期间跳过请求",
  invalid_plan: "计划未通过校验或模型调用失败",
  invalid_vector: "无效向量",
};
const ms = (n) =>
  n == null
    ? "—"
    : n >= 1000
      ? (n / 1000).toFixed(2) + " s"
      : (n >= 10 ? Math.round(n) : +n.toFixed(2)) + " ms";
const fmt = (n) => (n == null ? "—" : n.toLocaleString("zh-CN"));
const fee = (v) =>
  v == null ? "未计价" : v === 0 ? "¥0.00" : v < 0.000001 ? "< ¥0.000001" : "¥" + Number(v.toFixed(6));
const status = (k) => `<span class="mon-tag mon-${k}">${outcomes[k]}</span>`;
function route(r) {
  return [
    r.planner || (r.kind === "review" ? "规则预审" : r.kind === "reader" ? "原文查证" : "本地规则"),
    r.engine && (r.engine === "hybrid" ? "混合检索" : "BM25"),
  ]
    .filter(Boolean)
    .join(" · ");
}
function monHead(s) {
  return `<div class="between mon-head"><h1>质量看板</h1><button class="ghost" data-a="refresh">${ic("refresh")} 刷新</button></div>
 ${
   s.role === "pharmacist"
     ? `<div class="mon-tabs"><button data-a="dashboard" data-v="board" aria-pressed="${!s.monitor}">处方概览</button>
 <button data-a="dashboard" data-v="runs" aria-pressed="${!!s.monitor}">${ic("trace", 16)} Agent 运行</button></div>`
     : ""
 }`;
}
function monBody(s) {
  const data = s.stats;
  const { count, p95, calls, ok_steps, outcomes: o, engines, models } = data;
  const modelCalls = (models.remote || 0) + (models.ollama || 0);
  const bad = (o.fallback || 0) + (o.error || 0);
  const items = [
    ["执行次数", fmt(count), `${bad} 次降级或异常`],
    ["P95 耗时", ms(p95), "服务端工作流"],
    [
      "步骤成功率",
      calls ? ((ok_steps * 100) / calls).toFixed(1) + "%" : "—",
      `${fmt(ok_steps)} / ${fmt(calls)} 步完成`,
    ],
    [
      "规划 Token",
      fmt(data.planner_tokens),
      `${modelCalls} 次模型调用` + (data.unknown_usage ? ` · ${data.unknown_usage} 次未知` : ""),
    ],
    [
      "API 费用估算",
      fee(data.cost),
      models.remote ? (data.cost == null ? "以供应商账单为准" : "按配置单价折算") : "未使用计费 API",
    ],
  ];
  const group = data.tools.slice(0, 6);
  const statusLine = Object.keys(outcomes)
    .map((k) => `<span class="mon-freq mon-${k}">${outcomes[k]} <b>${o[k] || 0}</b></span>`)
    .join("");
  const activity = data.latest
    .map(
      (r) =>
        `<tr><td>${dt(r.ts, true)}</td><td>${labels[r.kind]}</td><td>${esc(route(r))}</td><td>${status(r.outcome)}</td><td>${fmt(r.total_tokens)}</td><td>${ms(r.ms)}</td><td><button data-a="runtrace" class="text" data-v="${r.id}"><code>${r.id}</code>${ic("right", 13)}</button></td></tr>`,
    )
    .join("");
  return `<section class="page scroll monitor">${monHead(s)}
 <div class="between mon-scope"><span>当前空间 · 最近 1,000 次执行内统计，示例预载不计入</span><div class="row">
 <select id="mon-kind" aria-label="筛选执行入口">${Object.entries(labels)
   .map(([k, v]) => `<option value="${k}" ${data.kind === k ? "selected" : ""}>${v}</option>`)
   .join("")}</select>
 <select id="mon-hours" aria-label="统计时间范围">${[
   [1, "近 1 小时"],
   [24, "近 24 小时"],
   [168, "近 7 天"],
 ]
   .map(([k, v]) => `<option value="${k}" ${data.hours === k ? "selected" : ""}>${v}</option>`)
   .join("")}</select></div></div>
 <div class="surface mon-kpis">${items.map(([k, value, desc]) => `<div><span>${k}</span><strong>${value}</strong><small>${desc}</small></div>`).join("")}</div>
 ${
   count
     ? `<div class="mon-cols"><article class="surface"><div class="between"><h2>工具与步骤</h2><small>按调用次数排序 · P95 耗时</small></div>
 <div class="mon-bars">${group.map((t) => `<div><span>${esc(tools[t.name] || t.name)}</span><progress max="${group[0].calls}" value="${t.calls}"></progress><b>${t.calls}</b><small>${ms(t.p95)}</small></div>`).join("")}</div>
 <button class="text" data-a="alltools">查看全部 ${data.tools.length} 项 ${ic("right", 13)}</button></article>
 <article class="surface"><h2>执行结果</h2>
 <div class="mon-strip">${Object.keys(outcomes)
   .filter((k) => o[k])
   .map(
     (k) =>
       `<svg viewBox="0 0 ${count} 10" preserveAspectRatio="none" aria-hidden="true"><rect x="${Object.keys(
         outcomes,
       )
         .slice(0, Object.keys(outcomes).indexOf(k))
         .reduce(
           (a, x) => a + (o[x] || 0),
           0,
         )}" y="0" width="${o[k]}" height="10" class="mon-${k}"/></svg>`,
   )
   .join("")}</div>
 <div class="mon-legend">${statusLine}</div>
 <div class="mon-total"><span>混合检索 / 仅 BM25</span><b>${engines.hybrid || 0} / ${engines.bm25 || 0} 次</b></div>
 <div class="mon-total"><span>向量 Token</span><b>${fmt(data.vector_tokens)}${data.unknown_vector ? "（部分未知）" : ""}</b></div>
 <div class="mon-total"><span>本机模型 / 远程模型</span><b>${models.ollama || 0} / ${models.remote || 0} 次</b></div>
 </article></div>
 <section class="surface mon-activity"><div class="between"><h2>最近执行</h2><small>最多 30 条 · 点击编号看详情</small></div>
 <div class="wrap"><table><thead><tr>${["时间", "入口", "执行方式", "结果", "规划 Token", "耗时", "追踪编号"].map((k) => `<th>${k}</th>`).join("")}</tr></thead><tbody>${activity}</tbody></table></div></section>
 <p class="hint">步骤成功率按完成步骤占全部步骤的比例计算，包含路由与校验。耗时含模型等待。费用不含本地硬件开销。数据用于运行排查，无法衡量药学准确性。</p>`
     : `<div class="surface mon-empty">${blank("所选范围内暂无执行记录", "trace")}<p>提交一次处方追问或在说明书内查证，刷新后可查看实际数据。</p><button class="primary" data-a="page" data-v="desk">前往处方复核 ${ic("arrow", 15)}</button></div>`
 }
 </section>`;
}
function showTrace(s, id) {
  const r = s.stats.latest.find((x) => x.id === id);
  if (!r) return;
  modal(
    "执行详情",
    `<div class="between"><code>${r.id}</code>${status(r.outcome)}</div>
 <div class="mon-summary">${labels[r.kind]} · ${esc(route(r))} · ${ms(r.ms)}<br>引文 ${r.sources} 条 · 规划输入 / 输出 ${fmt(r.input_tokens)} / ${fmt(r.output_tokens)} · ${fee(r.cny)}
 ${r.embed_model ? `<br>向量模型 ${esc(r.embed_model)} · ${fmt(r.vector_tokens)} Token` : ""}
 ${r.reason ? `<br>${esc(reasons[r.reason] || "已回退至本地规则")}` : ""}</div>
 ${r.trace.map((t, i) => `<div class="mon-detail"><code>${String(i + 1).padStart(2, "0")}</code><strong>${esc(tools[t.tool] || t.tool)}</strong><small>${ms(t.ms)}</small><span class="mon-tag mon-${t.status}">${t.status === "ok" ? "完成" : t.status === "partial" ? "待核" : "异常"}</span></div>`).join("")}
 <p class="hint">只记录步骤与计数。合计时间含调度开销，嵌套步骤的耗时可能重叠。</p>`,
  );
}
function allTools(s) {
  modal(
    "全部执行步骤",
    `<div class="wrap"><table><thead><tr><th>步骤</th><th>调用</th><th>完成</th><th>待核</th><th>异常</th><th>P95</th></tr></thead><tbody>${s.stats.tools.map((t) => `<tr><td>${esc(tools[t.name] || t.name)}</td><td>${t.calls}</td><td>${t.ok}</td><td>${t.partial}</td><td>${t.errors}</td><td>${ms(t.p95)}</td></tr>`).join("")}</tbody></table></div>`,
    true,
  );
}
export { monHead, monBody, showTrace, allTools };
