"""Teaching corpus index and name vocabulary used for scope checks."""

import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "med.db"


@lru_cache(maxsize=1)
def _all_drug_names() -> list[str]:
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as conn:
        return [
            row[0]
            for row in conn.execute(
                "SELECT generic_name FROM drug ORDER BY length(generic_name) DESC, id"
            )
        ]


# Used to detect queries about drugs outside the active document or case.
COMMON_DRUGS = [
    "二甲双胍",
    "格列齐特",
    "格列吡嗪",
    "阿卡波糖",
    "西格列汀",
    "达格列净",
    "阿司匹林",
    "氯吡格雷",
    "华法林",
    "利伐沙班",
    "硝酸甘油",
    "单硝酸异山梨酯",
    "美托洛尔",
    "比索洛尔",
    "氨氯地平",
    "硝苯地平",
    "缬沙坦",
    "厄贝沙坦",
    "培哚普利",
    "阿托伐他汀",
    "瑞舒伐他汀",
    "辛伐他汀",
    "非诺贝特",
    "依折麦布",
    "奥美拉唑",
    "雷贝拉唑",
    "泮托拉唑",
    "铝碳酸镁",
    "蒙脱石",
    "多潘立酮",
    "莫沙必利",
    "对乙酰氨基酚",
    "布洛芬",
    "双氯芬酸",
    "塞来昔布",
    "洛索洛芬",
    "阿莫西林",
    "头孢克洛",
    "头孢呋辛",
    "阿奇霉素",
    "克拉霉素",
    "左氧氟沙星",
    "莫西沙星",
    "甲硝唑",
    "氟康唑",
    "奥司他韦",
    "阿昔洛韦",
    "氯雷他定",
    "西替利嗪",
    "依巴斯汀",
    "孟鲁司特",
    "甲钴胺",
    "维生素B12",
    "叶酸",
    "铁剂",
    "钙剂",
    "氨溴索",
    "右美沙芬",
    "复方甘草片",
    "连花清瘟",
    "蒲地蓝",
    "藿香正气",
    "地塞米松",
    "泼尼松",
    "甲泼尼龙",
    "坦索罗辛",
    "非那雄胺",
    "左甲状腺素",
    "甲巯咪唑",
    # 覆盖审计发现的缺口：进词表以便答"未收录"而不是"没识别到药名"
    "双歧杆菌",
    "枯草杆菌二联活菌",
    "聚乙二醇",
    "开塞露",
    "熊去氧胆酸",
    "复方甲氧那明",
    "左氧氟沙星滴眼液",
    "妥布霉素滴眼液",
    "丁酸氢化可的松",
    "甲硝唑栓",
    "金匮肾气丸",
    "银杏叶片",
    "小儿豉翘清热颗粒",
    "参苓白术散",
]
