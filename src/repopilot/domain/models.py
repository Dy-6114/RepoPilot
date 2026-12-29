from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"

class RunConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str = Field(default=SCHEMA_VERSION)
    model: Literal["deepseek-v4-pro", "deepseek-flash"] = "deepseek-v4-pro"
    thinking_mode: Literal["enabled", "disabled"] = "enabled"
    budget_usd: Decimal = Field(default=Decimal("1.00"), gt=Decimal("0"))
    max_model_calls: int = Field(default=20, ge=1)
    max_tool_calls: int = Field(default=60, ge=1)
    max_verify_rounds: int = Field(default=3, ge=1)
    max_duration_seconds: int = Field(default=1200, ge=1)
    max_output_tokens: int = Field(default=4096, ge=1)
    command_timeout_seconds: int = Field(default=120, ge=1)

class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    NEEDS_ATTENTION = "needs_attention"
    FINISHED = "finished"
    FAILED = "failed"

class RunOutcome(StrEnum):    
    PASSED_CHECKS = "passed_checks"
    CANDIDATE_ONLY = "candidate_only"
    UNRESOLVED = "unresolved"
    BUDGET_EXHAUSTED = "budget_exhausted"
    CANCELLED = "cancelled"
    ENVIRONMENT_ERROR = "environment_error"

def utc_now() -> datetime:
    return datetime.now(UTC)

class Run(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str = Field(default=SCHEMA_VERSION)
    run_id: str = Field(min_length=1)
    repo: str = Field(min_length=1)
    base_sha: str = Field(min_length=1)
    status: RunStatus = RunStatus.QUEUED
    outcome: RunOutcome | None = None
    config_hash: str = Field(min_length=1)
    environment_digest: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)


class OperationStatus(StrEnum):
    PREPARED = "prepared"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNCERTAIN = "uncertain"


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str =  Field(default=SCHEMA_VERSION)
    operation_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    args_hash: str = Field(min_length=1)
    pre_digest: str | None = None
    post_digest: str | None = None
    status: OperationStatus = OperationStatus.PREPARED
    result_ref: str | None = None


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    call_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class TokenUsage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)


class ModelTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str = Field(default=SCHEMA_VERSION)
    response_id: str = Field(min_length=1)
    model: str = Field(min_length=1)
    finish_reason: str = Field(min_length=1)
    public_text: str = ""
    reasoning_content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    raw_message: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str = Field(default=SCHEMA_VERSION)
    operation_id: str = Field(min_length=1)
    status: Literal["succeeded", "failed", "uncertain"]
    summary: str
    artifact_refs: list[str] = Field(default_factory=list)
    exit_code: int | None = None
    truncated: bool = False
    duration_ms: int = Field(ge=0)
    workspace_digest: str | None = None

class VerificationVerdict(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"


class VerificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str = Field(default=SCHEMA_VERSION)
    verification_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    candidate_digest: str = Field(min_length=1)
    profile_hash: str = Field(min_length=1)
    environment_digest: str = Field(min_length=1)
    results_ref: str = Field(min_length=1)
    verdict: VerificationVerdict
    tests_collected: int = Field(ge=0)
    tests_skipped: int = Field(default=0, ge=0)
    exit_code: int

    @model_validator(mode="after")
    def validate_verdict_invariants(self) -> Self:
        if self.tests_skipped > self.tests_collected:
            raise ValueError("tests_skipped 不能大于 tests_collected")
        if self.verdict == VerificationVerdict.PASSED:
            if self.exit_code != 0:
                raise ValueError("exit_code 非 0 时不能判定 passed")
            if self.tests_collected == 0 or self.tests_skipped == self.tests_collected:
                raise ValueError("未收集到测试或全部跳过时，不能判定 passed")
        return self

  