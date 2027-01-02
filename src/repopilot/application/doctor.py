import os
import platform
import shutil
import subprocess
import sys
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from repopilot.application.config import ENV_API_KEY, resolve_data_dir


class CheckCategory(StrEnum):
    RUNTIME = "runtime"
    CREDENTIALS = "credentials"
    DOCKER = "docker"
    REPOSITORY = "repository"


class CheckItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str
    category: CheckCategory
    ok: bool
    message: str


class DoctorReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    python_version: str
    machine_arch: str
    data_dir: str
    checks: list[CheckItem]

    @property
    def ok(self) -> bool:
        return all(item.ok for item in self.checks)

    @property
    def failed_categories(self) -> list[CheckCategory]:
        return [item.category for item in self.checks if not item.ok]


CommandRunner = Callable[[list[str]], tuple[int, str]]


def _default_command_runner(argv: list[str]) -> tuple[int, str]:
    if shutil.which(argv[0]) is None:
        return 127, f"command not found: {argv[0]}"

    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=False)
    except subprocess.TimeoutExpired:
        return 124, "command timed out"
    except OSError as exc:
        return 1, str(exc)
    return proc.returncode, (proc.stdout or proc.stderr).strip()


def run_doctor(
    repo_path: Path | None = None, *, command_runner: CommandRunner | None = None
) -> DoctorReport:
    runner = command_runner or _default_command_runner

    python_version = platform.python_version()
    machine_arch = platform.machine()
    data_dir = str(resolve_data_dir())

    python_runtime = CheckItem(
        name="python_runtime",
        category=CheckCategory.RUNTIME,
        ok=sys.version_info >= (3, 12),
        message=f"Python {platform.python_version()}",
    )

    api_key = os.getenv(ENV_API_KEY)
    has_api_key = bool(api_key and api_key.strip())
    deepseek_api_key = CheckItem(
        name="deepseek_api_key",
        category=CheckCategory.CREDENTIALS,
        ok=has_api_key,
        message=f"{ENV_API_KEY} is set"
        if has_api_key
        else f"Missing environment variable: {ENV_API_KEY}",
    )

    docker_code, docker_output = runner(["docker", "info", "--format", "{{.Architecture}}"])
    docker_ok = docker_code == 0
    docker_daemon = CheckItem(
        name="docker_daemon",
        category=CheckCategory.DOCKER,
        ok=docker_ok,
        message=f"Docker available ({docker_output})"
        if docker_ok
        else f"Docker unavailable: {docker_output}",
    )

    checks: list[CheckItem] = [python_runtime, deepseek_api_key, docker_daemon]

    if repo_path is not None:
        if not repo_path.exists() or not repo_path.is_dir():
            checks.append(
                CheckItem(
                    name="target_repo",
                    category=CheckCategory.REPOSITORY,
                    ok=False,
                    message=f"Repository path not found or not a directory: {repo_path}",
                )
            )
        else:
            git_code, git_output = runner(
                ["git", "-C", str(repo_path), "rev-parse", "--is-inside-work-tree"]
            )
            repo_ok = git_code == 0 and git_output == "true"
            checks.append(
                CheckItem(
                    name="target_repo",
                    category=CheckCategory.REPOSITORY,
                    ok=repo_ok,
                    message=(
                        f"Valid Git repository: {repo_path}"
                        if repo_ok
                        else f"Invalid Git repository: {git_output}"
                    ),
                )
            )

    return DoctorReport(
        python_version=python_version, machine_arch=machine_arch, data_dir=data_dir, checks=checks
    )
