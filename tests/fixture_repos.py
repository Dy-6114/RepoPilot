import shutil
import subprocess
from pathlib import Path
from typing import Literal

FixtureName = Literal["clean_repo", "failing_repo"]

FIXTURES_ROOT = Path(__file__).resolve().parent / "fixtures"


def _run_git(repo_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def create_fixture_git_repo(name: FixtureName, dest: Path) -> tuple[Path, str]:
    """将指定 fixture 模板复制到 dest 并初始化为单提交 Git 仓库，返回 (路径, base_sha)。"""
    src = FIXTURES_ROOT / name
    if not src.is_dir():
        raise FileNotFoundError(f"Fixture template not found: {src}")

    shutil.copytree(src, dest)
    _run_git(dest, "init", "-b", "main")
    _run_git(dest, "config", "user.name", "RepoPilot Fixture")
    _run_git(dest, "config", "user.email", "fixture@repopilot.local")
    _run_git(dest, "add", ".")
    _run_git(dest, "commit", "-m", f"chore: initialize {name} fixture")
    base_sha = _run_git(dest, "rev-parse", "HEAD")
    return dest, base_sha
