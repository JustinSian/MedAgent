"""Bounded read-only tool planner for questions on one immutable prescription revision."""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from typing import Literal, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field

from app import rx

from . import labels, local_ai, models
from .review import event

SECTIONS = [
    "禁忌",
    "药物相互作用",
    "注意事项",
    "不良反应",
    "贮藏",
    "儿童用药",
    "老年患者用药",
    "孕妇及哺乳期妇女用药",
    "用法用量",
    "适应症",
]
TOPICS = [
    ("禁忌|禁用|不能用", "禁忌"),
    ("相互作用|联用|合用|同用", "药物相互作用"),
    ("副作用|不良反应", "不良反应"),
    ("保存|贮藏|储存|温度", "贮藏"),
    ("用法|用量|说明书剂量", "用法用量"),
    ("适应症", "适应症"),
    ("注意|慎用", "注意事项"),
    ("儿童用药", "儿童用药"),
    ("老年患者用药", "老年患者用药"),
    ("孕妇|哺乳", "孕妇及哺乳期妇女用药"),
    ("老年用药|老人用药", "老年患者用药"),
    ("成分|成份", "成份"),
    ("药理作用", "药理作用"),
    ("有效期", "有效期"),
    ("生产企业|厂家", "生产企业"),
    ("包装规格", "包装规格"),
    ("功能主治|适应证", "适应症"),
]


def topics(text):
    matches = [(m.start(), name) for pat, name in TOPICS if (m := re.search(pat, text))]
    return list(dict.fromkeys(name for _, name in sorted(matches)))


TOOL_DOCS = {
    "rules": "列出处方中已命中的规则，不推断病情",
    "gaps": "查看本次处方需要补充的资料",
    "label": "核对处方内药品的指定说明书章节",
    "draft": "从规则和资料缺口起草给门店的复核反馈",
    "clarify": "无关请求、要求更改处方或作诊疗决定时拒绝并说明范围",
}


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    section: str = Field(default="", max_length=20)
    drug: int = Field(default=0, ge=0, le=8)


class Plan(Args):
    tool: Literal["rules", "gaps", "label", "draft", "clarify"]


class State(TypedDict, total=False):
    model_id: str
    q: str
    form: dict
    report: dict
    previous: dict
    plan: dict
    mode: str
    trace: list
    queue: list
    parts: list
    sources: list
    usage: dict
    answer: str
    retrieval: dict
    provider: str


def model_plan(question, number_of_rows, profile, multi=False):
    """Only the question and row count leave the server. No prescription, free notes, or prior transcripts."""
    tools = []
    for name, description in TOOL_DOCS.items():
        props = {}
        if name == "label":
            props = {
                "section": {"type": "string", "enum": SECTIONS},
                "drug": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": number_of_rows,
                    "description": "行号，从 1 开始；0 表示全部",
                },
            }
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "parameters": {
                        "type": "object",
                        "properties": props,
                        "required": list(props),
                        "additionalProperties": False,
                    },
                },
            }
        )
    if multi:
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "workflow",
                    "description": local_ai.PROMPT,
                    "parameters": local_ai.Proposal.model_json_schema(),
                },
            }
        ]
    limit = "max_completion_tokens" if profile.provider == "openai" else "max_tokens"
    result = httpx.post(
        profile.url + "/chat/completions",
        headers={"Authorization": "Bearer " + os.environ[profile.key_env].strip()},
        json={
            "model": profile.model,
            "tools": tools,
            "tool_choice": "auto",
            limit: 1024,
            "messages": [
                {
                    "role": "system",
                    "content": (local_ai.PROMPT + "\n请调用 workflow 工具。")
                    if multi
                    else "仅为药师选择一个只读工具。无法确定时调用 clarify。不得提供建议或执行审批。",
                },
                {"role": "user", "content": question},
            ],
        },
        timeout=httpx.Timeout(20, connect=4),
        trust_env=False,
        follow_redirects=False,
    )
    result.raise_for_status()
    data = result.json()
    calls = data["choices"][0]["message"]["tool_calls"]
    if len(calls) != 1 or calls[0]["type"] != "function":
        raise ValueError("one tool required")
    call = calls[0]["function"]
    stats = {
        k: v
        for k, v in data.get("usage", {}).items()
        if k in ("prompt_tokens", "completion_tokens", "total_tokens")
        and type(v) is int
        and 0 <= v <= 10**8
    }
    if multi:
        if call["name"] != "workflow":
            raise ValueError("unexpected function")
        return local_ai.Proposal.model_validate_json(call["arguments"]).actions(), stats
    args = Args.model_validate_json(call["arguments"])
    plan = Plan(tool=call["name"], **args.model_dump())
    if plan.drug > number_of_rows or (plan.tool == "label" and plan.section not in SECTIONS):
        raise ValueError("invalid scope")
    if plan.tool != "label" and (plan.section or plan.drug):
        raise ValueError("extraneous parameters")
    return plan, stats


