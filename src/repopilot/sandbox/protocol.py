from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    argv: list[str] = Field(min_length=1)
    cwd: str = Field(default=".", min_length=1)
    timeout_seconds: int = Field(default=120, ge=1)


class CommandResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    exit_code: int
    timed_out: bool = False
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = Field(ge=0)


@runtime_checkable
class Executor(Protocol):
    async def run(self, request: CommandRequest) -> CommandResult: ...
