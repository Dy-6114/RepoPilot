import asyncio

import pytest
from pydantic import ValidationError

from repopilot.domain import ModelTurn, Operation, Run, TokenUsage, ToolCall
from repopilot.models import FakeModelClient, ModelClient, ModelRequest
from repopilot.sandbox import CommandRequest, CommandResult, Executor
from repopilot.storage import RunStore


def _sample_turns() -> list[ModelTurn]:
    turn1 = ModelTurn(
        response_id="resp-001",
        model="deepseek-v4-pro",
        finish_reason="tool_calls",
        public_text="",
        reasoning_content="Let me read app.py before editing.",
        tool_calls=[
            ToolCall(
                call_id="call_001",
                name="read_file",
                arguments={"path": "src/app.py", "start_line": 1, "end_line": 40},
            )
        ],
        usage=TokenUsage(input_tokens=500, output_tokens=90, reasoning_tokens=60),
    )
    turn2 = ModelTurn(
        response_id="resp-002",
        model="deepseek-v4-pro",
        finish_reason="stop",
        public_text="Patch applied and checks requested.",
        reasoning_content="All edits complete.",
        usage=TokenUsage(
            input_tokens=900,
            output_tokens=40,
            cached_input_tokens=450,
            reasoning_tokens=20,
        ),
    )
    return [turn1, turn2]


def test_fake_model_client_satisfies_protocol_and_replays_turns():
    turns = _sample_turns()
    fake = FakeModelClient(turns)

    assert isinstance(fake, ModelClient)

    req1 = ModelRequest(
        model="deepseek-v4-pro",
        messages=[{"role": "user", "content": "Fix empty input crash"}],
    )
    req2 = ModelRequest(
        model="deepseek-v4-pro",
        messages=[
            {"role": "user", "content": "Fix empty input crash"},
            {
                "role": "assistant",
                "content": "",
                "reasoning_content": turns[0].reasoning_content,
            },
            {"role": "tool", "tool_call_id": "call_001", "content": "def parse(x): ..."},
        ],
    )

    out1 = asyncio.run(fake.respond(req1))
    out2 = asyncio.run(fake.respond(req2))

    assert out1 == turns[0]
    assert out2 == turns[1]
    assert fake.recorded_requests == [req1, req2]

    with pytest.raises(RuntimeError, match="no more recorded turns"):
        asyncio.run(fake.respond(req2))


def test_fake_model_client_from_jsonl_replay(tmp_path):
    turns = _sample_turns()
    recording = tmp_path / "transcript.jsonl"
    recording.write_text(
        f"{turns[0].model_dump_json()}\n\n{turns[1].model_dump_json()}\n",
        encoding="utf-8",
    )

    fake = FakeModelClient.from_jsonl(recording)
    req = ModelRequest(
        model="deepseek-v4-pro",
        messages=[{"role": "user", "content": "Replay test"}],
    )

    assert asyncio.run(fake.respond(req)) == turns[0]
    assert asyncio.run(fake.respond(req)) == turns[1]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"model": "deepseek-v4-pro", "messages": []},
        {"model": "", "messages": [{"role": "user", "content": "hi"}]},
        {
            "model": "deepseek-v4-pro",
            "thinking_mode": "high",
            "messages": [{"role": "user", "content": "hi"}],
        },
        {
            "model": "deepseek-v4-pro",
            "messages": [{"role": "user", "content": "hi"}],
            "unknown": 1,
        },
    ],
)
def test_model_request_validation(kwargs):
    with pytest.raises(ValidationError):
        ModelRequest(**kwargs)


def test_command_request_and_result_validation():
    req = CommandRequest(argv=["pytest", "-q"])
    assert req.cwd == "."
    assert req.timeout_seconds == 120

    res = CommandResult(exit_code=0, stdout="3 passed", duration_ms=120)
    assert res.timed_out is False

    timed_out_res = CommandResult(
        exit_code=124,
        stderr="timeout",
        duration_ms=120_000,
        timed_out=True,
    )
    assert timed_out_res.timed_out is True

    with pytest.raises(ValidationError):
        CommandRequest(argv=[])

    with pytest.raises(ValidationError):
        CommandResult(exit_code=0, duration_ms=-1)


def test_executor_and_run_store_protocols_runtime_checkable():
    class DummyExecutor:
        async def run(self, request: CommandRequest) -> CommandResult:
            return CommandResult(exit_code=0, stdout="ok", duration_ms=1)

    class InMemoryRunStore:
        def __init__(self) -> None:
            self._runs: dict[str, Run] = {}
            self._ops: dict[str, list[Operation]] = {}

        def save_run(self, run: Run) -> None:
            self._runs[run.run_id] = run

        def get_run(self, run_id: str) -> Run | None:
            return self._runs.get(run_id)

        def save_operation(self, operation: Operation) -> None:
            self._ops.setdefault(operation.run_id, []).append(operation)

        def list_operations(self, run_id: str) -> list[Operation]:
            return list(self._ops.get(run_id, []))

    executor = DummyExecutor()
    store = InMemoryRunStore()

    assert isinstance(executor, Executor)
    assert isinstance(store, RunStore)

    result = asyncio.run(executor.run(CommandRequest(argv=["echo", "hi"])))
    assert result.exit_code == 0
