"""Full-stack integration tests covering multi-language patching, mutators, LLM retries, and FastAPI."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException

from factory.config import FactorySettings
from factory.llm import StructuredLLMClient, _extract_json_block
from factory.mutator import MutationGenerator
from factory.schemas import (
    FeatureContractSpec,
    FeatureProposal,
    FileChange,
    GeneratedSolution,
    RepoIndex,
    RepoLanguage,
    TaskSpec,
)
from factory.server import PipelineRunManager, _allowed_cors_origins, _resolve_task_dir, create_app
from factory.solution_gen import ModuleAppend, PatchPlan, SymbolSnippetEdit, _apply_ast_patch_plan
from factory.validator import _classify_repair_target


def test_extract_json_block_handles_fences_and_prose() -> None:
    raw = 'Here is the result:\n```json\n{"a": 1, "b": "ok"}\n```\nDone.'
    assert _extract_json_block(raw) == '{"a": 1, "b": "ok"}'


def test_llm_structured_retry_recovers_on_schema_error() -> None:
    settings = FactorySettings(provider="nvidia", api_key="test-key", model="test-model")
    client = StructuredLLMClient(settings)
    responses = iter(['{"slug": 123}', '{"axis_id": "a1", "axis_name": "Axis One", "accepted": true}'])

    from pydantic import BaseModel

    class MiniResp(BaseModel):
        axis_id: str
        axis_name: str
        accepted: bool

    client._chat = lambda **_kwargs: next(responses)  # type: ignore[method-assign]
    parsed = client.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        response_model=MiniResp,
        repair_attempts=1,
    )
    assert parsed.axis_id == "a1"
    assert parsed.accepted is True


def test_patch_plan_supports_typescript_and_blocks_python_signature_regression(tmp_path: Path) -> None:
    # TypeScript snippet + module addition
    ts_file = tmp_path / "src" / "types.ts"
    ts_file.parent.mkdir(parents=True, exist_ok=True)
    ts_file.write_text('import { util } from "./util";\n\nexport const check = (x: number) => x === 1;\n', encoding="utf-8")

    ts_plan = PatchPlan(
        summary="Update TS equality and add helper",
        module_additions=[
            ModuleAppend(
                path="src/types.ts",
                add_imports=['import { extra } from "./extra";'],
                append_code="export const helper = (v: boolean) => v === true;",
            )
        ],
        snippet_edits=[
            SymbolSnippetEdit(
                path="src/types.ts",
                symbol="check",
                search="export const check = (x: number) => x === 1;",
                replace="export const check = (x: number) => x >= 1;",
            )
        ],
    )
    resolved = _apply_ast_patch_plan(tmp_path, ts_plan)
    assert len(resolved) == 1
    assert 'import { extra } from "./extra";' in resolved[0].content
    assert "x >= 1" in resolved[0].content

    # Python baseline signature regression check
    py_file = tmp_path / "core.py"
    py_file.write_text("class Ctx:\n    def lookup_default(self, name: str, call: bool = True):\n        return name\n", encoding="utf-8")
    bad_py_plan = PatchPlan(
        summary="Accidentally drop call param",
        snippet_edits=[
            SymbolSnippetEdit(
                path="core.py",
                symbol="Ctx.lookup_default",
                search="def lookup_default(self, name: str, call: bool = True):",
                replace="def lookup_default(self, name: str, layer_index: int | None = None):",
            )
        ],
    )
    with pytest.raises(ValueError, match="Signature regression"):
        _apply_ast_patch_plan(tmp_path, bad_py_plan)


def test_generic_mutator_generates_typescript_mutants(tmp_path: Path) -> None:
    ts_file = tmp_path / "src" / "schema.ts"
    ts_file.parent.mkdir(parents=True, exist_ok=True)
    ts_file.write_text("export function base() { return true; }\n", encoding="utf-8")

    updated = (
        "export function base() { return true; }\n"
        "export function validateStrict(x: number) {\n"
        "  const enabled = true;\n"
        "  if (x === 0) { throw new Error('bad'); }\n"
        "  return enabled && x > 1;\n"
        "}\n"
    )
    settings = FactorySettings(project_root=tmp_path, output_dir=tmp_path / "output", work_dir=tmp_path / "work")
    repo_index = RepoIndex(
        repo_slug="colinhacks/zod",
        repo_url="https://github.com/colinhacks/zod",
        language=RepoLanguage.TYPESCRIPT,
        license_name="MIT",
        base_tag="v3.23.0",
        base_commit="b" * 40,
        local_repo_path=str(tmp_path),
        baseline_tests_passed=True,
        baseline_test_count=10,
        baseline_test_duration_sec=1.0,
    )
    proposal = FeatureProposal(
        slug="strict-check",
        title="Strict Check",
        axis_id="schema_refinement_cross_field",
        axis_name="Schema Refinement",
        summary="Strict check helper.",
        rationale="Validation.",
        target_files=["src/schema.ts"],
        new_public_apis=["validateStrict"],
        behavioral_changes=["Validate non-zero", "Throw on invalid"],
        upstream_novelty_check="Novel.",
    )
    contract = FeatureContractSpec(
        slug="strict-check",
        title="Strict Check",
        axis_id="schema_refinement_cross_field",
        axis_name="Schema Refinement",
        difficulty="medium",
        problem_statement="Add validateStrict",
        public_apis=["validateStrict"],
        behavioral_rules=["Rule 1", "Rule 2"],
        backward_compatibility="Unchanged",
        instruction_markdown="Add validateStrict helper.",
    )
    spec = TaskSpec(repo=repo_index, proposal=proposal, contract=contract)
    sol = GeneratedSolution(
        summary="Add validateStrict",
        files=[FileChange(path="src/schema.ts", action="modify", content=updated)],
        patch_diff="diff --git a/src/schema.ts b/src/schema.ts\n",
    )
    mutants = MutationGenerator(settings, None).generate_mutants(spec, sol, count=3)
    assert len(mutants) >= 2
    assert all(m.patch_diff.strip() for m in mutants)


def test_repair_classifier_routes_cleanly() -> None:
    assert _classify_repair_target(nop_reward=0.2, oracle_reward=1.0, reg_passed=5, reg_total=5, oracle_log="") == "nop_tests"
    assert _classify_repair_target(nop_reward=0.0, oracle_reward=0.0, reg_passed=4, reg_total=5, oracle_log="") == "regression_solution"
    assert _classify_repair_target(nop_reward=0.0, oracle_reward=0.5, reg_passed=5, reg_total=5, oracle_log="got an unexpected keyword argument 'obj'") == "test_harness"
    assert _classify_repair_target(nop_reward=0.0, oracle_reward=0.5, reg_passed=5, reg_total=5, oracle_log="AssertionError: expected True") == "feature_solution"
    assert _classify_repair_target(nop_reward=0.0, oracle_reward=1.0, reg_passed=5, reg_total=5, oracle_log="") == "mutation_tests"


def test_fastapi_endpoints_and_path_traversal_guard(tmp_path: Path) -> None:
    tasks_dir = tmp_path / "output" / "tasks" / "sample-task"
    (tasks_dir / "tests").mkdir(parents=True, exist_ok=True)
    (tasks_dir / "task.toml").write_text(
        'schema_version = "1.4"\n[task]\nname = "innodata/sample-task"\ndescription = "Sample"\n[metadata]\nvariation_axis = "a"\n',
        encoding="utf-8",
    )
    (tasks_dir / "instruction.md").write_text("# Sample\n", encoding="utf-8")

    # Security checks: CORS origins & path traversal blocking
    origins = _allowed_cors_origins()
    assert "*" not in origins
    with pytest.raises(HTTPException) as bad_exc:
        _resolve_task_dir(tmp_path / "output" / "tasks", "../secret")
    assert bad_exc.value.status_code == 400
    assert _resolve_task_dir(tmp_path / "output" / "tasks", "sample-task") == tasks_dir.resolve()

    # Run manager thread-safe single-flight + cancel + bounded ring buffer
    mgr = PipelineRunManager(max_events=3)
    run_id = mgr.try_start("pallets/click")
    assert len(run_id) == 12
    with pytest.raises(HTTPException) as conflict_exc:
        mgr.try_start("pallets/click")
    assert conflict_exc.value.status_code == 409
    for i in range(5):
        mgr.append_event("step", {"i": i})
    assert len(mgr.snapshot(limit=10)["events"]) == 3
    assert mgr.request_cancel() is True
    mgr.finish(error="boom")
    snap = mgr.snapshot(limit=10)
    assert snap["running"] is False
    assert snap["last_error"] == "boom"

    # Exercise FastAPI route endpoints directly on configured app
    app = create_app(project_root=tmp_path)
    routes = {getattr(r, "path", ""): getattr(r, "endpoint", None) for r in app.routes}
    assert "/api/run/stream" in routes
    assert routes["/api/health"]()["status"] == "ok"
    assert len(routes["/api/adapters"]()) == 3
    assert [t["slug"] for t in routes["/api/tasks"]()] == ["sample-task"]
    assert routes["/api/tasks/{slug}"]("sample-task")["instruction_md"] == "# Sample\n"
    assert routes["/api/run/status"]()["running"] is False
    assert routes["/api/run/cancel"]()["cancel_requested"] is False