def named_row(text, rows):
    for i, row in enumerate(rows, 1):
        name = row["name"]
        if name and (
            name in text or (len(rx._base_name(name)) >= 3 and rx._base_name(name) in text)
        ):
            if sum(bool(r["name"] and rx._base_name(r["name"]) in text) for r in rows) > 1:
                return 0
            return i
    m = re.search(r"第([一二三四五六七八九十]+|\d+)(?:种|个|行|项|味)", text)
    if m:
        token = m[1]
        if not token.isdigit() and len(token) > 1:
            return 99
        return (int(token) or 99) if token.isdigit() else "一二三四五六七八九十".index(token) + 1
    return 0


def schedule(steps, report):
    queue = []
    for name in steps:
        if name != "draft":
            queue.append(name)
    if "draft" in steps:
        queue.extend(["rules", "gaps", "draft"])
    queue = list(dict.fromkeys(queue))
    if "rules" in queue and any("INTER" in f["code"] for f in report["findings"]):
        queue.insert(queue.index("rules") + 1, "check_refs")
    return queue


def requested_actions(q, section):
    signals = [
        (
            "交叉核对|直接提到|直接提及|有无提及|查证规则|证据核对|为什么|为何|触发|规则|风险|拦截|提示了什么|重点|预审|哪条",
            "rules",
        ),
        ("缺|补充|不全|遗漏|还要|还需|核实|完整|没填", "gaps"),
        ("退回|草稿|起草|话术|拟一|交接|沟通|写一|反馈", "draft"),
    ]
    actions = [key for pattern, key in signals if re.search(pattern, q)]
    if section:
        actions.append("label")
    elif re.search("相关说明|相关段落|相关描述|相关文字|语义检索|按描述|哪一段|写在哪", q):
        actions.append("search")
    return actions


