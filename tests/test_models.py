"""No network access or vendor keys required."""

import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from app.desk import local_ai, models, server, store

Q = "先核对风险，再查缺项"


@pytest.fixture
def multi(monkeypatch, tmp_path):
    for k, v in {
        "MED_MODE": "demo",
        "MED_DB": str(tmp_path / "profiles.db"),
        "MED_ENABLE_MODEL": "1",
        "MED_OPENAI_MODEL": "openai-example",
        "MED_OPENAI_KEY": "example-oai",
        "MED_DEEPSEEK_MODEL": "deepseek-example",
        "MED_DEEPSEEK_KEY": "example-ds",
        "MED_COMPATIBLE_MODEL": "team/test",
        "MED_COMPATIBLE_BASE_URL": "https://gateway.example/v1/",
        "MED_COMPATIBLE_KEY": "example-gateway",
        "MED_MODEL_PROFILES": json.dumps(
            [
                dict(id="small", provider="ollama", model="local:tiny"),
                dict(id="large", provider="ollama", model="local:large"),
            ]
        ),
    }.items():
        monkeypatch.setenv(k, v)
    server.buckets.clear()
    with TestClient(server.app, headers={"X-Med-Desk": "1"}) as c:
        assert c.get("/api/session").json()["models"] == []
        c.post("/api/session", json=dict(role="pharmacist")).raise_for_status()
        yield c


def question(model_id, req="request1", **extra):
    return dict(model_id=model_id, version=1, question=Q, request_id=req, **extra)


def test_profiles_are_server_owned(multi, monkeypatch):
    session = multi.get("/api/session").json()
    assert session["default_model"] == "rules"
    assert {p["id"] for p in session["models"]} == {
        "rules",
        "openai",
        "deepseek",
        "compatible",
        "large",
        "small",
    }
    assert not any(
        t in str(session)
        for t in ["example-oai", "example-ds", "example-gateway", "MED_", "gateway.example"]
    )
    for bad in (
        question("unknown"),
        question("openai", base_url="https://bad.example"),
        question("deepseek", key="not-accepted"),
    ):
        assert multi.post("/api/cases/1026/ask", json=bad).status_code == 422
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("rules must not call API"))
    multi.post("/api/cases/1026/ask", json=question("rules")).raise_for_status()
    assert multi.get("/api/cases/1026").json()["qa"][-1]["mode"] == "local"
    multi.post("/api/session", json=dict(role="clerk")).raise_for_status()
    assert multi.get("/api/session").json()["models"] == []
    assert multi.post("/api/cases/1026/ask", json=question("openai")).status_code == 403


@pytest.mark.parametrize(
    "kind,host,key,model",
    [
        ("openai", "https://api.openai.com/v1", "example-oai", "openai-example"),
        ("deepseek", "https://api.deepseek.com", "example-ds", "deepseek-example"),
        ("compatible", "https://gateway.example/v1", "example-gateway", "team/test"),
    ],
)
def test_vendor_contract_and_replay(multi, monkeypatch, kind, host, key, model):
    calls = []

    def provider(url, **kwargs):
        calls.append(url)
        assert url == host + "/chat/completions"
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        assert kwargs["headers"]["Authorization"] == "Bearer " + key
        data = kwargs["json"]
        assert data["model"] == model and data["tools"][0]["function"]["name"] == "workflow"
        assert data["messages"][-1]["content"] == Q
        assert "华法林钠片" not in str(data)
        assert "max_completion_tokens" in data if kind == "openai" else "max_tokens" in data
        tool = dict(
            type="function",
            function=dict(
                name="workflow", arguments=json.dumps({"steps": ["核对规则", "检查缺项"]})
            ),
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"tool_calls": [tool]}}], "usage": {"total_tokens": 30}},
        )

    monkeypatch.setattr(httpx, "post", provider)
    path = "/api/cases/1026/ask"
    for _ in range(2):
        multi.post(path, json=question(kind)).raise_for_status()
    assert multi.post(path, json=question("rules")).status_code == 409
    assert len(calls) == 1
    data = multi.get("/api/cases/1026").json()
    assert data["state"] == "pending" and data["qa"][-1]["planner"] == model
    report = multi.get("/api/agent/metrics").json()
    assert report["latest"][0]["vendor"] == kind and report["cost"] is None
    assert key not in str(data) + str(report)
    with store.db() as db:
        assert key not in "".join(db.iterdump())


def test_no_cross_request_routing(multi, monkeypatch):
    seen = []

    def propose(q, usage, tag):
        seen.append(tag)
        return ["rules", "gaps"]

    monkeypatch.setattr(local_ai, "propose", propose)

    def ask(mid):
        multi.post("/api/cases/1026/ask", json=question(mid, "session-" + mid)).raise_for_status()

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(ask, ["large", "small", "rules"]))
    assert sorted(seen) == ["local:large", "local:tiny"]
    replies = multi.get("/api/cases/1026").json()["qa"]
    assert {r["model_id"]: r["planner"] for r in replies} == {
        "large": "local:large",
        "small": "local:tiny",
        "rules": "",
    }


@pytest.mark.parametrize(
    "bad",
    [
        '[{"id":"rules","provider":"ollama","model":"x"}]',
        '[{"id":"a","provider":"ollama","model":"x"},{"id":"a","provider":"ollama","model":"y"}]',
        '[{"id":"bad","provider":"openai","model":"x","key":"NO_ECHO"}]',
        '[{"id":"bad","provider":"compatible","model":"x","base_url":"http://insecure.example"}]',
        '[{"id":"bad","provider":"compatible","model":"x","base_url":"https://gateway.example/?key=NO_ECHO"}]',
        '[{"id":"bad","provider":"openai","model":"x","key_env":"PATH"}]',
        "not valid JSON",
    ],
)
def test_invalid_config_fails_closed(multi, monkeypatch, bad):
    monkeypatch.setenv("MED_MODEL_PROFILES", bad)
    with pytest.raises(RuntimeError) as ex:
        models.catalog()
    assert "NO_ECHO" not in str(ex.value)
