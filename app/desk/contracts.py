"""The browser can submit input, never findings, roles or target state."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def check_sample(cls, value, info):
        if (
            isinstance(value, str)
            # Opaque request IDs have their own strict syntax. Random digit runs in
            # a UUID must never turn an otherwise valid retry into a 422.
            and info.field_name not in {"password", "request_id"}
            and re.search(
                r"(?<!\d)(?:1[3-9]\d{9}|\d{17}[\dxX])(?!\d)|身份证号|手机号|住址|患者姓名",
                value,
            )
        ):
            raise ValueError("仅允许合成数据")
        return value


class Prescription(Contract):
    age: int = Field(ge=1, le=120, strict=True)
    sex: Literal["男", "女", "未知"]
    note: str = Field(default="", max_length=180)
    allergy: str = Field(default="未提供", max_length=60)
    text: str = Field(min_length=2, max_length=900)

    @field_validator("text")
    @classmethod
    def split_drugs(cls, text):
        lines = [s.strip() for s in re.split("[\r\n;；]+", text) if s.strip()]
        if not 1 <= len(lines) <= 8 or any(len(s) > 110 for s in lines):
            raise ValueError("每行一种药，最多 8 行，每行最多 110 字")
        return "\n".join(lines)


class Mutation(Contract):
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{8,64}$")


class Intake(Mutation):
    form: Prescription


class Revision(Intake):
    version: int = Field(ge=1)


class Decision(Mutation):
    version: int = Field(ge=1)
    action: Literal["return", "refer", "archive"]
    reason: str = Field(min_length=3, max_length=300)


class Question(Mutation):
    version: int = Field(ge=1)
    model_id: str = Field(default="", pattern=r"^(?:[a-z][a-z0-9_-]{0,31})?$")
    question: str = Field(min_length=1, max_length=250)


class ReaderContext(Contract):
    drug_id: int = Field(strict=True, ge=1, le=2147483647)
    term: str = Field(min_length=1, max_length=32)


class ReaderQuestion(Contract):
    question: str = Field(min_length=1, max_length=160)
    strategy: Literal["exact", "hybrid"] = "exact"
    previous: ReaderContext | None = None


class Login(Contract):
    role: Literal["clerk", "pharmacist"]
    password: str = Field(default="", max_length=256)


SAMPLES = [
    dict(
        age=62,
        sex="女",
        note="房颤随访，合并用药待核对",
        allergy="自述无",
        text="华法林钠片 2.5mg 每日1次 7天\n阿司匹林肠溶片 100mg 每日1次 7天",
    ),
    dict(
        age=38,
        sex="男",
        note="门诊处方，核对用药频次",
        allergy="自述无",
        text="蒙脱石散 3g 每日3次 3天\n奥美拉唑肠溶胶囊 20mg 每日1次 7天",
    ),
    dict(
        age=29,
        sex="女",
        note="门诊初诊，过敏史待确认",
        allergy="未提供",
        text="阿莫西林胶囊 0.5g 每日3次 3天",
    ),
    dict(
        age=56,
        sex="男",
        note="慢病续方",
        allergy="自述无",
        text="盐酸二甲双胍缓释片 0.5g 每日1次 14天",
    ),
    dict(
        age=35,
        sex="女",
        note="季节性鼻炎",
        allergy="自述无",
        text="氯雷他定片 10mg 每日1次 5天",
    ),
    dict(
        age=47,
        sex="男",
        note="门诊用药，资料待核",
        allergy="未提供",
        text="布洛芬 每日2次 3天",
    ),
]
