from collections.abc import Sequence
from pathlib import Path
from typing import Self

from repopilot.domain import ModelTurn
from repopilot.models.protocol import ModelRequest


class FakeModelClient:
    def __init__(self, turns: Sequence[ModelTurn]) -> None:
        self._turns: list[ModelTurn] = list(turns)
        self._index: int = 0
        self.recorded_requests: list[ModelRequest] = []

    @classmethod
    def from_jsonl(cls, path: Path) -> Self:
        lines = path.read_text(encoding="utf-8").splitlines()
        turns = [
            ModelTurn.model_validate_json(line) for line in lines if line.strip()
        ]
        return cls(turns)


    async def respond(self, request: ModelRequest) -> ModelTurn:
        self.recorded_requests.append(request)
        if self._index >= len(self._turns):
            raise RuntimeError("FakeModelClient has no more recorded turns")
        turn = self._turns[self._index]
        self._index += 1
        return turn