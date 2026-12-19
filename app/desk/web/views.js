import { modelButton, modelHint } from "./models.js";
import {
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
  trace,
  retrieval,
} from "./common.js";
const nav = {
  home: ["home", "工作台"],
  desk: ["list", "处方复核"],
  library: ["book", "说明书库"],
  metrics: ["graph", "质量看板"],
  log: ["history", "操作记录"],
};
function header(s) {
  const todo = s.items.filter(
    (r) => r.state === (s.role === "pharmacist" ? "pending" : "returned"),
  ).length;
  $("#header").innerHTML =
    `<button data-a="page" data-v="site" class="brand" aria-label="返回 MedAgent 官网"><img src="/assets/mark.svg" alt="">MedAgent</button>
 <nav>${Object.entries(nav)
   .map(
     ([id, [k, t]]) =>
       `<button data-a="page" data-v="${id}" ${s.page === id ? 'aria-current="page"' : ""} class="${s.page === id ? "on" : ""}">${ic(k, 18)}${t}</button>`,
   )
   .join("")}</nav>
 <div class="headtools"><button class="env" data-a="help">${ic("flask", 15)}${s.showcase ? "限定演示" : s.demo ? "演示空间" : "内部演练"} · 合成数据</button>
 <button data-a="help" class="icon" aria-label="操作指南">${ic("help", 20)}</button>
 <button data-a="inbox" class="icon inbox-icon" aria-label="查看待办，${todo} 项">${ic("bell", 19)}${todo ? "<i></i>" : ""}</button>
 <button data-a="role" class="profile"><b>${s.role === "pharmacist" ? "药" : "店"}</b>${s.demo ? "演示" : ""}${roles[s.role]} ${ic("down", 14)}</button></div>`;
}
const matches = (row, tab) =>
  tab === "done" ? ["referred", "archived"].includes(row.state) : row.state === tab;
function queue(s) {
  return `<aside class="queue surface">
 <div class="between"><h2>处方队列</h2><div class="row"><button class="icon" aria-label="刷新" data-a="refresh">${ic("refresh", 16)}</button>${s.demo || s.role === "clerk" ? `<button class="primary sm" data-a="new">${ic("plus", 15)}新建</button>` : ""}</div></div>
 <div class="search">${ic("search")}<input id="find" value="${esc(s.find)}" autocomplete="off" placeholder="搜索处方号或药品" aria-label="搜索处方号或药品"></div>
 <div class="tabs filters">${[
   ["pending", "待复核"],
   ["returned", "待补充"],
   ["done", "已处理"],
 ]
   .map(
     ([id, t]) =>
       `<button class="${s.tab === id ? "on" : ""}" data-a="filter" data-v="${id}">${t} <b>${s.items.filter((r) => matches(r, id)).length}</b></button>`,
   )
   .join("")}</div>
 <div class="scroll" id="tickets">${tickets(s)}</div>
 <div class="qbottom"><i class="live"></i>上次同步 ${dt(s.time)}<small>${s.items.length} 张处方</small></div></aside>`;
}
function filtered(s) {
  return s.items.filter(
    (x) =>
      matches(x, s.tab) &&
      `RX-${x.num} ${x.form.text}`.toLowerCase().includes(s.find.trim().toLowerCase()),
  );
}
function tickets(s) {
  return (
    filtered(s)
      .map((x) => {
        const lines = x.form.text.split("\n"),
          drug = lines[0].split(/[\s\d，,]/)[0] || lines[0];
        return `<button data-a="select" data-v="${x.num}" class="ticket ${x.num === s.num ? "chosen" : ""}">
 <div class="between"><strong>RX-${x.num}</strong>${pill(s.tab === "done" ? x.state : x.level)}</div>
 <div class="subject">${esc(drug)}${lines.length > 1 ? " 等 " + lines.length + " 种药品" : ""}</div>
 <div class="between"><small>${esc(x.form.sex)} · ${x.form.age} 岁</small><small>${dt(x.updated, new Date(x.updated).toDateString() !== new Date().toDateString())}</small></div></button>`;
      })
      .join("") || blank(s.find ? "没有匹配的处方" : "此队列暂无处方")
  );
}
function record(c) {
  const f = c.form,
    r = c.report;
  return `<section class="paper surface">
 <div class="paperTop between"><div class="row"><span class="rx">℞</span><h1>RX-${c.num}</h1>${pill(c.state)}</div>
 <button class="plain" data-a="export" title="导出本次演示记录">${ic("download", 16)}导出</button></div>
 <div class="subline">门店提交于 ${dt(c.created, true)}<span>版本 ${c.version}</span>${c.sample ? "<span>示例处方</span>" : ""}</div>
 <div class="patient"><div>患者<strong>${esc(f.sex)}，${f.age} 岁</strong></div><div>过敏史<strong>${esc(f.allergy || "未提供")}</strong></div><div>就诊背景<strong>${esc(f.note || "未提供")}</strong></div></div>
 <div class="between"><h3>处方明细 <small>${r.rows.length} 项</small></h3><button class="text" data-a="original">${ic("file", 15)}查看原文</button></div>
 <div class="wrap"><table class="meds"><thead><tr><th>药品名称</th><th>单次剂量</th><th>频次</th><th>疗程</th></tr></thead>
 <tbody>${r.rows.map((v, i) => `<tr><td><div class="drug"><span>${ic("pill", 17)}</span>${esc(v.name || "待核对 #" + (i + 1))}</div></td><td>${v.dose ? v.dose + " mg" : "待核对"}</td><td>${v.freq ? "每日 " + v.freq + " 次" : "待核对"}</td><td>${v.days ? v.days + " 天" : "待核对"}</td></tr>`).join("")}</tbody></table></div>
 ${c.reason ? `<p class="note">${states[c.state]} · ${esc(c.reason)}</p>` : ""}</section>`;
}
const group = (code) =>
  ({
    INTER: "药物相互作用",
    DUP: "重复用药",
    DOSE: "剂量核对",
    ABX: "抗菌药管理",
    INS: "医保提示",
    PILOT: "职业用药",
    FREQ: "用药频次",
    AGE: "年龄限制",
    RENAL: "肾功能相关",
  })[code.split("-")[1]] || "处方核查";
