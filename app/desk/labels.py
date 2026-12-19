"""Retrieve by verified full product name first and section second. No fuzzy substitution."""

import html
import re
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from urllib.parse import urlparse

from app.kb import DB

# Group titles for lookup only. Preserve the exact source title on every citation.
ALIASES = {
    "副作用/不良反应": "不良反应",
    "副作用": "不良反应",
    "禁忌症": "禁忌",
    "老年患者用药": "老年用药",
    "老人注意事项": "老年用药",
    "儿童注意事项": "儿童用药",
    "妊娠与哺乳期注意事项": "孕妇及哺乳期妇女用药",
    "储藏方法": "贮藏",
    "适应症/功能主治": "适应症",
    "功能主治": "适应症",
    "主要成份": "成份",
    "成分": "成份",
    "药品相互作用": "药物相互作用",
}


def canonical(title):
    return ALIASES.get(title, title)


def gap(text):
    """Catch heading-only and boilerplate fields, never infer a negative finding."""
    value = re.sub(r"^[^。；：:]{1,28}[：:]\s*", "", text).strip(" 。.")
    if not value:
        return "仅有标题"
    if re.fullmatch(
        r"(?:无|暂无(?:信息|资料)?|详见说明书|(?:尚)?不(?:明确|清楚|详)|尚无(?:相关)?(?:资料|数据))"
        r"(?:。?详见说明书)?",
        value,
    ):
        return "内容未明确"
    return ""


@contextmanager
def reader():
    with_db = sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)
    with_db.row_factory = sqlite3.Row
    try:
        yield with_db
    finally:
        with_db.close()


def tidy(value):
    text = html.unescape(value or "")
    text = re.split("猜你喜欢|39搜索|相关问答|相关文章|同药企药品|相关推荐|热门搜索", text)[0]
    return re.sub(r"\s+", " ", text).strip()


def source(value):
    try:
        u = urlparse(value or "")
        if u.scheme == "https" and u.hostname and not u.username:
            return value
    except ValueError:
        pass
    return ""


@lru_cache(maxsize=1)
def names():
    with reader() as c:
        return tuple(
            r[0]
            for r in c.execute(
                "SELECT generic_name FROM drug WHERE length(generic_name)>=3 ORDER BY length(generic_name) DESC,id"
            )
        )


def drug_for(line):
    text = re.sub(r"^\s*(?:\d{1,2}[.、)）]\s*)?", "", line)
    for name in names():
        if text.startswith(name) and re.match(
            r"^(?:$|[\d\s，。：:(（,]|每|一日|口服|一次)", text[len(name) :]
        ):
            return name
    return ""


def lookup(term="", offset=0):
    with reader() as c:
        total = c.execute(
            "SELECT count(*) FROM drug WHERE instr(generic_name,?)>0", (term,)
        ).fetchone()[0]
        rows = c.execute(
            """SELECT id,generic_name AS name,manufacturer FROM drug
            WHERE instr(generic_name,?)>0 ORDER BY generic_name=? DESC, id LIMIT 30 OFFSET ?""",
            (term, term, offset),
        ).fetchall()
        return dict(
            total=total,
            rows=[
                dict(id=r["id"], name=r["name"], maker=tidy(r["manufacturer"])[:65]) for r in rows
            ],
        )


def retrieve(*, name=None, drug_id=None, sections=()):
    if not name and not drug_id:
        return []
    field, param = ("d.generic_name", name) if name else ("d.id", drug_id)
    with reader() as c:
        rows = c.execute(
            f"""SELECT d.id AS drug_id,d.generic_name AS name,d.fetched_at,
            s.id, s.section, s.content,coalesce(nullif(s.source_url,''),d.source_url) AS url
            FROM drug d JOIN label_section s ON s.drug_id=d.id WHERE {field}=? ORDER BY s.id""",
            (param,),
        ).fetchall()
    hits = []
    order = [canonical(t) for t in sections]
    for row in rows:
        title = re.sub(r"\s+", "", row["section"] or "")
        text = tidy(row["content"])
        if not text or not title or title.endswith("医院"):
            continue
        issue = gap(text)
        if sections and (issue or canonical(title) not in order):
            continue
        hits.append(
            dict(
                id=row["id"],
                drug_id=row["drug_id"],
                name=row["name"],
                section=title,
                gap=issue,
                clipped=(len(text) == 255 or len(text) >= 600)
                and not text.endswith(("。", "！", "？", ".")),
                text=text[:650],
                url=source(row["url"]),
                date=(row["fetched_at"] or "")[:10],
            )
        )
    if sections:
        hits.sort(key=lambda h: order.index(canonical(h["section"])))
    return hits
