
import typer
from rich.console import Console

from repopilot import __version__

app = typer.Typer(no_args_is_help=True, help="RepoPilot: 面向个人代码仓库的 Coding Agent")

@app.command()
def version():
    Console().print(f"RepoPilot {__version__}")


@app.callback()
def app_callback() -> None:
    """RepoPilot: 面向个人代码仓库的 Coding Agent。"""

def main() -> None:
    app()