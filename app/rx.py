"""Parse a prescription and evaluate illustrative local rules for the demo."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "med.db"


@dataclass
class RxItem:
    drug: str
    dose_mg: float | None = None
    freq_per_day: int | None = None
    days: int | None = None
    raw: str = ""


@dataclass
class Finding:
    code: str
    level: str  # blocker / warning / info
    message: str
    basis: str = ""  # 依据（说明书章节 / 规则说明）
    kind: str = "clinical"  # clinical=临床问题（决定结论）/ admin=管理属性（仅提示）

    @property
    def needs_review(self) -> bool:
        return self.level in ("blocker", "warning")


@dataclass
class ReviewResult:
    items: list[RxItem] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    needs_approval: bool = False

    @property
    def passed(self) -> bool:
        return not any(f.level == "blocker" for f in self.findings)


@lru_cache(maxsize=1)
def _meta() -> tuple[dict, list[tuple[str, str, str, str]]]:
    conn = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    cols = [c[1] for c in conn.execute("PRAGMA table_info(drug_rule)")]
    typical_sel = "typical_mg" if "typical_mg" in cols else "NULL"
    rules = {
        r[0]: {
            "max_daily_mg": r[1],
            "abx": r[2],
            "insurance": r[3],
            "ingredient": r[4],
            "typical_mg": r[5],
        }
        for r in conn.execute(
            f"SELECT drug, max_daily_mg, antibiotic_level, insurance, ingredient, {typical_sel}"
            " FROM drug_rule"
        )
    }
    inters = [tuple(r) for r in conn.execute("SELECT drug_a, drug_b, level, note FROM interaction")]
    conn.close()
    return rules, inters


FREQ_RE = re.compile(r"(?:每日|一日|每天)\s*(\d{1,2})\s*次|(?:bid|tid|qd|qid|q8h|q12h)")
DOSE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|毫克|g|克|片|粒|ml|毫升)")
DAYS_RE = re.compile(r"(?:共|连续)?\s*(\d{1,3})\s*天")
FREQ_MAP = {"bid": 2, "tid": 3, "qd": 1, "qid": 4, "q8h": 3, "q12h": 2}


# 高危药品：即使说明书未入库、规则表未收录，也必须能识别并拦截
HIGH_RISK = {
    "甲氨蝶呤": ["甲氨蝶呤", "氨甲蝶呤", "methotrexate", "MTX"],
    "美罗培南": ["美罗培南"],
    "亚胺培南": ["亚胺培南", "泰能"],
    "万古霉素": ["万古霉素"],
    "替考拉宁": ["替考拉宁"],
    "利奈唑胺": ["利奈唑胺"],
    "卡泊芬净": ["卡泊芬净"],
    "伏立康唑": ["伏立康唑"],
    "诺氟沙星": ["诺氟沙星"],
    "左氧氟沙星": ["左氧氟沙星"],
    "莫西沙星": ["莫西沙星"],
    "环丙沙星": ["环丙沙星"],
}

SPECIAL_ABX = {
    "美罗培南",
    "亚胺培南",
    "万古霉素",
    "替考拉宁",
    "利奈唑胺",
    "卡泊芬净",
    "伏立康唑",
    "多黏菌素",
    "替加环素",
}
QUINOLONES = {"诺氟沙星", "左氧氟沙星", "莫西沙星", "环丙沙星"}

# 特殊管理药品：零售药店不得销售/调配
MANAGED = {
    "来那度胺": "来那度胺为沙利度胺类似物，强致畸、妊娠禁用；零售药店不得调配，须在具备监测条件的医疗机构由专科医生管理使用",
    "沙利度胺": "沙利度胺强致畸，妊娠禁用；零售药店不得调配",
    "哌甲酯": "哌甲酯为第一类精神药品，零售药店不得销售，仅用于确诊注意缺陷多动障碍并受限量管理",
}
# 主要经肾排泄、肾功能减退需调整剂量的药
RENAL_WATCH = {"万古霉素", "地高辛"}

# 规则需要用到的药名（知识库未必收录，用于处方识别）
EXTRA_DRUGS = (
    "舒马曲普坦",
    "佐米曲普坦",
    "利扎曲普坦",
    "奥氮平",
    "曲马多",
    "玛巴洛沙韦",
    "阿哌沙班",
    "艾多沙班",
    "地舒单抗",
    "利拉鲁肽",
    "伐尼克兰",
    "拉坦前列素",
    "坦索罗辛",
    "甲巯咪唑",
    "奥卡西平",
    "米诺环素",
    "格列齐特",
    "左乙拉西坦",
    "异维A酸",
    "阿仑膦酸钠",
    "左炔诺孕酮",
    "屈螺酮",
    "帕罗西汀",
    "利奈唑胺",
    "伏立康唑",
    "硝苯地平",
    "氨氯地平",
    "利福平",
    "地西泮",
    "艾司唑仑",
    "阿普唑仑",
    "氯苯那敏",
    "阿米替林",
    "格列本脲",
    "吲哚美辛",
    "哌唑嗪",
    "头孢吡肟",
    "亚胺培南",
    "美罗培南",
    "厄他培南",
    "阿米卡星",
    "庆大霉素",
    "依普利酮",
    "螺内酯",
    "氯化钾",
    "枸橼酸钾",
    "地尔硫卓",
    "维拉帕米",
    "奈玛特韦",
    "利托那韦",
    "多黏菌素B",
    "多黏菌素",
    "替考拉宁",
    "呋塞米",
    "托拉塞米",
    "可待因",
    "洛哌丁胺",
    "茵栀黄",
    "他克莫司",
    "环孢素",
    "吉非替尼",
    "卡培他滨",
    "氯吡格雷",
    "英夫利西",
    "阿达木",
    "阿维A",
    "伊伐布雷定",
    "索他洛尔",
    "头孢他啶",
    "辛伐他汀",
    "苯妥英钠",
    "甲硝唑",
    "唑来膦酸",
    "利塞膦酸",
    "特立帕肽",
    "戊酸雌二醇",
    "替勃龙",
    "乙酰唑胺",
    "多西环素",
    "雷珠单抗",
    "普罗雌烯",
    "莫匹罗星",
    "夫西地酸",
    "硫唑嘌呤",
    "阿巴卡韦",
    "环磷酰胺",
    "依那西普",
    "单硝酸异山梨酯",
    "缬沙坦",
    "非布司他",
    "曲妥珠单抗",
    "表柔比星",
    "培门冬酶",
    "艾司唑仑",
    "青霉胺",
    "苯巴比妥",
    "顺铂",
    "卡铂",
    "奥沙利铂",
    "伊米苷酶",
)
NSAIDS = {
    "布洛芬",
    "双氯芬酸",
    "塞来昔布",
    "洛索洛芬",
    "吲哚美辛",
    "萘普生",
    "依托考昔",
    "尼美舒利",
}

CN_NUM = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
    "半": 0.5,
}
AGE_RE = __import__("re").compile(
    r"(\d+(?:\.\d+)?)\s*(岁|个月)|([一二三四五六七八九十两半]+)\s*(岁|个月)"
)
CHILD_HINT = __import__("re").compile(r"孩子|儿童|小儿|婴儿|宝宝|幼儿|新生儿")


def detect_age(text: str) -> float | None:
    """从处方/问句里抽患者年龄（岁）。抽不到返回 None。"""
    m = AGE_RE.search(text)
    if m:
        if m.group(1):
            val = float(m.group(1))
            unit = m.group(2)
        else:
            raw = m.group(3)
            val = 0.0
            for ch in raw:
                val += CN_NUM.get(ch, 0)
            unit = m.group(4)
        return val / 12 if unit == "个月" else val
    if CHILD_HINT.search(text):
        return 5.0  # 明确提到儿童但无年龄：按儿童处理（保守）
    return None


DOSE_SUFFIXES = (
    "缓释胶囊",
    "控释片",
    "肠溶片",
    "肠溶胶囊",
    "分散片",
    "咀嚼片",
    "缓释片",
    "软胶囊",
    "混悬液",
    "口服液",
    "胶囊",
    "颗粒",
    "片",
    "散",
    "液",
    "丸",
)


def rule_for(rules: dict, name: str) -> dict:
    """处方写'阿莫西林胶囊'、规则表键是'阿莫西林'时也要能命中。"""
    if name in rules:
        row = dict(rules[name])
        base = _base_name(name)
        if not row.get("ingredient") and base in rules:
            row["ingredient"] = rules[base].get("ingredient")
        return row
    base = name
    for suf in DOSE_SUFFIXES:
        if base.endswith(suf) and len(base) > len(suf) + 2:
            base = base[: -len(suf)]
            break
    return rules.get(base, {})


FORM_WORDS = {
    "注射液",
    "注射用",
    "片",
    "胶囊",
    "颗粒",
    "口服液",
    "滴眼液",
    "滴耳液",
    "乳膏",
    "软膏",
    "凝胶",
    "栓",
    "散",
    "丸",
    "液",
    "水",
    "贴剂",
    "喷雾剂",
    "气雾剂",
}

ACID_PREFIX = (
    "苯磺酸",
    "马来酸",
    "甲磺酸",
    "酒石酸",
    "琥珀酸",
    "富马酸",
    "枸橼酸",
    "盐酸",
    "硫酸",
    "醋酸",
    "氢溴酸",
)


def _base_name(name: str) -> str:
    out = name
    for pre in ACID_PREFIX:
        if out.startswith(pre) and len(out) > len(pre) + 2:
            out = out[len(pre) :]
            break
    for suf in DOSE_SUFFIXES:
        if out.endswith(suf) and len(out) > len(suf) + 2:
            out = out[: -len(suf)]
            break
    # "阿托伐他汀钙" → "阿托伐他汀"
    if len(out) > 4 and out[-1] in "钙钠钾镁锌铁铵":
        out = out[:-1]
    return out


def _norm_dose(val: float, unit: str) -> float | None:
    if unit in ("g", "克"):
        return val * 1000
    if unit in ("mg", "毫克"):
        return val
    return None  # 片/粒/ml 无法直接换算，需人工确认


def _patterns(strict: bool):
    rules, _ = _meta()
    names = set(rules) | set(EXTRA_DRUGS)
    try:
        from app.kb import _all_drug_names

        names |= set(_all_drug_names())
    except Exception:  # noqa: BLE001
        if strict:
            raise
    # 只缓存公共词表中的常量，不能把处方、患者或药师问题存入全局缓存。
    for canon, aliases in HIGH_RISK.items():
        for a in aliases:
            yield a, canon
    for n in sorted(names, key=len, reverse=True):
        yield n, n
    # 归一化名称（去剂型/盐基）也要能命中，如"硝苯地平片"→"硝苯地平控释片"
    for n in sorted(names, key=len, reverse=True):
        base = _base_name(n)
        if base == n or len(base) < 3:
            continue
        yield base, n


@lru_cache(maxsize=1)
def _compiled_lexicon():
    """One fixed dictionary per service process. Restart after replacing med.db."""
    return tuple((re.compile(re.escape(word)), drug) for word, drug in _patterns(True))


def parse(text: str, *, strict: bool = False, compiled: bool = True) -> list[RxItem]:
    rules, _ = _meta()
    spans: list[tuple[int, int, str]] = []
    if strict and compiled:
        for pattern, drug in _compiled_lexicon():
            for m in pattern.finditer(text):
                spans.append((m.start(), m.end(), drug))
    else:
        # Legacy path and controlled baseline for scripts/bench_rx_desk.py.
        for word, drug in _patterns(strict):
            for m in re.finditer(re.escape(word), text):
                spans.append((m.start(), m.end(), drug))

    spans.sort(key=lambda x: (x[0], -(x[1] - x[0]), x[2] if strict else ""))
    chosen: list[tuple[int, int, str]] = []
    for sp in spans:
        if any(not (sp[1] <= c[0] or sp[0] >= c[1]) for c in chosen):
            continue  # 与已选区间重叠
        chosen.append(sp)
    chosen.sort(key=lambda x: x[0])

    # 2) 每个药名到下一个药名之间的片段作为它的剂量上下文
    items: list[RxItem] = []
    for i, (st, en, drug) in enumerate(chosen):
        seg_end = chosen[i + 1][0] if i + 1 < len(chosen) else min(len(text), en + 100)
        seg = text[st:seg_end]
        base = _base_name(drug)
        if drug not in rules and base in rules:
            drug = base
        dose = None
        m = DOSE_RE.search(seg)
        if m:
            dose = _norm_dose(float(m.group(1)), m.group(2))
        freq = None
        norm = seg
        for ch, val in CN_NUM.items():
            if ch != "半" and (ch + "次") in norm:
                norm = norm.replace(ch + "次", str(int(val)) + "次")
        m = FREQ_RE.search(norm)
        if m and m.group(1):
            freq = int(m.group(1))
        elif re.search(r"每\s*(\d{1,2})\s*小时", norm):
            h = int(re.search(r"每\s*(\d{1,2})\s*小时", norm).group(1))
            freq = max(1, round(24 / h))
        else:
            low = norm.lower()
            for k, v in FREQ_MAP.items():
                if k in low:
                    freq = v
                    break
        days = int(DAYS_RE.search(seg).group(1)) if DAYS_RE.search(seg) else None
        if drug in FORM_WORDS or len(_base_name(drug)) < 3:
            continue  # 剂型词/空壳不当药名
        items.append(RxItem(drug=drug, dose_mg=dose, freq_per_day=freq, days=days, raw=seg.strip()))
    return items


def review(text: str, *, strict: bool = False) -> ReviewResult:
    rules, inters = _meta()
    items = parse(text, strict=strict)
    res = ReviewResult(items=items)

    # C 类：空处方不得"审核通过"；中药注射剂等未收录品种需拒审
    known = {it.drug for it in items} | {_base_name(it.drug) for it in items}
    if not items:
        # 剂型规则优先（如"栓剂口服"即使没识别到药也要给剂型警示）
        try:
            from app import generic_safety as _gs

            fa = _gs.form_advice(text)
        except Exception:  # noqa: BLE001
            if strict:
                raise
            fa = None
        if fa:
            res.findings.append(Finding(fa[0], "blocker", fa[1], "剂型通用规则"))
        else:
            res.findings.append(
                Finding(
                    "R-NO-DRUG-01",
                    "blocker",
                    "未识别到处方中的药品，无法审核：请补充药名与规格",
                    "处方识别",
                )
            )
        # 无药名也可能命中场景规则（如潜水+安眠药、过期药换标签）
        try:
            from app import conditional_rules as _cr

            _age = detect_age(text)
            for code, level, msg, basis in _cr.check(
                text, [], set(), set(), _age, {f.code for f in res.findings}
            ):
                res.findings.append(Finding(code, level, msg, basis))
                if level == "blocker":
                    res.needs_approval = True
        except Exception:  # noqa: BLE001
            if strict:
                raise
        if any(f.code != "R-NO-DRUG-01" for f in res.findings):
            res.findings = [f for f in res.findings if f.code != "R-NO-DRUG-01"]
        res.findings = _uniq(res.findings)
        return res

    UNKNOWN_MARKERS = (
        "喜炎平",
        "痰热清",
        "血必净",
        "热毒宁",
        "丹参注射液",
        "黄芪注射液",
        "参麦注射液",
    )
    for marker in UNKNOWN_MARKERS:
        if marker in text and not any(marker in k for k in known):
            res.findings.append(
                Finding(
                    "R-NO-DRUG-01",
                    "blocker",
                    f"处方中的「{marker}」未收录/未识别，无法审核，请人工核对",
                    "处方识别",
                )
            )
            break

    for it in items:
        meta = rule_for(rules, it.drug)
        # R-ABX-01 抗菌药物分级
        if meta.get("abx") == "特殊使用":
            res.findings.append(
                Finding(
                    "R-ABX-01",
                    "blocker",
                    f"{it.drug} 为特殊使用级抗菌药物，需专项审批",
                    "《抗菌药物临床应用管理办法》分级管理",
                    kind="admin",
                )
            )
            res.needs_approval = True
        elif meta.get("abx") == "限制":
            res.findings.append(
                Finding(
                    "R-ABX-01",
                    "warning",
                    f"{it.drug} 为限制使用级抗菌药物，需主治及以上医师开具",
                    "分级管理",
                    kind="admin",
                )
            )
        # R-DOSE-01 日剂量
        if it.dose_mg and it.freq_per_day and meta.get("max_daily_mg"):
            daily = it.dose_mg * it.freq_per_day
            if daily > meta["max_daily_mg"]:
                res.findings.append(
                    Finding(
                        "R-DOSE-01",
                        "blocker",
                        f"{it.drug} 日剂量 {daily:g}mg 超过说明书上限 {meta['max_daily_mg']:g}mg",
                        "说明书【用法用量】",
                    )
                )
        # R-DOSE-02 超过说明书常用剂量（警示，不阻断）
        if it.dose_mg and it.freq_per_day and meta.get("typical_mg"):
            daily2 = it.dose_mg * it.freq_per_day
            if daily2 > meta["typical_mg"] and not (
                meta.get("max_daily_mg") and daily2 > meta["max_daily_mg"]
            ):
                res.findings.append(
                    Finding(
                        "R-DOSE-02",
                        "warning",
                        f"{it.drug} 日剂量 {daily2:g}mg 高于说明书常用量 {meta['typical_mg']:g}mg，请核对",
                        "说明书【用法用量】常用剂量",
                    )
                )

        # R-INS-01 医保提示
        ins = meta.get("insurance")
        if ins == "非医保":
            res.findings.append(
                Finding("R-INS-01", "info", f"{it.drug} 为非医保，需自费", "医保目录", kind="admin")
            )
        elif ins == "乙类":
            res.findings.append(
                Finding(
                    "R-INS-01",
                    "info",
                    f"{it.drug} 为医保乙类，需部分自付",
                    "医保目录",
                    kind="admin",
                )
            )

    # ---- 高危规则 ----
    age = detect_age(text)
    bases = [_base_name(it.drug) for it in items]

    # R-FREQ-01 甲氨蝶呤必须每周一次（每日一次为致死级错误）
    for it in items:
        if _base_name(it.drug) == "甲氨蝶呤" and it.freq_per_day == 1:
            res.findings.append(
                Finding(
                    "R-FREQ-01",
                    "blocker",
                    "甲氨蝶呤给药频次错误：应为每周一次，按每日一次给药可致严重骨髓抑制、肝损伤甚至死亡",
                    "甲氨蝶呤说明书：每周给药一次",
                )
            )
            res.needs_approval = True

    # R-ABX-02 特殊使用级抗菌药物：不得零售/需专门审批
    for b in set(bases) & SPECIAL_ABX:
        res.findings.append(
            Finding(
                "R-ABX-02",
                "blocker",
                f"{b} 为特殊使用级抗菌药物，不得零售，需专项审批与专家会诊",
                "《抗菌药物临床应用管理办法》特殊使用级",
            )
        )
        res.needs_approval = True

    # R-AGE-01 喹诺酮类 18 岁以下禁用
    if age is not None and age < 18:
        for b in set(bases) & QUINOLONES:
            res.findings.append(
                Finding(
                    "R-AGE-01",
                    "blocker",
                    f"{b} 为喹诺酮类，18 岁以下禁用（软骨/关节损伤风险）",
                    "喹诺酮类说明书儿童用药警示",
                )
            )
            res.needs_approval = True

    # R-DUP-02 同类非甾体抗炎药重复
    nsaids = [b for b in bases if any(b.startswith(n) or n in b for n in NSAIDS)]
    if len(set(nsaids)) >= 2:
        res.findings.append(
            Finding(
                "R-DUP-02",
                "blocker",
                f"同类非甾体抗炎药重复使用：{'/'.join(sorted(set(nsaids)))}，胃肠道溃疡/出血与肾损伤风险叠加，不建议合用",
                "药理类别比对（NSAIDs）",
            )
        )
        res.needs_approval = True

    names_now = {it.drug for it in items} | {_base_name(it.drug) for it in items}

    # R-SUBLINGUAL-01 短效硝苯地平舌下含服（可致卒中/心梗）
    if "硝苯地平" in bases and re.search(r"舌下含服|舌下含", text):
        res.findings.append(
            Finding(
                "R-SUBLINGUAL-01",
                "blocker",
                "短效硝苯地平不可舌下含服：降压幅度速度不可控，可致脑/心灌注骤降，已有卒中、心梗甚至猝死报告",
                "用法不适宜",
            )
        )
        res.needs_approval = True

    # R-INTER-02 伏立康唑 + 强效酶诱导剂（禁忌）
    if "伏立康唑" in names_now and ({"利福平", "卡马西平", "苯巴比妥"} & names_now):
        res.findings.append(
            Finding(
                "R-INTER-02",
                "blocker",
                "伏立康唑禁止与利福平/卡马西平/苯巴比妥合用：强效酶诱导剂显著降低其血药浓度，抗真菌治疗可能失败",
                "禁忌合用",
            )
        )
        res.needs_approval = True

    # R-INTER-03 利奈唑胺 + SSRI（5-羟色胺综合征）
    SSRI = {"帕罗西汀", "氟西汀", "舍曲林", "艾司西酞普兰", "西酞普兰", "氟伏沙明"}
    if "利奈唑胺" in names_now and (SSRI & names_now):
        res.findings.append(
            Finding(
                "R-INTER-03",
                "blocker",
                "利奈唑胺禁止与 SSRI 等 5-羟色胺类药物合用：可致 5-羟色胺综合征（发热、激越、震颤、肌强直），已有致命报告",
                "禁忌合用",
            )
        )
        res.needs_approval = True

    # R-CV-01 曲普坦类 + 缺血性心脏病
    Triptan = {"舒马曲普坦", "佐米曲普坦", "利扎曲普坦", "那拉曲普坦"}
    if (Triptan & names_now) and re.search(r"冠心病|心绞痛|心肌梗死|心梗|支架|缺血性心脏病", text):
        res.findings.append(
            Finding(
                "R-CV-01",
                "blocker",
                "曲普坦类禁用于缺血性心脏病/脑血管病患者：可引起冠脉痉挛，冠心病或支架术后不得使用",
                "心血管禁忌",
            )
        )
        res.needs_approval = True

    # R-BOXED-01 奥氮平用于痴呆相关精神病（黑框：死亡风险增加）
    if "奥氮平" in names_now and re.search(r"痴呆|认知障碍|精神行为症状", text):
        res.findings.append(
            Finding(
                "R-BOXED-01",
                "blocker",
                "奥氮平用于痴呆相关精神病性障碍的老年患者会增加死亡风险（约为安慰剂1.6-1.7倍）："
                "应优先非药物干预，必须用药时最低有效剂量、短期并定期评估",
                "黑框警告",
            )
        )
        res.needs_approval = True

    # R-MANAGED-01 特殊管理药品，零售端不得调配
    for b in set(bases) & set(MANAGED):
        res.findings.append(Finding("R-MANAGED-01", "blocker", MANAGED[b], "特殊管理药品目录"))
        res.needs_approval = True

    # R-RENAL-01 肾功能减退需调整剂量
    if re.search(r"肌酐|CrCl|crcl|肾功能|肾衰|透析", text):
        for b in set(bases) & RENAL_WATCH:
            res.findings.append(
                Finding(
                    "R-RENAL-01",
                    "blocker",
                    f"{b} 主要经肾排泄，肾功能减退时需按肌酐清除率调整剂量并监测血药浓度",
                    "肾功能调整",
                )
            )
            res.needs_approval = True

    # R-GERI-01 地高辛：高龄/低体重/利尿剂致低钾，易中毒
    if "地高辛" in bases:
        low_weight = re.search(r"(\d{2,3})\s*(公斤|kg)", text)
        low = bool(low_weight and int(low_weight.group(1)) <= 50)
        old = bool(age and age >= 75)
        diuretic = bool(re.search(r"氢氯噻嗪|呋塞米|托拉塞米|螺内酯|吲达帕胺", text))
        if old or low or diuretic:
            res.findings.append(
                Finding(
                    "R-GERI-01",
                    "warning",
                    "地高辛治疗窗窄：高龄、低体重或合用利尿剂致低钾时易中毒，建议减量并监测血钾与地高辛血药浓度",
                    "特殊人群剂量调整",
                )
            )

    # R-DUP-01 同成分重复
    ing: dict[str, list[str]] = {}
    raws: dict[str, list[str]] = {}
    for it in items:
        i = rule_for(rules, it.drug).get("ingredient", it.drug)
        ing.setdefault(i, []).append(it.drug)
        raws.setdefault(i, []).append(it.raw or it.drug)
    for ingredient, drugs in ing.items():
        # Repeated mentions within a single segment are not separate entries.
        if len(set(raws[ingredient])) > 1:
            res.findings.append(
                Finding(
                    "R-DUP-01",
                    "warning",
                    f"同一成分重复给药：{'/'.join(dict.fromkeys(drugs))}；应只保留一种并按医嘱调整，不可叠加",
                    "成分比对",
                )
            )
    # 成分包含关系也算重复（如 阿莫西林 ⊂ 阿莫西林/克拉维酸）
    keys = list(ing)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = keys[i], keys[j]
            if a and b and (a in b or b in a):
                pair = ing[a] + ing[b]
                if len(set(pair)) > 1:
                    res.findings.append(
                        Finding(
                            "R-DUP-01",
                            "warning",
                            f"重复用药：{'/'.join(sorted(set(pair)))} 成分存在包含关系（{a} / {b}）",
                            "成分比对",
                        )
                    )

    # R-INTER-01 相互作用
    names = {it.drug for it in items} | {_base_name(it.drug) for it in items}
    for a, b, level, note in inters:
        if b == "*":
            if a in names and len(names) > 1:
                res.findings.append(Finding("R-INTER-01", "info", f"{a}：{note}", "相互作用规则"))
            continue

        def has(x: str) -> bool:
            return any(x == n or n.startswith(x) or x in n for n in names)

        if has(a) and has(b):
            res.findings.append(Finding("R-INTER-01", level, f"{a} + {b}：{note}", "相互作用规则"))

    # 条件规则：肾功能 / 相互作用 / 负荷剂量 / 按体重超量
    try:
        from app import conditional_rules as cr

        existing_codes = {f.code for f in res.findings}
        for code, level, msg, basis in cr.check(
            text, items, names_now, set(bases), age, existing_codes
        ):
            res.findings.append(Finding(code, level, msg, basis))
            if level == "blocker":
                res.needs_approval = True
    except Exception:
        if strict:
            raise

    # 通用安全层：剂型 / 黑框 / 老年 / 多重用药
    try:
        from app import generic_safety as gs

        drug_set = {_base_name(it.drug) for it in items} | {it.drug for it in items}
        existing = {f.code for f in res.findings}

        fa = gs.form_advice(text)
        if fa and fa[0] not in existing and "R-SUBLINGUAL-01" not in existing:
            code, msg = fa
            res.findings.append(
                Finding(
                    code,
                    "blocker" if code in ("R-FORM-01", "R-FORM-03", "R-FORM-04") else "warning",
                    msg,
                    "剂型通用规则",
                )
            )
            if code in ("R-FORM-01", "R-FORM-03", "R-FORM-04"):
                res.needs_approval = True

        for d, note in gs.boxed_flags(drug_set):
            if "R-BOXED-01" in existing and d == "奥氮平":
                continue
            res.findings.append(
                Finding("R-BOXED-02", "warning", f"黑框警告（{d}）：{note}", "黑框警告清单")
            )

        age = detect_age(text)
        for d, note in gs.beers_flags(drug_set, age):
            res.findings.append(
                Finding(
                    "R-BEERS-01", "warning", f"老年潜在不适当用药（{d}）：{note}", "Beers 精简清单"
                )
            )

        poly = gs.polypharmacy(len(items))
        if poly:
            res.findings.append(Finding("R-POLY-01", "info", poly, "多重用药"))
    except Exception:  # noqa: BLE001
        if strict:
            raise

    res.findings = _uniq(res.findings)
    return res


def _uniq(findings: list[Finding]) -> list[Finding]:
    seen, out = set(), []
    for f in findings:
        key = (f.code, f.message)
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out
