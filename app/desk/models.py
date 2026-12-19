"""Server-managed planner profiles. Only a short id crosses the request boundary."""

import json
import os
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import local_ai

BASES = {"openai": "https://api.openai.com/v1", "deepseek": "https://api.deepseek.com"}


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")
    provider: Literal["openai", "deepseek", "compatible", "ollama"]
    label: str = Field(default="", max_length=48)
    model: str = Field(pattern=r"^[a-zA-Z0-9_./:@+-]{1,128}$")
    key_env: str = Field(default="", pattern=r"^MED_[A-Z0-9_]*KEY$")
    base_url: str = Field(default="", max_length=320)


@dataclass(frozen=True)
class Profile:
    id: str
    provider: str
    label: str
    model: str = ""
    url: str = ""
    key_env: str = ""

    @property
    def remote(self):
        return self.provider not in ("rules", "ollama")

    def public(self):
        return dict(
            id=self.id,
            provider=self.provider,
            label=self.label,
            model=self.model,
            remote=self.remote,
        )


def make_profile(item):
    if item.provider == "ollama":
        if item.key_env or item.base_url:
            raise ValueError
        local_ai.validate_tag(item.model)
        return Profile(item.id, item.provider, item.label or item.model, item.model)
    if os.getenv("MED_ENABLE_MODEL") != "1" or os.getenv("MED_MODE") == "showcase":
        raise ValueError
    if item.provider in BASES and item.base_url:
        raise ValueError
    url = BASES.get(item.provider, item.base_url).rstrip("/")
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or "\\" in url
        or any(c.isspace() for c in url)
        or parts.path.endswith("/chat/completions")
    ):
        raise ValueError
    if parts.port == 0:
        raise ValueError
    key_env = item.key_env or "MED_" + item.provider.upper() + "_KEY"
    if not os.getenv(key_env, "").strip() or os.getenv(key_env, "").lower().startswith(
        ("sk-example", "replace-me")
    ):
        raise ValueError
    return Profile(item.id, item.provider, item.label or item.model, item.model, url, key_env)


def catalog():
    """Read trusted process settings. Never log validation inputs or expose key references."""
    try:
        items = json.loads(os.getenv("MED_MODEL_PROFILES") or "[]")
        if not isinstance(items, list) or len(items) > 20:
            raise ValueError
        tag = local_ai.model("chat")
        if tag:
            items.insert(0, dict(id="local", provider="ollama", model=tag))
        if os.getenv("MED_ENABLE_MODEL") == "1":
            for kind in ("openai", "deepseek", "compatible"):
                model = os.getenv(f"MED_{kind.upper()}_MODEL", "").strip()
                if model:
                    items.append(
                        dict(
                            id=kind,
                            provider=kind,
                            model=model,
                            base_url=os.getenv("MED_COMPATIBLE_BASE_URL", "")
                            if kind == "compatible"
                            else "",
                        )
                    )
            # Preserve the original private single-model deployment.
            if os.getenv("MED_MODE") == "private" and os.getenv("MED_MODEL_NAME"):
                items.append(
                    dict(
                        id="legacy",
                        provider="compatible",
                        model=os.environ["MED_MODEL_NAME"],
                        key_env="MED_MODEL_KEY",
                        base_url=os.getenv("MED_MODEL_URL", "https://api.deepseek.com"),
                    )
                )
        result = {"rules": Profile("rules", "rules", "本地规则")}
        for spec in items:
            entry = Entry.model_validate(spec)
            if entry.id in result:
                raise ValueError
            result[entry.id] = make_profile(entry)
        if os.getenv("MED_ENABLE_MODEL") == "1" and not any(p.remote for p in result.values()):
            raise ValueError
        default = os.getenv("MED_DEFAULT_MODEL") or (
            "local" if tag else "legacy" if "legacy" in result else "rules"
        )
        if default not in result:
            raise ValueError
        return result, default
    except (ValueError, TypeError, ValidationError):
        raise RuntimeError(
            "Invalid model configuration. Check model IDs, provider, HTTPS base URL, MED_ENABLE_MODEL and key environment names."
        ) from None


def resolve(identifier=""):
    available, default = catalog()
    return available[identifier or default]
