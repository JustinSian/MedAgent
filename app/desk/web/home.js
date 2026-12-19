import { ic, esc, roles, modal, dt, pill } from "./common.js";
function tasks(s) {
  return s.items
    .filter((x) => x.state === (s.role === "pharmacist" ? "pending" : "returned"))
    .sort(
      (a, b) => Number(b.level === "blocker") - Number(a.level === "blocker") || b.updated - a.updated,
    );
}
function taskRows(s, limit = 4) {
  const items = tasks(s);
  return (
    items
      .slice(0, limit)
      .map((x) => {
        const title = x.drug || "药品信息待复核";
        return `<button class="hub-row" data-a="select" data-v="${x.num}"><span>RX-${x.num}</span><span>${esc(title)}${x.drug_count > 1 ? " 等" : ""}</span>${pill(s.role === "pharmacist" ? x.level : x.state)}<small>${dt(x.updated, true)}</small>${ic("right", 15)}</button>`;
      })
      .join("") ||
    `<div class="hub-none">${ic("check", 20)}<strong>目前没有${s.role === "pharmacist" ? "待复核" : "待补充"}的处方</strong><p>${s.role === "pharmacist" ? "有新的提交时，可刷新工作台查看。" : "新建一张合成处方，提交后可跟进复核进度。"}</p></div>`
  );
}
function inbox(s) {
  const role = s.role === "pharmacist",
    list = tasks(s);
  modal(
    (role ? "待复核" : "待补充") + ` · ${list.length} 张`,
    `<div class="hub-short">${taskRows(s, 6)}</div><div class="end"><button class="ghost" data-a="close">关闭</button>${list.length ? `<button class="primary" data-a="bucket" data-v="${role ? "pending" : "returned"}">查看全部</button>` : ""}</div>`,
    true,
  );
}
function home(s) {
  const ph = s.role === "pharmacist",
    list = tasks(s);
  const pending = s.items.filter((r) => r.state === "pending").length,
    returned = s.items.filter((r) => r.state === "returned").length;
  const counts = [
    ["pending", "待复核", pending],
    ["returned", "待补充", returned],
    ["done", "已处理", s.items.length - pending - returned],
  ];
  const ready = ph && list.length;
  const issue = list.filter((r) => r.level === "blocker").length;
  const summary = ph
    ? list.length
      ? `有 ${pending} 张处方待复核${issue ? `，其中 ${issue} 张有重点风险提示` : ""}。`
      : "当前没有待复核处方。"
    : returned
      ? `有 ${returned} 张处方需要补充资料。`
      : "可以新建处方，或跟进已提交的复核进度。";
  const guide = ph
    ? ["查看预审提示", "定位说明书原文", "使用审方助手", "记录复核意见"]
    : ["选择合成示例", "核对录入信息", "提交预审", "跟进复核状态"];
  const links = [
    ["library", "book", "说明书库", "查询药品原文"],
    ["metrics", "graph", "质量看板", "查看工作量与风险"],
    ["log", "history", "操作记录", "追溯版本与处理"],
    ["help", "help", "帮助中心", "查阅岗位指南"],
  ];
  return `<div class="hub scroll"><div class="hub-frame">
   <div class="hub-welcome"><div><h1>${ph ? "药师" : "店员"}工作台</h1><p>${summary}</p></div><div class="row">
    <button class="ghost" data-a="refresh" aria-label="刷新待办">${ic("refresh", 16)}刷新</button>
    ${ready ? `<button class="primary" data-a="select" data-v="${list[0].num}">开始复核 ${ic("arrow", 16)}</button>` : ph ? `<button class="primary" data-a="page" data-v="library">${ic("book")}查询说明书</button>` : `<button data-a="new" class="primary">${ic("plus")}新建处方</button>`}
   </div></div>
   <div class="hub-grid"><section class="hub-tasks surface">
    <div class="pt-between"><h2>我的待办</h2><small>更新于 ${dt(s.time)}</small></div>
    <div class="hub-counts">${counts.map(([id, t, n]) => `<button data-a="bucket" data-v="${id}"><span>${t}${ic("right", 14)}</span><strong>${n}</strong></button>`).join("")}</div>
    <div class="pt-between hub-listtitle"><h3>${ph ? "待复核处方" : "退回待补充"}</h3>${list.length ? `<button class="text" data-a="bucket" data-v="${ph ? "pending" : "returned"}">全部 ${list.length} 张 ${ic("right", 14)}</button>` : ""}</div>
    ${taskRows(s)}</section>
    <aside class="hub-guide surface"><div class="hub-guideicon">${ic("book", 24)}</div><h2>${ph ? "第一次复核处方？" : "第一次提交处方？"}</h2>
    <p>${ph ? "跟随向导，逐步了解一张处方的复核过程。" : "跟随向导，用合成示例体验录入和提交。"}</p>
    <ol>${guide.map((t) => `<li>${t}</li>`).join("")}</ol>
    ${ph && !list.length ? '<button class="primary" data-a="page" data-v="flow">查看协作演示</button>' : `<button class="primary" data-a="tour">${ic("play", 18)}跟随向导</button>`}
    </aside></div>
   <section class="hub-links"><h2>常用入口</h2><div>${links.map(([page, k, t, desc]) => `<button class="surface" data-a="page" data-v="${page}">${ic(k, 21)}<div><strong>${t}</strong><small>${desc}</small></div>${ic("right", 16)}</button>`).join("")}</div></section>
   <div class="hub-foot"><span>${ic("shield", 15)} ${s.demo ? "演示空间" : "内部演练"}仅限合成数据，复核意见由药师确认。</span><button data-a="info" data-v="data">数据说明</button><button data-a="page" data-v="site">返回官网</button></div>
   </div></div>`;
}
function profile(s) {
  const other = s.role === "pharmacist" ? "clerk" : "pharmacist";
  modal(
    `${s.demo ? "演示" : "内部"}${roles[s.role]}`,
    `<p>${s.demo ? "当前浏览器内的两个演示岗位共享工作记录。退出登录后将无法再访问这个演示空间。" : "当前账号使用内部演练空间。请使用合成数据。"}</p>
    <div class="pt-account">${s.demo ? `<button data-a="switch-home" data-v="${other}">${ic("refresh")}切换至${roles[other]}${ic("right", 15)}</button>` : ""}
    <button data-a="page" data-v="site">${ic("home")}返回官网${ic("right", 15)}</button>
    <button data-a="info" data-v="data">${ic("shield")}数据说明${ic("right", 15)}</button>
    <button data-a="logout" class="pt-exit">${ic("exit")}退出登录${ic("right", 15)}</button></div>`,
  );
}
const tourSteps = [
  ["risk", "detail", ".analysis", "查看预审提示", "对照处方明细，查看已命中的规则和资料缺口。"],
  [
    "refs",
    "detail",
    ".analysis",
    "定位说明书原文",
    "展开参考依据，点击“定位章节”核对上下文，关闭后可继续。",
  ],
  [
    "refs",
    "chat",
    ".assistant",
    "使用审方助手",
    "试试“综合查证”，查看核对步骤和草稿。助手不会代替你提交意见。",
  ],
  [
    "risk",
    "detail",
    ".bottom",
    "记录复核意见",
    "查看下方可用操作。向导结束后可自行选择，当前不会提交任何意见。",
  ],
];
function guided(s) {
  const i = s.tour;
  if (i == null) return "";
  const [, , , t, tip] = tourSteps[i];
  const desc =
    i === 1 && !s.current?.report.evidence.length
      ? "本次没有匹配的说明书摘录。请核对药名和剂型，并保留资料缺口。"
      : tip;
  return `<section class="hub-walk" aria-label="复核向导"><div><b>${i + 1} / 4</b><strong>${t}</strong><span>${desc}</span></div><div class="row">
     ${i ? `<button data-a="walk" data-v="${i - 1}" class="text">上一步</button>` : ""}
     <button data-a="walk" data-v="${i + 1}" class="primary sm">${i === 3 ? "完成向导" : "下一步"}</button><button data-a="walk" data-v="4" class="icon" aria-label="退出向导">${ic("close", 18)}</button></div></section>`;
}
function clerkGuide() {
  modal(
    "店员录入向导",
    `<div class="pt-instructions">
    <p><b>1. 选择合成示例</b>下面将为你填入一张常规演示处方，你也可以更换示例。</p>
    <p><b>2. 核对录入信息</b>确认过敏史、药品完整通用名和剂型。每种药品单独一行。</p>
    <p><b>3. 提交预审</b>核对后点击“提交预审”。提交会生成一张演示处方。</p>
    <p><b>4. 跟进复核状态</b>回到工作台查看待补充队列，收到退回意见后修改原记录。</p>
    </div><div class="end"><button class="ghost" data-a="close">暂不录入</button><button class="primary" data-a="sample" data-v="3">填入合成示例</button></div>`,
  );
}
export { home, tasks, inbox, profile, clerkGuide, tourSteps, guided };
