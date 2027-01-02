import json
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from repopilot import __version__
from repopilot.application import (
    ConfigSecurityError,
    compute_config_hash,
    load_run_config,
    resolve_data_dir,
    run_doctor,
)

app = typer.Typer(no_args_is_help=True, help="RepoPilot: 面向个人代码仓库的 Coding Agent")
console = Console()
err_console = Console(stderr=True)


@app.command()
def version() -> None:
    console.print(f"RepoPilot {__version__}")


@app.command()
def doctor(
    repo: Annotated[Path | None, typer.Option(help="可选：检查目标 Git 仓库路径")] = None,
) -> None:
    report = run_doctor(repo)

    console.print(f"Python: {report.python_version} ({report.machine_arch})")
    console.print(f"Data dir: {report.data_dir}", soft_wrap=True)

    table = Table(title="RepoPilot Doctor")
    table.add_column("Name")
    table.add_column("Category")
    table.add_column("Status")
    table.add_column("Message")

    for item in report.checks:
        status = "[green]PASS[/green]" if item.ok else "[red]FAIL[/red]"
        table.add_row(item.name, item.category, status, item.message)

    console.print(table)

    if not report.ok:
        err_console.print("[red]环境检查未通过，请先处理以上FAIL项。[/red]")
        raise typer.Exit(code=1)


@app.command()
def fix(
    repo: Annotated[Path, typer.Option("--repo", help="目标 Git 仓库路径")],
    task: Annotated[str, typer.Option("--task", help="要修复的问题描述")],
    budget_cny: Annotated[
        str | None,
        typer.Option("--budget-cny", help="任务预算上限（人民币，元）"),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help="DeepSeek 模型名"),
    ] = None,
    thinking_mode: Annotated[
        str | None,
        typer.Option("--thinking-mode", help="思考模式: enabled/disabled"),
    ] = None,
    max_model_calls: Annotated[
        int | None,
        typer.Option("--max-model-calls", help="最大模型调用次数"),
    ] = None,
    max_tool_calls: Annotated[
        int | None,
        typer.Option("--max-tool-calls", help="最大工具调用次数"),
    ] = None,
    max_verify_rounds: Annotated[
        int | None,
        typer.Option("--max-verify-rounds", help="最大验收轮数"),
    ] = None,
    max_duration_seconds: Annotated[
        int | None,
        typer.Option("--max-duration-seconds", help="任务最大耗时（秒）"),
    ] = None,
    max_output_tokens: Annotated[
        int | None,
        typer.Option("--max-output-tokens", help="单次模型最大输出 token 数"),
    ] = None,
    command_timeout_seconds: Annotated[
        int | None,
        typer.Option("--command-timeout-seconds", help="单条命令超时时间（秒）"),
    ] = None,
    user_config: Annotated[
        Path | None,
        typer.Option("--user-config", help="用户配置文件路径（JSON）"),
    ] = None,
    repo_config: Annotated[
        Path | None,
        typer.Option("--repo-config", help="仓库配置文件路径（JSON）"),
    ] = None,
) -> None:
    """启动代码修复任务（M0 阶段仅做配置优先级与安全校验）。"""
    try:
        config = load_run_config(
            user_config_path=user_config,
            repo_config_path=repo_config,
            model=model,
            thinking_mode=thinking_mode,
            budget_cny=budget_cny,
            max_model_calls=max_model_calls,
            max_tool_calls=max_tool_calls,
            max_verify_rounds=max_verify_rounds,
            max_duration_seconds=max_duration_seconds,
            max_output_tokens=max_output_tokens,
            command_timeout_seconds=command_timeout_seconds,
        )
    except FileNotFoundError as exc:
        err_console.print(f"[red]配置文件不存在：[/red]{exc}")
        raise typer.Exit(code=2) from None
    except json.JSONDecodeError as exc:
        err_console.print(f"[red]配置文件 JSON 格式错误：[/red]{exc}")
        raise typer.Exit(code=2) from None
    except ConfigSecurityError as exc:
        err_console.print(f"[red]配置安全错误：[/red]{exc}")
        raise typer.Exit(code=2) from None
    except ValidationError as exc:
        err_console.print(f"[red]配置参数校验失败：[/red]{exc}")
        raise typer.Exit(code=2) from None
    except ValueError as exc:
        err_console.print(f"[red]配置值错误：[/red]{exc}")
        raise typer.Exit(code=2) from None

    config_hash = compute_config_hash(config)

    table = Table(title="RepoPilot Fix (M0 配置校验通过)")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("repo", str(repo))
    table.add_row("task", task)
    table.add_row("model", config.model)
    table.add_row("thinking_mode", config.thinking_mode)
    table.add_row("budget_cny", f"¥{config.budget_cny}")
    table.add_row("config_hash", config_hash)
    console.print(table)
    console.print(
        "[yellow]提示：当前为 M0 阶段，仅完成配置校验；完整修复执行将在 M1/M2 启用。[/yellow]"
    )


@app.command()
def status(
    run_id: str = typer.Argument(..., help="任务 ID"),
) -> None:
    run_dir = resolve_data_dir() / "runs" / run_id
    if not run_dir.is_dir():
        err_console.print(
            f"[red]未找到任务：[/red]{run_id}（目录不存在：{run_dir}）",
            soft_wrap=True,
        )
        raise typer.Exit(code=1)

    console.print(f"任务目录：{run_dir}", soft_wrap=True)
    console.print("[yellow]M0 阶段尚未接入 SQLite 存储，完整状态查询将在 M1 启用。[/yellow]")


@app.callback()
def app_callback() -> None:
    """RepoPilot: 面向个人代码仓库的 Coding Agent。"""


def main() -> None:
    app()
