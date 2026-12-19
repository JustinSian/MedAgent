import { resetModel, chooseModel, useModel, confirmRemote } from "./models.js";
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
  uid,
  api,
  toast,
  blank,
  modal,
} from "./common.js";
import { openReader as showReader } from "./reader.js";
import { presetSelect, lockIntake } from "./presets.js";
import {
  publicHeader,
  landing,
  loginScreen,
  helpScreen,
  faqs,
  info,
  example,
  feature,
} from "./portal.js";
import { home, tasks, inbox, profile, clerkGuide, tourSteps, guided } from "./home.js";
import { monHead, monBody, showTrace, allTools } from "./monitor.js";
import { header, filtered, tickets, pane, desk, assistant } from "./views.js";
const s = {
  num: null,
  page: "site",
  tab: "pending",
  find: "",
  pane: "risk",
  mobile: "list",
  offset: 0,
  term: "",
  items: [],
  logs: [],
};
let busy = false,
  sequence = 0,
  searchTimer;
const close = () => $("#modal").close();
const openReader = (id, anchor = 0) => showReader(id, anchor, s.presets);
function bindPrompts() {
  if (s.presets && $("#ask textarea"))
    presetSelect($("#ask textarea"), s.presets.questions, "选择预设问题");
}
function revealTurn() {
  const chat = $("#chat"),
    turn = chat?.querySelector(".userMsg:nth-last-child(2)");
  if (chat && turn)
    chat.scrollTop += turn.getBoundingClientRect().top - chat.getBoundingClientRect().top - 8;
}
function render() {
  document.body.className = document.body.classList.contains("busy") ? "busy workspace" : "workspace";
  document.title =
    {
      home: "工作台",
      desk: "处方复核",
      library: "说明书库",
      log: "操作记录",
      metrics: s.monitor ? "Agent 运行" : "质量看板",
    }[s.page] + " · MedAgent";
  $("#main").className = s.tour != null ? "guided-view" : "";
  header(s);
  if (s.page === "desk") {
    $("#main").innerHTML = guided(s) + `<div class="desk-shell">${desk(s)}</div>`;
    bindPrompts();
    if (s.tour != null) {
      const spot = $(tourSteps[s.tour][2]);
      spot?.classList.add("walk-focus");
      if (s.tour < 2 && spot)
        spot.parentElement.scrollTop +=
          spot.getBoundingClientRect().top - spot.parentElement.getBoundingClientRect().top - 9;
    }
    if (s.current?.qa.length) revealTurn();
  } else if (s.page === "home") $("#main").innerHTML = home(s);
  else if (s.page === "metrics") metrics();
  else if (s.page === "log") logs();
  else if (s.page === "library") library();
}
function checkRole(form) {
  return `<div class="formgrid"><label>年龄（岁）<input name="age" type="number" min="1" max="120" required value="${esc(form.age)}"></label><label>性别<select name="sex">${["未知", "男", "女"].map((v) => `<option ${form.sex === v ? "selected" : ""}>${v}</option>`).join("")}</select></label></div>
 <label>就诊背景<input name="note" maxlength="180" value="${esc(form.note)}" placeholder="就诊原因、相关病史或其他背景"></label>
 <label>过敏史<input name="allergy" maxlength="60" value="${esc(form.allergy)}" placeholder="自述无 / 未提供 / 需核实的过敏记录"></label>
 <label>处方原文<textarea name="text" required minlength="2" maxlength="900" rows="5" placeholder="药品完整通用名、单次剂量、每日频次、天数">${esc(form.text)}</textarea></label><p class="hint">一行一种药，最多 8 行。仅用于合成处方，请勿录入真实患者信息。</p>`;
}
function intake(revise = false, form = null) {
  if (s.role !== "clerk") {
    modal(
      "新建处方预审",
      `<p>本流程由店员录入处方，药师独立复核。演示空间允许你切换岗位，体验双方操作。</p><div class="end"><button data-a="start" class="primary">以店员身份录入</button></div>`,
    );
    return;
  }
  const c = s.current;
  if (s.presets) form = revise ? c.revision_example : form || s.examples[3];
  modal(
    revise ? "补充资料并重新预审" : "新建处方预审",
    `<form id="intake" data-v="${revise ? "revise" : "new"}">
 ${revise ? `<p class="note">上次退回原因　${esc(c.reason)}</p>` : `<div class="samples">填入示例 ${["联合用药", "资料缺失", "常规处方"].map((t, i) => `<button type="button" data-a="sample" data-v="${[0, 5, 3][i]}">${t}</button>`).join("")}</div>`}
 ${checkRole(form || (revise ? c.form : {}))}<div class="end"><button type="button" data-a="close" class="ghost">取消</button><button class="primary">提交预审</button></div></form>`,
  );
  if (s.presets) lockIntake($("#intake"));
}
function decision(v) {
  const c = s.current;
  const tip = {
    return: s.showcase
      ? "请选择退回原因。店员补充后会重新运行预审。"
      : "请写明缺失或需要更正的资料。店员补充后会重新运行预审。",
    refer: "记录已转交医师或上级药师核实的情况。系统只记录转交，不会联系外部人员。",
    archive: "记录本次复核意见并结束流程。此操作不代表同意调配。",
  }[v];
  modal(
    `${actions[v]} · RX-${c.num}`,
    `<form id="decision" data-v="${v}"><p>${tip}</p><label>处理意见<textarea name="reason" rows="5" required minlength="3" maxlength="300" placeholder="请填写实际核对情况（至少 3 个字）"></textarea></label><div class="end"><button type="button" class="ghost" data-a="close">取消</button><button class="primary">确认${actions[v]}</button></div></form>`,
  );
  if (s.presets) presetSelect($("#decision textarea"), s.presets.reasons[v], "请选择演示处理意见");
}
async function refresh(num = s.num, auto = true) {
  if (s.role !== "pharmacist") s.monitor = false;
  if (s.page === "metrics" && s.monitor) {
    s.items = (await api("overview")).items;
    s.current = null;
    s.stats = await api(`agent/metrics?kind=${s.monKind || "all"}&hours=${s.monHours || 24}`);
    render();
    return;
  }
  const board = await api(["home", "library"].includes(s.page) ? "overview" : "board");
  s.logs = [];
  Object.assign(s, board, { time: Date.now() });
  if (s.page !== "desk") {
    s.current = null;
    render();
    return;
  }
  if (num && !s.items.some((r) => r.num === num)) {
    num = null;
    toast("这张处方在当前空间不可用，已返回队列。");
    path("desk", true);
  }
  if (num && auto) {
    const row = s.items.find((r) => r.num === num);
    if (row) s.tab = ["pending", "returned"].includes(row.state) ? row.state : "done";
  }
  s.num = num || filtered(s)[0]?.num || null;
  s.current = s.num ? await api("cases/" + s.num) : null;
  if (!s.current) s.mobile = "list";
  render();
}
async function login(role, password = "", destination = "home") {
  await api("session", { role, password });
  Object.assign(s, await api("session"));
  resetModel(s);
  if (!s.role) throw Error("登录状态未保存。请检查浏览器 Cookie 和站点的 HTTPS 设置。");
  close();
  s.tour = null;
  if (destination === "stay") return refresh();
  s.num = null;
  s.tab = "pending";
  s.find = "";
  s.pane = "risk";
  s.mobile = "list";
  return navigate(destination, true);
}
const publicRoutes = ["site", "features", "flow", "faq", "help", "login"];
const workspaceRoutes = ["home", "desk", "library", "log", "agent", "metrics"];
const deepLabel = /^label\/(\d{1,10})(?:\/(\d{1,10}))?$/;
const deepCase = /^desk\/(\d{1,10})(?:\/(history))?$/;
const activeRoute = () => location.hash.slice(1) || "site";
function path(to, replace = false) {
  const url = location.pathname + location.search + (to === "site" ? "" : "#" + to);
  if (activeRoute() === to && !replace) return;
  history[replace ? "replaceState" : "pushState"](null, "", url);
}
function publicView(page) {
  const prev = s.page;
  const sameLanding = document.body.classList.contains("pt-site") && !["help", "login"].includes(page);
  s.page = page;
  s.tour = null;
  document.title = { login: "登录工作台", help: "帮助中心" }[page]
    ? `${page === "login" ? "登录工作台" : "帮助中心"} · MedAgent`
    : "MedAgent · 药店处方预审与协作平台";
  document.body.classList.remove("workspace", "pt-site", "pt-auth", "pt-guide");
  document.body.classList.add(
    "public-view",
    page === "login" ? "pt-auth" : page === "help" ? "pt-guide" : "pt-site",
  );
  $("#header").innerHTML = publicHeader(s, page);
  $("#main").className = "pt-main";
  if (!sameLanding)
    $("#main").innerHTML =
      page === "login" ? loginScreen(s) : page === "help" ? helpScreen(s) : landing(s);
  const target = ["features", "flow", "faq"].includes(page) ? $("#" + page) : null;
  if (target) target.scrollIntoView({ block: "start" });
  else window.scrollTo(0, 0);
  if (!sameLanding && prev !== page) $("#main").focus({ preventScroll: true });
}
async function navigate(to, replace = false, options = {}) {
  const label = to.match(deepLabel),
    rx = to.match(deepCase);
  if (!publicRoutes.includes(to) && !workspaceRoutes.includes(to) && !label && !rx) to = "site";
  close();
  clearTimeout(searchTimer);
  sequence++;
  if (!s.role && !publicRoutes.includes(to)) {
    s.afterLogin = to;
    to = "login";
  } else if (to === "login" && s.role) to = "home";
  else if (to !== "login") s.afterLogin = null;
  path(to, replace);
  if (publicRoutes.includes(to)) return publicView(to);
  window.scrollTo(0, 0);
  s.page = label ? "library" : rx ? "desk" : to === "agent" ? "metrics" : to;
  s.monitor = to === "agent" && s.role === "pharmacist";
  if (to === "agent" && !s.monitor) {
    path("metrics", true);
    toast("Agent 运行记录仅药师可查看。");
  }
  s.tour = options.tour ?? null;
  if (s.page === "desk") {
    s.find = "";
    s.pane = rx?.[2] || "risk";
    s.tab = options.tab || "pending";
    s.mobile = rx ? "detail" : "list";
    if (s.tour != null) [s.pane, s.mobile] = tourSteps[s.tour];
    await refresh(rx ? Number(rx[1]) : null, !!rx);
  } else await refresh();
  $("#main").focus({ preventScroll: true });
  if (label) await openReader(+label[1], Number(label[2]) || 0);
}
async function start() {
  Object.assign(s, await api("session"));
  resetModel(s);
  await navigate(activeRoute(), true);
}
function metrics() {
  if (s.monitor) {
    $("#main").innerHTML = monBody(s);
    return;
  }
  const all = s.items,
    pending = all.filter((r) => r.state === "pending"),
    stats = all.map((r) => r.ms).sort((a, b) => a - b);
  const cards = [
    ["处方总数", all.length],
    ["待药师复核", pending.length],
    ["资料有缺口", all.filter((r) => r.gaps > 0).length],
    [
      "预审耗时 P95",
      stats.length ? Math.round(stats[Math.ceil(stats.length * 0.95) - 1]) + " ms" : "—",
    ],
  ];
  const counts = {};
  all.forEach((r) => new Set(r.codes).forEach((code) => (counts[code] = (counts[code] || 0) + 1)));
  const bars = (entries) =>
    entries
      .map(
        ([k, v]) =>
          `<div class="bar"><span>${esc(k)}</span><progress max="${all.length || 1}" value="${v}"></progress><b>${v}</b></div>`,
      )
      .join("") || blank("暂无数据");
  $("#main").innerHTML = `<section class="page scroll">${monHead(s)}
 <p class="hint">当前空间 · 每张处方只统计最新版本，含 ${all.filter((x) => x.sample).length} 张示例。耗时仅统计服务端预审，不包含等待人工处理。</p>
 <div class="statistics surface">${cards.map(([t, v]) => `<div>${t}<strong>${v}</strong></div>`).join("")}</div>
 <div class="columns"><article class="surface"><h2>风险分布</h2>${bars(Object.entries(levels).map(([k, t]) => [t, all.filter((i) => i.level === k).length]))}</article>
 <article class="surface"><h2>命中规则的处方数</h2>${bars(
   Object.entries(counts)
     .sort((a, b) => b[1] - a[1])
     .slice(0, 8),
 )}</article></div><p class="hint">该页展示工作量与工具运行情况，不能据此推断临床准确性。</p></section>`;
}
function logs() {
  $("#main").innerHTML =
    `<section class="page scroll"><div class="between"><h1>操作记录</h1><button class="ghost" data-a="refresh">${ic("refresh")} 刷新</button></div><p class="hint">按时间倒序显示最近 200 条操作。选择处方号查看处理经过。</p>
 <div class="surface wrap"><table><thead><tr><th>操作时间</th><th>处方</th><th>角色</th><th>动作</th><th>摘要</th></tr></thead><tbody>
 ${s.logs.map((l) => `<tr><td>${dt(l.ts, true)}</td><td><button class="text" data-a="openlog" data-v="${l.num}">RX-${l.num}</button></td><td>${roles[l.actor]}</td><td>${actions[l.action]}</td><td>${esc(l.tool ? tools[l.tool] + " · " + l.note : l.note || "v" + l.version)}</td></tr>`).join("")}</tbody></table></div></section>`;
}
function library() {
  $("#main").innerHTML =
    `<section class="page scroll"><h1>说明书库</h1><p class="hint">以下均为自编教学章节，仅演示查证流程，不提供真实说明书或用药意见。</p>
 <div class="search surface">${ic("search")}<input id="lookup" value="${esc(s.term)}" maxlength="50" placeholder="输入药品通用名，例如华法林" aria-label="检索说明书"></div><div id="results"></div></section>`;
  if (s.presets) {
    presetSelect($("#lookup"), s.presets.drugs, "全部演示药品").value = s.term;
    $(".page .hint").textContent = "限定演示仅提供自编教学章节，不提供真实说明书。";
  }
  listDrugs().catch((e) => toast(e.message));
}
async function listDrugs() {
  const current = ++sequence;
  const a = await api(`labels?q=${encodeURIComponent(s.term)}&offset=${s.offset}`);
  if (current !== sequence || !$("#results")) return;
  $("#results").innerHTML =
    `<div class="between pagination"><small>共 ${a.total} 项　${a.total ? s.offset + 1 : 0} – ${s.offset + a.rows.length}</small><div class="row"><button class="ghost sm" data-a="prev" ${!s.offset ? "disabled" : ""}>上一页</button><button class="ghost sm" data-a="next" ${s.offset + 30 >= a.total ? "disabled" : ""}>下一页</button></div></div>
 <div class="surface drugs">${a.rows.map((x) => `<button data-a="label" data-v="${x.id}"><strong>${esc(x.name)}</strong><small>${esc(x.maker || "厂家信息待核实")}</small>${ic("right")}</button>`).join("") || blank("没有匹配的通用名")}</div>`;
}
async function ask(q) {
  if (!q.trim()) return;
  if (s.activeModel.remote && s.confirmedModel !== s.activeModel.id) {
    confirmRemote(s.activeModel, true);
    $("#modal [data-a=accept-model]").dataset.question = q;
    return;
  }
  let c = s.current;
  const chat = $("#chat");
  chat.insertAdjacentHTML(
    "beforeend",
    `<div class="userMsg pendingMsg">${esc(q)}</div><p class="hint pendingMsg">正在核对处方资料…</p>`,
  );
  chat.scrollTop = chat.scrollHeight;
  const waiting = window.setTimeout(() => {
    const node = chat.querySelector("p.pendingMsg");
    if (node) node.textContent = "仍在查证，模型首次加载可能需要十几秒…";
  }, 3000);
  try {
    await api(`cases/${c.num}/ask`, {
      request_id: uid(),
      version: c.version,
      question: q,
      model_id: s.activeModel.id,
    });
    s.current = await api("cases/" + c.num);
    if (c.version !== s.current.version) {
      await refresh(c.num);
      toast("处方已由另一位用户更新，请重新核对。");
      return;
    }
    $(".assistant").outerHTML = assistant(s);
    bindPrompts();
    if (s.tour === 2) $(".assistant").classList.add("walk-focus");
    revealTurn();
    $("#ask :is(textarea,select)")?.focus({ preventScroll: true });
  } finally {
    clearTimeout(waiting);
    document.querySelectorAll(".pendingMsg").forEach((el) => el.remove());
  }
}
async function command(a, v) {
  const c = s.current;
  if (a === "models") return chooseModel(s);
  if (a === "use-model") return useModel(s, v, false);
  if (a === "accept-model") {
    const q = $("#modal [data-a=accept-model]").dataset.question;
    useModel(s, v, true);
    if (q) return ask(q);
    return;
  }
  if (a === "close") return close();
  if (a === "menu") {
    const open = $("#public-menu").classList.toggle("pt-shown");
    $(".pt-hamburger").setAttribute("aria-expanded", String(open));
    $(".pt-hamburger").setAttribute("aria-label", open ? "收起导航" : "展开导航");
    return;
  }
  if (a === "stage") {
    document
      .querySelectorAll(".pt-steps button")
      .forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === v)));
    const next = document.activeElement?.closest("#example");
    $("#example").innerHTML = example(+v);
    if (next) $("#example button").focus({ preventScroll: true });
    if (innerWidth <= 760 && !next) $("#example").scrollIntoView({ block: "nearest" });
    return;
  }
  if (a === "feature") return feature(+v, s);
  if (a === "info") return info(v, s);
  if (a === "help") return navigate("help");
  if (a === "role") return profile(s);
  if (a === "inbox") return inbox({ ...s, ...(await api("overview")) });
  if (a === "logout") {
    await api("logout", {});
    close();
    path("site", true);
    location.reload();
    return;
  }
  if (a === "switch-home") return login(v, "", "home");
  if (a === "switch") return login(v, "", "stay");
  if (a === "start") {
    await login("clerk", "", "stay");
    return intake();
  }
  if (a === "tour") {
    if (s.role === "clerk") return clerkGuide();
    const row = tasks(s)[0];
    if (row) return navigate("desk/" + row.num, false, { tour: 0 });
    return navigate("flow");
  }
  if (a === "walk") {
    s.tour = +v < tourSteps.length ? +v : null;
    if (s.tour != null) [s.pane, s.mobile] = tourSteps[s.tour];
    render();
    return;
  }
  if (a === "bucket") return navigate("desk", false, { tab: v });
  if (a === "retry") return start();
  if (a === "refresh") {
    await refresh();
    toast("数据已更新");
    return;
  }
  if (a === "page") return navigate(v);
  if (a === "filter") return navigate("desk", false, { tab: v });
  if (a === "select" || a === "openlog")
    return navigate("desk/" + v + (a === "openlog" ? "/history" : ""));
  if (a === "mobile") {
    s.mobile = c ? v : "list";
    $(".desk").className = "desk " + s.mobile;
    return;
  }
  if (a === "pane") {
    s.pane = v;
    s.mobile = "detail";
    $(".desk").className = "desk detail";
    $(".analysis").outerHTML = pane(s);
    if (s.tour != null && s.tour < 2) $(".analysis").classList.add("walk-focus");
    $(".analysis").scrollIntoView({ block: "nearest" });
    return;
  }
  if (a === "original")
    return modal(
      "处方原文 · RX-" + c.num,
      `<p class="raw">${esc(c.form.text)}</p><p class="hint">明细中的数值由系统换算，请按原文核对。</p>`,
    );
  if (a === "evidence") {
    const h = c.report.evidence.find((x) => x.id === +v);
    return openReader(h.drug_id, h.id);
  }
  if (a === "label" || a === "read") return openReader(...v.split("/").map(Number));
  if (a === "next" || a === "prev") {
    s.offset += a === "next" ? 30 : -30;
    await listDrugs();
    $(".page").scrollTop = 0;
    return;
  }
  if (a === "export") {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify({ notice: "合成数据，仅供演示，不构成调配许可", ...c }, null, 2)], {
        type: "application/json",
      }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "RX-" + c.num + "-v" + c.version + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    return;
  }
  if (a === "copy") {
    const draft = c.qa.find((x) => x.id === v);
    await navigator.clipboard.writeText(
      draft.answer.slice(Math.max(0, draft.answer.indexOf("沟通草稿（未发送）"))),
    );
    toast("草稿已复制");
    return;
  }
  if (a === "ask") return ask(v);
  if (a === "dashboard") return navigate(v === "runs" ? "agent" : "metrics");
  if (a === "runtrace") return showTrace(s, v);
  if (a === "alltools") return allTools(s);
  if (a === "new" || a === "revise" || a === "sample")
    return intake(a === "revise", a === "sample" ? s.examples[+v] : null);
  if (a === "decision") return decision(v);
}
async function submit(form) {
  const data = Object.fromEntries(new FormData(form));
  if (form.id === "login") return login(data.role, data.password, s.afterLogin || "home");
  if (form.id === "ask") return ask($("#ask :is(textarea,select)").value);
  if (!["intake", "decision"].includes(form.id)) return;
  const c = s.current,
    revise = form.dataset.v === "revise";
  let url = "cases",
    payload = {};
  if (form.id === "intake") {
    data.age = Number(data.age);
    payload.form = data;
    if (revise) {
      url += `/${c.num}/revise`;
      payload.version = c.version;
    }
  } else {
    url += `/${c.num}/decision`;
    payload = { version: c.version, action: form.dataset.v, reason: data.reason };
  }
  const content = JSON.stringify(payload);
  if (form.dataset.content !== content) {
    form.dataset.content = content;
    form.dataset.key = uid();
  }
  const res = await api(url, { ...payload, request_id: form.dataset.key });
  close();
  s.find = "";
  s.pane = "risk";
  s.mobile = "detail";
  s.tour = null;
  s.page = "desk";
  path("desk/" + res.num);
  await refresh(res.num);
  toast("RX-" + res.num + " · " + states[res.state]);
}
async function run(task) {
  if (busy) return;
  busy = true;
  document.body.classList.add("busy");
  try {
    await task();
  } catch (e) {
    if (e.status === 409) {
      close();
      await refresh().catch(() => {});
    }
    if (e.status === 401 && !$("#login")) {
      location.reload();
      return;
    }
    const msg = e.message === "Failed to fetch" ? "服务未连接，请重试" : e.message;
    if ($("#modal").open) {
      $("#modal .err")?.remove();
      $(".dbody").insertAdjacentHTML("afterbegin", `<p class="err">${esc(msg)}</p>`);
      $(".dbody").scrollTop = 0;
    } else if ($("#login-error")) {
      $("#login-error").hidden = false;
      $("#login-error").textContent = msg;
    } else if ($("#main .loading")) {
      $("#main").innerHTML =
        '<div class="loading"><p>暂时无法连接服务。</p><button class="primary" data-a="retry">重新连接</button></div>';
    } else toast(msg);
  } finally {
    busy = false;
    document.body.classList.remove("busy");
    if (deferred) {
      const next = deferred;
      deferred = null;
      run(next);
    }
  }
}
document.addEventListener("click", (e) => {
  if ($(".pt-menu.pt-shown") && !e.target.closest(".pt-menu,.pt-hamburger")) command("menu");
  const detail = e.target.closest(".reply > details:not(.ref) > summary");
  if (detail)
    requestAnimationFrame(() => {
      if (detail.parentElement.open) detail.scrollIntoView({ block: "start" });
    });
  const b = e.target.closest("button[data-a]");
  if (b) run(() => command(b.dataset.a, b.dataset.v));
});
document.addEventListener("change", (e) => {
  if (e.target.id === "mon-kind" || e.target.id === "mon-hours") {
    s.monKind = $("#mon-kind").value;
    s.monHours = Number($("#mon-hours").value);
    run(() => refresh());
  }
});
document.addEventListener("submit", (e) => {
  e.preventDefault();
  run(() => submit(e.target));
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.target.matches("#ask textarea")) {
    e.preventDefault();
    run(() => ask(e.target.value));
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id === "help-find") $("#help-results").innerHTML = faqs(e.target.value);
  if (e.target.id === "find") {
    s.find = e.target.value;
    $("#tickets").innerHTML = tickets(s);
  }
  if (e.target.id === "lookup") {
    s.term = e.target.value;
    s.offset = 0;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => listDrugs().catch((e) => toast(e.message)), 180);
  }
});
function requestRoute(to, replace = false) {
  const route = () => navigate(to, replace);
  if (busy) deferred = route;
  else run(route);
}
window.addEventListener("hashchange", () => requestRoute(activeRoute(), true));
document.addEventListener("click", (e) => {
  const link = e.target.closest('a[href^="#"]');
  if (!link || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey)
    return;
  e.preventDefault();
  requestRoute(link.getAttribute("href").slice(1));
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $(".pt-menu.pt-shown")) {
    command("menu");
    $(".pt-hamburger").focus();
  }
});
let deferred = null;
run(start);
