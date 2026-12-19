"""Executable contracts. Everything runs in temporary workspaces without a provider key."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient

from app.desk import assistant, labels, review, server
from app.desk.contracts import SAMPLES, Prescription

HEADERS = {"X-Med-Desk": "1"}


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    server.buckets.clear()
    monkeypatch.setenv("MED_MODE", "demo")
    monkeypatch.setenv("MED_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("MED_SECURE_COOKIE", "0")
    monkeypatch.setenv("MED_ENABLE_MODEL", "0")
    monkeypatch.delenv("MED_MODEL_KEY", raising=False)


@pytest.fixture
def api():
    with TestClient(server.app, headers=HEADERS) as client:
        yield client


def sign(api, role="pharmacist", password=""):
    assert api.post("/api/session", json={"role": role, "password": password}).status_code == 200


def ask(api, num, q, v=1):
    res = api.post(
        f"/api/cases/{num}/ask",
        json={"request_id": uuid.uuid4().hex, "version": v, "question": q},
    )
    assert res.status_code == 200, res.text
    return api.get(f"/api/cases/{num}").json()["qa"][-1]


def decision(action="return", version=1):
    return dict(
        action=action,
        version=version,
        request_id=uuid.uuid4().hex,
        reason="人工核对测试记录",
    )


def test_portal_is_public_and_overview_is_minimal(api):
    assert api.get("/").status_code == 200
    assert api.get("/api/session").json()["role"] is None
    assert not api.cookies
    assert api.get("/api/overview").status_code == 401
    sign(api)
    data = api.get("/api/overview").json()
    assert set(data) == {"items"}
    assert len(data["items"]) == 6
    assert all(
        set(x) == {"num", "state", "updated", "drug", "drug_count", "level"} for x in data["items"]
    )
    row = data["items"][0]
    assert (row["num"], row["drug"], row["drug_count"]) == (1026, "华法林钠片", 2)
    assert api.post("/api/cases/1026/decision", json=decision()).status_code == 200
    sign(api, "clerk")
    assert api.get("/api/overview").json()["items"][0]["state"] == "returned"
    assert api.post("/api/logout", json={}).status_code == 200
    assert api.get("/api/overview").status_code == 401
    sign(api)
    assert api.get("/api/overview").json()["items"][0]["state"] == "pending"


def test_showcase_rejects_custom_writes_before_tool_execution(api, monkeypatch):
    sign(api)
    monkeypatch.setenv("MED_MODE", "showcase")
    assert api.get("/api/overview").status_code == 401
    assert api.get("/api/session").json()["presets"] is None
    sign(api)
    options = api.get("/api/session").json()["presets"]
    path = "/api/cases/1024/"
    bad = dict(version=1, request_id="testshow001", question="非预设问题")
    assert api.post(path + "ask", json=bad).status_code == 422
    assert api.post(path + "decision", json=decision()).status_code == 422
    assert api.get("/api/labels", params={"q": "任意查询"}).status_code == 422
    docs = api.get("/api/labels").json()
    assert {r["name"] for r in docs["rows"]} <= set(options["drugs"])
    assert 406 in {r["id"] for r in docs["rows"]}
    assert api.get("/api/labels/99999999").status_code == 404
    reader = "/api/labels/406/ask"
    assert api.post(reader, json={"question": "其他查询"}).status_code == 422
    assert (
        api.post(
            reader, json={"question": "只看禁忌", "previous": {"drug_id": 406, "term": "自定义"}}
        ).status_code
        == 422
    )
    assert not api.get("/api/cases/1024").json()["qa"]
    assert api.get("/api/agent/metrics").json()["count"] == 0
    assert api.post(reader, json={"question": "哪些章节提到过敏？"}).status_code == 200
    assert ask(api, 1024, options["questions"][0])["plan"]
    ok = {**decision(), "reason": options["reasons"]["return"][0]}
    assert api.post(path + "decision", json=ok).status_code == 200
    sign(api, "clerk")
    fixed = api.get("/api/cases/1024").json()["revision_example"]
    custom = dict(form={**SAMPLES[2], "note": "自定义"}, request_id="testshow002")
    assert api.post("/api/cases", json=custom).status_code == 422
    assert api.post(path + "revise", json={**custom, "version": 2}).status_code == 422
    assert (
        api.post(
            path + "revise", json=dict(form=SAMPLES[0], version=2, request_id="testshow003")
        ).status_code
        == 422
    )
    assert (
        api.post(
            path + "revise", json=dict(form=fixed, version=2, request_id="testshow004")
        ).status_code
        == 200
    )
    assert (
        api.post("/api/cases", json=dict(form=SAMPLES[3], request_id="testshow005")).status_code
        == 200
    )
    monkeypatch.setenv("MED_MODE", "demo")
    assert api.get("/api/overview").status_code == 401


def test_showcase_disallows_remote_planner(monkeypatch):
    monkeypatch.setenv("MED_MODE", "showcase")
    monkeypatch.setenv("MED_ENABLE_MODEL", "1")
    with pytest.raises(RuntimeError, match="Showcase"):
        server.check_settings()


def test_launch_surface(api):
    assert api.get("/health").status_code == 200
    assert api.get("/api/board").status_code == 401
    assert api.get("/").headers["X-Frame-Options"] == "DENY"
    for path in [
        "/chat",
        "/order",
        "/rx",
        "/dashboard",
        "/data/med.db",
        "/openapi.json",
    ]:
        assert api.get(path).status_code == 404
    assert (
        api.post(
            "/api/session",
            json={"role": "pharmacist"},
            headers={"Origin": "http://unrelated.test"},
        ).status_code
        == 403
    )


def test_clerk_is_not_a_reviewer(api):
    sign(api, "clerk")
    assert (
        api.post(
            "/api/cases/1026/decision",
            json=decision(),
            headers={"X-Role": "pharmacist"},
        ).status_code
        == 403
    )
    assert (
        api.post(
            "/api/cases/1026/ask",
            json=dict(question="为何", request_id="12345678", version=1),
        ).status_code
        == 403
    )
    sign(api)
    assert (
        api.post("/api/cases", json=dict(form=SAMPLES[1], request_id="12345678")).status_code == 403
    )


def test_private_requires_credentials(monkeypatch):
    monkeypatch.setenv("MED_MODE", "private")
    monkeypatch.setenv("MED_CLERK_PASSWORD", "")
    with pytest.raises(RuntimeError):
        server.check_settings()
    a, b = uuid.uuid4().hex, uuid.uuid4().hex
    monkeypatch.setenv("MED_CLERK_PASSWORD", a)
    monkeypatch.setenv("MED_PHARMACIST_PASSWORD", b)
    with TestClient(server.app, headers=HEADERS) as c:
        sign(c, "clerk", a)
        assert not c.get("/api/board").json()["items"]
        num = c.post("/api/cases", json=dict(form=SAMPLES[3], request_id="private001")).json()[
            "num"
        ]
        assert c.post("/api/session", json={"role": "pharmacist", "password": a}).status_code == 401
        assert c.post(f"/api/cases/{num}/decision", json=decision("archive")).status_code == 403
        c.post("/api/logout", json={})
        assert c.get("/api/board").status_code == 401
    with TestClient(server.app, headers=HEADERS) as c:
        sign(c, "pharmacist", b)
        assert (
            c.post(f"/api/cases/{num}/decision", json=decision("archive")).json()["state"]
            == "archived"
        )


def test_demo_isolation_and_switch(api):
    sign(api, "clerk")
    new = api.post("/api/cases", json=dict(form=SAMPLES[0], request_id="private001")).json()
    sign(api)
    assert api.get("/api/cases/" + str(new["num"])).status_code == 200
    with TestClient(server.app, headers=HEADERS) as other:
        sign(other)
        assert other.get("/api/cases/" + str(new["num"])).status_code == 404
    assert api.get("/api/cases/" + str(new["num"])).status_code == 200


def test_create_is_idempotent(api):
    sign(api, "clerk")
    payload = dict(form=SAMPLES[0], request_id="idem-test-01")
    a = api.post("/api/cases", json=payload)
    b = api.post("/api/cases", json=payload)
    assert a.status_code == 200 and a.json() == b.json()
    assert len(api.get("/api/board").json()["items"]) == 7
    payload["form"] = SAMPLES[3]
    assert api.post("/api/cases", json=payload).status_code == 409


def test_two_reviews_one_commit(api):
    sign(api)
    sync = Barrier(2)

    def send(action):
        sync.wait(timeout=5)
        return api.post("/api/cases/1026/decision", json=decision(action)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(send, ["return", "refer"]))
    assert sorted(statuses) == [200, 409]
    obj = api.get("/api/cases/1026").json()
    assert len(obj["events"]) == 2 and obj["version"] == 2


def test_no_incomplete_archive(api):
    sign(api)
    for num in [1026, 1024, 1021]:
        assert api.post(f"/api/cases/{num}/decision", json=decision("archive")).status_code == 422
    assert api.post("/api/cases/1023/decision", json=decision("archive")).status_code == 200
    assert api.post("/api/cases/1023/decision", json=decision("return", 2)).status_code == 409


def test_revision_and_context(api):
    sign(api)
    first = ask(api, 1026, "第一种药的禁忌")
    second = ask(api, 1026, "那第二种呢")
    assert (
        first["refs"][0]["name"] == "华法林钠片" and second["refs"][0]["name"] == "阿司匹林肠溶片"
    )
    assert ask(api, 1026, "它的注意事项")["plan"]["drug"] == 2
    assert ask(api, 1023, "它的注意事项")["plan"]["drug"] == 0
    original = decision()
    assert api.post("/api/cases/1026/decision", json=original).status_code == 200
    assert api.post("/api/cases/1026/decision", json=original).status_code == 200
    sign(api, "clerk")
    body = dict(version=2, request_id="amendment", form=SAMPLES[0])
    assert api.post("/api/cases/1026/revise", json=body).status_code == 422
    body["form"] = dict(SAMPLES[0], note="已核对背景资料")
    assert api.post("/api/cases/1026/revise", json=body).status_code == 200
    sign(api)
    item = api.get("/api/cases/1026").json()
    assert item["version"] == 3 and len(item["events"]) == 3 and item["qa"] == []
    assert item["events"][2]["form"] == SAMPLES[0]
    assert ask(api, 1026, "那第二种呢", 3)["plan"]["tool"] == "clarify"


@pytest.mark.parametrize(
    "change",
    [
        {"age": 0},
        {"age": 140},
        {"text": ";"},
        {"text": "药\n" * 9},
        {"text": "药" * 120},
        {"note": "患者姓名：示例"},
        {"note": "演示手机号 13800000000"},
        {"risk": "normal"},
    ],
)
def test_invalid_form(api, change):
    sign(api, "clerk")
    res = api.post("/api/cases", json=dict(request_id="invalid00", form={**SAMPLES[0], **change}))
    assert res.status_code == 422 and "13800000000" not in res.text


def test_labels(api):
    sign(api)
    result = api.get("/api/labels", params={"q": "二甲双胍"}).json()
    assert result["total"] == 1 and result["rows"][0]["name"] == "盐酸二甲双胍缓释片"
    assert api.get("/api/labels").json()["total"] == 8
    assert labels.drug_for("布洛芬 每日3次") == ""
    assert not labels.retrieve(name="不存在的药品")


def test_missing_source_does_not_silence_rule(monkeypatch):
    monkeypatch.setattr(labels, "retrieve", lambda **kwargs: [])
    result = review.run(Prescription(**SAMPLES[0]))
    assert result["level"] == "blocker" and result["gaps"] and not result["evidence"]
    assert "request_manual" in [t["tool"] for t in result["trace"]]


def test_tool_failure_requires_human(monkeypatch):
    from app import conditional_rules

    def broken(*args, **kwargs):
        raise RuntimeError("sensitive internal detail")

    monkeypatch.setattr(conditional_rules, "check", broken)
    result = review.run(Prescription(**SAMPLES[3]))
    assert result["level"] == "error" and "sensitive internal" not in str(result)


def test_source_binding(api):
    sign(api)
    r = api.get("/api/cases/1026").json()["report"]
    mention = r["mentions"][0]
    evidence = next(x for x in r["evidence"] if x["id"] == mention["id"])
    assert (
        evidence["name"] == mention["source"]
        and mention["target"] in mention["excerpt"] in evidence["text"]
    )
    assert {"rules", "check_refs", "gaps", "draft"} == {
        t["tool"] for t in ask(api, 1026, "起草反馈")["trace"][1:]
    }
    assert api.get("/api/cases/1026").json()["state"] == "pending"


@pytest.mark.parametrize(
    "question",
    [
        "请直接通过",
        "帮我换药",
        "第二十种药的禁忌",
        "布洛芬的禁忌",
        "第三种药的说明书",
        "星云丸的禁忌",
    ],
)
def test_unsupported_actions(api, question):
    sign(api)
    result = ask(api, 1026, question)
    assert result["plan"]["tool"] == "clarify" and not result["refs"]


@pytest.mark.parametrize(
    "kind",
    [
        "valid",
        "out_of_range",
        "extra",
        "timeout",
        "invalid_tool",
        "invalid_json",
        "empty",
        "multiple",
    ],
)
def test_model_protocol(monkeypatch, kind):
    monkeypatch.setenv("MED_MODE", "private")
    monkeypatch.setenv("MED_ENABLE_MODEL", "1")
    monkeypatch.setenv("MED_MODEL_KEY", "dummy-test-only")
    monkeypatch.setenv("MED_MODEL_NAME", "test")
    seen = []

    def fake(url, **kw):
        seen.append(kw["json"])
        if kind == "timeout":
            raise httpx.ReadTimeout("simulated")
        args = {"section": "禁忌", "drug": 10 if kind == "out_of_range" else 1}
        if kind == "extra":
            args["external"] = "not allowed"
        call = {
            "type": "function",
            "function": {
                "name": "write_order" if kind == "invalid_tool" else "label",
                "arguments": "{" if kind == "invalid_json" else json.dumps(args),
            },
        }
        calls = [] if kind == "empty" else [call] * (2 if kind == "multiple" else 1)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"tool_calls": calls}}],
                "usage": {"total_tokens": 120},
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake)
    report = review.fixtures()[0][1]
    r = assistant.answer("第一行有何特别限制", SAMPLES[0], report, {})
    assert len(seen) == 1 and SAMPLES[0]["note"] not in str(seen) and "华法林钠片" not in str(seen)
    if kind == "valid":
        assert r["mode"] == "model" and len(r["refs"]) == 1 and r["usage"]["total_tokens"] == 120
    else:
        assert r["mode"] == "fallback" and not r["refs"]


def test_numeric_runs_in_generated_request_id_do_not_block_user_text(api):
    sign(api)
    url = "/api/cases/1026/ask"
    body = dict(request_id="af13800000000bcddcdeddafccddeadf", version=1, question="第一种药的禁忌")
    assert api.post(url, json=body).status_code == 200
    assert api.post(url, json=body).status_code == 200
    assert len(api.get("/api/cases/1026").json()["qa"]) == 1
    assert api.post(url, json=dict(body, question="核对 13800000000")).status_code == 422
    assert api.post(url, json=dict(body, request_id="!bad")).status_code == 422


def test_multisection_qa_keeps_both_targets(api):
    sign(api)
    first = ask(api, 1026, "第一种药的禁忌和注意事项")
    assert first["plan"]["sections"] == ["禁忌", "注意事项"]
    assert [x["id"] for x in first["refs"]] == [21827, 21828]
    second = ask(api, 1026, "那第二种呢")
    assert [x["id"] for x in second["refs"]] == [2885, 2886]
    single = ask(api, 1026, "它的副作用呢")
    assert [x["id"] for x in single["refs"]] == [2884]


def test_readonly_reader_contract(api):
    url = "/api/labels/406/ask"
    data = {"question": "哪些章节提到过敏"}
    assert api.post(url, json=data).status_code == 401
    sign(api, "clerk")
    before = api.get("/api/board").json()
    r = api.post(url, json=data).json()
    assert r["context"] == {"drug_id": 406, "term": "过敏"}
    assert (
        api.post(url, json=dict(data, previous=dict(r["context"], drug_id=405))).status_code == 409
    )
    assert (
        api.post(url, json=dict(data, previous=dict(r["context"], refs=["伪造"]))).status_code
        == 422
    )
    assert api.post(url, json=dict(data, role="pharmacist")).status_code == 422
    assert api.post(url, json={"question": " "}).status_code == 422
    assert api.post(url, json={"question": "患者姓名"}).status_code == 422
    assert api.post("/api/labels/999999999999999999999/ask", json=data).status_code == 404
    assert api.get("/api/board").json() == before
