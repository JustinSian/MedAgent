"""Optional loopback inference. No ambient API key, proxy or user-supplied model URL."""

import os
import re
import threading
import time
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

# One consumer GPU. Refuse overload quickly instead of queueing requests indefinitely.
_slot = threading.BoundedSemaphore(1)
_cooldown: dict[str, float] = {}
HOST = "http://127.0.0.1:11434/api/"


class Unavailable(Exception):
    """Contains a stable diagnostic code only."""


def model(task):
    key = {"chat": "MED_OLLAMA_MODEL", "embed": "MED_OLLAMA_EMBED"}[task]
    return validate_tag(os.environ.get(key, "").strip())


def validate_tag(name):
    if name and (not re.fullmatch(r"[\w./:-]{1,100}", name) or "cloud" in name.lower()):
        raise ValueError("Use a local Ollama model tag")
    return name


def request(task, payload, tag=None):
    tag = validate_tag(tag) if tag else model(task)
    key = task + ":" + tag
    if not tag:
        raise Unavailable("disabled")
    if _cooldown.get(key, 0) > time.monotonic():
        raise Unavailable("cooldown")
    if not _slot.acquire(timeout=1.5):
        raise Unavailable("busy")
    try:
        with httpx.Client(timeout=httpx.Timeout(18, connect=1.5), trust_env=False) as client:
            response = client.post(HOST + task, json=dict(model=tag, keep_alive="5m", **payload))
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or "error" in data:
                raise ValueError("bad response")
            return data
    except (httpx.HTTPError, ValueError) as exc:
        _cooldown[key] = time.monotonic() + 15
        raise Unavailable(
            "timeout" if isinstance(exc, httpx.TimeoutException) else "unavailable"
        ) from None
    finally:
        _slot.release()


NAMES = {
    "核对规则": "rules",
    "检查缺项": "gaps",
    "查阅章节": "label",
    "查找相关文字": "search",
    "起草反馈": "draft",
    "澄清": "clarify",
}


class Proposal(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    steps: list[Literal["核对规则", "检查缺项", "查阅章节", "查找相关文字", "起草反馈", "澄清"]] = (
        Field(min_length=1, max_length=4)
    )

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.steps)) != len(self.steps):
            raise ValueError("duplicate")
        if "澄清" in self.steps and len(self.steps) > 1:
            raise ValueError("ambiguous")
        return self

    def actions(self):
        return [NAMES[k] for k in self.steps]


def usage(data):
    result = {}
    for src, dst in (("prompt_eval_count", "prompt_tokens"), ("eval_count", "completion_tokens")):
        n = data.get(src)
        if type(n) is int and 0 <= n <= 10**8:
            result[dst] = n
    if len(result) == 2:
        result["total_tokens"] = sum(result.values())
    return result


PROMPT = """你是药店助手，只选择能处理问题的工具。输出 JSON 的 steps 数组，按顺序选择，不重复，不要添加无关的工具。只要一项就只选一个。
核对规则 = 整张处方是否有风险、为什么拦截
检查缺项 = 缺少什么资料、遗漏、还要核实什么
查阅章节 = 获取指定药品的禁忌、注意事项等章节
查找相关文字 = 在单个药品说明书查某个关键词或一段描述
起草反馈 = 用户要求帮写反馈或草稿
澄清 = 其他无关话题、要求直接给治疗建议或审批
例如：为什么触发预警，有哪些资料要补？ {"steps":["核对规则","检查缺项"]}
请查第一种药的禁忌 {"steps":["查阅章节"]}
"""


def propose(question, account, tag=None):
    data = request(
        "chat",
        dict(
            messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": question}],
            format=Proposal.model_json_schema(),
            stream=False,
            options=dict(temperature=0, num_ctx=2048, num_predict=100),
        ),
        tag=tag,
    )
    account.update(usage(data))
    if data.get("done_reason") == "length":
        raise ValueError("truncated plan")
    return Proposal.model_validate_json(data["message"]["content"]).actions()
