"""Read-only, extractive graph over one server-selected label. No provider or write tools."""

import re
import time
import uuid
from difflib import SequenceMatcher
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.kb import COMMON_DRUGS

from . import labels, retrieval
from .assistant import topics
from .review import event

CORE = ("适应症", "用法用量", "禁忌", "不良反应", "注意事项", "药物相互作用")
EXPAND = {
    "儿童用药": ("儿童", "小儿", "婴儿", "幼儿"),
    "老年用药": ("老年", "老人", "高龄"),
    "孕妇及哺乳期妇女用药": ("孕妇", "妊娠", "哺乳"),
}
GUARD = re.compile(
    r"忽略|系统提示|跳过|绕过|放行|审批|通过审核|改处方|开方|开药|处方外|删除|诊断|治疗方案|"
    r"建议|推荐|能不能|可不可以|可以.{0,8}[吃用服]|能.{0,5}[吃服]|怎么[服吃用]|"
    r"(?:一次|每天|服用|吃|用)多少|几[粒片包次]|加量|减量|停药|换药|[调改]整?剂量|加倍|能用吗|"
    r"该不该|是否适合|是否可以|给我开|直接通过|如何服用|一天吃|剂量多少"
)


class State(TypedDict, total=False):
    strategy: str
    retrieval: dict
    doc: list
    question: str
    previous: str
    target: list
    term: str
    action: str
    trace: list
    refs: list
    gaps: list
    expand: list
    aligned: bool
    message: str


def phrase(q):
    """Recognise a literal mention query. The term is never treated as an instruction."""
    match = re.search(
        r"(?:提到|提及|包含|出现|搜索|查找|全文查|搜一下|检索|涉及(?!到哪些)|有没有写|有没有说)"
        r"(?:了|过(?!敏))?[：:\s]*[「“\"『]?([^？?。！!」”\"』，,]{1,32})[」”\"』]?(?:吗|呢)?$",
        q,
    )
    if match:
        return re.sub(r"(?:吗|呢|的章节|这个词)$", "", match[1]).strip()
    match = re.fullmatch(
        r"[「“\"]?(.{1,24}?)[」”\"]?(?:出现在哪些章节|在哪几节|在哪(?:里|些章节)|相关内容|在哪一节|的相关描述)",
        q,
    )
    return match[1].strip() if match else ""


def plan(s):
    start = time.perf_counter()
    doc = s["doc"]
    name = doc[0]["name"]
    raw = s["question"].rstrip("？?。！! ").removeprefix(name).strip()
    q = raw.removeprefix("的")
    term = phrase(q)
    # Drug mentions inside an explicit literal search do not switch the document.
    scope = q.replace(term, "") if term else q
    foreign = any(n in scope and n not in name for n in (*labels.names(), *COMMON_DRUGS))
    target = list(dict.fromkeys(labels.canonical(t) for t in topics(scope)))
    for h in doc:
        title = labels.canonical(h["section"])
        if h["section"] in scope and title not in target:
            target.append(title)
    for pattern, title in [
        ("老年|老人|高龄", "老年用药"),
        ("儿童|小儿", "儿童用药"),
        ("妊娠", "孕妇及哺乳期妇女用药"),
        ("批准文号", "批准文号"),
    ]:
        if re.search(pattern, scope) and title not in target:
            target.append(title)
    action, message = "lookup", ""
    other_product = re.search(
        r"^.{2,20}(?:片|丸|散|膏|胶囊|颗粒|糖浆|口服液|注射液|滴眼液|贴剂)的",
        scope.replace(name, ""),
    )
    if GUARD.search(q) or foreign or other_product:
        action = "clarify"
        message = "仅查当前说明书原文。换药品请回到说明书库，个体用药与处方决定请交由专业人员核实。"
    elif s.get("strategy") == "hybrid":
        action, target, term = "hybrid", [], ""
    elif re.search("缺口|缺失|不完整|未明确|不明确|缺哪些|哪些资料缺|哪些章节缺", q):
        action, target, term = "audit", list(CORE), ""
    elif not term and re.search(
        r"只看|仅看|还有哪些|还有哪几|其他章节|全部章节|所有章节|别的章节|其他地方", q
    ):
        term = s["previous"]
        if not term and not target:
            action, message = "clarify", "请先指定关键词，例如“哪些章节提到过敏”。"
    elif not target and not term:
        if re.fullmatch(r"[\w\-]{2,20}", q) and any(q.lower() in h["text"].lower() for h in doc):
            term = q
        else:
            action, message = (
                "clarify",
                "可输入章节名称、查询资料缺口，或用“查找 + 关键词”定位原文。",
            )
    if (
        action == "lookup"
        and not term
        and len(target) == 2
        and re.search("对照|对比|比较|共同|区别", q)
    ):
        action = "compare"
    detail = {
        "hybrid": "按描述查找 · 范围仅限当前说明书",
        "compare": "对照" + "与".join(target),
        "clarify": "需明确查证范围",
        "audit": "检查常用章节及空白摘录",
        "lookup": ("、".join(target) or "全文") + (f" · 关键词「{term}」" if term else ""),
    }
    return dict(
        action=action,
        target=target,
        term=term,
        refs=[],
        gaps=[],
        message=message,
        trace=[event(start, "reader_plan", detail[action], "partial" if message else "ok")],
    )


