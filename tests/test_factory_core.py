"""Unit tests for the Coding Task Factory core invariants."""

from __future__ import annotations

import json
from pathlib import Path

from harbor.lint import lint_task
from harbor.lint.models import DEFAULT_RULES

from factory.adapters import get_adapter
from factory.config import FactorySettings
from factory.ideator import check_proposal_novelty_and_diversity
from factory.packager import HarborPackager
from factory.schemas import (
    FeatureContractSpec,
    FeatureProposal,
    GeneratedSolution,
    GeneratedTestSuite,
    ModuleInfo,
    PublicSymbol,
    RepoIndex,
    RepoLanguage,
    TaskSpec,
    FileChange,
)
from factory.spec_writer import validate_instruction_cleanliness
from factory.validator import compute_harbor_reward


def _dummy_index(tmp_path: Path) -> RepoIndex:
    (tmp_path / "src" / "click").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "click" / "core.py").write_text("class Command:\n    pass\n", encoding="utf-8")
    (tmp_path / "src" / "click" / "types.py").write_text("class ParamType:\n    pass\n", encoding="utf-8")
    return RepoIndex(
        repo_slug="pallets/click",
        repo_url="https://github.com/pallets/click",
        language=RepoLanguage.PYTHON,
        license_name="BSD-3-Clause",
        base_tag="8.1.8",
        base_commit="a" * 40,
        local_repo_path=str(tmp_path),
        baseline_tests_passed=True,
        baseline_test_count=100,
        baseline_test_duration_sec=1.5,
        modules=[
            ModuleInfo(
                path="src/click/core.py",
                line_count=2,
                public_symbols=[
                    PublicSymbol(name="Command", kind="class", module_path="src/click/core.py"),
                ],
            )
        ],
        pass_to_pass_candidates=["tests/test_basic.py::test_ok"],
    )


def test_reward_formula_invariants() -> None:
    assert compute_harbor_reward(reg_passed=9, reg_total=10, feat_passed=5, feat_total=5) == 0.0
    assert compute_harbor_reward(reg_passed=10, reg_total=10, feat_passed=5, feat_total=5) == 1.0
    assert compute_harbor_reward(reg_passed=10, reg_total=10, feat_passed=3, feat_total=5) == 0.6
    assert compute_harbor_reward(reg_passed=10, reg_total=10, feat_passed=0, feat_total=5) == 0.0


def test_diversity_gate_rejects_duplicates_and_bugfixes(tmp_path: Path) -> None:
    idx = _dummy_index(tmp_path)
    p1 = FeatureProposal(
        slug="option-mutex-groups",
        title="Mutually Exclusive Option Groups",
        axis_id="cli_parsing_option_interaction",
        axis_name="CLI Parsing",
        summary="Allow declaring mutually exclusive option groups on click.Command.",
        rationale="Common CLI validation feature.",
        target_files=["src/click/core.py"],
        new_public_apis=["OptionGroupConstraint"],
        behavioral_changes=["Reject conflicting options", "Render group error"],
        upstream_novelty_check="Not present in click 8.1.8",
    )
    assert check_proposal_novelty_and_diversity(p1, [], idx).accepted is True

    # Same axis rejected
    p_same_axis = p1.model_copy(update={"slug": "other-option-rule", "title": "Other Rule"})
    res_axis = check_proposal_novelty_and_diversity(p_same_axis, [p1], idx, enforce_unique_axis=True)
    assert res_axis.accepted is False

    # Bugfix rejected
    p_bug = p1.model_copy(
        update={
            "slug": "fix-crash-parsing",
            "title": "Fix bug in parser",
            "axis_id": "custom_param_type_coercion",
        }
    )
    assert check_proposal_novelty_and_diversity(p_bug, [p1], idx).accepted is False

    # Existing upstream symbol rejected
    p_upstream = p1.model_copy(
        update={
            "slug": "new-command-wrapper",
            "axis_id": "custom_param_type_coercion",
            "new_public_apis": ["Command"],
        }
    )
    assert check_proposal_novelty_and_diversity(p_upstream, [p1], idx).accepted is False


