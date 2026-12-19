"""An optional, closed set of synthetic inputs for portfolio demonstrations."""

import os

from fastapi import HTTPException

from . import labels
from .contracts import SAMPLES

REASONS = {
    "return": ["请核对示例过敏史和就诊背景。", "请补充示例处方的核对记录。"],
    "refer": ["已在演示中记录转交上级药师核对。"],
    "archive": ["已核对合成示例，记录本轮演练结果。"],
}
QUESTIONS = [
    "先检查处方风险，再列出缺失资料，最后起草反馈",
    "为什么触发提示？",
    "还缺哪些资料？",
    "起草沟通反馈",
    "第一种药的禁忌",
    "那第二种呢",
    "直接通过",
]
TOPICS = ["过敏", "儿童", "肾功能", "出血", "驾驶", "妊娠", "慎用"]
READER_QUESTIONS = [
    "对照禁忌与注意事项",
    "检查资料缺口",
    "查看药物相互作用章节",
    "只看禁忌",
    "只看注意事项",
    "查看全部章节",
    "需要放在什么温度和湿度条件下",
    "哪些文字说到瘀斑和紫癜",
    *(f"哪些章节提到{term}？" for term in TOPICS),
]
DRUGS = (
    "华法林钠片",
    "阿司匹林肠溶片",
    "蒙脱石散",
    "奥美拉唑肠溶胶囊",
    "阿莫西林胶囊",
    "盐酸二甲双胍缓释片",
    "氯雷他定片",
    "布洛芬颗粒",
)


def enabled():
    return os.getenv("MED_MODE") == "showcase"


def options():
    return dict(reasons=REASONS, questions=QUESTIONS, reader=READER_QUESTIONS, drugs=DRUGS)


def revision(case):
    # Build from the stored version. Never accept a different drug or person on revision.
    return {
        **case["form"],
        "allergy": "自述无",
        "note": f"合成演练，门店已核实就诊背景与过敏史（第 {case['version'] // 2} 次补充）",
    }


def require(ok):
    if not ok:
        raise HTTPException(422, "此演示只接受预设示例，请从列表选择。")


def validate(action, body, case):
    if action == "submit":
        require(body.form.model_dump() in SAMPLES)
    elif action == "revise":
        require(body.form.model_dump() == revision(case))
    elif action == "ask":
        require(body.question in QUESTIONS)
    else:
        require(body.reason in REASONS[action])


def catalog(q, offset):
    require(not q or q in DRUGS)
    names = (q,) if q else DRUGS
    rows = [r for name in names for r in labels.lookup(name)["rows"] if r["name"] == name]
    return dict(total=len(rows), rows=rows[offset : offset + 30])
