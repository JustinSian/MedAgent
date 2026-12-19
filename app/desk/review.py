"""Deterministic review graph. Only factual tool outputs are recorded in the trace."""

import logging
import re
import time
import uuid
from dataclasses import asdict
from functools import lru_cache
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app import rx

from . import labels
from .contracts import Prescription

log = logging.getLogger(__name__)
RULE_VERSION = "rx-desk-2.0"


class State(TypedDict, total=False):
    form: dict
    rows: list
    findings: list
    gaps: list
    sections: list
    evidence: list
    mentions: list
    trace: list
    level: str
    summary: str


def event(start, tool, detail, status="ok"):
    return {
        "tool": tool,
        "detail": detail,
        "status": status,
        "ms": round((time.perf_counter() - start) * 1000, 2),
    }


def parse_rows(s):
    start = time.perf_counter()
    form = s["form"]
    rows = []
    gaps = []
    for i, line in enumerate(form["text"].splitlines(), 1):
        name = labels.drug_for(line)
        parsed = rx.parse(line, strict=True)
        item = parsed[0] if len(parsed) == 1 else None
        dose = item.dose_mg if item else None
        freq = item.freq_per_day if item else None
        days = item.days if item else None
        if not name:
            gaps.append(f"第 {i} 行未匹配到完整通用名和剂型，请核对原处方。")
        if not item:
            gaps.append(f"第 {i} 行药品识别不唯一或未收录，请按一行一种药录入。")
        if not dose or not freq:
            gaps.append(f"第 {i} 行未能换算单次剂量或每日频次。")
        if not days:
            gaps.append(f"第 {i} 行缺少可识别的用药天数。")
        # Reject ambiguous dual quantities (e.g. tablet strength + number of tablets).
        if len(rx.DOSE_RE.findall(line)) > 1 or re.search(
            r"(每周|隔日|需要时|必要时|按需|隔天|加量|减量)", line
        ):
            gaps.append(f"第 {i} 行含多组剂量或复杂频次，需手工复算。")
            dose = None
            freq = None
        rows.append(dict(name=name, raw=line, dose=dose, freq=freq, days=days))
    if not form["allergy"] or form["allergy"] not in [
        "无",
        "无已知过敏史",
        "自述无",
        "否认过敏史",
    ]:
        gaps.append("过敏史未确认或有过敏记录，请人工核实。")
    if not form["note"]:
        gaps.append("请补充本次就诊背景。")
    exact = sum(bool(x["name"]) for x in rows)
    return dict(
        rows=rows,
        gaps=gaps,
        trace=[
            event(
                start,
                "parse_rx",
                f"{len(rows)} 行，完整药名匹配 {exact} 行",
                "ok" if not gaps else "partial",
            )
        ],
    )


def check(s):
    start = time.perf_counter()
    f = s["form"]
    # Separate free-text context from drug lines. Never convert allergy names into prescriptions.
    text = f"{f['sex']}，{f['age']}岁，{f['note']}。处方：" + "；".join(f["text"].splitlines())
    result = rx.review(text, strict=True)
    findings = [asdict(x) for x in result.findings]
    gaps = list(s["gaps"])
    if len(result.items) != len(s["rows"]):
        gaps.append("正文识别的药品数与录入行数不一致，需核对背景与处方。")
    if len({row["name"] for row in s["rows"] if row["name"]}) < sum(
        bool(row["name"]) for row in s["rows"]
    ):
        gaps.append("多行出现同一药品，需核对是否重复录入。")
    for issue in findings:
        # Internal rule text is a screening clue. Do not reproduce a suggested treatment.
        issue["message"] = re.split(
            "；应|；建议|，应避免，镇痛|，建议改用|；应只", issue["message"]
        )[0]
        if issue["code"] == "R-DOSE-01":
            issue["message"] = issue["message"].replace("说明书上限", "本地规则阈值")
    return dict(
        findings=findings,
        gaps=gaps,
        trace=s["trace"]
        + [
            event(
                start,
                "check_rules",
                f"命中 {len(findings)} 项规则，版本 {RULE_VERSION}",
            )
        ],
    )


def plan(s):
    start = time.perf_counter()
    codes = [x["code"] for x in s["findings"]]
    targets = []
    if len(s["rows"]) > 1 or any("INTER" in x for x in codes):
        targets.append("药物相互作用")
    if any("DOSE" in x or "FREQ" in x for x in codes):
        targets.append("用法用量")
    if s["form"]["age"] < 18:
        targets.append("儿童用药")
    if s["form"]["age"] >= 65:
        targets.append("老年患者用药")
    if not targets or s["gaps"]:
        targets.append("禁忌")
    targets.append("注意事项")
    return dict(
        sections=targets,
        trace=s["trace"] + [event(start, "plan_lookup", "优先检索" + "、".join(targets))],
    )


