import pytest
from typer.testing import CliRunner

from repopilot.cli import app


@pytest.fixture
def prepare_env():
    runner = CliRunner()
    return app, runner

def test_cli_help(prepare_env):
    app, runner = prepare_env
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert "RepoPilot" in res.stdout

def test_cli_version(prepare_env):
    app, runner = prepare_env
    res = runner.invoke(app, ["version"])
    assert res.exit_code == 0
    assert "0.1.0" in res.stdout
