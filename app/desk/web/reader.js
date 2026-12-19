import { $, api, blank, esc, ic, modal, trace, retrieval } from "./common.js";
import { presetSelect } from "./presets.js";

const grouping = [
  [
    "用药与安全",
    [
      "适应症",
      "适应症/功能主治",
      "功能主治",
      "禁忌",
      "禁忌症",
      "注意事项",
      "药物相互作用",
      "药品相互作用",
      "不良反应",
      "副作用/不良反应",
      "副作用",
      "用法用量",
    ],
  ],
  [
    "特殊人群",
    [
      "儿童用药",
      "儿童注意事项",
      "孕妇及哺乳期妇女用药",
      "妊娠与哺乳期注意事项",
      "孕妇用药",
      "哺乳期用药",
      "老年用药",
      "老年患者用药",
      "老人注意事项",
      "特殊人群用药",
    ],
  ],
  [
    "药品资料",
    [
      "药品名称",
      "成份",
      "成分",
      "主要成份",
      "性状",
      "药理作用",
      "药理毒理",
      "规格",
      "包装规格",
      "贮藏",
      "储藏方法",
      "有效期",
      "批准文号",
      "生产企业",
    ],
  ],
];
const seq = (i) => String(i + 1).padStart(2, "0");
function arrange(list) {
  const groups = grouping.map(([label, keys]) => ({
    label,
    hits: list
      .filter((h) => keys.includes(h.section))
      .sort((a, b) => keys.indexOf(a.section) - keys.indexOf(b.section)),
  }));
  const present = new Set(groups.flatMap((g) => g.hits));
  groups.at(-1).hits.push(...list.filter((h) => !present.has(h)));
  return groups.filter((g) => g.hits.length);
}
function paragraphs(h) {
  if (h.section === "药品名称" || h.section === "生产企业") {
    return h.text.split(/\s+(?=(?:通用名称|商品名称|英文名称|企业名称|企业简称|汉语拼音)[：:])/);
  }
  return h.text.split(/(?<=[。；])\s*(?=(?:\d{1,2}[、.．](?!\d)|[（(]\d{1,2}[）)]|[①-⑳]|年龄[（(]))/);
}
function highlight(text, term) {
  if (!term) return esc(text);
  const rx = new RegExp(term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
  let html = "",
    start = 0;
  for (const m of text.matchAll(rx)) {
    html += esc(text.slice(start, m.index)) + `<mark>${esc(m[0])}</mark>`;
    start = m.index + m[0].length;
  }
  return html + esc(text.slice(start));
}
function warning(h) {
  return h.gap || (h.clipped ? "末句疑似截断" : "");
}
function article(h, i) {
  const issue = warning(h);
  const warn = issue ? `<span class="rd-flag">${esc(issue)}</span>` : "";
  return `<section class="rd-section" data-id="${h.id}" aria-labelledby="rd-h-${h.id}">
    <div class="rd-title"><h3 id="rd-h-${h.id}"><span>${seq(i)}</span>${esc(h.section)}</h3>${warn}
    <button class="rd-copy" data-r="copy" data-id="${h.id}" aria-label="复制${esc(h.section)}摘录及出处" title="复制摘录及出处">#${h.id} ${ic("copy", 14)}</button></div>
    <div class="rd-bodytext">${paragraphs(h)
      .map((p) => `<p>${esc(p)}</p>`)
      .join("")}</div>
    ${h.clipped || h.section === "用法用量" ? `<div class="rd-note">${ic("alert", 14)}摘录可能不完整，请以对应版本的原始说明书为准。</div>` : ""}
    </section>`;
}
function startPanel(list) {
  const topic = ["过敏", "儿童", "肾功能", "出血", "驾驶", "妊娠", "慎用"].find((t) =>
    list.some((h) => !h.gap && h.text.includes(t)),
  );
  const prompts = [
    ["对照禁忌与注意事项", "list"],
    [topic ? `哪些章节提到${topic}？` : "查看药物相互作用章节", "search"],
    ["检查资料缺口", "shield"],
  ];
  const gaps = list.filter(warning);
  return `<div class="rd-intro">可同时核对多个章节，点击引文回到原文。</div>
    <div class="rd-examples">${prompts.map(([q, icon]) => `<button data-r="ask" data-q="${esc(q)}">${ic(icon, 16)}${esc(q)}${ic("right", 14)}</button>`).join("")}</div>
    ${
      gaps.length
        ? `<div class="rd-warnings"><strong>${ic("alert", 15)}待核实的摘录 <span>${gaps.length}</span></strong>
    ${gaps.map((h) => `<button data-r="jump" data-id="${h.id}">${esc(h.section)}<small>${esc(warning(h))}</small>${ic("right", 13)}</button>`).join("")}</div>`
        : ""
    }`;
}
function result(r) {
  return `<div class="rd-message"><p>${esc(r.answer)}</p>
    ${r.gaps.map((g) => `<button class="rd-gap" data-r="jump" ${g.id ? `data-id="${g.id}"` : "disabled"}>${ic("alert", 14)}${esc(g.section)} · ${esc(g.reason)}${g.id ? ic("right", 14) : ""}</button>`).join("")}
    ${r.refs
      .map(
        (h) => `<button class="rd-cite" data-r="cite" data-id="${h.id}" data-term="${esc(h.term)}">
    <span>${h.kind === "related" ? "相关提及 · " : ""}${esc(h.section)}<small>#${h.id}</small>${ic("right", 14)}</span>
    <span>${highlight(h.quote, h.term)}</span></button>`,
      )
      .join("")}
    ${r.retrieval?.engine ? `<small class="retrieval-note">${r.retrieval.degraded ? "向量服务不可用，已降级到 BM25" : r.retrieval.engine === "hybrid" ? "BM25 + 向量检索 · 已重排" : "BM25 检索 · 已重排"}</small>` : ""}
    <details class="rd-trace"><summary>查证过程 · ${r.trace.length} 步 · ${Math.round(r.ms)} ms</summary>${retrieval(r.retrieval)}${trace(r)}</details>
    ${r.context ? `<div class="rd-follow">${(r.refs.length > 1 ? ["只看禁忌", "只看注意事项"] : ["查看全部章节"]).map((q) => `<button data-r="ask" data-q="${q}">${q}</button>`).join("")}</div>` : ""}
    </div>`;
}
function shell(groups, list) {
  const h = list[0];
  const maker = list
    .find((row) => row.section === "生产企业")
    ?.text.match(/(?:企业名称[：:]\s*)?(.+?)(?:\s+企业简称[：:]|$)/)?.[1];
  const source = h.url
    ? `<a class="rd-source" target="_blank" rel="noopener noreferrer" href="${esc(h.url)}" aria-label="打开原网页"><span>原网页</span>${ic("external", 16)}</a>`
    : "";
  const index = groups
    .map(
      (g) =>
        `<div class="rd-group">${g.label}</div>${g.hits.map((row) => `<button data-r="jump" data-id="${row.id}"><span>${seq(list.indexOf(row))}</span>${esc(row.section === "孕妇及哺乳期妇女用药" ? "孕妇及哺乳期" : row.section)}${warning(row) ? `<i title="${esc(warning(row))}"></i>` : ""}</button>`).join("")}`,
    )
    .join("");
  return `<div class="rd-head">
    <div class="rd-logo">${ic("book", 24)}</div>
    <div class="rd-identity"><div><h2 id="rd-name" tabindex="-1" autofocus>${esc(h.name)}</h2><span>教学样本</span></div>
    <small>${h.date ? (maker ? esc(maker) + " · " : "") + "采集于 " + esc(h.date) : "MedAgent 自编资料 · 仅限演练"}</small></div>
    <div class="rd-search">${ic("search", 17)}<input id="rd-find" autocomplete="off" maxlength="40" placeholder="搜索说明书内容" aria-label="搜索说明书内容">
    <small id="rd-count" role="status"></small>
    <button data-r="prev" title="上一处" aria-label="上一处" hidden>${ic("down", 15)}</button>
    <button data-r="next" title="下一处" aria-label="下一处" hidden>${ic("down", 15)}</button>
    <button data-r="clear" title="清空搜索" aria-label="清空搜索" hidden>${ic("close", 15)}</button>
    </div>${source}
    <button class="icon" data-a="close" aria-label="关闭说明书">${ic("close", 21)}</button></div>
    <div class="rd-switch"><select aria-label="跳转章节">${list.map((row, i) => `<option value="${row.id}">${seq(i)}　${esc(row.section)}</option>`).join("")}</select>
    <button data-r="toggle" aria-expanded="false">${ic("spark", 16)}问助手</button></div>
    <div class="dbody">
    <aside class="rd-index scroll" aria-label="章节目录"><div class="rd-toc">章节目录 <small>${list.length}</small></div>${index}</aside>
    <article class="rd-article scroll" tabindex="0" aria-label="说明书正文">${list.map(article).join("")}<div class="rd-end">已到摘录末尾 · 请核对厂家和说明书版本</div></article>
    <aside class="rd-agent" aria-label="说明书助手">
    <div class="rd-agenthead"><h3>${ic("spark", 19)}说明书助手</h3><small>本地查证</small><button data-r="reset" title="清空对话" aria-label="清空对话" hidden>${ic("refresh", 16)}</button></div>
    <div id="rd-chat" class="scroll" aria-live="polite">${startPanel(list)}</div>
    <div class="rd-compose"><div class="rd-scope" hidden></div>
    <div class="rd-mode"><button data-r="exact" aria-pressed="true">原文查证</button><button data-r="hybrid" aria-pressed="false">${ic("search", 13)}按描述查找</button></div>
    <form id="rd-ask"><textarea aria-label="向说明书助手提问" rows="2" maxlength="160" placeholder="输入章节或关键词，按回车提问" required></textarea>
    <div><small>${ic("book", 14)}仅限当前说明书</small><button class="primary" aria-label="发送问题">${ic("send", 17)}</button></div></form>
    <small>自编教学章节，不可作为用药依据。</small></div>
    </aside></div><div role="status" class="rd-status" hidden></div>`;
}
function bindReader(d, list, anchor) {
  const one = (s) => d.querySelector(s);
  const doc = one(".rd-article"),
    rail = one(".rd-index"),
    select = one(".rd-switch select");
  const articles = [...doc.querySelectorAll(".rd-section")],
    entries = [...rail.querySelectorAll("button")];
  const search = one("#rd-find"),
    count = one("#rd-count"),
    chat = one("#rd-chat"),
    question = one("#rd-ask :is(textarea,select)"),
    toggle = one('[data-r="toggle"]');
  const controls = new AbortController(),
    opts = { signal: controls.signal };
  let selected = -1,
    cursor = -1,
    matches = [],
    previous = null,
    pending = false,
    timer,
    frame,
    forceId;
  function say(msg) {
    const node = one(".rd-status");
    node.textContent = msg;
    node.hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => (node.hidden = true), 2600);
  }
  function showAgent(show) {
    d.classList.toggle("rd-show-agent", show);
    toggle.setAttribute("aria-expanded", String(show));
    toggle.innerHTML = show ? `${ic("back", 16)}看原文` : `${ic("spark", 16)}问助手`;
  }
  function active(i) {
    if (i < 0 || i === selected) return;
    if (selected >= 0) {
      entries[selected].removeAttribute("aria-current");
      articles[selected].classList.remove("rd-current");
    }
    selected = i;
    entries[i].setAttribute("aria-current", "location");
    articles[i].classList.add("rd-current");
    select.value = list[i].id;
    const b = entries[i].getBoundingClientRect(),
      box = rail.getBoundingClientRect();
    if (b.top < box.top + 6 || b.bottom > box.bottom - 6)
      rail.scrollTop += b.top - box.top - rail.clientHeight / 2;
  }
  function scrollToNode(node, offset = 0) {
    doc.scrollTop += node.getBoundingClientRect().top - doc.getBoundingClientRect().top - offset;
  }
  function jump(id, focus = false) {
    showAgent(false);
    const i = list.findIndex((h) => h.id === id);
    if (i < 0) {
      say("当前版本未找到该摘录");
      return;
    }
    forceId = id;
    active(i);
    scrollToNode(articles[i]);
    if (focus) doc.focus({ preventScroll: true });
  }
  function follow() {
    if (forceId) {
      const i = list.findIndex((h) => h.id === forceId);
      const r = articles[i].getBoundingClientRect(),
        box = doc.getBoundingClientRect();
      if (r.top >= box.top - 2 && r.top < box.bottom - 15) return;
      forceId = null;
    }
    const top = doc.getBoundingClientRect().top + 36;
    let i = articles.findLastIndex((el) => el.getBoundingClientRect().top <= top);
    if (doc.scrollTop > 0 && doc.scrollHeight - doc.clientHeight - doc.scrollTop < 2)
      i = articles.length - 1;
    active(Math.max(i, 0));
  }
  function move(index) {
    matches[cursor]?.classList.remove("rd-hit");
    if (!matches.length) return;
    cursor = (index + matches.length) % matches.length;
    const mark = matches[cursor];
    mark.classList.add("rd-hit");
    count.textContent = `${cursor + 1}/${matches.length}`;
    jump(+mark.closest("section").dataset.id);
    if (mark.getBoundingClientRect().bottom > doc.getBoundingClientRect().bottom - 12)
      scrollToNode(mark, doc.clientHeight / 3);
  }
  function find(term, preferred = 0) {
    search.value = term;
    const value = term.trim();
    for (const section of articles) {
      for (const p of section.querySelectorAll("p")) p.innerHTML = highlight(p.textContent, value);
    }
    matches = [...doc.querySelectorAll("mark")];
    cursor = -1;
    for (const k of ["prev", "next"]) one(`[data-r="${k}"]`).hidden = matches.length < 2;
    one('[data-r="clear"]').hidden = !value;
    count.textContent = value ? "无匹配" : "";
    if (matches.length)
      move(
        Math.max(
          0,
          matches.findIndex((el) => +el.closest("section").dataset.id === preferred),
        ),
      );
    else if (preferred) jump(preferred);
  }
  let strategy = "exact";
  function switchMode(mode) {
    strategy = mode;
    for (const b of d.querySelectorAll(".rd-mode button"))
      b.setAttribute("aria-pressed", String(b.dataset.r === mode));
    if (question.tagName === "SELECT") {
      question.options[0].text = mode === "exact" ? "选择原文查证问题" : "选择描述检索示例";
    }
    question.placeholder =
      mode === "exact" ? "输入章节或关键词，按回车提问" : "例如，药品应放在什么温度和湿度条件下？";
    one(".rd-scope").hidden = mode !== "exact" || !previous;
  }
  function reset() {
    switchMode("exact");
    previous = null;
    chat.innerHTML = startPanel(list);
    one(".rd-scope").hidden = true;
    one('[data-r="reset"]').hidden = true;
    question.value = "";
    question.focus();
  }
  async function ask(value, context = previous, method = strategy) {
    const q = value.trim();
    if (!q || pending) return;
    pending = true;
    question.value = "";
    const resetBtn = one('[data-r="reset"]');
    resetBtn.hidden = false;
    resetBtn.disabled = true;
    one("#rd-ask button").disabled = true;
    if (one(".rd-examples")) chat.replaceChildren();
    const turn = document.createElement("div");
    turn.className = "rd-turn";
    turn.innerHTML = `<div class="rd-query">${esc(q)}</div><div class="rd-wait">正在核对原文…</div>`;
    chat.append(turn);
    chat.scrollTop = chat.scrollHeight;
    try {
      const r = await api(`labels/${list[0].drug_id}/ask`, {
        question: q,
        previous: method === "exact" ? context : null,
        strategy: method,
      });
      if (controls.signal.aborted || !turn.isConnected) return;
      previous = r.context;
      const scope = one(".rd-scope");
      scope.hidden = !previous || strategy !== "exact";
      scope.textContent = previous ? `可继续限定「${previous.term}」的查找范围` : "";
      turn.lastElementChild.outerHTML = result(r);
      if (previous) turn.dataset.keyword = previous.term;
      if (r.refs.length && one(".rd-article").clientWidth) {
        const hit = r.refs[0];
        find(hit.term, hit.id);
      }
    } catch (err) {
      if (!turn.isConnected) return;
      turn.lastElementChild.innerHTML = `${esc(err.status ? err.message : "请求失败，请检查连接。")} <button class="text" data-r="ask" data-method="${method}" data-q="${esc(q)}">重试</button>`;
    } finally {
      if (!controls.signal.aborted && turn.isConnected) {
        pending = false;
        one("#rd-ask button").disabled = false;
        resetBtn.disabled = false;
        while (chat.children.length > 10) chat.firstElementChild.remove();
        chat.scrollTop += turn.getBoundingClientRect().top - chat.getBoundingClientRect().top - 12;
      }
    }
  }
  async function copy(id) {
    const h = list.find((item) => item.id === id);
    try {
      await navigator.clipboard.writeText(
        `《${h.name}》${h.section} · 本地摘录 #${id}\n${h.text}\n${warning(h) || "摘录可能不完整，需人工核实"} · ${h.date} ${h.url}`,
      );
      if (doc.isConnected) say("已复制摘录和出处");
    } catch {
      if (doc.isConnected) say("无法访问剪贴板，请选中正文复制");
    }
  }
  d.addEventListener(
    "click",
    (e) => {
      const b = e.target.closest("button[data-r]");
      if (!b) return;
      const { r, id, term, q } = b.dataset;
      if (r === "jump") jump(+id, !rail.contains(b));
      if (r === "copy") copy(+id);
      if (r === "clear") {
        find("");
        search.focus();
      }
      if (r === "prev" || r === "next") move(cursor + (r === "next" ? 1 : -1));
      if (r === "toggle") showAgent(!d.classList.contains("rd-show-agent"));
      if (r === "hybrid" || r === "exact") {
        switchMode(r);
        question.focus();
      }
      if (r === "ask") {
        const priorTerm = b.closest(".rd-turn")?.dataset.keyword;
        switchMode(b.dataset.method || "exact");
        ask(q, priorTerm ? { drug_id: list[0].drug_id, term: priorTerm } : previous);
      }
      if (r === "reset") reset();
      if (r === "cite") {
        showAgent(false);
        find(term, +id);
        doc.focus({ preventScroll: true });
      }
    },
    opts,
  );
  doc.addEventListener(
    "scroll",
    () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(follow);
    },
    opts,
  );
  select.addEventListener("change", () => jump(+select.value), opts);
  search.addEventListener(
    "input",
    () => {
      showAgent(false);
      find(search.value);
    },
    opts,
  );
  d.addEventListener(
    "keydown",
    (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
        e.preventDefault();
        showAgent(false);
        search.focus();
        search.select();
      }
      if (e.key === "Enter" && !e.isComposing) {
        if (e.target === search) {
          e.preventDefault();
          move(cursor + (e.shiftKey ? -1 : 1));
        }
        if (e.target === question && question.tagName === "TEXTAREA" && !e.shiftKey) {
          e.preventDefault();
          ask(question.value);
        }
      }
      if (e.key === "Escape" && e.target === search && search.value) {
        e.preventDefault();
        find("");
      }
    },
    opts,
  );
  one("#rd-ask").addEventListener(
    "submit",
    (e) => {
      e.preventDefault();
      e.stopPropagation();
      ask(question.value);
    },
    opts,
  );
  const unbind = () => {
    if (controls.signal.aborted) return;
    release = null;
    controls.abort();
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    if (location.hash.startsWith("#label/"))
      history.replaceState(null, "", location.pathname + location.search + "#library");
    d.removeAttribute("aria-labelledby");
    d.replaceChildren();
    d.className = "";
  };
  d.addEventListener("close", unbind, { ...opts, once: true });
  jump(anchor || list[0].id);
  return unbind;
}
let release;
async function openReader(id, anchor = 0, presets = null) {
  const rows = await api("labels/" + id);
  const d = $("#modal");
  release?.();
  release = null;
  if (!rows.length) return modal("说明书", blank("暂无可用资料"));
  const groups = arrange(rows);
  const list = groups.flatMap((g) => g.hits);
  d.className = "reader";
  d.setAttribute("aria-labelledby", "rd-name");
  d.innerHTML = shell(groups, list);
  if (presets) presetSelect(d.querySelector("#rd-ask textarea"), presets.reader, "选择原文查证问题");

  if (!d.open) d.showModal();
  release = bindReader(d, list, anchor);
}
export { openReader };
