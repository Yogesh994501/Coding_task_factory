"""Strict Pydantic v2 schemas for all stages of the Coding Task Factory."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class RepoLanguage(str, Enum):
    PYTHON = "python"
    TYPESCRIPT = "typescript"
    CPP = "cpp"


class VariationAxis(BaseModel):
    """One of the 5 distinct behavioral variation axes for a target repository."""

    axis_id: str
    name: str
    description: str
    target_modules: list[str] = Field(default_factory=list)
    example_patterns: list[str] = Field(default_factory=list)


class PublicSymbol(BaseModel):
    """Public class, function, method, or type indexed from the repository."""

    name: str
    kind: Literal["class", "function", "method", "constant", "type"]
    module_path: str
    signature: str = ""
    docstring_summary: str = ""


class ExtensionSeam(BaseModel):
    """An architectural seam where new behavior can be cleanly introduced."""

    module_path: str
    symbol: str
    seam_type: str
    rationale: str


class ModuleInfo(BaseModel):
    """Summary of a single source module in the indexed repository."""

    path: str
    line_count: int
    public_symbols: list[PublicSymbol] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)


class RepoIndex(BaseModel):
    """Complete architectural index produced by Stage 1 (indexer.py)."""

    repo_slug: str
    repo_url: str
    language: RepoLanguage
    license_name: str
    base_tag: str
    base_commit: str = Field(..., min_length=40, max_length=40)
    local_repo_path: str
    baseline_tests_passed: bool
    baseline_test_count: int
    baseline_test_duration_sec: float
    modules: list[ModuleInfo] = Field(default_factory=list)
    extension_seams: list[ExtensionSeam] = Field(default_factory=list)
    pass_to_pass_candidates: list[str] = Field(default_factory=list)
    existing_symbols_summary: list[str] = Field(default_factory=list)

    @field_validator("base_commit")
    @classmethod
    def _validate_sha(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if len(cleaned) != 40 or any(c not in "0123456789abcdef" for c in cleaned):
            raise ValueError(f"base_commit must be a 40-char hex SHA, got: {value!r}")
        return cleaned


class FeatureProposal(BaseModel):
    """A candidate new feature task proposed by Stage 2 (ideator.py)."""

    slug: str = Field(..., pattern=r"^[a-z0-9][a-z0-9-]{2,60}$")
    title: str
    axis_id: str
    axis_name: str
    difficulty: Literal["medium", "hard"] = "medium"
    summary: str
    rationale: str
    target_files: list[str] = Field(..., min_length=1)
    new_public_apis: list[str] = Field(default_factory=list)
    behavioral_changes: list[str] = Field(..., min_length=2)
    edge_cases: list[str] = Field(default_factory=list)
    upstream_novelty_check: str = Field(
        ...,
        description="Explanation confirming this feature does not already exist upstream.",
    )


class CandidateProposalBatch(BaseModel):
    """Batch of candidate feature proposals returned by the LLM ideator."""

    proposals: list[FeatureProposal] = Field(..., min_length=1)


class DiversityCheckResult(BaseModel):
    """Output of the behavioral diversity & anti-duplication gate."""

    accepted: bool
    axis_unique: bool
    max_similarity_score: float
    reason: str
    overlapping_with: str | None = None


class ParameterSpec(BaseModel):
    name: str
    type_annotation: str
    default_value: str | None = None
    description: str


class FeatureContractSpec(BaseModel):
    """Strict specification produced by Stage 3 (spec_writer.py)."""

    slug: str
    title: str
    axis_id: str
    axis_name: str
    difficulty: Literal["medium", "hard"]
    problem_statement: str
    public_apis: list[str] = Field(..., min_length=1)
    parameters: list[ParameterSpec] = Field(default_factory=list)
    behavioral_rules: list[str] = Field(..., min_length=2)
    error_handling_rules: list[str] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)
    backward_compatibility: str
    instruction_markdown: str = Field(
        ...,
        description="Complete self-contained instruction.md with zero implementation hints.",
    )


class TaskSpec(BaseModel):
    """Combined spec ready for isolated solution & test generation."""

    repo: RepoIndex
    proposal: FeatureProposal
    contract: FeatureContractSpec


class SearchReplaceHunk(BaseModel):
    """Exact search-and-replace edit hunk inside an existing file."""

    search: str = Field(..., min_length=1)
    replace: str


class FileChange(BaseModel):
    """Single file edit or creation for solution or test suites."""

    path: str
    action: Literal["modify", "create"] = "modify"
    hunks: list[SearchReplaceHunk] = Field(default_factory=list)
    content: str = ""


class GeneratedSolution(BaseModel):
    """Reference solution produced by Stage 4a (solution_gen.py)."""

    summary: str
    files: list[FileChange] = Field(..., min_length=1)
    patch_diff: str = ""


class GeneratedTestSuite(BaseModel):
    """Isolated feature test suite produced by Stage 4b (test_gen.py)."""

    test_file_path: str
    test_file_content: str
    fail_to_pass_node_ids: list[str] = Field(..., min_length=3)
    pass_to_pass_node_ids: list[str] = Field(..., min_length=5)
    rationale: str = ""


class MutantSpec(BaseModel):
    """A deliberately broken mutant of the reference patch."""

    mutant_id: str
    mutation_type: str
    description: str
    mutated_files: list[FileChange] = Field(default_factory=list)
    patch_diff: str = ""


class MutationRunResult(BaseModel):
    """Execution result of running the verifier against one mutant."""

    mutant_id: str
    mutation_type: str
    description: str
    reward: float | None
    killed: bool
    output_excerpt: str = ""


class LintFindingSummary(BaseModel):
    rule: str
    path: str
    message: str


class ValidationAttempt(BaseModel):
    """Record of a single validation or retry attempt for a task."""

    attempt_number: int
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    harbor_lint_passed: bool
    lint_findings: list[LintFindingSummary] = Field(default_factory=list)
    execution_backend: Literal["harbor_docker", "local_worktree_fallback"]
    nop_reward: float | None = None
    oracle_reward: float | None = None
    regression_total: int = 0
    regression_passed: int = 0
    feature_total: int = 0
    feature_passed: int = 0
    mutation_results: list[MutationRunResult] = Field(default_factory=list)
    mutation_kill_rate: float = 0.0
    duration_sec: float = 0.0
    passed: bool = False
    failure_reasons: list[str] = Field(default_factory=list)


class RejectedTaskRecord(BaseModel):
    """Logged in output/evidence/rejected_tasks.json whenever an attempt fails."""

    task_slug: str
    axis_id: str
    attempt_number: int
    stage: str
    reasons: list[str]
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    repair_action_taken: str = ""


class TaskEvidence(BaseModel):
    """Final validation evidence for a packaged Harbor task."""

    task_slug: str
    title: str
    axis_id: str
    axis_name: str
    difficulty: str
    task_dir: str
    base_commit: str
    harbor_lint_passed: bool
    execution_backend: Literal["harbor_docker", "local_worktree_fallback"]
    docker_available: bool
    nop_reward: float | None
    oracle_reward: float | None
    regression_passed: int
    regression_total: int
    feature_passed: int
    feature_total: int
    mutation_killed: int
    mutation_total: int
    mutation_kill_rate: float
    attempts_used: int
    duration_sec: float
    status: Literal["VALIDATED", "FAILED"]
    attempts: list[ValidationAttempt] = Field(default_factory=list)


class ValidationSummary(BaseModel):
    """Top-level validation summary exported by Stage 7 (reporter.py)."""

    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    repo_slug: str
    repo_url: str
    base_tag: str
    base_commit: str
    harbor_version: str
    docker_available: bool
    llm_provider: str
    llm_model: str
    requested_count: int
    validated_count: int
    rejected_attempts_count: int
    tasks: list[TaskEvidence] = Field(default_factory=list)
    rejected_attempts: list[RejectedTaskRecord] = Field(default_factory=list)