function findings(r) {
  return `<div class="checks">${r.findings.map((t) => `<article class="issue ${t.level}"><div class="row">${ic(t.level === "info" ? "file" : "alert", 18)}<strong>${group(t.code)}</strong><code>${esc(t.code)}</code><small>${t.kind === "admin" ? "管理提示" : t.level === "blocker" ? "重点风险" : t.level === "warning" ? "需核实" : "一般提示"}</small></div><p>${esc(t.message)}</p><footer>内部规则 · ${esc(t.basis || "来源待核实")}</footer></article>`).join("")}
 ${r.gaps.length ? `<article class="issue warning"><div class="row">${ic("alert")}<strong>待核对资料</strong></div>${r.gaps.map((g) => `<p>${esc(g)}</p>`).join("")}</article>` : ""}
 ${!r.findings.length && !r.gaps.length ? `<article class="issue ok"><strong>${ic("shield")} 未发现已配置的风险信号</strong><p>当前规则覆盖有限，请逐项核对原处方。</p></article>` : ""}
 </div>`;
}
function pane(s) {
  const c = s.current,
    r = c.report;
  const tabs = [
    ["risk", "预审结果"],
    ["refs", "参考依据 " + r.evidence.length],
    ["trace", "执行轨迹"],
    ["history", "流转记录"],
  ];
  let content = "";
  if (s.pane === "risk") {
    content =
      findings(r) +
      `<div class="mention">${r.mentions?.length ? `<b>原文定位</b>　${esc(r.mentions[0].source)} · 药物相互作用<button data-a="evidence" data-v="${r.mentions[0].id}" class="text">#${r.mentions[0].id}</button><p>“${esc(r.mentions[0].excerpt)}…”</p><small>仅匹配到同方药名，未验证风险等级。</small>` : ""}</div><div class="between subtle"><span>${ic("book", 15)} 已检索 ${r.evidence.length} 段说明书摘录</span><button class="text" data-a="pane" data-v="refs">对照原文 ${ic("right", 14)}</button></div>`;
  } else if (s.pane === "refs") {
    content =
      `<p class="hint">自编教学资料仅演示查证流程，不可作为用药或调配依据。</p>` +
      (r.evidence.map((x, i) => ref(x, !i)).join("") || blank("未找到对应章节，请人工查证", "book"));
  } else if (s.pane === "trace") {
    content =
      trace(r) +
      `<small>规则版本 ${esc(r.version)}${c.sample ? " · 示例预审来自启动时计算" : ""}</small>`;
  } else
    content = c.events
      .map(
        (e) =>
          `<div class="event"><div class="between"><strong>${roles[e.actor]} · ${actions[e.action]}</strong><small>v${e.version} · ${dt(e.ts, true)}</small></div><p>${esc(e.note)}</p>${e.form ? `<details><summary>当时的处方与预审结果</summary><p>${esc(e.form.sex)}，${e.form.age} 岁 · ${esc(e.form.note)} · 过敏史 ${esc(e.form.allergy)}\n${esc(e.form.text)}\n${esc(e.summary)}</p><code>${esc(e.trace_id)}</code></details>` : ""}</div>`,
      )
      .join("");
  return `<section class="surface analysis"><div class="tabs">${tabs.map(([id, t]) => `<button data-a="pane" data-v="${id}" class="${s.pane === id ? "on" : ""}">${t}</button>`).join("")}</div>${content}</section>`;
}
function controls(s) {
  const c = s.current,
    r = c.report;
  if (c.state === "pending" && s.role === "pharmacist") {
    const ok = r.level === "normal" && !r.gaps.length;
    return `<button class="ghost" data-a="decision" data-v="return">${ic("return", 16)}退回补充</button>
 <button class="primary" data-a="decision" data-v="${ok ? "archive" : "refer"}">${ic(ok ? "check" : "arrow", 16)}${ok ? "复核归档" : "记录转交"}</button>`;
  }
  if (c.state === "returned" && s.role === "clerk")
    return '<button class="primary" data-a="revise">补充并重审</button>';
  if (["returned", "pending"].includes(c.state)) {
    const next = c.state === "pending" ? "pharmacist" : "clerk";
    return s.demo
      ? `<button class="primary" data-a="switch" data-v="${next}">切换至${roles[next]}处理 ${ic("arrow")}</button>`
      : `<span>等待${roles[next]}处理</span>`;
  }
  return `<span>${states[c.state]} · 已结束</span>`;
}
function center(s) {
  return `<section class="center"><div class="scroll">${record(s.current)}${pane(s)}</div>
 <div class="bottom"><small>${ic("shield", 15)} 仅辅助复核，不执行调配</small><div class="row">${controls(s)}</div></div></section>`;
}
function reply(x) {
  const list = x.plan.steps || [];
  const multi = x.parts?.length > 1 && x.parts.length === list.length;
  const content = multi
    ? `<div class="plan-path">${x.parts.map((part, i) => `<div class="plan-part ${list[i] === "draft" ? "is-draft" : ""}"><span>${esc(tools[list[i]])}</span><p>${esc(part.trim())}</p></div>`).join("")}</div>`
    : `<p>${esc(x.answer)}</p>`;
  const label = multi ? "综合查证" : tools[x.plan.tool];
  const note =
    x.mode === "fallback"
      ? `<small class="plan-fail">模型规划未完成，已使用本地规则。</small>`
      : x.retrieval?.degraded
        ? `<small class="plan-fail">向量服务暂不可用，已使用 BM25。</small>`
        : "";
  const plan = x.plan.proposed
    ? `<div class="plan-proposal">模型提议 · ${x.plan.proposed.map((t) => esc(tools[t])).join(" → ")}<br>实际执行 · ${list.map((t) => esc(tools[t])).join(" → ")}</div>`
    : "";
  const mode = x.mode === "model" ? "模型规划" : x.mode === "fallback" ? "模型降级" : "本地路由";
  const copy =
    x.plan.tool === "draft"
      ? `<button class="text" data-a="copy" data-v="${x.id}">${ic("copy", 14)}复制草稿</button>`
      : "";
  return `<div class="userMsg">${esc(x.question)}</div><div class="reply"><strong>${ic("spark", 15)} ${esc(label)}</strong>
    ${note}${content}${copy}
    ${x.refs.map((a) => ref(a, x.refs.length === 1 && x.plan.tool !== "draft")).join("")}
    <details><summary>${mode} · ${x.trace.length} 步 · ${Math.round(x.ms)} ms</summary>${x.planner ? `<small>规划模型　${esc(x.vendor)} / ${esc(x.planner)}</small>` : ""}${plan}${retrieval(x.retrieval)}${trace(x)}${x.usage?.total_tokens ? `<small>共 ${x.usage.total_tokens} tokens</small>` : ""}</details></div>`;
}
function assistant(s) {
  const c = s.current,
    r = c.report;
  const prompts = ["为什么触发提示？", "还缺哪些资料？", "起草沟通反馈"];
  const focus = r.evidence.filter((h) => !r.sections?.length || h.section === r.sections[0]);
  const title =
    r.level === "blocker" ? "请优先核对以下风险" : r.gaps.length ? "请先核对资料缺口" : "预审已完成";
  const check = r.findings.find((x) => x.level !== "info" && x.kind === "clinical") || r.findings[0];
  const info =
    r.level === "error"
      ? "请人工接管本次预审。"
      : check
        ? check.message
        : r.gaps[0] || "本次未命中重点风险规则。请结合原处方和药品说明书复核。";
  return `<section class="assistant surface">
 <div class="ahead between"><h2><span class="star">${ic("spark", 21)}</span>审方助手</h2>${modelButton(s)}</div>
 <div class="scroll chat" id="chat"><div class="brief"><div class="between"><strong>${title}</strong></div>
 <p>${esc(r.mentions?.length ? `${r.mentions[0].source}的相互作用章节提到${r.mentions[0].target}。请结合原处方核实联合使用的背景。` : info)}</p><button class="traceLink" data-a="pane" data-v="trace">${ic("trace", 15)} ${r.trace.length} 步预审 · ${Math.round(r.ms)} ms ${ic("right", 13)}</button></div>
 ${
   focus.length
     ? `<div class="refsHeading">${ic("book", 16)} 相关说明书</div>${focus
         .slice(0, 2)
         .map(
           (h) =>
             `<button class="clip" data-a="evidence" data-v="${h.id}"><b>${esc(h.name)} ${ic("external", 13)}</b><small>${esc(h.section)}</small><p>${esc(h.text)}</p></button>`,
         )
         .join("")}`
     : ""
 }
 ${c.qa.map(reply).join("")}</div>
 ${
   s.role === "pharmacist"
     ? `<div class="chatFoot"><div class="prompts"><button class="smart-plan" data-a="ask" data-v="先检查处方风险，再列出缺失资料，最后起草反馈" title="核对风险、缺失资料并起草反馈">${ic("spark", 13)}综合查证</button>${prompts.map((q) => `<button data-a="ask" data-v="${q}">${q}</button>`).join("")}</div>
 <form id="ask"><textarea maxlength="250" aria-label="向审方助手提问" required placeholder="就这张处方提问…"></textarea><div class="between"><small>${modelHint(s)}</small><button class="primary icon" aria-label="发送问题">${ic("send", 17)}</button></div></form></div>`
     : '<p class="hint clerkNote">店员可提交和补充资料。处方追问由药师操作。</p>'
 }</section>`;
}
function desk(s) {
  return `<div class="mobileBar"><button class="plain" data-a="mobile" data-v="list">${ic("back", 15)}队列</button><button class="plain" data-a="mobile" data-v="detail">处方详情</button><button class="text" data-a="mobile" data-v="chat">${ic("spark", 15)}助手</button></div>
 <div class="desk ${s.mobile}">${queue(s)}${s.current ? center(s) + assistant(s) : `<div class="placeholder surface">${blank("选择一张处方开始核对")}</div>`}</div>`;
}
export { header, queue, filtered, tickets, pane, desk, assistant, controls };
