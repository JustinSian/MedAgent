"""SQLite owns waiting states between HTTP requests. Transactions never span LLM calls."""

import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from fastapi import HTTPException

from . import review, showcase

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
 token TEXT PRIMARY KEY, space TEXT NOT NULL, role TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS sess_exp ON sessions(expires);
CREATE TABLE IF NOT EXISTS cases(
 space TEXT NOT NULL, num INTEGER NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL,
 created INTEGER NOT NULL, updated INTEGER NOT NULL, form TEXT NOT NULL, report TEXT NOT NULL,
 reason TEXT NOT NULL, sample INTEGER NOT NULL, PRIMARY KEY(space,num));
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, space TEXT NOT NULL, num INTEGER NOT NULL, version INTEGER NOT NULL,
 actor TEXT NOT NULL, action TEXT NOT NULL, ts INTEGER NOT NULL, note TEXT NOT NULL, payload TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS evt_case ON events(space,num,id);
CREATE TABLE IF NOT EXISTS agent_runs(
 id INTEGER PRIMARY KEY, space TEXT NOT NULL, ts INTEGER NOT NULL,
 kind TEXT NOT NULL, summary TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS agent_space_id ON agent_runs(space,id);
CREATE TABLE IF NOT EXISTS receipts(
 space TEXT NOT NULL, key TEXT NOT NULL, fingerprint TEXT NOT NULL, response TEXT NOT NULL, PRIMARY KEY(space,key));
"""


def demo():
    return os.getenv("MED_MODE", "demo") in ("demo", "showcase")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def now():
    return int(time.time() * 1000)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def path():
    return Path(os.getenv("MED_DB", "runtime/review.sqlite3"))


@contextmanager
def db(write=False):
    conn = sqlite3.connect(path(), timeout=6)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init():
    path().parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path()) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
    c.close()


def need(user, role):
    if user["role"] != role:
        raise HTTPException(403, "当前角色没有此权限，请使用对应岗位账号。")


def identity(conn, token):
    space_clause = "space='private'"
    if demo():
        space_clause = (
            "space LIKE 'show-%'"
            if showcase.enabled()
            else "space!='private' AND space NOT LIKE 'show-%'"
        )
    row = conn.execute(
        "SELECT space,role FROM sessions WHERE token=? AND expires>? AND " + space_clause,
        (digest(token or ""), now()),
    ).fetchone()
    return dict(row) if row else None


def create_session(token, role):
    new = secrets.token_urlsafe(36)
    # Compute once per worker before taking the write lock.
    data = review.fixtures() if demo() else []
    with db(True) as c:
        existing = identity(c, token)
        c.execute(
            "DELETE FROM sessions WHERE expires<=? OR token=?",
            (now(), digest(token or "")),
        )
        prefix = "show-" if showcase.enabled() else ""
        space = (
            existing["space"]
            if existing
            else (prefix + secrets.token_hex(16) if demo() else "private")
        )
        c.execute(
            "INSERT INTO sessions VALUES (?,?,?,?)",
            (digest(new), space, role, now() + 12 * 3600000),
        )
        if demo() and not existing:
            # Reap expired spaces only after registering the replacement token.
            for table in ("cases", "events", "receipts", "agent_runs"):
                c.execute(
                    f"DELETE FROM {table} WHERE space!='private' AND space NOT IN (SELECT space FROM sessions)"
                )
            for i, (form, report) in enumerate(data):
                num = 1026 - i
                ts = now() - (i * 6 + 2) * 60000
                c.execute(
                    "INSERT INTO cases VALUES(?,?,1,'pending',?,?,?,?,?,1)",
                    (space, num, ts, ts, dump(form), dump(report), ""),
                )
                log(
                    c,
                    {"role": "clerk", "space": space},
                    num,
                    1,
                    "submit",
                    "合成示例",
                    {"form": form, "report": report},
                    ts,
                )
    return new


def log(c, user, num, version, action, note, payload, ts=None):
    c.execute(
        """INSERT INTO events(space,num,version,actor,action,ts,note,payload)
                  VALUES (?,?,?,?,?,?,?,?)""",
        (
            user["space"],
            num,
            version,
            user["role"],
            action,
            ts or now(),
            note,
            dump(payload),
        ),
    )


def case(c, space, num, version=None):
    row = c.execute("SELECT * FROM cases WHERE space=? AND num=?", (space, num)).fetchone()
    if not row:
        raise HTTPException(404, "未找到这张处方。")
    if version is not None and row["version"] != version:
        raise HTTPException(409, "处方已更新，请刷新后查看最新版本。")
    obj = dict(row)
    obj.pop("space")
    for key in ["form", "report"]:
        obj[key] = json.loads(obj[key])
    return obj


def detail(c, space, num):
    obj = case(c, space, num)
    events = []
    qa = []
    for r in c.execute(
        "SELECT id,version,action,note,actor,ts,payload FROM events WHERE space=? AND num=? ORDER BY id DESC",
        (space, num),
    ):
        event = dict(r)
        data = json.loads(event.pop("payload"))
        if event["action"] == "ask":
            if event["version"] == obj["version"] and len(qa) < 12:
                qa.append(data)
            continue
        if "form" in data:
            event["form"] = data["form"]
            event["summary"] = data["report"]["summary"]
            event["trace_id"] = data["report"]["id"]
        events.append(event)
    obj.update(events=events, qa=qa[::-1])
    return obj


def overview(c, space):
    """Navigation needs counts and a short task label, never the full intake or history."""
    rows = c.execute(
        """SELECT num,state,updated,
                  json_extract(report,'$.level') AS level,
                  substr(json_extract(report,'$.rows[0].name'),1,36) AS drug,
                  json_array_length(report,'$.rows') AS drug_count
           FROM cases WHERE space=? ORDER BY updated DESC,num DESC""",
        (space,),
    )
    return {"items": [dict(row) for row in rows]}


def index(c, space):
    items = []
    for row in c.execute(
        """SELECT num,state,updated,created,version,sample,form,
        json_extract(report,'$.level') AS level,json_extract(report,'$.ms') AS ms,
        json_extract(report,'$.findings') AS issues,json_array_length(report,'$.gaps') AS gaps,
        json_array_length(report,'$.evidence') AS refs FROM cases WHERE space=? ORDER BY updated DESC,num DESC""",
        (space,),
    ):
        d = dict(row)
        d["form"] = json.loads(d["form"])
        d["codes"] = [f["code"] for f in json.loads(d.pop("issues"))]
        items.append(d)
    logs = [
        dict(r)
        for r in c.execute(
            """SELECT id,num,version,action,note,actor,ts,
          json_extract(payload,'$.mode') AS mode, json_extract(payload,'$.plan.tool') AS tool
          FROM events WHERE space=? ORDER BY id DESC LIMIT 200""",
            (space,),
        )
    ]
    return dict(items=items, logs=logs)


def fingerprint(user, num, action, body):
    return digest(dump([user["role"], num, action, body.model_dump()]))


def cached(c, user, body, fp):
    row = c.execute(
        "SELECT * FROM receipts WHERE space=? AND key=?",
        (user["space"], body.request_id),
    ).fetchone()
    if not row:
        return None
    if row["fingerprint"] != fp:
        raise HTTPException(409, "此请求标识已用于其他操作。")
    return json.loads(row["response"])


def remember(c, user, body, fp, answer):
    c.execute(
        "INSERT INTO receipts VALUES(?,?,?,?)",
        (user["space"], body.request_id, fp, dump(answer)),
    )
    return answer


def commit(user, num, body, fp, action, data):
    space = user["space"]
    with db(True) as c:
        replay = cached(c, user, body, fp)
        if replay:
            return replay
        if num is not None:
            current = case(c, space, num, body.version)
        ts = now()
        note = ""
        if action == "submit":
            need(user, "clerk")
            count, maximum = c.execute(
                "SELECT count(*),max(num) FROM cases WHERE space=?", (space,)
            ).fetchone()
            if demo() and count >= 80:
                raise HTTPException(409, "此演示空间已达到 80 张处方上限。")
            num = (maximum or 1000) + 1
            state = "pending"
            version = 1
            c.execute(
                "INSERT INTO cases VALUES(?,?,?,?,?,?,?,?,?,0)",
                (
                    space,
                    num,
                    version,
                    state,
                    ts,
                    ts,
                    dump(data["form"]),
                    dump(data["report"]),
                    "",
                ),
            )
        elif action == "ask":
            need(user, "pharmacist")
            version = body.version
            state = current["state"]
            count = c.execute(
                "SELECT count(*) FROM events WHERE space=? AND num=? AND action='ask'",
                (space, num),
            ).fetchone()[0]
            if count >= 60:
                raise HTTPException(409, "本处方已达到助手对话上限。")
            note = data["id"]
        else:
            version = body.version + 1
            if action == "revise":
                need(user, "clerk")
                if current["state"] != "returned":
                    raise HTTPException(409, "仅退回的处方可补充。")
                if data["form"] == current["form"]:
                    raise HTTPException(422, "请补充资料后重新提交。")
                state = "pending"
                form, report = data["form"], data["report"]
            else:
                need(user, "pharmacist")
                if current["state"] != "pending":
                    raise HTTPException(409, "当前处方已处理。")
                form, report = current["form"], current["report"]
                note = body.reason
                state = {
                    "return": "returned",
                    "refer": "referred",
                    "archive": "archived",
                }[action]
                if state == "archived" and (report["level"] != "normal" or report["gaps"]):
                    raise HTTPException(422, "风险或资料缺口尚未处理，只可退回补充或记录转交。")
            cur = c.execute(
                """UPDATE cases SET state=?,version=?,updated=?,reason=?,form=?,report=?
               WHERE space=? AND num=? AND version=?""",
                (
                    state,
                    version,
                    ts,
                    note,
                    dump(form),
                    dump(report),
                    space,
                    num,
                    body.version,
                ),
            )
            if cur.rowcount != 1:
                raise HTTPException(409, "其他人已处理，请刷新。")
        log(c, user, num, version, action, note, data, ts)
        return remember(c, user, body, fp, dict(num=num, version=version, state=state))
