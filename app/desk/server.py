"""Launch only this ASGI app for v2. No legacy admin, ERP or chat routes mounted."""

import os
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import assistant, labels, local_ai, models, reader, review, showcase, store, telemetry
from .contracts import SAMPLES, Decision, Intake, Login, Question, ReaderQuestion, Revision

STATIC = Path(__file__).parent / "web"
COOKIE = "med_review"
limit_lock = Lock()
ask_locks = [Lock() for _ in range(128)]
buckets = defaultdict(deque)


def check_settings():
    telemetry.pricing()
    local_ai.model("embed")
    if os.getenv("MED_MODE", "demo") not in ("private", "demo", "showcase"):
        raise RuntimeError("MED_MODE must be private, demo or showcase")
    if showcase.enabled() and os.getenv("MED_ENABLE_MODEL") == "1":
        raise RuntimeError("Showcase does not support remote planning")
    if not store.demo():
        p1, p2 = (os.getenv(k, "") for k in ("MED_CLERK_PASSWORD", "MED_PHARMACIST_PASSWORD"))
        if min(len(p1), len(p2)) < 16 or p1 == p2:
            raise RuntimeError("Set distinct private passwords (at least 16 characters).")
    models.catalog()


@asynccontextmanager
async def lifespan(app):
    check_settings()
    store.init()
    labels.names()
    if store.demo():
        review.fixtures()
    yield


app = FastAPI(
    title="MedAgent Review",
    version="2.4",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def limited(addr, category, cap):
    with limit_lock:
        t = time.monotonic()
        if len(buckets) > 4000:
            for k in list(buckets):
                if not buckets[k] or buckets[k][-1] < t - 60:
                    del buckets[k]
        q = buckets[(addr, category)]
        while q and q[0] < t - 60:
            q.popleft()
        if len(q) >= cap:
            return True
        q.append(t)
        return False


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method != "GET":
        h = request.headers
        origin = h.get("origin")
        if (
            h.get("x-med-desk") != "1"
            or h.get("sec-fetch-site") == "cross-site"
            or (origin and (origin == "null" or urlparse(origin).netloc != h.get("host")))
        ):
            return JSONResponse({"detail": "仅允许本站操作。"}, 403)
        if not h.get("content-length", "").isdigit() or int(h["content-length"]) > 16384:
            return JSONResponse({"detail": "请求正文过大或缺少长度。"}, 413)
        login = request.url.path == "/api/session"
        if limited(
            request.client.host if request.client else "local",
            "login" if login else "write",
            20 if login else 90,
        ):
            return JSONResponse({"detail": "操作过于频繁，请稍后再试。"}, 429)
    res = await call_next(request)
    res.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
        }
    )
    return res


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {"detail": "请核对输入字段及长度。每行一种药，限 8 行，请勿输入真实个人信息。"},
        422,
    )


@app.exception_handler(sqlite3.Error)
async def db_error(request, exc):
    return JSONResponse({"detail": "数据库暂时不可用，请检查服务后重试。"}, 503)


def current(request: Request):
    with store.db() as c:
        actor = store.identity(c, request.cookies.get(COOKIE))
    if not actor:
        raise HTTPException(401, "请登录工作台。")
    return actor


@app.get("/health")
def health():
    with store.db() as c, labels.reader() as lib:
        c.execute("SELECT 1 FROM cases LIMIT 1")
        if not lib.execute("SELECT 1 FROM label_section LIMIT 1").fetchone():
            raise HTTPException(503, "说明书库未就绪。")
    return {"ok": True, "version": app.version}


@app.get("/api/session")
def session(request: Request):
    with store.db() as c:
        actor = store.identity(c, request.cookies.get(COOKIE))
    choices, default = models.catalog()
    pharmacist = actor and actor["role"] == "pharmacist"
    return dict(
        demo=store.demo(),
        showcase=showcase.enabled(),
        presets=showcase.options() if actor and showcase.enabled() else None,
        role=actor and actor["role"],
        model=any(p.remote for p in choices.values()),
        models=[p.public() for p in choices.values()] if pharmacist else [],
        default_model=default if pharmacist else "",
        local_planner=local_ai.model("chat") if actor else "",
        local_embed=local_ai.model("embed") if actor else "",
        examples=SAMPLES if actor else [],
    )


@app.post("/api/session")
def login(body: Login, request: Request, response: Response):
    if showcase.enabled():
        showcase.require(not body.password)
    if not store.demo():
        expected = os.environ["MED_" + body.role.upper() + "_PASSWORD"]
        if not secrets.compare_digest(body.password.encode(), expected.encode()):
            raise HTTPException(401, "账号或口令不正确。")
    token = store.create_session(request.cookies.get(COOKIE), body.role)
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=os.getenv("MED_SECURE_COOKIE") == "1",
        max_age=43200,
        path="/",
    )
    return dict(role=body.role)


