import { ic, modal, blank } from "./common.js";
const brand = () =>
  `<a href="#site" class="pt-brand" aria-label="MedAgent 首页"><img src="/assets/mark-teal.svg" alt="">MedAgent</a>`;
const entrance = (s) => (s.role ? "返回工作台" : s.demo ? "登录工作台" : "内部登录");
function publicHeader(s, page) {
  const nav = [
    ["site", "首页"],
    ["features", "产品功能"],
    ["flow", "协作流程"],
    ["faq", "常见问题"],
  ];
  return `<div class="pt-frame pt-head">${brand()}
   <div id="public-menu" class="pt-menu" role="navigation" aria-label="网站导航">
     ${nav.map(([k, t]) => `<a href="#${k}" ${k === page ? 'aria-current="page"' : ""}>${t}</a>`).join("")}
     <a class="pt-help-mobile" href="#help">帮助中心</a>
   </div>
   <div class="pt-tools"><a class="pt-help" href="#help">${ic("help", 17)} 帮助中心</a>
    ${page === "login" ? `<a href="#site" class="pt-outline">${ic("back", 15)}返回首页</a>` : `<a class="pt-btn" href="#home">${entrance(s)}${ic("arrow", 16)}</a>`}
    <button class="pt-hamburger" data-a="menu" aria-controls="public-menu" aria-expanded="false" aria-label="展开导航">${ic("menu", 23)}</button></div></div>`;
}
const features = [
  [
    "approve",
    "处方预审",
    "核查处方中的风险，列出缺失的资料。",
    "收到的处方如何预审？",
    "店员录入合成处方，系统核对药名、剂型和剂量信息，并将风险提示和待补资料放在同一张处方下。药师可查看具体规则和参考出处。",
    "desk",
    "查看处方队列",
  ],
  [
    "book",
    "说明书查证",
    "按章节或描述查找依据，点击引文定位原句。",
    "一条提示的依据在哪里？",
    "打开一份说明书，试试“对照禁忌与注意事项”，点击引文回到对应原句。查不到时会显示资料缺口。请核实原始版本和厂家。",
    "library",
    "进入说明书库",
  ],
  [
    "team",
    "门店协作",
    "店员补充被退回的资料，药师对照前后版本。",
    "退回后如何接着处理？",
    "药师写明原因并退回，店员在待补充队列修改。再次提交时系统重新预审，旧版本和每次提交的处理意见保留在流转记录里。",
    "log",
    "查看操作记录",
  ],
  [
    "graph",
    "质量追踪",
    "查看复核进度与风险，追踪助手的执行耗时。",
    "怎样查看运行情况？",
    "处方概览统计当前空间的工作量和风险分布。药师可进一步查看助手执行耗时、工具步骤、引用数量与降级记录。",
    "metrics",
    "打开质量看板",
  ],
];
function feature(n, s) {
  const f = features[n];
  if (!f) return;
  modal(
    f[3],
    `<p>${f[4]}</p><div class="end"><button class="ghost" data-a="page" data-v="flow">查看协作流程</button><button data-a="page" data-v="${f[5]}" class="primary">${s.role ? f[6] : "登录后" + f[6]}</button></div>`,
  );
}
const steps = [
  [
    "店员提交处方",
    "按原文录入药品，注明就诊背景和已知的过敏史。",
    "门店录入",
    "待预审",
    "就诊背景",
    "门诊初诊",
    "过敏史",
    "未提供",
    "已填入一条药品明细，等待预审。",
    "file",
  ],
  [
    "系统提示缺口",
    "系统核对必填信息，把需要药师确认的问题列出来。",
    "预审结果",
    "待复核",
    "药品明细",
    "已识别 1 项",
    "过敏史",
    "尚未确认",
    "过敏史缺失，请核实后再处理。",
    "alert",
  ],
  [
    "药师查证并退回",
    "对照原文核实情况，写明店员需要补充的内容。",
    "复核意见",
    "待补充",
    "查证材料",
    "原始处方与说明书",
    "处理方式",
    "退回门店",
    "请核对过敏史，在原处方下补充记录。",
    "return",
  ],
  [
    "店员补充，药师再审",
    "资料变更后重新运行预审，药师可以查看前后两个版本。",
    "补充记录",
    "待复核",
    "过敏史",
    "已补充自述信息",
    "流转记录",
    "已保留上次退回意见",
    "处方已重新进入药师的待复核队列。",
    "history",
  ],
];
function example(n) {
  const [, , heading, status, key, val, key2, val2, msg, icon] = steps[n];
  return `<div class="pt-sheet"><div class="pt-between"><b><i>℞</i> 示例处方</b><span class="pt-badge">${status}</span></div>
   <div class="pt-sheettop"><strong>${heading}</strong><small>演示数据</small></div>
   <div class="pt-field"><span>${key}</span><b>${val}</b></div>
   <div class="pt-field"><span>${key2}</span><b>${val2}</b></div>
   <div class="pt-callout ${n === 1 ? "amber" : ""}">${ic(icon, 18)}${msg}</div>
   <div class="pt-between pt-democtrl"><small>第 ${n + 1} 步，共 4 步</small>
   <button data-a="stage" data-v="${(n + 1) % 4}">${n === 3 ? "重新演示 " + ic("refresh", 15) : "下一步 " + ic("arrow", 16)}</button></div>
   </div>`;
}
const questions = [
  [
    "如何第一次体验处方复核？",
    "选择药师身份进入工作台，点击“跟随向导”打开示例处方。你可以先查看预审结果，再核对说明书和助手的引用。向导不会替你提交处理意见。",
  ],
  [
    "店员和药师分别能做什么？",
    "店员新建处方、补充退回的资料。药师查证说明书、使用审方助手，决定退回、记录转交或复核归档。演示空间可在右上角切换岗位。",
  ],
  [
    "可以上传真实处方吗？",
    "请只使用合成数据，不要录入患者姓名、联系方式或真实病例。系统用于演示查证和协作流程，不能替代专业审核，也不会开具处方或调配药品。",
  ],
  [
    "查不到说明书依据怎么办？",
    "先核对药品完整通用名和剂型，再尝试章节查找或按描述搜索。引文仅来自当前药品的本地摘录。没有检索到信息时，仍需人工核对原始说明书。",
  ],
  [
    "助手会替我做决定吗？",
    "助手可以核对规则、找原文、列出资料缺口和起草反馈。反馈不会自动发出。只有药师可以在复核页填写处理意见并确认。",
  ],
  [
    "切换岗位或退出后还能继续吗？",
    "演示空间在同一浏览器内切换岗位时保留记录，会话有效期为 12 小时。退出演示后再次登录会创建新空间。如需保留合成示例，可在处方详情中导出本次记录。",
  ],
  [
    "模型不可用时还能操作吗？",
    "可以继续使用规则预审、原文查证和关键词检索。模型或向量服务临时不可用时，系统会标明降级。药师可在质量看板的 Agent 运行页查看执行情况。",
  ],
  [
    "为什么找不到归档按钮？",
    "重点风险、资料缺失和预审异常都需要进一步处理。请查看预审提示，选择退回或记录转交。常规处方经药师确认后才有复核归档操作。",
  ],
];
function faqs(q = "", limit = questions.length) {
  return (
    questions
      .slice(0, limit)
      .filter((a) => a.join("").toLowerCase().includes(q.trim().toLowerCase()))
      .map(([t, a]) => `<details><summary>${t}${ic("plus", 19)}</summary><p>${a}</p></details>`)
      .join("") || blank("没有匹配的内容，可以尝试“处方”或“退回”。", "search")
  );
}
function footer() {
  return `<footer class="pt-foot"><div class="pt-frame"><div>${brand()}<span>药店处方预审与协作平台</span></div>
  <div><a href="#help">帮助中心</a><button data-a="info" data-v="data">数据说明</button><button data-a="info" data-v="scope">使用边界</button><button data-a="info" data-v="about">关于 MedAgent</button></div>
  </div></footer>`;
}
function landing(s) {
  return `<section class="pt-hero" id="site">
   <img src="/assets/pharmacy.jpg" fetchpriority="high" class="pt-photo" alt="药师在门店用平板核对资料">
   <div class="pt-frame pt-heroin"><div class="pt-copy">
   <h1>让每一次处方复核<br>都有据可查</h1>
   <p>店员提交处方，AI 助手查找依据、提示资料缺口。<br>药师核对说明书原文，记录复核意见或退回补充。</p>
   <div class="pt-actions"><a class="pt-btn" href="#home">${s.role ? "进入工作台" : s.demo ? "开始体验" : "登录工作台"}${ic("arrow", 18)}</a>
   <a class="pt-outline" href="#flow">${ic("play", 20)}查看协作演示</a></div>
   <small>${ic("shield", 16)}${s.demo ? "合成处方与自编教学资料，无需注册" : "内部演练环境，请使用合成处方"}</small>
   </div></div></section>
   <section id="features" class="pt-frame pt-features" aria-label="产品功能">${features.map(([icon, t, desc], i) => `<button data-a="feature" data-v="${i}"><div class="pt-ico">${ic(icon, 25)}</div><div><h2>${t}${ic("right", 15)}</h2><p>${desc}</p></div></button>`).join("")}</section>
   <section id="flow" class="pt-flow"><div class="pt-frame pt-flowgrid"><div><h2>一张处方，如何流转？</h2><p class="pt-lead">以一张缺少过敏史的合成处方为例。</p>
   <div class="pt-steps">${steps.map(([t, a], i) => `<button data-a="stage" data-v="${i}" aria-pressed="${i === 0}" aria-controls="example"><span>${i + 1}</span><div><strong>${t}</strong><p>${a}</p></div></button>`).join("")}</div></div>
   <div><div class="pt-paperback" id="example" aria-live="polite">${example(0)}</div>
   <a class="pt-try" href="${s.demo ? "#desk/1024" : "#home"}">${s.demo ? (s.role ? "打开" : "登录后体验") + "示例处方 RX-1024" : entrance(s)}${ic("arrow", 16)}</a></div></div></section>
   <section id="faq" class="pt-frame pt-faq"><div><h2>常见问题</h2><a href="#help">查看完整指南 ${ic("arrow", 16)}</a></div>
   <div class="pt-faqs">${faqs("", 4)}</div></section>${footer()}`;
}
function loginScreen(s) {
  const entries = [
    ["pharmacist", "药师", "复核处方、查证说明书并记录处理意见", "shield"],
    ["clerk", "店员", "新建处方、跟进退回并补充资料", "file"],
  ];
  return `<section class="pt-login"><div class="pt-loginart" aria-hidden="true"></div>
    <form id="login" class="pt-sign">
    <h1>${s.demo ? "选择体验身份" : "登录工作台"}</h1>
    <p>${s.showcase ? "仅可选择预设处方、问题与意见，登录后可切换岗位。" : s.demo ? "使用合成数据体验门店协作，登录后可切换岗位。" : "请选择工作岗位，并输入内部访问口令。"}</p>
    <fieldset><legend>工作岗位</legend>${entries.map(([v, t, desc, k], i) => `<label><input type="radio" name="role" value="${v}" ${i ? "" : "checked"}><span>${ic(k, 23)}</span><div><strong>${t}</strong><small>${desc}</small></div></label>`).join("")}</fieldset>
    ${s.demo ? "" : '<label>访问口令<input name="password" maxlength="256" type="password" required autocomplete="current-password" placeholder="输入访问口令"></label>'}
    <div id="login-error" role="alert" hidden></div><button class="pt-btn">${s.demo ? "模拟登录" : "登录"}${ic("arrow", 18)}</button>
    <div class="pt-loginbottom">${ic("unlock", 15)}仅限演练，请勿录入真实患者信息</div></form></section>`;
}
function helpScreen(s) {
  return `<section class="pt-helphead"><div class="pt-frame"><h1>帮助中心</h1><p>按岗位了解工作步骤，或者搜索遇到的问题。</p>
   <div class="pt-search">${ic("search", 18)}<input type="search" id="help-find" placeholder="搜索帮助，例如退回、查证、归档" aria-label="搜索常见问题" maxlength="40"></div></div></section>
   <div class="pt-frame pt-support">
   <section class="pt-manual"><h2>从岗位开始</h2>
   <h3>${ic("shield", 17)}药师</h3><p>打开待复核处方，查证预审提示，填写复核意见。</p>
   <h3>${ic("file", 17)}店员</h3><p>在工作台新建处方。收到退回后进入待补充，修改原记录并重新提交。</p>
   <a class="pt-btn" href="${s.role ? "#home" : "#login"}">${entrance(s)}${ic("arrow", 16)}</a><a href="#flow">查看协作流程</a></section>
   <section><h2>常见问题</h2><div id="help-results" class="pt-faqs">${faqs()}</div></section></div>${footer()}`;
}
function info(k, s) {
  const content = {
    data: [
      "数据说明",
      `<p>仅使用合成处方。工作台在服务端保存演示输入、处理记录、审方问答与查证引用。说明书侧栏的对话仅留在当前窗口。运行监控另存步骤与用量摘要。</p><p>${s.demo ? "演示空间按浏览器会话隔离。退出后无法继续访问该空间。过期空间在后续创建演示空间时清理。" : "内部演练空间由同一部署中的岗位账号共享，退出不会删除工作记录。"}</p><p>${s.model ? "此环境开启远程规划。复杂问题可能发送至配置的模型服务。" : "此环境未启用远程规划。"} 导出文件由你自行保管。</p>`,
    ],
    scope: [
      "使用边界",
      "<p>MedAgent 用于演示药店处方复核与沟通协作。仅限合成数据，禁止输入真实个人信息。</p><p>说明书摘录可能过时、缺漏或与实际厂家版本不同。自动提示只供人工查证，不能代替药师审核，不提供诊疗意见或调配许可。</p>",
    ],
    about: [
      "关于 MedAgent",
      "<p>MedAgent 2.4 面向药店店员与药师，将处方预审、说明书查证、复核意见和处理历史放在一个工作台中。</p><p>当前是工程演示版本。未接入真实门店、医院或处方流转网络。</p>",
    ],
  }[k];
  if (content) modal(...content);
}
export { publicHeader, landing, loginScreen, helpScreen, faqs, info, example, feature };