def fetch(s):
    start = time.perf_counter()
    evidence = []
    gaps = list(s["gaps"])
    for name in dict.fromkeys(row["name"] for row in s["rows"] if row["name"]):
        hits = labels.retrieve(name=name, sections=s["sections"])
        missing = [key for key in s["sections"] if not any(r["section"] == key for r in hits)]
        if missing:
            gaps.append(f"{name} 缺少可用的{'、'.join(missing)}章节。")
        evidence.extend(hits)
    return dict(
        evidence=evidence,
        gaps=gaps,
        trace=s["trace"]
        + [
            event(
                start,
                "lookup_sections",
                f"按完整药名检索，取回 {len(evidence)} 段参考资料",
                "partial" if len(gaps) > len(s["gaps"]) else "ok",
            )
        ],
    )


def scan_mentions(s):
    """Lexical evidence check. A mention is not entailment or a severity determination."""
    start = time.perf_counter()
    pairs = []
    for hit in s["evidence"]:
        if hit["section"] != "药物相互作用":
            continue
        for other in dict.fromkeys(r["name"] for r in s["rows"]):
            base = rx._base_name(other)
            if len(base) < 3 or base == rx._base_name(hit["name"]):
                continue
            pos = hit["text"].find(base)
            if pos >= 0:
                pairs.append(
                    dict(
                        source=hit["name"],
                        target=base,
                        id=hit["id"],
                        excerpt=hit["text"][max(0, pos - 18) : pos + len(base) + 18],
                    )
                )
    return dict(
        mentions=pairs,
        trace=s["trace"]
        + [
            event(
                start,
                "scan_mentions",
                f"在相互作用章节找到 {len(pairs)} 处同方药名，未验证语义",
                "ok" if pairs else "partial",
            )
        ],
    )


def request_manual(s):
    start = time.perf_counter()
    return dict(
        gaps=s["gaps"] + ["相互作用章节未直接提及其他同方药名，请核对原始资料。"],
        trace=s["trace"]
        + [
            event(
                start,
                "request_manual",
                "证据未直接命名，保留规则并提示人工查证",
                "partial",
            )
        ],
    )


def finish(s):
    start = time.perf_counter()
    clinical = [f for f in s["findings"] if f["kind"] == "clinical" and f["level"] != "info"]
    admin = [f for f in s["findings"] if f["kind"] == "admin" and f["level"] != "info"]
    if any(f["level"] == "blocker" for f in clinical):
        level = "blocker"
        summary = "命中重点风险规则"
    elif clinical or admin:
        level = "warning"
        summary = "有待核实的用药或管理事项"
    elif s["gaps"]:
        level = "missing"
        summary = "现有资料不足以完成核对"
    else:
        level = "normal"
        summary = "当前规则未提示重点风险"
    return dict(
        level=level,
        summary=summary,
        trace=s["trace"]
        + [
            event(
                start,
                "review_gate",
                f"临床提示 {len(clinical)} 项，待核对 {len(s['gaps'])} 项，交药师复核",
            )
        ],
    )


def build():
    g = StateGraph(State)
    for fun in [parse_rows, check, plan, fetch, scan_mentions, request_manual, finish]:
        g.add_node(fun.__name__, fun)
    g.add_edge(START, "parse_rows")
    g.add_edge("parse_rows", "check")
    g.add_conditional_edges(
        "check",
        lambda s: "plan" if any(r["name"] for r in s["rows"]) else "finish",
        {"plan": "plan", "finish": "finish"},
    )
    g.add_edge("plan", "fetch")
    g.add_conditional_edges(
        "fetch",
        lambda s: "scan_mentions" if any("INTER" in i["code"] for i in s["findings"]) else "finish",
        {"scan_mentions": "scan_mentions", "finish": "finish"},
    )
    g.add_conditional_edges(
        "scan_mentions",
        lambda s: "finish" if s["mentions"] else "request_manual",
        {"finish": "finish", "request_manual": "request_manual"},
    )
    g.add_edge("request_manual", "finish")
    g.add_edge("finish", END)
    return g.compile()


GRAPH = build()


def run(form: Prescription):
    start = time.perf_counter()
    trace_id = uuid.uuid4().hex[:14]
    last = {
        "form": form.model_dump(),
        "evidence": [],
        "mentions": [],
        "findings": [],
        "rows": [],
        "gaps": [],
        "trace": [],
    }
    try:
        for step in GRAPH.stream(last, stream_mode="values"):
            last = step
    except Exception as exc:  # noqa: BLE001 - last-resort fail-closed boundary for tool failures
        log.error("review failure trace=%s error=%s", trace_id, type(exc).__name__)
        last.update(
            level="error",
            summary="预审未完成，需人工接管",
            gaps=["工具运行异常，请人工核对原处方。"],
            trace=last.get("trace", [])
            + [event(start, "review_error", "预审中断，禁止常规归档", "error")],
        )
    last.pop("form", None)
    return {
        **last,
        "id": trace_id,
        "version": RULE_VERSION,
        "ms": round((time.perf_counter() - start) * 1000, 2),
    }


@lru_cache(maxsize=1)
def fixtures():
    from .contracts import SAMPLES

    return [(f, run(Prescription(**f))) for f in SAMPLES]
