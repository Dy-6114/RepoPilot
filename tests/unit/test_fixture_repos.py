import subprocess
import sys

from fixture_repos import create_fixture_git_repo


def test_clean_fixture_repo_is_valid_git_and_passes_pytest(tmp_path):
    repo_dir, base_sha = create_fixture_git_repo("clean_repo", tmp_path / "clean")

    assert (repo_dir / ".git").is_dir()
    assert len(base_sha) == 40

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--color=no"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "2 passed" in proc.stdout


def test_failing_fixture_repo_is_valid_git_and_has_deterministic_failure(tmp_path):
    repo_dir, base_sha = create_fixture_git_repo("failing_repo", tmp_path / "failing")

    assert (repo_dir / ".git").is_dir()
    assert len(base_sha) == 40

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--color=no"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "1 failed, 1 passed" in proc.stdout
    assert "test_parse_csv_ints_empty_input" in proc.stdout
