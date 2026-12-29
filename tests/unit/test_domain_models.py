from datetime import UTC
from decimal import Decimal

import pytest
from pydantic import ValidationError

from repopilot.domain import (
    SCHEMA_VERSION,
    ModelTurn,
    Operation,
    OperationStatus,
    Run,
    RunConfig,
    RunOutcome,
    RunStatus,
    TokenUsage,
    ToolCall,
    ToolResult,
    VerificationResult,
    VerificationVerdict,
)


def test_run_config_defaults():
    cfg = RunConfig()

    assert cfg.schema_version == SCHEMA_VERSION
    assert cfg.model == "deepseek-v4-pro"
    assert cfg.thinking_mode == "enabled"
    assert cfg.budget_usd == Decimal("1.00")
    assert cfg.max_model_calls == 20
    assert cfg.max_tool_calls == 60
    assert cfg.max_verify_rounds == 3
    assert cfg.max_duration_seconds == 1200
    assert cfg.max_output_tokens == 4096
    assert cfg.command_timeout_seconds == 120


def test_run_config_switch_deepseek_flash_and_disable_thinking():
    cfg = RunConfig(
        model="deepseek-flash",
        thinking_mode="disabled",
        budget_usd=Decimal("0.50"),
    )

    assert cfg.model == "deepseek-flash"
    assert cfg.thinking_mode == "disabled"
    assert cfg.budget_usd == Decimal("0.50")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"model": "gpt-4"},
        {"model": "deepseek-chat"},
        {"thinking_mode": "high"},
        {"budget_usd": Decimal("0")},
        {"budget_usd": Decimal("-1.00")},
        {"max_model_calls": 0},
        {"max_tool_calls": 0},
        {"unknown_field": 123},
    ],
)
def test_run_config_invalid_values(kwargs):
    with pytest.raises(ValidationError):
        RunConfig(**kwargs)


def test_run_config_is_frozen_and_supports_model_copy():
    cfg = RunConfig()

    with pytest.raises(ValidationError):
        cfg.budget_usd = Decimal("2.00")  # type: ignore[misc]

    updated = cfg.model_copy(update={"max_model_calls": 5})
    assert updated.max_model_calls == 5
    assert cfg.max_model_calls == 20


def test_run_defaults_and_json_roundtrip():
    run = Run(
        run_id="run-001",
        repo="/tmp/demo-repo",
        base_sha="abc1234",
        config_hash="cfg-hash-1",
        environment_digest="sha256:env-1",
    )

    assert run.schema_version == SCHEMA_VERSION
    assert run.status == RunStatus.QUEUED
    assert run.outcome is None
    assert run.created_at.tzinfo == UTC

    raw_json = run.model_dump_json()
    restored = Run.model_validate_json(raw_json)
    assert restored == run


def test_run_outcome_enum_values():
    assert RunOutcome.PASSED_CHECKS == "passed_checks"
    assert RunOutcome.CANDIDATE_ONLY == "candidate_only"
    assert RunOutcome.UNRESOLVED == "unresolved"
    assert RunOutcome.BUDGET_EXHAUSTED == "budget_exhausted"
    assert RunOutcome.CANCELLED == "cancelled"
    assert RunOutcome.ENVIRONMENT_ERROR == "environment_error"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": "done"},
        {"outcome": "ok"},
        {"run_id": ""},
        {"unknown_field": "x"},
    ],
)
def test_run_invalid_values(kwargs):
    base = {
        "run_id": "run-001",
        "repo": "/tmp/demo-repo",
        "base_sha": "abc1234",
        "config_hash": "cfg-hash-1",
        "environment_digest": "sha256:env-1",
    }
    base.update(kwargs)

    with pytest.raises(ValidationError):
        Run(**base)


def test_operation_defaults_and_frozen():
    op = Operation(
        operation_id="op-001",
        run_id="run-001",
        call_id="call-001",
        kind="apply_patch",
        args_hash="sha256:args-1",
        pre_digest="sha256:pre-1",
    )

    assert op.schema_version == SCHEMA_VERSION
    assert op.status == OperationStatus.PREPARED
    assert op.post_digest is None
    assert op.result_ref is None

    with pytest.raises(ValidationError):
        op.status = OperationStatus.SUCCEEDED  # type: ignore[misc]