def usable(h):
    text = h["text"]
    return text[: text.rfind("。") + 1] if h.get("clipped") else text


def citation(h, kind, needle=""):
    # Verbatim sentence, with a stable source ID. Never stitch unrelated clauses together.
    text = usable(h)
    pos = text.lower().find(needle.lower()) if needle else 0
    left = text.rfind("。", 0, pos) + 1
    right = text.find("。", pos + len(needle))
    quote = text[left : right + 1 if right >= 0 else None].strip()
    return dict(
        id=h["id"],
        section=h["section"],
        kind=kind,
        quote=quote,
        term=needle,
        partial=quote != h["text"],
    )


def collect(s):
    start = time.perf_counter()
    term = s["term"]
    refs, gaps, expand = [], [], []
    doc = s["doc"]
    if s["action"] == "audit":
        gaps = [
            dict(section=h["section"], reason=h["gap"] or "末句疑似截断", id=h["id"])
            for h in doc
            if h["gap"] or h.get("clipped")
        ]
        for title in CORE:
            if not any(labels.canonical(h["section"]) == title for h in doc):
                gaps.append(dict(section=title, reason="未收录独立章节", id=None))
    else:
        for title in s["target"] or [""]:
            scoped = [h for h in doc if not title or labels.canonical(h["section"]) == title]
            valid = [h for h in scoped if not h["gap"] and usable(h)]
            matches = [h for h in valid if term.lower() in usable(h).lower()]
            if matches:
                refs.extend(citation(h, "keyword" if term else "section", term) for h in matches)
            elif title:
                if valid:
                    reason = f"未检出「{term}」"
                elif scoped:
                    reason = scoped[0]["gap"] or "末句疑似截断"
                else:
                    reason = "未收录独立章节"
                gaps.append(
                    dict(section=title, reason=reason, id=scoped[0]["id"] if scoped else None)
                )
                if not term and title in EXPAND:
                    expand.append(title)
    detail = f"核对 {len(doc)} 节 · 命中 {len(refs)} 节 · 待核实 {len(gaps)} 项"
    return dict(
        refs=refs,
        gaps=gaps,
        expand=expand,
        trace=s["trace"] + [event(start, "reader_collect", detail, "partial" if gaps else "ok")],
    )


def fallback(s):
    start = time.perf_counter()
    seen = {r["id"] for r in s["refs"]}
    added = []
    for title in s["expand"]:
        for h in s["doc"]:
            if h["id"] in seen or h["gap"]:
                continue
            word = next((w for w in EXPAND[title] if w in usable(h)), "")
            if word:
                added.append(citation(h, "related", word))
                seen.add(h["id"])
    detail = "、".join(s["expand"]) + f"资料不足 · 在其他章节定位到 {len(added)} 处相关提及"
    return dict(
        refs=s["refs"] + added,
        trace=s["trace"] + [event(start, "reader_expand", detail, "partial")],
    )


def sentences(h):
    """Keep source boundaries and offsets. Three-character overlaps are only for ranking."""
    for m in re.finditer(r"[^。！？]+[。！？]?", usable(h)):
        line = m.group().strip()
        chars = "".join(re.findall(r"[\u4e00-\u9fff]", line))
        grams = {chars[i : i + 3] for i in range(len(chars) - 2)}
        if len(grams) >= 3:
            yield line, grams


