"""Build the standalone teaching corpus without downloads or existing databases.

The ids are stable interface fixtures. All text below is original test material,
not prescribing information. A partial excerpt is intentional for the gap test.
"""

import argparse
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = """
CREATE TABLE drug(id INTEGER PRIMARY KEY, generic_name TEXT UNIQUE, trade_names TEXT, manufacturer TEXT, source_url TEXT, fetched_at TEXT);
CREATE TABLE label_section(id INTEGER PRIMARY KEY,drug_id INTEGER REFERENCES drug(id),section TEXT,content TEXT,source_url TEXT);
CREATE TABLE drug_rule(drug TEXT PRIMARY KEY,max_daily_mg REAL,antibiotic_level TEXT,insurance TEXT,ingredient TEXT,typical_mg REAL);
CREATE TABLE interaction(drug_a TEXT,drug_b TEXT,level TEXT,note TEXT);
"""

# A small, intentionally imperfect set of documents for retrieval and provenance exercises.
DOCS = {
    406: (
        "布洛芬颗粒",
        [
            (5564, "药品名称", "通用名为布洛芬颗粒。本页是模拟章节，仅用于训练检索。"),
            (5565, "成份", "本例按完整通用名定位，不能把不同剂型的片段合并。"),
            (5566, "性状", "演示表单预留了外观、包装完好性两栏。"),
            (
                5567,
                "适应症",
                "示例背景含发热和牙痛两个检索词，不构成适应症说明。病史示例栏另有消化道溃疡的核对记录。",
            ),
            (5568, "用法用量", "教学样本不提供服法或剂量。"),
            (5569, "不良反应", "模拟报告含过敏、耳鸣和呕吐三个待核对词。肾功能字段标记为待补充。"),
            (
                5570,
                "禁忌",
                "请核实既往过敏记录，尤其要区分药品名和成分名。此处的阿司匹林仅用于跨药名查找练习。",
            ),
            (
                5571,
                "注意事项",
                "交接时请核实既往过敏记录，并在核对表登记处理人。肾功能资料有缺项时，请核实肾功能报告的日期。",
            ),
            (5572, "药物相互作用", "核对同方药物清单；本例没有预设联合用药结论。"),
            (5573, "药理作用", "练习文档不提供药理结论。"),
            (
                5575,
                "贮藏",
                "演示登记表的贮藏栏目包含存放地点、温度和湿度三个字段。请核对原始包装。",
            ),
            (5576, "包装规格", "演示包装，规格未录入。"),
            (5577, "批准文号", "本教学样本没有真实批准文号。"),
            (5578, "生产企业", "MedAgent 教学样本"),
            (14123, "儿童用药", "儿童资料需另行核对，此处没有剂量说明。"),
            (14124, "老年患者用药", "尚不明确"),
            (14125, "孕妇及哺乳期妇女用药", "专节："),
        ],
    ),
    901: (
        "华法林钠片",
        [
            (
                21826,
                "不良反应",
                "本例核对单中有瘀斑、紫癜和出血相关描述。请对照记录时间，示例本身不判断因果关系。",
            ),
            (21827, "禁忌", "练习要求核对既往史，逐项标记缺失信息。"),
            (21828, "注意事项", "老年随访表中，交接人和记录时间为两个独立字段。"),
            (21829, "用法用量", "儿童、老年人群的示例栏均不提供用量数据。"),
            (
                21830,
                "药物相互作用",
                "合成案例 A 的同方药品包括华法林钠片与阿司匹林肠溶片。此处仅供定位药名，实际联用需由专业人员核对。",
            ),
        ],
    ),
    902: (
        "阿司匹林肠溶片",
        [
            (2884, "不良反应", "本例仅展示随访条目的索引，不提供实际不良反应资料。"),
            (2885, "禁忌", "本节模拟核查既往反应的登记情况。"),
            (2886, "注意事项", "请对照原始剂型、规格和提交记录。"),
            (2887, "药物相互作用", "联用演练记录提到华法林。请回到原始材料复核。"),
            (13922, "儿童用药", "儿童信息练习只核对记录是否完整。"),
            (13924, "老年患者用药", "老年病例请核对就诊日期字段。"),
        ],
    ),
    903: (
        "阿莫西林胶囊",
        [
            (3930, "禁忌", "本次演练重点核实过敏史。未提供时保留资料缺口。"),
            (3931, "注意事项", "由门店补录背景，再转交药师复核。"),
        ],
    ),
    904: (
        "氯雷他定片",
        [
            (3273, "适应症", "本例演练过敏相关词条查找。"),
            (3275, "不良反应", "事件词表的示例检索词为过敏。"),
            (3276, "禁忌", "模拟表单要求查验过敏史。"),
            (3277, "注意事项", "过敏资料由人工核对原始来源。"),
            (3280, "成份", "演示中可以按过敏关键词定位此行。"),
        ],
    ),
    905: (
        "蒙脱石散",
        [
            (16424, "适应症", "儿童栏位缺失是本次练习的核对点。"),
            (16427, "用法用量", "此处只有儿童登记字段，无具体用法。"),
            (16428, "注意事项", "儿童条目需要另查原始资料。"),
            (16429, "药物相互作用", "示例未明确列出同方药品，留给人工核实。"),
        ],
    ),
    906: ("奥美拉唑肠溶胶囊", [(5101, "注意事项", "核对完整剂型后再查证。")]),
    907: (
        "盐酸二甲双胍缓释片",
        [
            (5102, "禁忌", "本练习核对既往信息，未给出药学结论。"),
            (5103, "注意事项", "核对处方与外包装上的剂型是否一致。"),
        ],
    ),
}


def build(path):
    if path.exists():
        raise FileExistsError("Choose a new output path. Existing databases are never overwritten.")
    path.parent.mkdir(exist_ok=True, parents=True)
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        for key, (name, sections) in DOCS.items():
            db.execute("INSERT INTO drug VALUES(?,?, '', '自编教学资料', '', '')", (key, name))
            for sid, section, text in sections:
                if sid == 5571:
                    # End a 255-character capture mid-sentence to exercise clipping.
                    text = (text + "以下为截断演练。" + "示例记录仍需核实，" * 40)[:254] + "待"
                db.execute(
                    "INSERT INTO label_section VALUES(?,?,?,?,'')", (sid, key, section, text)
                )
        for drug in (
            "华法林",
            "阿司匹林",
            "阿莫西林",
            "氯雷他定",
            "二甲双胍",
            "蒙脱石散",
            "奥美拉唑",
            "布洛芬",
        ):
            db.execute("INSERT INTO drug_rule(drug,ingredient) VALUES(?,?)", (drug, drug))
        db.execute(
            "INSERT INTO interaction VALUES('华法林','阿司匹林','blocker','教学规则要求转交人工复核，未评估实际风险程度。')"
        )
    db.close()
    print(f"Built {len(DOCS)} synthetic documents in {path.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "med.db")
    build(parser.parse_args().output)
