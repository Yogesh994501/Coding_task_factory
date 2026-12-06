"""Stage 6: Automated Harbor Validation, Mutation Gate & Auto-Repair Loop."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Literal

from harbor.lint import lint_task
from harbor.lint.models import DEFAULT_RULES

from factory.adapters.base import RepoAdapter
from factory.config import FactorySettings
from factory.mutator import MutationGenerator
from factory.packager import HarborPackager
from factory.schemas import (
    GeneratedSolution,
    GeneratedTestSuite,
    LintFindingSummary,
    MutationRunResult,
    RejectedTaskRecord,
    TaskEvidence,
    TaskSpec,
    ValidationAttempt,
)
from factory.solution_gen import SolutionGenerator
from factory.test_gen import IsolatedTestGenerator


def is_docker_available() -> bool:
    """Return True iff the Docker CLI exists and the daemon is responding."""
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False
    try:
        proc = subprocess.run(
            [docker_bin, "info"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return proc.returncode == 0
    except Exception:
        return False


def compute_harbor_reward(
    *,
    reg_passed: int,
    reg_total: int,
    feat_passed: int,
    feat_total: int,
) -> float:
    """Exact Harbor reward formula specified by the hackathon rules."""
    if reg_total > 0 and reg_passed < reg_total:
        return 0.0
    if feat_total == 0:
        return 0.0
    if feat_passed == feat_total:
        return 1.0
    return round(feat_passed / feat_total, 6)


def _classify_repair_target(
    *,
    nop_reward: float | None,
    oracle_reward: float | None,
    reg_passed: int,
    reg_total: int,
    oracle_log: str,
) -> Literal["nop_tests", "regression_solution", "test_harness", "feature_solution", "mutation_tests"]:
    """Classify the failure mode cleanly to route repair to tests vs. solution."""
    if nop_reward != 0.0:
        return "nop_tests"
    if oracle_reward != 1.0 and reg_passed < reg_total:
        return "regression_solution"
    harness_markers = (
        "isinstance(SystemExit(2)",
        "Regex pattern did not match",
        ".invoke(ctx,",
        "has no attribute 'make_formatter'",
        "got an unexpected keyword argument",
    )
    if oracle_reward != 1.0 and (
        any(m in oracle_log for m in harness_markers)
        or ("AssertionError: assert" in oracle_log and "in ''" in oracle_log)
    ):
        return "test_harness"
    if oracle_reward != 1.0:
        return "feature_solution"
    return "mutation_tests"


class TaskValidator:
    """Validates generated tasks via Harbor lint, Harbor Docker (or local worktree fallback), and mutation testing."""

    def __init__(
        self,
        settings: FactorySettings,
        adapter: RepoAdapter,
        packager: HarborPackager,
        solution_gen: SolutionGenerator,
        test_gen: IsolatedTestGenerator,
        mutator: MutationGenerator,
    ):
        self.settings = settings
        self.adapter = adapter
        self.packager = packager
        self.solution_gen = solution_gen
        self.test_gen = test_gen
        self.mutator = mutator
        self.docker_available = is_docker_available()

    def run_harbor_lint(self, task_dir: Path) -> tuple[bool, list[LintFindingSummary]]:
        """Run Harbor v0.25.0 static lint rules against task_dir."""
        findings = lint_task(task_dir, selected_rules=set(DEFAULT_RULES))
        summaries = [
            LintFindingSummary(
                rule=f.rule.value,
                path=str(f.path),
                message=f.message,
            )
            for f in findings
        ]
        return len(summaries) == 0, summaries

    def _run_harbor_docker_trial(
        self, task_dir: Path, agent: str, out_dir: Path
    ) -> float | None:
        """Execute official `harbor run -p <task_dir> -a <agent> -k 1 -o <out_dir> --no-delete -y`."""
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            self.settings.harbor_bin,
            "run",
            "-p",
            str(task_dir),
            "-a",
            agent,
            "-k",
            "1",
            "-o",
            str(out_dir),
            "--no-delete",
            "-y",
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=int(self.settings.build_timeout_sec + self.settings.verifier_timeout_sec),
        )
        # Locate reward.txt or reward.json produced by Harbor trial
        for reward_json in out_dir.rglob("reward.json"):
            try:
                data = json.loads(reward_json.read_text(encoding="utf-8"))
                if "reward" in data and data["reward"] is not None:
                    return float(data["reward"])
            except Exception:
                pass
        for reward_txt in out_dir.rglob("reward.txt"):
            try:
                return float(reward_txt.read_text(encoding="utf-8").strip())
            except Exception:
                pass
        if proc.returncode != 0:
            return None
        return None

    def _run_local_worktree_eval(
        self,
        *,
        base_repo_path: Path,
        patch_diff: str | None,
        test_suite: GeneratedTestSuite,
    ) -> tuple[float | None, int, int, int, int, str]:
        """Execute exact nop/oracle/mutant verification in an isolated temporary clone."""
        with tempfile.TemporaryDirectory(prefix="harbor_local_eval_") as tmpdir:
            tmp_repo = Path(tmpdir) / "app"
            shutil.copytree(
                base_repo_path,
                tmp_repo,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"),
            )

            logs: list[str] = []
            if patch_diff is not None and patch_diff.strip():
                patch_file = Path(tmpdir) / "candidate.patch"
                patch_file.write_text(
                    patch_diff.replace("\r\n", "\n"),
                    encoding="utf-8",
                    newline="\n",
                )
                apply_proc = subprocess.run(
                    [self.settings.git_bin, "-C", str(tmp_repo), "apply", str(patch_file)],
                    capture_output=True,
                    text=True,
                )
                if apply_proc.returncode != 0:
                    return (
                        0.0,
                        0,
                        len(test_suite.pass_to_pass_node_ids),
                        0,
                        len(test_suite.fail_to_pass_node_ids),
                        f"git apply failed:\n{apply_proc.stderr}",
                    )

            python_bin = sys.executable
            extra_files = {test_suite.test_file_path: test_suite.test_file_content}

            reg_passed, reg_total, reg_log = self.adapter.run_test_nodes(
                repo_path=tmp_repo,
                node_ids=test_suite.pass_to_pass_node_ids,
                python_bin=python_bin,
                extra_test_files=None,
            )
            logs.append("=== REGRESSION ===\n" + reg_log)

            if reg_passed < reg_total:
                return (
                    0.0,
                    reg_passed,
                    reg_total,
                    0,
                    len(test_suite.fail_to_pass_node_ids),
                    "\n".join(logs),
                )

            feat_passed, feat_total, feat_log = self.adapter.run_test_nodes(
                repo_path=tmp_repo,
                node_ids=test_suite.fail_to_pass_node_ids,
                python_bin=python_bin,
                extra_test_files=extra_files,
            )
            logs.append("=== FEATURE ===\n" + feat_log)

            reward = compute_harbor_reward(
                reg_passed=reg_passed,
                reg_total=reg_total,
                feat_passed=feat_passed,
                feat_total=feat_total,
            )
            # When regressions all passed, put feature log first so repair sees exact feature tracebacks!
            combined_log = (
                "=== FEATURE ===\n" + feat_log + "\n=== REGRESSION ===\n" + reg_log
            )
            return reward, reg_passed, reg_total, feat_passed, feat_total, combined_log

    def validate_and_repair(
        self,
        *,
        spec: TaskSpec,
        solution: GeneratedSolution,
        test_suite: GeneratedTestSuite,
        rejected_log: list[RejectedTaskRecord],
    ) -> tuple[Path, GeneratedSolution, GeneratedTestSuite, TaskEvidence]:
        """Package task, run nop/oracle/mutation gates, and auto-repair up to settings.max_retries."""
        slug = spec.contract.slug
        attempts: list[ValidationAttempt] = []
        current_solution = solution
        current_tests = test_suite
        task_dir = Path()
        base_repo_path = Path(spec.repo.local_repo_path)

        total_start = time.perf_counter()
        max_attempts = 1 + self.settings.max_retries

        for attempt_num in range(1, max_attempts + 1):
            attempt_start = time.perf_counter()
            task_dir = self.packager.package(
                spec=spec, solution=current_solution, test_suite=current_tests
            )
            lint_ok, lint_findings = self.run_harbor_lint(task_dir)

            backend = (
                "harbor_docker" if self.docker_available else "local_worktree_fallback"
            )
            failure_reasons: list[str] = []
            if not lint_ok:
                failure_reasons.append(
                    f"harbor lint failed with {len(lint_findings)} findings: "
                    + "; ".join(f"[{lf.rule}] {lf.message}" for lf in lint_findings)
                )

            nop_reward: float | None = None
            oracle_reward: float | None = None
            reg_passed = 0
            reg_total = len(current_tests.pass_to_pass_node_ids)
            feat_passed = 0
            feat_total = len(current_tests.fail_to_pass_node_ids)
            nop_log = ""
            oracle_log = ""

            if self.docker_available:
                harbor_out = self.settings.output_dir / "harbor_runs" / slug / f"attempt_{attempt_num}"
                nop_reward = self._run_harbor_docker_trial(task_dir, "nop", harbor_out / "nop")
                oracle_reward = self._run_harbor_docker_trial(task_dir, "oracle", harbor_out / "oracle")
                # Also get detailed counts via local runner for reporting
                _, reg_passed, reg_total, feat_passed, feat_total, oracle_log = self._run_local_worktree_eval(
                    base_repo_path=base_repo_path,
                    patch_diff=current_solution.patch_diff,
                    test_suite=current_tests,
                )
            elif self.settings.allow_local_verify:
                nop_reward, _, _, nop_feat_passed, _, nop_log = self._run_local_worktree_eval(
                    base_repo_path=base_repo_path,
                    patch_diff=None,
                    test_suite=current_tests,
                )
                oracle_reward, reg_passed, reg_total, feat_passed, feat_total, oracle_log = self._run_local_worktree_eval(
                    base_repo_path=base_repo_path,
                    patch_diff=current_solution.patch_diff,
                    test_suite=current_tests,
                )
            else:
                failure_reasons.append("Docker daemon is not running and allow_local_verify is False.")

            if nop_reward != 0.0:
                failure_reasons.append(
                    f"Baseline (nop) reward must be 0.0, got {nop_reward!r}"
                )
            if oracle_reward != 1.0:
                failure_reasons.append(
                    f"Oracle reward must be 1.0, got {oracle_reward!r} "
                    f"(regression {reg_passed}/{reg_total}, feature {feat_passed}/{feat_total})"
                )

            mutation_results: list[MutationRunResult] = []
            kill_rate = 0.0
            if oracle_reward == 1.0:
                mutants = self.mutator.generate_mutants(spec, current_solution, count=3)
                for mut in mutants:
                    mut_reward, _, _, _, _, mut_log = self._run_local_worktree_eval(
                        base_repo_path=base_repo_path,
                        patch_diff=mut.patch_diff,
                        test_suite=current_tests,
                    )
                    killed = mut_reward is not None and mut_reward < 1.0
                    mutation_results.append(
                        MutationRunResult(
                            mutant_id=mut.mutant_id,
                            mutation_type=mut.mutation_type,
                            description=mut.description,
                            reward=mut_reward,
                            killed=killed,
                            output_excerpt=mut_log[-400:],
                        )
                    )
                if mutation_results:
                    killed_count = sum(1 for r in mutation_results if r.killed)
                    kill_rate = round(killed_count / len(mutation_results), 3)
                    if killed_count < len(mutation_results):
                        survived = [r.mutant_id for r in mutation_results if not r.killed]
                        failure_reasons.append(
                            f"Mutation gate failed: {len(survived)}/{len(mutation_results)} mutants survived ({survived})"
                        )
                else:
                    failure_reasons.append("Mutation gate produced 0 valid mutants.")

            attempt_passed = (
                lint_ok
                and nop_reward == 0.0
                and oracle_reward == 1.0
                and len(mutation_results) >= 2
                and all(r.killed for r in mutation_results)
            )

            attempt_rec = ValidationAttempt(
                attempt_number=attempt_num,
                harbor_lint_passed=lint_ok,
                lint_findings=lint_findings,
                execution_backend=backend,
                nop_reward=nop_reward,
                oracle_reward=oracle_reward,
                regression_total=reg_total,
                regression_passed=reg_passed,
                feature_total=feat_total,
                feature_passed=feat_passed,
                mutation_results=mutation_results,
                mutation_kill_rate=kill_rate,
                duration_sec=round(time.perf_counter() - attempt_start, 2),
                passed=attempt_passed,
                failure_reasons=failure_reasons,
            )
            attempts.append(attempt_rec)

            if attempt_passed:
                break

            repair_action = "Max retries exhausted"
            if attempt_num < max_attempts:
                repair_target = _classify_repair_target(
                    nop_reward=nop_reward,
                    oracle_reward=oracle_reward,
                    reg_passed=reg_passed,
                    reg_total=reg_total,
                    oracle_log=oracle_log,
                )
                if repair_target == "nop_tests":
                    # Identify which specific feature nodes unexpectedly passed on unmodified baseline
                    passing_on_baseline: list[str] = []
                    with tempfile.TemporaryDirectory(prefix="nop_diag_") as dtmp:
                        drepo = Path(dtmp) / "app"
                        shutil.copytree(
                            base_repo_path,
                            drepo,
                            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"),
                        )
                        extra = {current_tests.test_file_path: current_tests.test_file_content}
                        for fnid in current_tests.fail_to_pass_node_ids:
                            p_cnt, _, _ = self.adapter.run_test_nodes(
                                repo_path=drepo,
                                node_ids=[fnid],
                                python_bin=sys.executable,
                                extra_test_files=extra,
                            )
                            if p_cnt > 0:
                                passing_on_baseline.append(fnid)
                    repair_action = f"Repaired isolated test suite so all feature tests fail on baseline (removed/rewrote {len(passing_on_baseline)} baseline-passing tests)"
                    current_tests = self.test_gen.repair(
                        spec=spec,
                        previous_suite=current_tests,
                        failure_log=(
                            f"NOP RUN MUST RETURN 0.0 ON BASELINE BUT RETURNED {nop_reward}.\n"
                            f"These specific test functions PASSED on the unmodified baseline and MUST be removed or rewritten "
                            f"to test ONLY the new feature behavior:\n{passing_on_baseline}\n\n{nop_log[:1800]}"
                        ),
                    )
                elif repair_target == "regression_solution":
                    repair_action = "Repaired reference solution to eliminate regression failures"
                    current_solution = self.solution_gen.repair(
                        spec=spec,
                        previous_solution=current_solution,
                        failure_log=oracle_log,
                    )
                elif repair_target == "test_harness":
                    repair_action = "Repaired isolated test suite to fix test-harness/spec alignment issues"
                    current_tests = self.test_gen.repair(
                        spec=spec,
                        previous_suite=current_tests,
                        failure_log=oracle_log,
                    )
                elif repair_target == "feature_solution":
                    repair_action = "Repaired reference solution to satisfy feature specification"
                    current_solution = self.solution_gen.repair(
                        spec=spec,
                        previous_solution=current_solution,
                        failure_log=oracle_log,
                    )
                else:
                    repair_action = "Strengthened isolated test suite to catch surviving mutants"
                    survived_desc = "\n".join(
                        f"- {r.mutant_id}: {r.description}" for r in mutation_results if not r.killed
                    )
                    current_tests = self.test_gen.repair(
                        spec=spec,
                        previous_suite=current_tests,
                        failure_log=f"Mutation testing found weak coverage; surviving mutants:\n{survived_desc}",
                    )

            rejected_log.append(
                RejectedTaskRecord(
                    task_slug=slug,
                    axis_id=spec.contract.axis_id,
                    attempt_number=attempt_num,
                    stage="validator_and_mutation_gate",
                    reasons=failure_reasons,
                    repair_action_taken=repair_action,
                )
            )

        last = attempts[-1]
        evidence = TaskEvidence(
            task_slug=slug,
            title=spec.contract.title,
            axis_id=spec.contract.axis_id,
            axis_name=spec.contract.axis_name,
            difficulty=spec.contract.difficulty,
            task_dir=str(task_dir),
            base_commit=spec.repo.base_commit,
            harbor_lint_passed=last.harbor_lint_passed,
            execution_backend=last.execution_backend,
            docker_available=self.docker_available,
            nop_reward=last.nop_reward,
            oracle_reward=last.oracle_reward,
            regression_passed=last.regression_passed,
            regression_total=last.regression_total,
            feature_passed=last.feature_passed,
            feature_total=last.feature_total,
            mutation_killed=sum(1 for m in last.mutation_results if m.killed),
            mutation_total=len(last.mutation_results),
            mutation_kill_rate=last.mutation_kill_rate,
            attempts_used=len(attempts),
            duration_sec=round(time.perf_counter() - total_start, 2),
            status="VALIDATED" if last.passed else "FAILED",
            attempts=attempts,
        )
        return task_dir, current_solution, current_tests, evidence