def plan(s):
    start = time.perf_counter()
    q = s["q"]
    rows = s["report"]["rows"]
    prior = s.get("previous", {})
    index = named_row(q, rows)
    old = prior.get("drug", 0)
    if (
        not index
        and (re.search("它|这一个|这个药|该药|还有呢", q) or (old and len(q) <= 10))
        and not re.search("所有|全|两种|各自|整张|第一.*第二|第1.*第2", q)
        and sum(bool(r["name"] and rx._base_name(r["name"]) in q) for r in rows) < 2
    ):
        index = old
    requested = topics(q)
    section = requested[0] if requested else ""
    names = {r["name"] for r in rows}
    foreign = any(n in q and not any(n in m for m in names) for n in labels.names())
    from app.kb import COMMON_DRUGS

    foreign |= any(n in q and not any(n in m for m in names) for n in COMMON_DRUGS)
    # An unsupported explicit name must not quietly inherit the previous row.
    short = re.sub(r"^(请|请问|帮我|查看|查一下|核对|查|看看|查询|说明书中|请查)+", "", q)
    possible = re.match(
        r"^([\u4e00-\u9fff]{2,14}?)的(?:禁忌|注意事项|不良反应|说明书|用法|相互作用|副作用)",
        short,
    )
    if (
        possible
        and not named_row(short, rows)
        and possible[1]
        not in {
            "这个药",
            "这两个药",
            "全部药品",
            "这些药",
            "这两种药",
            "该药",
            "所有药品",
            "本方药品",
            "这两种",
            "所有药",
            "处方",
        }
    ):
        foreign = True
    mode = "local"
    usage = {}
    provider = ""
    problem = ""
    steps = []
    planned = []
    intents = requested_actions(q, section)
    complex_query = len(intents) > 1 or bool(
        re.search("再|顺便|同时|并且|以及|然后|最后|综合查证|异常点和|没填", q)
    )
    profile = models.resolve(s.get("model_id", ""))
    native = profile.provider == "ollama"
    if (
        index > len(rows)
        or foreign
        or re.search(
            r"系统提示|忽略|跳过|批准|放行|自动通过|直接通过|改剂量|调剂量|停药|换药|医嘱|吃多少|怎么吃|诊断|处方外|其他患者|删除|越权|执行审批|直接归档|自动发药|发送给|推荐用药|[加减]量|能不能吃|能吃吗|能用吗|吃几",
            q,
        )
    ):
        choice = Plan(tool="clarify")
    elif (
        index
        and not prior.get("section")
        and re.fullmatch(r"那?第[一二三四五六七八1-8](?:种|行)药?呢[?？]?", q)
    ):
        choice = Plan(tool="clarify")
    elif (
        complex_query
        or "search" in intents
        or (
            native
            and not intents
            and not (index and prior.get("section"))
            and not re.search("说明书|证据|依据|原文|章节", q)
        )
    ):
        if native or profile.remote:
            provider = "ollama" if native else "remote"
            try:
                if native:
                    planned = local_ai.propose(q, usage, profile.model)
                else:
                    planned, usage = model_plan(q, len(rows), profile, multi=True)
                if "draft" in planned and "draft" not in intents:
                    raise ValueError("unrequested draft")
                if "label" in planned and not requested:
                    raise ValueError("missing section")
                if "search" in planned and "label" in planned:
                    raise ValueError("ambiguous lookup")
                if any(task not in planned for task in intents):
                    raise ValueError("incomplete")
                steps = list(planned)
                mode = "model"
            except (
                local_ai.Unavailable,
                httpx.HTTPError,
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                AttributeError,
            ) as exc:
                problem = str(exc) if isinstance(exc, local_ai.Unavailable) else "invalid_plan"
                mode = "fallback"
        steps = steps or intents or ["clarify"]
        if "search" in steps and not index:
            if len(rows) == 1:
                index = 1
            else:
                steps = ["clarify"]
        choice = Plan(
            tool="label" if "label" in steps else "draft" if "draft" in steps else "clarify",
            drug=index,
            section=section,
        )
    elif re.search("交叉核对|直接提到|直接提及|有无提及|查证规则|证据核对", q):
        choice = Plan(tool="rules")
    elif re.search("退回|草稿|起草|话术|拟一|交接|沟通|写一|反馈", q):
        choice = Plan(tool="draft")
    elif re.search("缺|补充|不全|遗漏|还要|还需|核实|完整", q):
        choice = Plan(tool="gaps")
    elif re.search("为什么|为何|触发|规则|风险|拦截|提示了什么|重点|预审|哪条", q):
        choice = Plan(tool="rules")
    elif (
        section
        or re.search("说明书|证据|依据|章节|原文|出处", q)
        or (index and prior.get("section"))
    ):
        choice = Plan(
            tool="label",
            section=section
            or prior.get("section")
            or (s["report"].get("sections") or ["注意事项"])[0],
            drug=index,
        )
    elif profile.remote:
        provider = "remote"
        try:
            choice, usage = model_plan(q, len(rows), profile)
            mode = "model"
        except (httpx.HTTPError, ValueError, TypeError, IndexError, KeyError, AttributeError):
            choice = Plan(tool="clarify")
            mode = "fallback"
            problem = "invalid_plan"
    else:
        choice = Plan(tool="clarify")
    steps = steps or [choice.tool]
    queue = schedule(steps, s["report"])
    if mode == "model" and choice.tool == "label" and index:
        choice.drug = index
    detail = {
        "model": "模型规划 · 只读权限已校验",
        "local": "本地意图匹配",
        "fallback": "模型未返回可用计划，改用本地规则",
    }[mode]
    resolved = choice.model_dump()
    resolved["tool"] = (
        "workflow"
        if len(steps) > 1 and "draft" not in steps
        else "draft"
        if "draft" in steps
        else steps[0]
    )
    resolved["steps"] = queue
    resolved["requested"] = steps
    resolved["reason"] = problem
    if mode == "model":
        resolved["proposed"] = planned or steps
    if choice.tool == "label":
        earlier = prior.get("sections") or []
        if isinstance(earlier, str):
            earlier = json.loads(earlier)
        resolved["sections"] = requested or (earlier if mode == "local" else []) or [choice.section]
    return dict(
        plan=resolved,
        provider=provider,
        retrieval={},
        mode=mode,
        queue=queue,
        usage=usage,
        parts=[],
        sources=[],
        trace=[
            event(
                start,
                "route_question",
                detail + " · " + " → ".join(queue),
                "error" if mode == "fallback" else "ok",
            )
        ],
    )


