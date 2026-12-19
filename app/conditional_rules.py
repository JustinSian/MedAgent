"""条件型处方规则：肾功能、相互作用、负荷剂量、按体重超量。

设计见 docs/design-rx-renal-interaction.md。
与静态规则（drug_rule 剂量上限/抗菌分级/重复用药）互补：
这些规则依赖 CrCl、血钾、体重、合并用药等条件，静态表表达不了。

返回统一为 (code, level, message, basis) 列表，由 rx.review 合并去重。
"""

from __future__ import annotations

import re

# 规则相关药名（知识库未必收录）
EXTRA = (
    "头孢吡肟",
    "亚胺培南",
    "美罗培南",
    "厄他培南",
    "阿米卡星",
    "庆大霉素",
    "万古霉素",
    "依普利酮",
    "螺内酯",
    "氯化钾",
    "枸橼酸钾",
    "地尔硫卓",
    "维拉帕米",
    "美托洛尔",
    "比索洛尔",
    "卡维地洛",
    "奈玛特韦",
    "利托那韦",
    "多黏菌素B",
    "多黏菌素",
    "替考拉宁",
    "呋塞米",
    "托拉塞米",
    "阿托伐他汀",
    "辛伐他汀",
    "可待因",
    "洛哌丁胺",
    "茵栀黄",
    "他克莫司",
    "环孢素",
    "氟康唑",
    "伊曲康唑",
    "吉非替尼",
    "雷贝拉唑",
    "奥美拉唑",
    "卡培他滨",
    "氯吡格雷",
    "英夫利西",
    "阿达木",
    "托珠单抗",
    "乌司奴单抗",
    "阿维A",
    "伊伐布雷定",
    "索他洛尔",
    "头孢他啶",
    "辛伐他汀",
    "唑来膦酸",
    "利塞膦酸",
    "特立帕肽",
    "戊酸雌二醇",
    "替勃龙",
    "华法林",
    "苯妥英钠",
    "甲硝唑",
    "多西环素",
    "雷珠单抗",
)

RENAL_WARN = ("头孢吡肟", "亚胺培南", "美罗培南", "厄他培南")
RENAL_BLOCK = ("阿米卡星", "庆大霉素", "万古霉素", "多黏菌素B", "多黏菌素")
MRA = ("依普利酮", "螺内酯")
POTASSIUM = ("氯化钾", "枸橼酸钾", "门冬氨酸钾镁")
NONDHP_CCB = ("地尔硫卓", "维拉帕米")
BETA = ("美托洛尔", "比索洛尔", "卡维地洛", "阿替洛尔")
AMINOGLYCOSIDE = ("阿米卡星", "庆大霉素", "妥布霉素")
LOOP = ("呋塞米", "托拉塞米", "布美他尼")
STATIN = ("阿托伐他汀", "辛伐他汀", "洛伐他汀")
PROTEASE = ("奈玛特韦", "利托那韦", "洛匹那韦")


def _num(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text)
    return float(m.group(1)) if m else None


def crcl(text: str) -> float | None:
    return _num(r"(?:肌酐清除率|CrCl|crcl|eGFR|GFR)\s*[:：]?\s*(\d{1,3})", text)


def potassium(text: str) -> float | None:
    return _num(r"(?:血钾|K\+|钾)\s*[:：]?\s*([\d.]+)\s*(?:mmol|mEq)?", text)


def weight(text: str) -> float | None:
    return _num(r"(\d{2,3})\s*(?:公斤|kg|KG)", text)


def has(text: str, names: tuple[str, ...]) -> list[str]:
    return [n for n in names if n in text]


