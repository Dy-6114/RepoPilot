from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from repopilot.domain import ModelTurn


class ModelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    model: str = Field(min_length=1)
    thinking_mode: Literal["enabled", "disabled"] = "enabled"
    messages: list[dict[str, Any]] = Field(min_length=1)
    tools: list[dict[str, Any]] = Field(default_factory=list)
    max_output_tokens: int = Field(default=4096, ge=1)


@runtime_checkable
class ModelClient(Protocol):
    async def respond(self, request: ModelRequest) -> ModelTurn: ...
