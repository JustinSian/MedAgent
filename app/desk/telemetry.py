"""Workspace-scoped run summaries. Do not persist prompts, source text or exception messages."""

import json
import logging
import math
import os
import sqlite3
import time
import uuid
from collections import Counter, defaultdict

from . import local_ai, store

log = logging.getLogger(__name__)


def pricing():
    values = [os.getenv(k, "").strip() for k in ("MED_INPUT_CNY_PER_M", "MED_OUTPUT_CNY_PER_M")]
    if not any(values):
        return None
    if not all(values) or not all(
        math.isfinite(float(x)) and 0 <= float(x) <= 10**6 for x in values
    ):
        raise ValueError("Configure both nonnegative CNY prices per million tokens")
    return tuple(map(float, values))


def tokens(value):
    return value if type(value) is int and 0 <= value <= 10**9 else None


def summarize(kind, run, elapsed, failed=False):
    trace = [dict(tool=x["tool"], status=x["status"], ms=x["ms"]) for x in run.get("trace", [])]
    provider = run.get("provider", "")
    usage = run.get("usage", {})
    it, ot = tokens(usage.get("prompt_tokens")), tokens(usage.get("completion_tokens"))
    total = tokens(usage.get("total_tokens"))
    if it is not None and ot is not None:
        total = it + ot
    amount = 0
    if provider == "remote":
        rates = pricing() if run.get("model_id", "legacy") == "legacy" else None
        amount = (
            round((it * rates[0] + ot * rates[1]) / 1e6, 9)
            if rates is not None and it is not None and ot is not None
            else None
        )
    ret = run.get("retrieval", {})
    plan = run.get("plan", {})
    mode = run.get("mode", "local")
    outcome = "ok"
    if failed or run.get("level") == "error":
        outcome = "error"
    elif mode == "fallback" or ret.get("degraded"):
        outcome = "fallback"
    elif plan.get("tool") == "clarify" or run.get("action") == "clarify":
        outcome = "clarify"
    elif any(t["status"] == "partial" for t in trace):
        outcome = "partial"
    return dict(
        id=run.get("id") or uuid.uuid4().hex[:14],
        kind=kind,
        ms=round(elapsed, 2),
        outcome=outcome,
        mode=mode,
        provider=provider,
        planner=run.get("planner")
        or (local_ai.model("chat") if provider == "ollama" else ("API" if provider else "")),
        model_id=run.get("model_id", ""),
        vendor=run.get("vendor", ""),
        engine=ret.get("engine", ""),
        embed_model=ret.get("model", ""),
        cache=ret.get("cache_hit"),
        vector_tokens=tokens(ret.get("embedding_tokens")),
        input_tokens=it,
        output_tokens=ot,
        total_tokens=total,
        cny=amount,
        reason=plan.get("reason") or ret.get("degraded", ""),
        sources=len(run.get("refs", run.get("evidence", []))),
        trace=trace,
    )


def observe(user, kind, fn, *args):
    start = time.perf_counter()
    run = None
    try:
        run = fn(*args)
        return run
    finally:
        try:
            record = summarize(kind, run or {}, (time.perf_counter() - start) * 1000, run is None)
            space = user["space"]
            with store.db(True) as c:
                c.execute(
                    "INSERT INTO agent_runs(space,ts,kind,summary) VALUES(?,?,?,?)",
                    (space, store.now(), kind, store.dump(record)),
                )
                c.execute(
                    """DELETE FROM agent_runs WHERE space=? AND id<=(
                         SELECT id FROM agent_runs WHERE space=? ORDER BY id DESC LIMIT 1 OFFSET 1000)""",
                    (space, space),
                )
        except (sqlite3.Error, ValueError, TypeError, KeyError):
            log.warning("Agent telemetry unavailable for %s", kind)


def p95(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1] if values else None


def dashboard(user, kind, hours):
    store.need(user, "pharmacist")
    with store.db() as c:
        rows = c.execute(
            """SELECT ts,summary FROM agent_runs WHERE space=? AND ts>=?
                    AND (kind=? OR ?='all') ORDER BY id DESC LIMIT 1000""",
            (user["space"], store.now() - 3600000 * hours, kind, kind),
        ).fetchall()
    runs = [dict(ts=row["ts"], **json.loads(row["summary"])) for row in rows]
    tools = defaultdict(list)
    for r in runs:
        for t in r["trace"]:
            tools[t["tool"]].append(t)
    stats = []
    for name, steps in tools.items():
        counts = Counter(t["status"] for t in steps)
        stats.append(
            dict(
                name=name,
                calls=len(steps),
                ok=counts["ok"],
                partial=counts["partial"],
                errors=counts["error"],
                p95=p95([s["ms"] for s in steps]),
            )
        )
    stats.sort(key=lambda r: (-r["calls"], r["name"]))
    prices = [r["cny"] for r in runs]
    return dict(
        hours=hours,
        kind=kind,
        count=len(runs),
        p95=p95([r["ms"] for r in runs]),
        outcomes=Counter(r["outcome"] for r in runs),
        tools=stats,
        calls=sum(r["calls"] for r in stats),
        ok_steps=sum(r["ok"] for r in stats),
        models=Counter(r["provider"] for r in runs if r["provider"]),
        engines=Counter(r["engine"] for r in runs if r["engine"]),
        planner_tokens=sum(r["total_tokens"] or 0 for r in runs),
        unknown_usage=sum(1 for r in runs if r["provider"] and r["total_tokens"] is None),
        vector_tokens=sum(r["vector_tokens"] or 0 for r in runs),
        unknown_vector=sum(1 for r in runs if r["embed_model"] and r["vector_tokens"] is None),
        cost=round(sum(prices), 8) if None not in prices else None,
        latest=runs[:30],
    )