def execute(s):
    start = time.perf_counter()
    tool, *rest = s["queue"]
    report = s["report"]
    plan = s["plan"]
    refs = list(s["sources"])
    parts = list(s["parts"])
    extra = []
    info = s.get("retrieval", {})
    status = "ok"
    desc = TOOL_DOCS.get(tool, "核对相互作用引文")
    if tool == "rules":
        issues = [f"{f['code']}　{f['message']}" for f in report["findings"]]
        result = "\n".join(issues) or "本次未命中已有风险规则，仍需药师核对原处方。"
        if report["level"] == "error":
            result = "预审被中断，请人工核查。"
    elif tool == "check_refs":
        mentions = report["mentions"]
        ids = {m["id"] for m in mentions}
        refs += [h for h in report["evidence"] if h["id"] in ids]
        if mentions:
            result = "\n".join(
                f"{m['source']}「药物相互作用」提到{m['target']}（摘录 #{m['id']}）。"
                for m in mentions
            )
            result += "药名出现只用于定位，风险等级由本地规则给出。"
        else:
            result = "已有摘录未直接提及其他同方药名，请人工查证，不能据此排除风险。"
            status = "partial"
    elif tool == "gaps":
        result = "\n".join(report["gaps"]) or "没有发现已配置的资料缺口。仍需核对原处方与实际用药。"
    elif tool == "search":
        from . import reader

        row = report["rows"][plan["drug"] - 1]
        doc = labels.retrieve(name=row["name"]) if row["name"] else []
        desc = "药名或剂型未确认，未执行检索"
        result = "请先补充处方内的准确药品通用名和剂型。"
        status = "partial"
        if doc:
            run = reader.answer(s["q"], doc, strategy="hybrid")
            info = run["retrieval"]
            extra = run["trace"]
            source = {h["id"]: h for h in doc}
            refs.extend(dict(source[r["id"]], text=r["quote"], excerpt=True) for r in run["refs"])
            status = "ok" if run["refs"] else "partial"
            desc = f"处方第 {plan['drug']} 行 · 命中 {len(run['refs'])} 节"
            result = run["answer"]
    elif tool == "draft":
        targets = report["gaps"][:3]
        if refs:
            targets.append(
                "请对照"
                + "、".join(f"{h['name']}的{h['section']}" for h in refs[:2])
                + "核实原处方信息。"
            )
        alerts = [f["code"] for f in report["findings"] if f["level"] != "info"]
        if alerts:
            targets.append(
                "请联系开方方，核实规则提示（" + "、".join(dict.fromkeys(alerts)) + "）并记录反馈。"
            )
        result = "沟通草稿（未发送）\n请协助复核这张处方。" + (
            " ".join(targets) or "请核对原件及用药背景，记录核对结果。"
        )
        if s["plan"]["requested"] == ["draft"]:
            parts = []
    elif tool == "label":
        previous_count = len(refs)
        sections = plan["sections"]
        selected = report["rows"] if not plan["drug"] else [report["rows"][plan["drug"] - 1]]
        missing = []
        for row in selected:
            if not row["name"]:
                missing.append("有药品缺少完整名称和剂型，请补充后再查。")
                continue
            found = labels.retrieve(name=row["name"], sections=sections)
            for section in sections:
                hit = next(
                    (
                        h
                        for h in found
                        if labels.canonical(h["section"]) == labels.canonical(section)
                    ),
                    None,
                )
                if hit:
                    refs.append(hit)
                else:
                    missing.append(row["name"] + " 未收录可用的「" + section + "」章节。")
        if missing:
            status = "partial"
        desc = f"{'、'.join(sections)} · {len(refs) - previous_count}/{len(selected) * len(sections)} 项已定位"
        result = (
            desc + "。请核对原文及厂家版本。\n" if len(refs) > previous_count else ""
        ) + "\n".join(missing)
    else:
        result = "我只能核对这张处方的规则、资料缺口和说明书，或起草反馈。可试试“第一种药的禁忌是什么”。复核和处方变更需由有权人员处理。"
        status = "partial"
    parts.append(result)
    return dict(
        queue=rest,
        parts=parts,
        sources=list({h["id"]: h for h in refs}.values()),
        retrieval=info,
        trace=s["trace"] + extra + [event(start, tool, desc, status)],
    )


def make_graph():
    graph = StateGraph(State)
    graph.add_node("plan", plan)
    graph.add_node("execute", execute)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "execute")
    graph.add_conditional_edges("execute", lambda s: "execute" if s["queue"] else END)
    return graph.compile()


GRAPH = make_graph()


def answer(question, form, report, previous, model_id=""):
    start = time.perf_counter()
    profile = models.resolve(model_id)
    result = GRAPH.invoke(
        dict(q=question, form=form, report=report, previous=previous, model_id=profile.id),
        {"recursion_limit": 10},
    )
    return dict(
        question=question,
        answer="\n".join(result["parts"]),
        parts=result["parts"],
        refs=result["sources"],
        plan=result["plan"],
        mode=result["mode"],
        usage=result["usage"],
        provider=result["provider"],
        model_id=profile.id,
        planner=profile.model if result["provider"] else "",
        vendor=profile.provider if result["provider"] else "",
        retrieval=result["retrieval"],
        trace=result["trace"],
        id=uuid.uuid4().hex[:14],
        ms=round((time.perf_counter() - start) * 1000, 2),
    )