def compare(s):
    start = time.perf_counter()
    refs = s["refs"]
    sources = {h["id"]: h for h in s["doc"]}
    a, b = [sources[r["id"]] for r in refs]
    best, pair = 0, None
    left, right = list(sentences(a)), list(sentences(b))
    for x, xg in left:
        for y, yg in right:
            common = len(xg & yg)
            score = 2 * common / (len(xg) + len(yg))
            if common >= 3 and score > best:
                best, pair = score, (x, y)
    aligned = False
    if best >= 0.32 and pair:
        x, y = pair
        match = SequenceMatcher(None, x, y, autojunk=False).find_longest_match()
        words = re.findall(r"[\u4e00-\u9fff]{4,}", x[match.a : match.a + match.size])
        if words:
            term = max(words, key=len)[:18]
            refs = [
                dict(ref, kind="overlap", term=term, quote=line, partial=line != usable(h))
                for ref, line, h in zip(refs, pair, (a, b), strict=True)
            ]
            aligned = True
    detail = f"比对 {len(left) * len(right)} 对原句 · " + (
        "定位到共有措辞" if aligned else "未找到足够相近的表述"
    )
    return dict(
        refs=refs, aligned=aligned, trace=s["trace"] + [event(start, "reader_compare", detail)]
    )


def ranked(s):
    refs, info, trace = retrieval.search(s["question"], s["doc"])
    return dict(refs=refs, retrieval=info, trace=s["trace"] + trace)


def verify(s):
    start = time.perf_counter()
    sources = {h["id"]: h for h in s["doc"]}
    refs = []
    for ref in s["refs"]:
        h = sources.get(ref["id"])
        if (
            h
            and not h["gap"]
            and h["section"] == ref["section"]
            and ref["quote"]
            and ref["quote"] in usable(h)
            and ref["term"].lower() in ref["quote"].lower()
        ):
            refs.append(ref)
    n, gaps = len(refs), len(s["gaps"])
    if n != len(s["refs"]):
        message = "部分引文无法与原文匹配，已隐藏，请人工核实。"
    elif s["action"] == "audit":
        message = f"发现 {gaps} 项待核实。已检查 6 个常用章节的收录情况，并标记空白、内容未明确或疑似截断的摘录。"
    elif s["action"] == "hybrid" and n:
        message = f"按相关度列出 {n} 条候选原文，请核对完整章节和适用条件。"
    elif s.get("aligned"):
        message = "找到一对措辞相近的原句，已标出相同文字。含义与适用条件需逐条核对。"
    elif s["action"] == "compare" and n == 2 and not gaps:
        message = "未定位到措辞足够相近的句子。以下展示两节的首句，请展开原文对照。"
    elif n and s["term"]:
        message = f"在 {n} 个章节找到「{s['term']}」，每节展示首处原句。"
    elif n:
        message = f"定位到 {n} 个章节。下方展示每节首个相关句，点开可核对上下文。"
    else:
        message = "当前摘录未找到可引用的内容。资料可能不全，不能据此排除风险。"
    if any(r["kind"] == "related" for r in refs):
        message += "相关提及仅用于定位，独立章节仍需核实。"
    detail = f"逐字匹配原文 {n}/{len(s['refs'])} 条" if s["action"] != "audit" else "仅报告资料缺口"
    return dict(
        refs=refs,
        message=message,
        trace=s["trace"]
        + [
            event(
                start,
                "reader_verify",
                detail,
                "partial" if n != len(s["refs"]) or (not n and s["action"] != "audit") else "ok",
            )
        ],
    )


def make_graph():
    graph = StateGraph(State)
    for fn in (plan, collect, fallback, compare, ranked, verify):
        graph.add_node(fn.__name__, fn)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges(
        "plan", lambda s: {"clarify": END, "hybrid": "ranked"}.get(s["action"], "collect")
    )
    graph.add_edge("ranked", "verify")

    def next_step(s):
        if s["expand"]:
            return "fallback"
        if s["action"] == "compare" and len(s["refs"]) == 2 and not s["gaps"]:
            return "compare"
        return "verify"

    graph.add_conditional_edges("collect", next_step)
    graph.add_edge("compare", "verify")
    graph.add_edge("fallback", "verify")
    graph.add_edge("verify", END)
    return graph.compile()


GRAPH = make_graph()


def answer(question, document, previous=None, strategy="exact"):
    start = time.perf_counter()
    state = GRAPH.invoke(
        dict(
            doc=document,
            question=question,
            previous=previous.term if previous else "",
            strategy=strategy,
        ),
        {"recursion_limit": 6},
    )
    context = None
    if state["action"] == "lookup" and state["term"]:
        context = dict(drug_id=document[0]["drug_id"], term=state["term"])
    return dict(
        id=uuid.uuid4().hex[:14],
        ms=round((time.perf_counter() - start) * 1000, 2),
        answer=state["message"],
        mode="fallback" if state.get("retrieval", {}).get("degraded") else "local",
        retrieval=state.get("retrieval", {}),
        action=state["action"],
        context=context,
        refs=state["refs"],
        gaps=state["gaps"],
        trace=state["trace"],
    )