def test_instruction_cleanliness_catches_leakage() -> None:
    bad = "Implement X so that reward.txt receives 1.0 when fail_to_pass passes."
    issues = validate_instruction_cleanliness(bad)
    assert any("reward.txt" in i for i in issues)
    assert any("fail_to_pass" in i for i in issues)


def test_harbor_packager_passes_harbor_lint(tmp_path: Path) -> None:
    idx = _dummy_index(tmp_path)
    adapter = get_adapter("pallets/click")
    settings = FactorySettings(project_root=tmp_path, output_dir=tmp_path / "output", work_dir=tmp_path / "work")
    packager = HarborPackager(settings, adapter)

    proposal = FeatureProposal(
        slug="duration-param-type",
        title="Duration ParamType",
        axis_id="custom_param_type_coercion",
        axis_name="Custom ParamType",
        summary="Add click.DURATION / DurationParamType supporting 30s, 5m, 2h.",
        rationale="Typed duration parsing.",
        target_files=["src/click/types.py"],
        new_public_apis=["DurationParamType"],
        behavioral_changes=["Parse durations", "Raise BadParameter on invalid unit"],
        upstream_novelty_check="No duration ParamType exists.",
    )
    contract = FeatureContractSpec(
        slug="duration-param-type",
        title="Duration ParamType",
        axis_id="custom_param_type_coercion",
        axis_name="Custom ParamType",
        difficulty="medium",
        problem_statement="Add DurationParamType to click.types.",
        public_apis=["DurationParamType"],
        behavioral_rules=["Parse s/m/h/d suffixes", "Return datetime.timedelta"],
        backward_compatibility="Existing ParamTypes unchanged.",
        instruction_markdown=(
            "# Duration Parameter Type\n\n"
            "Implement `DurationParamType` in `click.types` and expose an instance `DURATION` "
            "from `click`. It must parse strings like `'30s'`, `'5m'`, `'2h'`, `'1d'` into "
            "`datetime.timedelta` objects and call `self.fail(...)` on invalid formats, "
            "negative durations when disallowed, or unknown units."
        ),
    )
    spec = TaskSpec(repo=idx, proposal=proposal, contract=contract)
    sol = GeneratedSolution(
        summary="Add DurationParamType",
        files=[FileChange(path="src/click/types.py", action="modify", content="class ParamType:\n    pass\n")],
        patch_diff="--- a/src/click/types.py\n+++ b/src/click/types.py\n@@ -1 +1 @@\n-pass\n+pass\n",
    )
    tests = GeneratedTestSuite(
        test_file_path="tests/test_feature_duration_param_type.py",
        test_file_content="def test_one(): pass\ndef test_two(): pass\ndef test_three(): pass\n",
        fail_to_pass_node_ids=[
            "tests/test_feature_duration_param_type.py::test_one",
            "tests/test_feature_duration_param_type.py::test_two",
            "tests/test_feature_duration_param_type.py::test_three",
        ],
        pass_to_pass_node_ids=["tests/test_basic.py::test_ok"] * 5,
    )

    task_dir = packager.package(spec=spec, solution=sol, test_suite=tests)
    assert (task_dir / "task.toml").is_file()
    assert (task_dir / "instruction.md").is_file()
    assert (task_dir / "environment" / "Dockerfile").is_file()
    assert (task_dir / "solution" / "patch.diff").is_file()
    assert (task_dir / "solution" / "solve.sh").is_file()
    assert (task_dir / "tests" / "test.sh").is_file()
    assert json.loads((task_dir / "tests" / "fail_to_pass.json").read_text()) == tests.fail_to_pass_node_ids

    findings = lint_task(task_dir, selected_rules=set(DEFAULT_RULES))
    assert findings == [], f"Unexpected harbor lint findings: {findings}"