def test_tool_result_valid_and_invalid():
    result = ToolResult(
        operation_id="op-001",
        status="succeeded",
        summary="pytest: 5 passed",
        artifact_refs=["artifacts/pytest.log"],
        exit_code=0,
        duration_ms=420,
        workspace_digest="sha256:post-1",
    )

    assert result.schema_version == SCHEMA_VERSION
    assert result.truncated is False
    assert result.artifact_refs == ["artifacts/pytest.log"]

    with pytest.raises(ValidationError):
        ToolResult(
            operation_id="op-001",
            status="prepared",  # type: ignore[arg-type]
            summary="invalid status",
            duration_ms=10,
        )

    with pytest.raises(ValidationError):
        ToolResult(
            operation_id="op-001",
            status="succeeded",
            summary="negative duration",
            duration_ms=-1,
        )


def test_model_turn_deepseek_reasoning_and_json_roundtrip():
    turn = ModelTurn(
        response_id="resp-001",
        model="deepseek-v4-pro",
        finish_reason="tool_calls",
        public_text="",
        reasoning_content="Need to inspect tests/test_app.py first.",
        tool_calls=[
            ToolCall(
                call_id="call_123",
                name="read_file",
                arguments={"path": "tests/test_app.py", "start_line": 1, "end_line": 50},
            )
        ],
        usage=TokenUsage(
            input_tokens=1200,
            output_tokens=180,
            cached_input_tokens=800,
            reasoning_tokens=120,
        ),
        raw_message={"role": "assistant", "reasoning_content": "Need to inspect..."},
    )

    raw_json = turn.model_dump_json()
    restored = ModelTurn.model_validate_json(raw_json)
    assert restored == turn
    assert restored.reasoning_content == "Need to inspect tests/test_app.py first."
    assert restored.tool_calls[0].call_id == "call_123"
    assert restored.usage.cached_input_tokens == 800


def test_verification_result_valid_passed_and_failed():
    passed = VerificationResult(
        verification_id="ver-001",
        run_id="run-001",
        candidate_digest="sha256:cand-1",
        profile_hash="sha256:prof-1",
        environment_digest="sha256:env-1",
        results_ref="artifacts/verify.json",
        verdict=VerificationVerdict.PASSED,
        tests_collected=10,
        tests_skipped=1,
        exit_code=0,
    )
    assert passed.verdict == VerificationVerdict.PASSED

    failed = VerificationResult(
        verification_id="ver-002",
        run_id="run-001",
        candidate_digest="sha256:cand-1",
        profile_hash="sha256:prof-1",
        environment_digest="sha256:env-1",
        results_ref="artifacts/verify.json",
        verdict=VerificationVerdict.FAILED,
        tests_collected=0,
        tests_skipped=0,
        exit_code=1,
    )
    assert failed.verdict == VerificationVerdict.FAILED


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "verdict": VerificationVerdict.PASSED,
            "tests_collected": 0,
            "tests_skipped": 0,
            "exit_code": 0,
        },
        {
            "verdict": VerificationVerdict.PASSED,
            "tests_collected": 5,
            "tests_skipped": 5,
            "exit_code": 0,
        },
        {
            "verdict": VerificationVerdict.PASSED,
            "tests_collected": 5,
            "tests_skipped": 0,
            "exit_code": 1,
        },
        {
            "verdict": VerificationVerdict.FAILED,
            "tests_collected": 3,
            "tests_skipped": 4,
            "exit_code": 1,
        },
        {"unknown_field": "extra"},
    ],
)
def test_verification_result_invariants_rejected(overrides):
    base = {
        "verification_id": "ver-bad",
        "run_id": "run-001",
        "candidate_digest": "sha256:cand-1",
        "profile_hash": "sha256:prof-1",
        "environment_digest": "sha256:env-1",
        "results_ref": "artifacts/verify.json",
        "verdict": VerificationVerdict.PASSED,
        "tests_collected": 5,
        "tests_skipped": 0,
        "exit_code": 0,
    }
    base.update(overrides)

    with pytest.raises(ValidationError):
        VerificationResult(**base)

