from pathlib import Path

from repopilot.application import (
    ENV_API_KEY,
    ENV_DATA_DIR,
    CheckCategory,
    run_doctor,
)


def _fake_runner_all_ok(argv: list[str]) -> tuple[int, str]:
    if argv[0] == "docker":
        return 0, "aarch64"
    if argv[0] == "git":
        return 0, "true"
    return 1, "unexpected command"


def test_run_doctor_all_ok(monkeypatch, tmp_path):
    monkeypatch.setenv(ENV_API_KEY, "sk-fake-secret-value")
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path / "data"))
    repo = tmp_path / "repo"
    repo.mkdir()

    report = run_doctor(repo_path=repo, command_runner=_fake_runner_all_ok)

    assert report.ok is True
    assert report.failed_categories == []
    assert report.data_dir == str(tmp_path / "data")
    assert len(report.checks) == 4
    # Ensure secret value is never leaked into check messages
    for item in report.checks:
        assert "sk-fake-secret-value" not in item.message


def test_run_doctor_without_repo_skips_repository_check(monkeypatch):
    monkeypatch.setenv(ENV_API_KEY, "sk-fake")

    report = run_doctor(command_runner=_fake_runner_all_ok)

    assert report.ok is True
    assert len(report.checks) == 3
    assert all(item.category != CheckCategory.REPOSITORY for item in report.checks)


def test_run_doctor_distinguishes_missing_credentials_and_docker_unavailable(monkeypatch):
    monkeypatch.delenv(ENV_API_KEY, raising=False)

    def fake_docker_down(argv: list[str]) -> tuple[int, str]:
        if argv[0] == "docker":
            return 1, "Cannot connect to the Docker daemon"
        return 0, "true"

    report = run_doctor(command_runner=fake_docker_down)

    assert report.ok is False
    assert CheckCategory.CREDENTIALS in report.failed_categories
    assert CheckCategory.DOCKER in report.failed_categories
    assert CheckCategory.RUNTIME not in report.failed_categories


def test_run_doctor_invalid_repo_missing_path_and_non_git_dir(monkeypatch, tmp_path):
    monkeypatch.setenv(ENV_API_KEY, "sk-fake")

    missing_repo = tmp_path / "does-not-exist"
    report_missing = run_doctor(repo_path=missing_repo, command_runner=_fake_runner_all_ok)
    assert report_missing.ok is False
    assert report_missing.failed_categories == [CheckCategory.REPOSITORY]

    plain_dir = tmp_path / "not-a-git-repo"
    plain_dir.mkdir()

    def fake_not_git(argv: list[str]) -> tuple[int, str]:
        if argv[0] == "docker":
            return 0, "aarch64"
        if argv[0] == "git":
            return 128, "fatal: not a git repository"
        return 1, "unexpected"

    report_non_git = run_doctor(repo_path=plain_dir, command_runner=fake_not_git)
    assert report_non_git.ok is False
    assert report_non_git.failed_categories == [CheckCategory.REPOSITORY]


def test_run_doctor_invalid_repo_file_instead_of_dir(monkeypatch, tmp_path):
    monkeypatch.setenv(ENV_API_KEY, "sk-fake")
    not_a_dir: Path = tmp_path / "plain.txt"
    not_a_dir.write_text("hi", encoding="utf-8")

    report = run_doctor(repo_path=not_a_dir, command_runner=_fake_runner_all_ok)
    assert report.ok is False
    assert report.failed_categories == [CheckCategory.REPOSITORY]