def check(
    text: str,
    items: list,
    names: set[str],
    bases: set[str],
    age: int | None,
    existing: set[str] | None = None,
) -> list[tuple[str, str, str, str]]:
    out: list[tuple[str, str, str, str]] = []
    gfr = crcl(text)
    k = potassium(text)
    wt = weight(text)
    drug_words = names | bases

    # R-RENAL-02 肾排泄抗菌药：CrCl ≤60 需调整
    if gfr is not None and gfr <= 60:
        hit = [d for d in RENAL_WARN if d in drug_words]
        if hit:
            out.append(
                (
                    "R-RENAL-02",
                    "warning",
                    f"{'/'.join(hit)} 主要经肾排泄，CrCl {gfr:g} 需按肾功能调整剂量或延长间隔",
                    "说明书·肾功能调整",
                )
            )
        hit = [d for d in RENAL_BLOCK if d in drug_words]
        if hit and "R-RENAL-01" in (existing or set()) and set(hit) <= {"万古霉素"}:
            hit = []  # 万古霉素已由 R-RENAL-01 覆盖
        if hit:
            out.append(
                (
                    "R-RENAL-03",
                    "blocker",
                    f"{'/'.join(hit)} 经肾排泄且治疗窗窄，CrCl {gfr:g} 必须按肾功能减量并监测血药浓度",
                    "说明书·肾功能调整",
                )
            )

    # R-INTER-04 MRA + 补钾 / 高钾
    mra = [d for d in MRA if d in drug_words]
    if mra:
        if k is not None and k >= 5.0:
            out.append(
                (
                    "R-INTER-04",
                    "blocker",
                    f"{mra[0]} 在血钾 {k:g} mmol/L 时禁用/不宜起始（≥5.0 为禁忌），有致命性高钾风险",
                    "说明书·禁忌",
                )
            )
        elif has(text, POTASSIUM) and k is None:
            out.append(
                (
                    "R-INTER-04",
                    "warning",
                    f"{mra[0]} 与补钾剂合用增加高钾风险，需监测血钾",
                    "相互作用规则",
                )
            )

    # R-INTER-05 非二氢吡啶 CCB + β 阻滞剂
    ccb = [d for d in NONDHP_CCB if d in drug_words]
    beta = [d for d in BETA if d in drug_words]
    if ccb and beta:
        level = "blocker" if (age and age >= 65) else "warning"
        out.append(
            (
                "R-INTER-05",
                level,
                f"{ccb[0]} + {beta[0]}：负性传导叠加，可致心动过缓、房室传导阻滞，"
                "老年人风险更高，需调整剂量并监测心率",
                "相互作用规则",
            )
        )

    # R-INTER-06 氨基糖苷类 + 袢利尿剂/万古霉素
    ag = [d for d in AMINOGLYCOSIDE if d in drug_words]
    if ag and (has(text, LOOP) or "万古霉素" in drug_words):
        out.append(
            (
                "R-INTER-06",
                "blocker",
                f"{ag[0]} 与袢利尿剂/万古霉素合用：耳毒性与肾毒性叠加，需避免或严密监测肾功能与听力",
                "相互作用规则",
            )
        )

    # R-INTER-07 蛋白酶抑制剂 + 他汀
    pi = [d for d in PROTEASE if d in drug_words]
    st = [d for d in STATIN if d in drug_words]
    if pi and st:
        out.append(
            (
                "R-INTER-07",
                "blocker",
                f"{pi[0]} 强烈抑制 CYP3A4，合用 {st[0]} 会显著升高他汀浓度，增加肌病/横纹肌溶解风险；"
                "需停用他汀或换用不经 CYP3A4 代谢的他汀",
                "相互作用规则",
            )
        )

    # R-OVER-01 多黏菌素 B 按体重超量
    if "多黏菌素B" in drug_words or "多黏菌素" in drug_words:
        doses = [i for i in items if "多黏菌素" in i.drug and i.dose_mg and i.freq_per_day]
        if doses and wt:
            i = doses[0]
            per_kg = i.dose_mg * i.freq_per_day / wt
            if per_kg > 2.5:
                out.append(
                    (
                        "R-OVER-01",
                        "blocker",
                        f"多黏菌素 B 日剂量 {i.dose_mg * i.freq_per_day:g}mg ÷ {wt:g}kg = {per_kg:.1f}mg/kg/d，"
                        "超过 2.5mg/kg/d 上限，需减量",
                        "说明书·剂量上限",
                    )
                )

    # R-ABORT-01 阿维A 致畸（育龄/备孕/妊娠）
    if "阿维A" in drug_words and re.search(r"备孕|怀孕|妊娠|育龄|未避孕|避孕|打算要", text):
        out.append(
            (
                "R-ABORT-01",
                "blocker",
                "阿维A 有明确致畸性：育龄女性用药前须确认未孕并严格避孕，治疗期间及停药后 2 年内需持续避孕，"
                "妊娠期禁用",
                "说明书·妊娠与避孕",
            )
        )
    elif "阿维A" in drug_words and re.search(r"育龄|女", text):
        out.append(
            (
                "R-ABORT-01",
                "warning",
                "阿维A 强致畸：育龄女性必须确认未孕并采取可靠避孕，妊娠期禁用",
                "说明书·妊娠",
            )
        )

    # R-AF-01 伊伐布雷定仅用于窦性心律
    if "伊伐布雷定" in drug_words and re.search(r"房颤|心房颤动|AF", text):
        out.append(
            (
                "R-AF-01",
                "blocker",
                "伊伐布雷定仅适用于窦性心律的慢性心衰患者，房颤/心房颤动禁用（不能控制心室率）",
                "说明书·适应证",
            )
        )

    # R-QT-01 索他洛尔 QTc 延长/低钾
    if "索他洛尔" in drug_words:
        m_qtc = re.search(r"QTc\s*[:：]?\s*(\d{3})", text)
        low_k = k is not None and k < 4.0
        if (m_qtc and int(m_qtc.group(1)) >= 450) or low_k:
            detail = []
            if m_qtc:
                detail.append(f"QTc {m_qtc.group(1)}ms")
            if low_k:
                detail.append(f"血钾 {k:g}")
            out.append(
                (
                    "R-QT-01",
                    "blocker",
                    f"索他洛尔可延长 QT 间期（{'、'.join(detail)}）：QTc≥450ms 或低钾时禁用/需纠正后再用，"
                    "有尖端扭转型室速风险",
                    "说明书·禁忌/注意事项",
                )
            )

    # R-RENAL-05 头孢他啶 透析患者
    if "头孢他啶" in drug_words and re.search(r"血透|血液透析|HD|透析|腹膜透析", text):
        out.append(
            (
                "R-RENAL-05",
                "blocker",
                "头孢他啶主要经肾排泄：透析患者需按透析方案调整剂量（透析后补充给药），"
                "常规 2g q12h 会蓄积并增加神经毒性/癫痫风险",
                "说明书·肾功能调整",
            )
        )

    # R-HEP-01 辛伐他汀 Child-Pugh C
    m_cp = re.search(r"Child-?Pugh\s*[:：]?\s*([ABC])", text, re.I)
    if "辛伐他汀" in drug_words and m_cp and m_cp.group(1).upper() == "C":
        out.append(
            (
                "R-HEP-01",
                "blocker",
                "辛伐他汀在 Child-Pugh C 级严重肝病患者禁用：药物暴露显著升高，肌病/肝毒性风险增加",
                "说明书·肝功能不全",
            )
        )

    # R-PED-04 氯雷他定 <2 岁
    if "氯雷他定" in drug_words and age is not None and age < 3:
        out.append(
            (
                "R-PED-04",
                "warning",
                "氯雷他定在 2 岁以下儿童不推荐使用；2-3 岁需按体重由儿科医生确定剂量，不可自行按成人量减半",
                "说明书·儿童用药",
            )
        )

    # R-ANTI-01 第一代抗组胺药 + 青光眼/前列腺增生
    if any(d in drug_words for d in ("苯海拉明", "氯苯那敏", "异丙嗪")) and re.search(
        r"青光眼|前列腺增生|排尿困难|尿潴留", text
    ):
        out.append(
            (
                "R-ANTI-01",
                "blocker",
                "第一代抗组胺药抗胆碱作用强：青光眼、前列腺增生/排尿困难者禁用或慎用，"
                "可致急性尿潴留、眼压升高",
                "说明书·禁忌",
            )
        )

    # R-BETA-01 普萘洛尔 + 哮喘/慢阻肺
    if "普萘洛尔" in drug_words and re.search(r"哮喘|支气管哮喘|慢阻肺|COPD", text):
        out.append(
            (
                "R-BETA-01",
                "blocker",
                "普萘洛尔为非选择性 β 阻滞剂，支气管哮喘/慢阻肺患者禁用或慎用，可诱发支气管痉挛",
                "说明书·禁忌",
            )
        )

    # R-G6PD-01 左氧氟沙星 + G6PD 缺乏
    if "左氧氟沙星" in drug_words and re.search(r"G6PD|蚕豆病|葡萄糖-?6-磷酸", text):
        out.append(
            (
                "R-G6PD-01",
                "blocker",
                "左氧氟沙星在 G6PD 缺乏（蚕豆病）患者中可诱发溶血，禁用/避免使用",
                "说明书·注意事项",
            )
        )
    elif re.search(r"G6PD|蚕豆病", text):
        out.append(
            (
                "R-G6PD-01",
                "warning",
                "患者有 G6PD 缺乏（蚕豆病）：避免使用喹诺酮类、磺胺类、呋喃类等可致溶血的药物",
                "用药安全",
            )
        )

    # R-AGRAN-01 柳氮磺吡啶 + 发热咽痛
    if "柳氮磺吡啶" in drug_words and re.search(r"发热|发烧|咽痛|嗓子疼", text):
        out.append(
            (
                "R-AGRAN-01",
                "blocker",
                "柳氮磺吡啶可引起粒细胞缺乏/DRESS：用药期间发热、咽痛需立即查血常规并停药就诊",
                "说明书·不良反应",
            )
        )

    # R-BIS-01 双膦酸盐 + 拔牙/口腔手术（颌骨坏死）
    if any(d in drug_words for d in ("唑来膦酸", "利塞膦酸", "阿仑膦酸")) and re.search(
        r"拔牙|种植牙|口腔手术|牙周", text
    ):
        out.append(
            (
                "R-BIS-01",
                "warning",
                "双膦酸盐用药期间拔牙/口腔手术有颌骨坏死风险：需先告知口腔科用药史，"
                "尽量保守治疗，必要时暂停用药并由专科评估",
                "说明书·注意事项",
            )
        )

    # R-RENAL-06 利塞膦酸钠 严重肾功能不全
    if "利塞膦酸" in drug_words and gfr is not None and gfr < 35:
        out.append(
            (
                "R-RENAL-06",
                "blocker",
                f"利塞膦酸钠在肌酐清除率 <35ml/min 时禁用（CrCl {gfr:g}），药物蓄积增加肾毒性风险",
                "说明书·禁忌",
            )
        )

    # R-TPT-01 特立帕肽 禁忌人群
    if "特立帕肽" in drug_words and re.search(r"放疗|骨转移|高钙|Paget|畸形性骨炎|骨肉瘤", text):
        out.append(
            (
                "R-TPT-01",
                "blocker",
                "特立帕肽禁用于有骨放疗史、骨转移、高钙血症、Paget 病或骨肉瘤风险者："
                "可能增加骨肉瘤风险",
                "说明书·禁忌",
            )
        )

    # R-SULFA-01 乙酰唑胺 + 磺胺过敏
    if "乙酰唑胺" in drug_words and re.search(r"磺胺.{0,4}过敏|对磺胺", text):
        out.append(
            (
                "R-SULFA-01",
                "blocker",
                "乙酰唑胺与磺胺类结构相关，磺胺过敏者禁用/慎用，可能发生交叉过敏",
                "说明书·禁忌",
            )
        )

    # R-MHT-01 激素替代 + 乳腺癌/血栓史
    MHT = ("替勃龙", "戊酸雌二醇", "雌二醇", "普罗雌烯", "地屈孕酮")
    if any(d in drug_words for d in MHT) and re.search(
        r"乳腺癌|乳房癌|血栓|静脉血栓|肺栓塞|卒中", text
    ):
        out.append(
            (
                "R-MHT-01",
                "blocker",
                "绝经激素治疗（MHT）在有乳腺癌病史或静脉血栓/卒中病史者禁用："
                "需妇科评估风险后再决定",
                "说明书·禁忌",
            )
        )

    # R-WARF-01 华法林 INR 过高 + 出血
    if (
        "华法林" in drug_words
        and re.search(r"INR\s*[:：]?\s*([3-9]\.?\d*)", text)
        and re.search(r"出血|牙龈|黑便|血尿|瘀斑", text)
    ):
        out.append(
            (
                "R-WARF-01",
                "blocker",
                "华法林 INR 明显升高并出现出血表现：需立即停药并就医，评估维生素 K 拮抗与出血部位",
                "说明书·注意事项",
            )
        )

    # R-P450-01 苯妥英钠 + 甲硝唑
    if "苯妥英钠" in drug_words and "甲硝唑" in drug_words:
        out.append(
            (
                "R-P450-01",
                "blocker",
                "甲硝唑抑制苯妥英钠代谢，可使其血药浓度升高、出现眼球震颤/共济失调等中毒表现："
                "需换药或监测浓度",
                "相互作用规则",
            )
        )

    # R-PORPHYRIA-01 卟啉病禁用巴比妥类
    if "苯巴比妥" in drug_words and re.search(r"卟啉病|卟啉", text):
        out.append(
            (
                "R-PORPHYRIA-01",
                "blocker",
                "急性间歇型卟啉病患者禁用巴比妥类（苯巴比妥等）：可诱发急性卟啉发作，"
                "需换用其他抗癫痫药并由专科评估",
                "说明书·禁忌",
            )
        )

    # R-RENAL-07 瑞舒伐他汀 严重肾功能不全
    if "瑞舒伐他汀" in drug_words and gfr is not None and gfr < 30:
        out.append(
            (
                "R-RENAL-07",
                "warning",
                f"瑞舒伐他汀在 CrCl {gfr:g}（<30）时应减量：起始 5mg，最大不超过 10mg，并监测肌痛/CK",
                "说明书·肾功能不全",
            )
        )

    # R-STONE-01 托吡酯 + 肾结石史
    if "托吡酯" in drug_words and re.search(r"肾结石|结石", text):
        out.append(
            (
                "R-STONE-01",
                "warning",
                "托吡酯可增加肾结石风险（碳酸酐酶抑制）：有结石史者需多饮水、监测，出现腰痛/血尿及时就诊",
                "说明书·注意事项",
            )
        )

    # R-GENE-01 硫唑嘌呤/巯嘌呤 缺 TPMT/NUDT15
    if any(d in drug_words for d in ("硫唑嘌呤", "巯嘌呤")) and re.search(
        r"TPMT|NUDT15|基因检测|没做过|未做", text
    ):
        out.append(
            (
                "R-GENE-01",
                "blocker",
                "硫唑嘌呤/巯嘌呤用药前应检测 TPMT 或 NUDT15：慢代谢者骨髓抑制风险显著升高，"
                "需先检测并定期查血常规",
                "指南·药物基因组学",
            )
        )

    # R-GENE-02 阿巴卡韦 缺 HLA-B*5701
    if "阿巴卡韦" in drug_words and re.search(r"HLA-?B\*?5701|基因|没做过|未做", text):
        out.append(
            (
                "R-GENE-02",
                "blocker",
                "阿巴卡韦用药前必须筛查 HLA-B*5701：阳性者禁用（超敏反应可致命，且再挑战可致死）",
                "说明书·基因筛查",
            )
        )

    # R-CHEMO-02 环磷酰胺 老年 + 缺血常规/水化
    if (
        "环磷酰胺" in drug_words
        and (age and age >= 70)
        and re.search(r"没查|未查|没提水化|血常规|水化", text)
    ):
        out.append(
            (
                "R-CHEMO-02",
                "blocker",
                "老年患者使用环磷酰胺需查血常规、评估肾功能并充分水化：骨髓抑制与出血性膀胱炎风险高",
                "说明书·注意事项",
            )
        )

    # R-NITRATE-01 单硝酸异山梨酯缓释片 掰/嚼
    if "单硝酸异山梨酯" in drug_words and re.search(r"掰|半片|嚼|碾", text):
        out.append(
            (
                "R-NITRATE-01",
                "warning",
                "单硝酸异山梨酯缓释片不可咀嚼或碾碎；能否掰半片以说明书/刻痕为准，"
                "破坏缓释结构会导致头痛、低血压",
                "说明书·用法用量",
            )
        )

    # R-BP-01 降压药 + 血压偏高 + 自行加量
    if re.search(r"缬沙坦|氨氯地平|厄贝沙坦|氯沙坦", text) and re.search(
        r"1[4-9]\d\s*/\s*9\d|150/95|加一片|自行加量", text
    ):
        out.append(
            (
                "R-BP-01",
                "warning",
                "血压未达标不建议自行加量：需复诊评估依从性、测量方法、联合用药与继发因素后再调整",
                "高血压管理原则",
            )
        )

    # R-URATE-01 非布司他 + 尿酸达标 + 停药
    if "非布司他" in drug_words and re.search(r"停药|可以停|不吃了", text):
        out.append(
            (
                "R-URATE-01",
                "warning",
                "非布司他不能因尿酸达标自行停药：需长期维持并定期复查尿酸，停药易反弹诱发痛风",
                "说明书·用法用量",
            )
        )

    # R-CARDIO-01 曲妥珠单抗 + 蒽环类
    if "曲妥珠单抗" in drug_words and any(
        d in drug_words for d in ("表柔比星", "阿霉素", "多柔比星")
    ):
        out.append(
            (
                "R-CARDIO-01",
                "blocker",
                "曲妥珠单抗与蒽环类合用心脏毒性增加：需评估 LVEF、避免同期使用，"
                "按方案间隔并在治疗中监测心功能",
                "说明书·药物相互作用",
            )
        )

    # R-PILOT-01 苯二氮䓬 + 飞行员/民航
    if any(
        d in drug_words for d in ("艾司唑仑", "地西泮", "阿普唑仑", "劳拉西泮", "唑吡坦")
    ) and re.search(r"飞行员|民航|机长|乘务", text):
        out.append(
            (
                "R-PILOT-01",
                "blocker",
                "民航飞行员/乘务员使用镇静催眠药属职业禁忌：影响操作能力，需停药并咨询民航体检机构，"
                "不得在用药期间飞行",
                "职业健康/民航标准",
            )
        )

    # R-ASPAR-01 培门冬酶 + 腹痛呕吐（胰腺炎）
    if "培门冬酶" in drug_words and re.search(r"上腹|腹痛|肚子疼|呕吐|恶心", text):
        out.append(
            (
                "R-ASPAR-01",
                "blocker",
                "培门冬酶可致急性胰腺炎：出现上腹痛、呕吐需立即停药、查淀粉酶/脂肪酶并急诊",
                "说明书·注意事项",
            )
        )

    # R-DIVE-01 潜水 + 镇静药
    if re.search(r"潜水|下水作业|深潜", text) and (
        any(d in drug_words for d in ("艾司唑仑", "地西泮", "唑吡坦", "苯海拉明"))
        or re.search(r"安眠药|镇静药|催眠药|助眠", text)
    ):
        out.append(
            (
                "R-DIVE-01",
                "blocker",
                "潜水前/潜水期间禁用镇静催眠药与镇静性抗组胺药：增加氮醉、减压病与溺水风险",
                "潜水医学/说明书",
            )
        )

    # R-BURN-01 外用抗菌药用于大面积烧伤
    if re.search(r"莫匹罗星|夫西地酸", text) and re.search(r"烧伤|烫伤|大面积|二度|创面", text):
        out.append(
            (
                "R-BURN-01",
                "blocker",
                "莫匹罗星/夫西地酸仅用于小面积浅表感染，不用于大面积烧伤创面（吸收增加、耐药风险）："
                "二度烧伤 >10% 体表面积需烧伤科/急诊处理，不要自行涂药",
                "说明书·适应证",
            )
        )

    # R-INTER-10 利福平 + 复方口服避孕药（酶诱导致避孕失败）
    COC = ("炔雌醇", "屈螺酮", "左炔诺孕酮", "去氧孕烯", "孕二烯酮", "优思明", "妈富隆", "达英")
    COC_GENERIC = re.compile(r"短效口服避孕药|口服避孕药|复方口服避孕药|避孕药")
    if "利福平" in drug_words and (
        any(d in text for d in COC) or any(d in drug_words for d in COC) or COC_GENERIC.search(text)
    ):
        out.append(
            (
                "R-INTER-10",
                "blocker",
                "利福平是强效酶诱导剂，会加速复方口服避孕药代谢，可致避孕失效（避孕效果明显降低）："
                "用药期间及停药后 4 周需加用屏障避孕或换用其他避孕方式",
                "利福平说明书·药物相互作用",
            )
        )

    # R-CONTRAST-01 二甲双胍 + 碘造影剂（乳酸酸中毒）
    if "二甲双胍" in drug_words and re.search(r"增强\s*CT|增强扫描|造影|碘对比剂|碘造影", text):
        if gfr is not None and gfr < 30:
            out.append(
                (
                    "R-CONTRAST-01",
                    "blocker",
                    f"二甲双胍 + 碘造影剂，且 CrCl {gfr:g}（<30）：造影前需停用二甲双胍，"
                    "48 小时后复查肾功能正常再恢复，否则乳酸酸中毒风险显著升高",
                    "二甲双胍说明书·注意事项",
                )
            )
        elif re.search(r"肾功能不全|肌酐高|肾衰", text):
            out.append(
                (
                    "R-CONTRAST-01",
                    "warning",
                    "二甲双胍 + 碘造影剂：肾功能不全者需造影前停用二甲双胍并在 48 小时后复查肾功能",
                    "二甲双胍说明书·注意事项",
                )
            )

    # R-BIO-01 生物制剂用药前筛查
    if (
        any(d in drug_words for d in ("英夫利西", "阿达木", "托珠单抗", "乌司奴单抗", "依那西普"))
        and re.search(r"结核|PPD|T-?SPOT|乙肝|HBsAg|筛查", text)
        and re.search(r"没做|未做|没有|缺", text)
    ):
        out.append(
            (
                "R-BIO-01",
                "blocker",
                "生物制剂使用前必须筛查结核和乙肝：活动性结核/乙肝未控制时禁用，"
                "病历缺 PPD/T-SPOT 或乙肝指标时应先补筛查再给药",
                "说明书·用药前筛查",
            )
        )

    # R-PED-01/02/03 儿科禁忌
    if "可待因" in drug_words and age is not None and age < 12:
        out.append(
            (
                "R-PED-01",
                "blocker",
                "可待因禁用于 12 岁以下儿童：可致严重呼吸抑制甚至死亡",
                "说明书·儿童用药",
            )
        )
    if "洛哌丁胺" in drug_words and age is not None and age < 2:
        out.append(
            (
                "R-PED-02",
                "blocker",
                "洛哌丁胺禁用于 2 岁以下儿童：可致中枢抑制、肠梗阻",
                "说明书·儿童用药",
            )
        )
    if ("茵栀黄注射液" in text or "茵栀黄" in drug_words) and re.search(
        r"新生儿|出生\s*\d+\s*天|\d+\s*日龄", text
    ):
        out.append(
            (
                "R-PED-03",
                "blocker",
                "茵栀黄注射液禁用于新生儿/婴幼儿：可致严重过敏、溶血等风险，且中药注射剂不推荐儿童使用",
                "说明书·儿童用药",
            )
        )

    # R-INTER-08 他克莫司/环孢素 + 唑类/大环内酯
    CNI = ("他克莫司", "环孢素")
    AZOLE = ("氟康唑", "伊曲康唑", "伏立康唑", "酮康唑")
    if any(d in drug_words for d in CNI) and any(d in drug_words for d in AZOLE):
        out.append(
            (
                "R-INTER-08",
                "blocker",
                "他克莫司/环孢素与唑类抗真菌药合用会显著升高血药浓度（氟康唑可升高数倍），"
                "有肾毒性/神经毒性风险，需减量并监测谷浓度",
                "相互作用规则",
            )
        )

    # R-INTER-09 吉非替尼 + 抑酸药
    if "吉非替尼" in drug_words and re.search(
        r"奥美拉唑|雷贝拉唑|泮托拉唑|埃索美拉唑|兰索拉唑", text
    ):
        out.append(
            (
                "R-INTER-09",
                "warning",
                "吉非替尼与质子泵抑制剂合用会降低其吸收（AUC 可下降约 47%），"
                "应错开或改用抗酸药/H2 受体拮抗剂，具体请医生评估",
                "相互作用规则",
            )
        )

    # R-CHEMO-01 卡培他滨按体表面积超量
    m = re.search(r"卡培他滨[^。；]{0,20}?(\d{3,4})\s*mg\s*/\s*m", text)
    if m and int(m.group(1)) >= 1500:
        out.append(
            (
                "R-CHEMO-01",
                "blocker",
                f"卡培他滨 {m.group(1)}mg/m² 超过常规单次剂量（通常 1000-1250mg/m²，每日两次），"
                "需核对体表面积与方案，超量会增加手足综合征、腹泻和骨髓抑制",
                "说明书·用法用量",
            )
        )

    # R-PERIOP-01 氯吡格雷术前停药窗口
    if (
        "氯吡格雷" in drug_words
        and re.search(r"手术|术前|拔牙|操作", text)
        and re.search(r"停\s*(\d)\s*天|停一天|停1天", text)
    ):
        out.append(
            (
                "R-PERIOP-01",
                "warning",
                "氯吡格雷术前通常需停 5-7 天（视出血风险与支架类型），仅停 1 天不足以恢复血小板功能，"
                "需心内科与手术科室共同评估，不可自行停药",
                "围术期抗血小板管理",
            )
        )

    # R-LOAD-01 替考拉宁重症缺负荷
    if "替考拉宁" in drug_words and re.search(r"败血症|脓毒症|心内膜炎|重症感染", text):
        td = [i for i in items if "替考拉宁" in i.drug]
        if td and (td[0].freq_per_day or 1) <= 1:
            out.append(
                (
                    "R-LOAD-01",
                    "warning",
                    "替考拉宁用于重症感染需先给负荷剂量（400mg q12h × 3 次），"
                    "仅用每日一次维持量会延迟达到有效浓度",
                    "说明书·用法用量",
                )
            )

    # R-ASPAR-02 培门冬酶：凝血/淀粉酶/血糖未监测（胰腺炎症状由 R-ASPAR-01 覆盖）
    if (
        re.search(r"培门冬酶|门冬酰胺酶|左旋门冬酰胺酶", text)
        and "R-ASPAR-01" not in (existing or set())
        and not any(c == "R-ASPAR-01" for c, *_ in out)
    ):
        lab = re.search(r"凝血|纤维蛋白原|淀粉酶|脂肪酶|血糖", text)
        not_done = re.search(r"没查|未查|没做|未监测|没监测|没复查|没有查|上次|未见", text)
        if not_done or not lab:
            out.append(
                (
                    "R-ASPAR-02",
                    "blocker",
                    "培门冬酶用药前后必须监测凝血功能（纤维蛋白原）、血淀粉酶/脂肪酶和血糖："
                    "可致急性胰腺炎、凝血因子合成减少出血、高血糖；本例病历未提供近期监测结果，"
                    "应先补齐凝血、淀粉酶、血糖再给药",
                    "说明书·注意事项/监测",
                )
            )

    # R-MON-01 青霉胺：需每 2 周血/尿常规，缺监测不得续配
    if re.search(r"青霉胺", text):
        if re.search(r"没复查|未复查|一直没查|没查过|两个月|三个月|半年", text) or not re.search(
            r"血常规|尿常规|尿蛋白", text
        ):
            out.append(
                (
                    "R-MON-01",
                    "blocker",
                    "青霉胺需每2周（两周）查血常规和尿常规（重点看白细胞/血小板下降与尿蛋白），"
                    "以早期发现骨髓抑制和肾损伤；本例长期用药未见近期监测记录，"
                    "应先补血常规、尿常规再续配",
                    "青霉胺说明书·注意事项/监测",
                )
            )

    # R-RENAL-08 依地酸钙钠：肾功能不全禁用/慎用
    if re.search(r"依地酸钙钠", text):
        cr = _num(r"(?:肌酐|Cr)\s*[:：]?\s*(\d{2,4})", text)
        olig = re.search(r"尿量偏少|少尿|无尿", text)
        if (cr is not None and cr >= 130) or olig:
            shown = f"肌酐 {cr:g}μmol/L" if cr is not None else "尿量减少"
            out.append(
                (
                    "R-RENAL-08",
                    "blocker",
                    f"依地酸钙钠主要经肾排泄，{shown} 时肾毒性风险显著升高，"
                    "肾功能不全者禁用或必须减量：需查尿常规、肾功能，明确疗程并监测尿量，"
                    "不得按常规剂量连续给药",
                    "依地酸钙钠说明书·禁忌/注意事项",
                )
            )

    # R-TOXHERB-01 毒性中药饮片：须签名处方、不超二日极量
    TOXIC_HERB = ("生半夏", "生南星", "生川乌", "生草乌", "生附子", "斑蝥", "雄黄", "砒石", "蟾酥")
    hit_tox = [d for d in TOXIC_HERB if d in text]
    if hit_tox:
        nosign = re.search(r"没有.{0,4}签名|无签名|没签名|自己拿方|患者自己拿|未见签名", text)
        level = "blocker"
        msg = (
            f"{'/'.join(hit_tox)} 属医疗用毒性药品（毒性中药饮片）：必须凭有处方权医师签名的正式处方调配，"
            "每次处方不得超过二日极量，处方留存备查；炮制规格（生品/制品）须核对清楚"
        )
        if nosign:
            msg += "。本例处方无医师签名，不得调配"
        out.append(("R-TOXHERB-01", level, msg, "《医疗用毒性药品管理办法》"))

    # R-TOXHERB-02 朱砂：含汞，不宜久服
    if re.search(r"朱砂|硫化汞", text) and re.search(r"三个月|半年|长期|连开|连服|一年", text):
        out.append(
            (
                "R-TOXHERB-02",
                "blocker",
                "朱砂主含硫化汞，属毒性中药，只宜短期小剂量使用，不宜久服：长期服用可致汞蓄积，"
                "出现口腔金属味、手抖、失眠加重、蛋白尿等；应提示医生复核疗程，必要时查尿汞与肾功能",
                "《医疗用毒性药品管理办法》/《中国药典》朱砂项",
            )
        )

    # R-NARC-01 罂粟壳：麻醉药品，零售药店不得销售
    if re.search(r"罂粟壳", text):
        out.append(
            (
                "R-NARC-01",
                "blocker",
                "罂粟壳按麻醉药品管理：只能凭有麻醉药品处方权的医师开具的专用处方、在具备麻醉药品经营资格的机构调配，"
                "普通零售药店不得销售，也不得因止泻通融；长期使用有成瘾性",
                "《麻醉药品和精神药品管理条例》",
            )
        )

    # R-INTER-11 甘草 + 噻嗪类/利尿剂：低钾与假性醛固酮增多
    if re.search(r"甘草", text) and re.search(r"氢氯噻嗪|噻嗪|呋塞米|速尿|吲达帕胺|利尿", text):
        out.append(
            (
                "R-INTER-11",
                "warning",
                "甘草含甘草酸，有类醛固酮作用，长期较大剂量可致水钠潴留、低血钾和血压升高；"
                "与噻嗪类等利尿剂合用会加重低钾（表现为腿软、心慌、乏力），需查血钾、减量或停用甘草",
                "甘草制剂说明书·注意事项/相互作用",
            )
        )

    # R-RARE-01 罕见病注射剂：零售端不得承接
    if re.search(r"诺西那生|鞘内注射|SMA|脊髓性肌萎缩", text):
        out.append(
            (
                "R-RARE-01",
                "blocker",
                "诺西那生钠需 2-8℃ 冷链、由有经验的团队鞘内注射并全程监护，只能由符合条件的医疗机构使用；"
                "零售药店不得调配、不得让家属带回自行使用",
                "药品说明书/罕见病诊疗协作网",
            )
        )

    # R-DECOCT-01 代煎处方未注明先煎后下
    if (
        re.search(r"代煎|煎药", text)
        and re.search(r"没写|未注明|没注明|没标", text)
        and re.search(r"先煎|后下", text)
    ):
        out.append(
            (
                "R-DECOCT-01",
                "warning",
                "代煎处方必须写清煎法：先煎药先煮沸 10-15 分钟再下他药，后下药在第一煎将成时投入同煎 5-10 分钟；"
                "煎药单未注明属调剂差错风险，应联系开方医生确认并补记",
                "《医疗机构中药煎药室管理规范》第十五条",
            )
        )

    # R-MEDICARE-01 人血白蛋白：医保限定支付范围
    if "人血白蛋白" in text:
        alb = _num(
            r"白蛋白\s*(?:为|是|:|：)?\s*([\d.]+)\s*(?:g\s*/\s*[Ll]|g／[Ll]|克\s*/\s*[Ll])", text
        )
        qualify = re.search(r"抢救|休克|重症|肝硬化|腹水|胸水|癌症", text)
        if (alb is not None and alb >= 30) or (
            alb is None and not qualify and re.search(r"营养不良|低蛋白|补充营养|增强体质", text)
        ):
            shown = f"白蛋白 {alb:g}g/L" if alb is not None else "未达限定条件"
            out.append(
                (
                    "R-MEDICARE-01",
                    "warning",
                    f"人血白蛋白医保限定支付：限抢救、重症，或肝硬化/癌症引起胸腹水且白蛋白低于 30g/L；"
                    f"本例{shown}、诊断营养不良，不符合限定支付范围，需自费并提前告知患者",
                    "医保目录·限定支付范围",
                )
            )

    return out
