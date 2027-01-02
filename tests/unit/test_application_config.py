import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from repopilot.application import (
    ENV_API_KEY,
    ENV_DATA_DIR,
    ConfigSecurityError,
    compute_config_hash,
    load_run_config,
    resolve_data_dir,
)
from repopilot.domain import RunConfig


def test_resolve_data_dir_default_and_env_override(monkeypatch, tmp_path):
    monkeypatch.delenv(ENV_DATA_DIR, raising=False)
    assert resolve_data_dir() == Path.home() / ".local" / "share" / "repopilot"

    custom = tmp_path / "custom-data"
    monkeypatch.setenv(ENV_DATA_DIR, str(custom))
    assert resolve_data_dir() == custom


def test_compute_config_hash_is_deterministic_and_sensitive():
    cfg_a = RunConfig(budget_cny=Decimal("1.50"), max_model_calls=15)
    cfg_b = RunConfig(max_model_calls=15, budget_cny=Decimal("1.50"))
    cfg_c = RunConfig(budget_cny=Decimal("2.00"), max_model_calls=15)

    hash_a = compute_config_hash(cfg_a)
    hash_b = compute_config_hash(cfg_b)
    hash_c = compute_config_hash(cfg_c)

    assert hash_a.startswith("sha256:")
    assert hash_a == hash_b
    assert hash_a != hash_c


def test_load_run_config_priority_cli_over_user_over_default(tmp_path):
    user_cfg = tmp_path / "user.json"
    user_cfg.write_text(
        json.dumps(
            {
                "model": "deepseek-flash",
                "budget_cny": "3.00",
                "max_model_calls": 12,
            }
        ),
        encoding="utf-8",
    )

    cfg = load_run_config(
        user_config_path=user_cfg,
        budget_cny="2.00",
        thinking_mode="disabled",
    )

    assert cfg.model == "deepseek-flash"
    assert cfg.budget_cny == Decimal("2.00")
    assert cfg.max_model_calls == 12
    assert cfg.thinking_mode == "disabled"
    assert cfg.max_tool_calls == 60


def test_load_run_config_rejects_repo_overriding_protected_keys(tmp_path):
    repo_cfg = tmp_path / ".repopilot.json"
    repo_cfg.write_text(
        json.dumps({"budget_cny": "99.00", "max_tool_calls": 999}),
        encoding="utf-8",
    )

    with pytest.raises(ConfigSecurityError, match="budget_cny"):
        load_run_config(repo_config_path=repo_cfg)


def test_load_run_config_allows_non_protected_repo_metadata(tmp_path):
    repo_cfg = tmp_path / ".repopilot.json"
    repo_cfg.write_text(
        json.dumps({"python_version": "3.12", "test_profile": "pytest"}),
        encoding="utf-8",
    )

    cfg = load_run_config(repo_config_path=repo_cfg)
    assert cfg == RunConfig()


@pytest.mark.parametrize(
    "secret_key",
    ["api_key", "DEEPSEEK_API_KEY", "token", "secret"],
)
def test_load_run_config_rejects_secrets_in_user_or_repo_config(tmp_path, secret_key):
    secret_value = "sk-super-secret-value-do-not-leak"
    user_cfg = tmp_path / "user.json"
    user_cfg.write_text(json.dumps({secret_key: secret_value}), encoding="utf-8")

    with pytest.raises(ConfigSecurityError) as exc_info:
        load_run_config(user_config_path=user_cfg)

    error_msg = str(exc_info.value)
    assert ENV_API_KEY in error_msg
    assert secret_value not in error_msg


def test_load_run_config_invalid_user_config_errors(tmp_path):
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{broken", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_run_config(user_config_path=bad_json)

    list_json = tmp_path / "list.json"
    list_json.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(ValueError):
        load_run_config(user_config_path=list_json)

    unknown_key = tmp_path / "unknown.json"
    unknown_key.write_text(json.dumps({"budjet_cny": "2.00"}), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_run_config(user_config_path=unknown_key)
