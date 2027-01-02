import json
import re

import pytest
from typer.testing import CliRunner

from repopilot.application import (
    ENV_DATA_DIR,
    CheckCategory,
    CheckItem,
    DoctorReport,
)
from repopilot.cli import app

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def _plain(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


@pytest.fixture
def cli_runner() -> CliRunner:
    return CliRunner(env={"NO_COLOR": "1", "COLUMNS": "200"})


def test_cli_help(cli_runner: CliRunner):
    res = cli_runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert "RepoPilot" in res.stdout


def test_cli_version(cli_runner: CliRunner):
    res = cli_runner.invoke(app, ["version"])
    assert res.exit_code == 0
    assert "0.1.0" in res.stdout


def test_doctor_all_ok(cli_runner: CliRunner, monkeypatch: pytest.MonkeyPatch, tmp_path):
    captured: list[object] = []

    def fake_run_doctor(repo_path=None):
        captured.append(repo_path)
        return DoctorReport(
            python_version="3.12.8",
            machine_arch="arm64",
            data_dir=str(tmp_path / "data"),
            checks=[
                CheckItem(
                    name="python_runtime",
                    category=CheckCategory.RUNTIME,
                    ok=True,
                    message="Python 3.12.8",
                ),
                CheckItem(
                    name="deepseek_api_key",
                    category=CheckCategory.CREDENTIALS,
                    ok=True,
                    message="DEEPSEEK_API_KEY is set",
                ),
                CheckItem(
                    name="docker_daemon",
                    category=CheckCategory.DOCKER,
                    ok=True,
                    message="Docker available (aarch64)",
                ),
            ],
        )

    monkeypatch.setattr("repopilot.cli.run_doctor", fake_run_doctor)

    res = cli_runner.invoke(app, ["doctor", "--repo", str(tmp_path)])
    assert res.exit_code == 0
    assert captured == [tmp_path]
    assert "python_runtime" in res.stdout
    assert "PASS" in res.stdout


def test_doctor_failure_returns_exit_code_1(
    cli_runner: CliRunner, monkeypatch: pytest.MonkeyPatch, tmp_path
):
    def fake_run_doctor(repo_path=None):
        return DoctorReport(
            python_version="3.12.8",
            machine_arch="arm64",
            data_dir=str(tmp_path / "data"),
            checks=[
                CheckItem(
                    name="deepseek_api_key",
                    category=CheckCategory.CREDENTIALS,
                    ok=False,
                    message="Missing environment variable: DEEPSEEK_API_KEY",
                ),
                CheckItem(
                    name="docker_daemon",
                    category=CheckCategory.DOCKER,
                    ok=False,
                    message="Docker unavailable",
                ),
            ],
        )

    monkeypatch.setattr("repopilot.cli.run_doctor", fake_run_doctor)

    res = cli_runner.invoke(app, ["doctor"])
    assert res.exit_code == 1
    assert "deepseek_api_key" in res.output
    assert "docker_daemon" in res.output
    assert "FAIL" in res.output


def test_fix_help(cli_runner: CliRunner):
    res = cli_runner.invoke(app, ["fix", "--help"])
    assert res.exit_code == 0
    plain = _plain(res.stdout)
    for option in ("--repo", "--task", "--budget-cny", "--model", "--user-config", "--repo-config"):
        assert option in plain


def test_fix_config_precedence_cli_overrides_user_config(cli_runner: CliRunner, tmp_path):
    user_cfg = tmp_path / "user.json"
    user_cfg.write_text(
        json.dumps({"model": "deepseek-flash", "budget_cny": "3.00"}),
        encoding="utf-8",
    )

    res = cli_runner.invoke(
        app,
        [
            "fix",
            "--repo",
            str(tmp_path),
            "--task",
            "修复空输入异常",
            "--user-config",
            str(user_cfg),
            "--budget-cny",
            "1.50",
        ],
    )
    assert res.exit_code == 0
    assert "deepseek-flash" in res.stdout
    assert "1.50" in res.stdout
    assert "sha256:" in res.stdout


def test_fix_rejects_protected_repo_config_with_exit_code_2(cli_runner: CliRunner, tmp_path):
    repo_cfg = tmp_path / "repo.json"
    repo_cfg.write_text(json.dumps({"budget_cny": "999.00"}), encoding="utf-8")

    res = cli_runner.invoke(
        app,
        [
            "fix",
            "--repo",
            str(tmp_path),
            "--task",
            "修复空输入异常",
            "--repo-config",
            str(repo_cfg),
        ],
    )
    assert res.exit_code == 2
    assert res.exception is None or isinstance(res.exception, SystemExit)
    assert "配置安全错误" in res.output
    assert "budget_cny" in res.output


def test_fix_rejects_missing_config_file_and_invalid_json(cli_runner: CliRunner, tmp_path):
    missing = tmp_path / "missing.json"
    res_missing = cli_runner.invoke(
        app,
        ["fix", "--repo", str(tmp_path), "--task", "test", "--user-config", str(missing)],
    )
    assert res_missing.exit_code == 2
    assert "配置文件不存在" in res_missing.output

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    res_bad = cli_runner.invoke(
        app,
        ["fix", "--repo", str(tmp_path), "--task", "test", "--user-config", str(bad_json)],
    )
    assert res_bad.exit_code == 2
    assert "JSON 格式错误" in res_bad.output


def test_fix_rejects_non_whitelist_model_with_exit_code_2(cli_runner: CliRunner, tmp_path):
    res = cli_runner.invoke(
        app,
        ["fix", "--repo", str(tmp_path), "--task", "test", "--model", "gpt-5"],
    )
    assert res.exit_code == 2
    assert "配置参数校验失败" in res.output


def test_status_missing_and_existing_run(
    cli_runner: CliRunner, monkeypatch: pytest.MonkeyPatch, tmp_path
):
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path))

    res_missing = cli_runner.invoke(app, ["status", "run-does-not-exist"])
    assert res_missing.exit_code == 1
    assert "未找到任务" in res_missing.output

    run_dir = tmp_path / "runs" / "run-001"
    run_dir.mkdir(parents=True)
    res_ok = cli_runner.invoke(app, ["status", "run-001"])
    assert res_ok.exit_code == 0
    assert "run-001" in _plain(res_ok.stdout)
