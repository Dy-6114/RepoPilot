import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from repopilot.domain import RunConfig

ENV_DATA_DIR = "REPOPILOT_DATA_DIR"
ENV_API_KEY = "DEEPSEEK_API_KEY"

PROTECTED_CONFIG_KEYS: frozenset[str] = frozenset(
    {
        "model",
        "thinking_mode",
        "budget_cny",
        "max_model_calls",
        "max_tool_calls",
        "max_verify_rounds",
        "max_duration_seconds",
        "max_output_tokens",
        "command_timeout_seconds",
    }
)

FORBIDDEN_SECRET_KEYS: frozenset[str] = frozenset(
    {
        "api_key",
        "deepseek_api_key",
        "openai_api_key",
        "token",
        "secret",
    }
)


class ConfigError(Exception):
    """配置相关错误的基类。"""


class ConfigSecurityError(ConfigError):
    """违反配置安全边界（如仓库配置试图覆盖受保护字段，或配置文件含凭据）。"""


def resolve_data_dir() -> Path:
    raw = os.getenv(ENV_DATA_DIR)
    if raw and raw.strip():
        return Path(raw.strip()).expanduser()
    return Path.home() / ".local" / "share" / "repopilot"


def compute_config_hash(config: RunConfig) -> str:
    payload = config.model_dump(mode="json")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def _read_json_object(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    raw = json.loads(text)
    if not isinstance(raw, dict):
        raise ValueError(f"配置文件顶层必须是 JSON 对象: {path}")
    return raw


def _reject_secret_keys(data: dict[str, Any], source: str) -> None:
    found = sorted(key for key in data if key.lower() in FORBIDDEN_SECRET_KEYS)
    if found:
        keys_str = ", ".join(found)
        raise ConfigSecurityError(
            f"{source}禁止包含敏感凭据字段: {keys_str}；请改用环境变量 {ENV_API_KEY}"
        )


def load_run_config(
    user_config_path: Path | None = None,
    repo_config_path: Path | None = None,
    *,
    model: str | None = None,
    thinking_mode: str | None = None,
    budget_cny: Decimal | str | None = None,
    max_model_calls: int | None = None,
    max_tool_calls: int | None = None,
    max_verify_rounds: int | None = None,
    max_duration_seconds: int | None = None,
    max_output_tokens: int | None = None,
    command_timeout_seconds: int | None = None,
) -> RunConfig:
    merged: dict[str, Any] = {}

    if user_config_path is not None:
        user_data = _read_json_object(user_config_path)
        _reject_secret_keys(user_data, "用户配置")
        merged.update(user_data)

    if repo_config_path is not None:
        repo_data = _read_json_object(repo_config_path)
        _reject_secret_keys(repo_data, "仓库配置")
        forbidden = sorted(set(repo_data.keys()) & PROTECTED_CONFIG_KEYS)
        if forbidden:
            keys_str = ", ".join(forbidden)
            raise ConfigSecurityError(f"仓库配置不允许覆盖受保护字段: {keys_str}")

    cli_overrides: dict[str, Any] = {
        "model": model,
        "thinking_mode": thinking_mode,
        "budget_cny": budget_cny,
        "max_model_calls": max_model_calls,
        "max_tool_calls": max_tool_calls,
        "max_verify_rounds": max_verify_rounds,
        "max_duration_seconds": max_duration_seconds,
        "max_output_tokens": max_output_tokens,
        "command_timeout_seconds": command_timeout_seconds,
    }
    for key, value in cli_overrides.items():
        if value is not None:
            merged[key] = value

    return RunConfig.model_validate(merged)