@app.post("/api/logout")
def logout(request: Request, response: Response):
    with store.db(True) as c:
        c.execute(
            "DELETE FROM sessions WHERE token=?",
            (store.digest(request.cookies.get(COOKIE, "")),),
        )
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/overview")
def overview(user=Depends(current)):
    with store.db() as c:
        return store.overview(c, user["space"])


@app.get("/api/board")
def board(user=Depends(current)):
    with store.db() as c:
        return store.index(c, user["space"])


@app.get("/api/agent/metrics")
def metrics(
    kind: Literal["all", "case", "reader", "review"] = "all",
    hours: int = Query(24, ge=1, le=168),
    user=Depends(current),
):
    return telemetry.dashboard(user, kind, hours)


@app.get("/api/cases/{num}")
def read(num: int, user=Depends(current)):
    with store.db() as c:
        case = store.detail(c, user["space"], num)
        if showcase.enabled() and user["role"] == "clerk" and case["state"] == "returned":
            case["revision_example"] = showcase.revision(case)
        return case


def handle(user, body, action, num=None):
    store.need(user, "clerk" if action in {"submit", "revise"} else "pharmacist")
    case = None
    fp = store.fingerprint(user, num, action, body)
    with store.db() as c:
        replay = store.cached(c, user, body, fp)
        if replay:
            return replay
        if num is not None:
            case = store.case(c, user["space"], num, body.version)
            if action == "ask":
                last = c.execute(
                    """SELECT json_extract(payload,'$.plan.drug') AS drug,
                        json_extract(payload,'$.plan.section') AS section,
                        json_extract(payload,'$.plan.sections') AS sections FROM events
                        WHERE space=? AND num=? AND version=? AND action='ask'
                        AND (json_extract(payload,'$.plan.tool')='label' OR
                             json_array_length(payload,'$.plan.sections')>0) ORDER BY id DESC LIMIT 1""",
                    (user["space"], num, body.version),
                ).fetchone()
    if showcase.enabled():
        showcase.validate(action, body, case)
    data = {}
    if action in {"submit", "revise"}:
        data = {
            "form": body.form.model_dump(),
            "report": telemetry.observe(user, "review", review.run, body.form),
        }
    elif action == "ask":
        try:
            profile = models.resolve(body.model_id)
        except KeyError:
            raise HTTPException(422, "模型未配置或已下线，请刷新后重新选择。") from None
        data = telemetry.observe(
            user,
            "case",
            assistant.answer,
            body.question,
            case["form"],
            case["report"],
            dict(last) if last else {},
            profile.id,
        )
    return store.commit(user, num, body, fp, action, data)


@app.post("/api/cases")
def submit(body: Intake, user=Depends(current)):
    return handle(user, body, "submit")


@app.post("/api/cases/{num}/revise")
def revise(num: int, body: Revision, user=Depends(current)):
    return handle(user, body, "revise", num)


@app.post("/api/cases/{num}/decision")
def decide(num: int, body: Decision, user=Depends(current)):
    return handle(user, body, body.action, num)


@app.post("/api/cases/{num}/ask")
def ask(num: int, body: Question, user=Depends(current)):
    # Serialize concurrent replays before inference, without holding a SQLite transaction.
    with ask_locks[hash((user["space"], body.request_id)) % len(ask_locks)]:
        return handle(user, body, "ask", num)


@app.get("/api/labels")
def catalog(
    q: str = Query("", max_length=50),
    offset: int = Query(0, ge=0, le=10000),
    user=Depends(current),
):
    if showcase.enabled():
        return showcase.catalog(q.strip(), offset)
    return labels.lookup(q.strip(), offset)


@app.get("/api/labels/{drug_id}")
def label(drug_id: int, user=Depends(current)):
    if not 1 <= drug_id <= 2147483647:
        raise HTTPException(404, "没有此说明书。")
    rows = labels.retrieve(drug_id=drug_id)
    if showcase.enabled() and (not rows or rows[0]["name"] not in showcase.DRUGS):
        raise HTTPException(404, "此说明书不在演示范围内。")
    return rows


@app.post("/api/labels/{drug_id}/ask")
def search_label(drug_id: int, body: ReaderQuestion, user=Depends(current)):
    if showcase.enabled():
        showcase.require(
            body.question in showcase.READER_QUESTIONS
            and (not body.previous or body.previous.term in showcase.TOPICS)
        )
    if body.previous and body.previous.drug_id != drug_id:
        raise HTTPException(409, "已切换说明书，请重新查询。")
    document = label(drug_id, user)
    if not document:
        raise HTTPException(404, "该说明书暂无可用摘录。")
    return telemetry.observe(
        user, "reader", reader.answer, body.question, document, body.previous, body.strategy
    )


@app.get("/")
@app.get("/ui/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/assets", StaticFiles(directory=STATIC), name="assets")
