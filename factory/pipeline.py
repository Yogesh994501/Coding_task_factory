"""End-to-end 7-stage Coding Task Factory orchestrator."""

from __future__ import annotations

import importlib.metadata
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from factory.adapters import get_adapter
from factory.config import FactorySettings
from factory.ideator import FeatureIdeator
from factory.indexer import RepoIndexer
from factory.llm import StructuredLLMClient
from factory.mutator import MutationGenerator
from factory.packager import HarborPackager
from factory.reporter import EvidenceReporter
from factory.schemas import FeatureProposal, RejectedTaskRecord, RepoIndex, TaskEvidence, ValidationSummary
from factory.solution_gen import SolutionGenerator
from factory.spec_writer import SpecWriter
from factory.test_gen import IsolatedTestGenerator
from factory.validator import TaskValidator, is_docker_available


EventCallback = Callable[[str, dict], None]


class TaskFactoryPipeline:
    """Runs Stages 1-7 end-to-end to produce validated Harbor v0.25.x feature tasks."""

    def __init__(
        self,
        settings: FactorySettings,
        on_event: EventCallback | None = None,
    ):
        self.settings = settings
        self.on_event = on_event or (lambda _stage, _payload: None)
        self._lock = threading.Lock()

    def _emit(self, stage: str, **payload: object) -> None:
        with self._lock:
            self.on_event(stage, dict(payload))

    def run(
        self,
        *,
        repo: str = "pallets/click",
        count: int = 5,
        explicit_tag: str | None = None,
        verify_full_baseline: bool = True,
    ) -> ValidationSummary:
        adapter = get_adapter(repo)
        llm = StructuredLLMClient(self.settings)

        self._emit("indexer_start", repo=adapter.repo_slug)
        indexer = RepoIndexer(self.settings, adapter)
        repo_index = indexer.index(
            explicit_tag=explicit_tag,
            verify_full_baseline=verify_full_baseline,
        )
        self._emit(
            "indexer_done",
            repo=repo_index.repo_slug,
            base_tag=repo_index.base_tag,
            base_commit=repo_index.base_commit,
            baseline_tests=repo_index.baseline_test_count,
            modules=len(repo_index.modules),
        )

        rejected_log: list[RejectedTaskRecord] = []

        self._emit("ideator_start", count=count)
        ideator = FeatureIdeator(llm, adapter)
        proposals = ideator.propose_features(
            repo_index=repo_index,
            count=count,
            rejected_log=rejected_log,
        )
        self._emit(
            "ideator_done",
            proposals=[{"slug": p.slug, "axis": p.axis_id, "title": p.title} for p in proposals],
        )

        def process_one(idx: int, proposal: FeatureProposal) -> TaskEvidence:
            task_llm = StructuredLLMClient(self.settings)
            spec_writer = SpecWriter(task_llm)
            solution_gen = SolutionGenerator(self.settings, task_llm)
            test_gen = IsolatedTestGenerator(task_llm, adapter)
            packager = HarborPackager(self.settings, adapter)
            mutator = MutationGenerator(self.settings, task_llm)
            validator = TaskValidator(
                settings=self.settings,
                adapter=adapter,
                packager=packager,
                solution_gen=solution_gen,
                test_gen=test_gen,
                mutator=mutator,
            )

            self._emit("task_start", index=idx, total=len(proposals), slug=proposal.slug, axis=proposal.axis_id)
            spec = spec_writer.write_spec(repo_index, proposal)
            self._emit("spec_done", slug=proposal.slug)

            # Generate solution and isolated test suite concurrently (structurally zero-leakage)
            with ThreadPoolExecutor(max_workers=2) as pair_pool:
                sol_fut = pair_pool.submit(solution_gen.generate, spec)
                tst_fut = pair_pool.submit(test_gen.generate, spec)
                solution = sol_fut.result()
                test_suite = tst_fut.result()

            self._emit("solution_done", slug=proposal.slug, files=[f.path for f in solution.files])
            self._emit(
                "tests_done",
                slug=proposal.slug,
                fail_to_pass=len(test_suite.fail_to_pass_node_ids),
                pass_to_pass=len(test_suite.pass_to_pass_node_ids),
            )

            task_rejected: list[RejectedTaskRecord] = []
            try:
                task_dir, _final_sol, _final_tests, evidence = validator.validate_and_repair(
                    spec=spec,
                    solution=solution,
                    test_suite=test_suite,
                    rejected_log=task_rejected,
                )
            except Exception as exc:
                task_rejected.append(
                    RejectedTaskRecord(
                        task_slug=proposal.slug,
                        axis_id=proposal.axis_id,
                        attempt_number=1,
                        stage="pipeline_execution",
                        reasons=[str(exc)],
                        repair_action_taken="Marked task failed cleanly; continuing pipeline",
                    )
                )
                with self._lock:
                    rejected_log.extend(task_rejected)
                return TaskEvidence(
                    task_slug=proposal.slug,
                    title=proposal.title,
                    axis_id=proposal.axis_id,
                    axis_name=proposal.axis_name,
                    difficulty=proposal.difficulty,
                    task_dir=str(self.settings.output_dir / "tasks" / proposal.slug),
                    base_commit=repo_index.base_commit,
                    harbor_lint_passed=False,
                    execution_backend="local_worktree_fallback",
                    docker_available=is_docker_available(),
                    nop_reward=None,
                    oracle_reward=None,
                    regression_passed=0,
                    regression_total=len(test_suite.pass_to_pass_node_ids),
                    feature_passed=0,
                    feature_total=len(test_suite.fail_to_pass_node_ids),
                    mutation_killed=0,
                    mutation_total=0,
                    mutation_kill_rate=0.0,
                    attempts_used=1,
                    duration_sec=0.0,
                    status="FAILED",
                )
            with self._lock:
                rejected_log.extend(task_rejected)

            self._emit(
                "task_validated",
                slug=proposal.slug,
                status=evidence.status,
                nop_reward=evidence.nop_reward,
                oracle_reward=evidence.oracle_reward,
                mutation_kill_rate=evidence.mutation_kill_rate,
                task_dir=str(task_dir),
            )
            return evidence

        def run_proposal(idx: int, prop: FeatureProposal) -> TaskEvidence:
            try:
                return process_one(idx, prop)
            except Exception as exc:
                with self._lock:
                    rejected_log.append(
                        RejectedTaskRecord(
                            task_slug=prop.slug,
                            axis_id=prop.axis_id,
                            attempt_number=1,
                            stage="generation_compile",
                            reasons=[str(exc)],
                            repair_action_taken="Logged failed generation attempt",
                        )
                    )
                return TaskEvidence(
                    task_slug=prop.slug,
                    title=prop.title,
                    axis_id=prop.axis_id,
                    axis_name=prop.axis_name,
                    difficulty=prop.difficulty,
                    task_dir=str(self.settings.output_dir / "tasks" / prop.slug),
                    base_commit=repo_index.base_commit,
                    harbor_lint_passed=False,
                    execution_backend="local_worktree_fallback",
                    docker_available=is_docker_available(),
                    nop_reward=None,
                    oracle_reward=None,
                    regression_passed=0,
                    regression_total=0,
                    feature_passed=0,
                    feature_total=0,
                    mutation_killed=0,
                    mutation_total=0,
                    mutation_kill_rate=0.0,
                    attempts_used=1,
                    duration_sec=0.0,
                    status="FAILED",
                )

        ordered_evidences: dict[str, TaskEvidence] = {}
        max_workers = min(len(proposals), 5) if len(proposals) > 1 else 1
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(run_proposal, idx, prop): prop.slug
                for idx, prop in enumerate(proposals, start=1)
            }
            for fut in as_completed(future_map):
                slug = future_map[fut]
                ordered_evidences[slug] = fut.result()

        # Replace failed tasks in parallel (up to 1 replacement per failed axis)
        axes_by_id = {a.axis_id: a for a in adapter.variation_axes()}
        failed_indices = [
            (i, prop)
            for i, prop in enumerate(list(proposals))
            if ordered_evidences[prop.slug].status != "VALIDATED" and prop.axis_id in axes_by_id
        ]
        if failed_indices:
            def replace_one(i: int, prop: FeatureProposal) -> tuple[int, FeatureProposal | None, TaskEvidence | None]:
                axis_obj = axes_by_id[prop.axis_id]
                self._emit("axis_replacement_start", failed_slug=prop.slug, axis=prop.axis_id)
                try:
                    rep_batch = ideator._request_batch(
                        repo_index=repo_index,
                        axes=[axis_obj],
                        already_accepted=[p for p in proposals if p.slug != prop.slug],
                        num_to_propose=1,
                    )
                    for cand in rep_batch.proposals:
                        if cand.slug != prop.slug and all(p.slug != cand.slug for p in proposals):
                            cand.axis_id = prop.axis_id
                            cand.axis_name = prop.axis_name
                            rep_ev = run_proposal(i + 1, cand)
                            return i, cand, rep_ev
                except Exception:
                    pass
                return i, None, None

            with ThreadPoolExecutor(max_workers=len(failed_indices)) as rep_pool:
                for fut in as_completed([rep_pool.submit(replace_one, i, prop) for i, prop in failed_indices]):
                    i, cand, rep_ev = fut.result()
                    if cand is not None and rep_ev is not None:
                        old_prop = proposals[i]
                        old_ev = ordered_evidences[old_prop.slug]
                        if rep_ev.status == "VALIDATED" or (
                            (rep_ev.oracle_reward or 0.0) > (old_ev.oracle_reward or 0.0)
                        ):
                            import shutil
                            old_dir = self.settings.output_dir / "tasks" / old_prop.slug
                            if old_dir.is_dir():
                                shutil.rmtree(old_dir, ignore_errors=True)
                            proposals[i] = cand
                            ordered_evidences[cand.slug] = rep_ev

        evidences = [ordered_evidences[p.slug] for p in proposals]

        try:
            harbor_ver = importlib.metadata.version("harbor")
        except Exception:
            harbor_ver = "0.25.0"

        summary = ValidationSummary(
            repo_slug=repo_index.repo_slug,
            repo_url=repo_index.repo_url,
            base_tag=repo_index.base_tag,
            base_commit=repo_index.base_commit,
            harbor_version=harbor_ver,
            docker_available=is_docker_available(),
            llm_provider=self.settings.provider,
            llm_model=self.settings.model,
            requested_count=count,
            validated_count=sum(1 for e in evidences if e.status == "VALIDATED"),
            rejected_attempts_count=len(rejected_log),
            tasks=evidences,
            rejected_attempts=rejected_log,
        )

        reporter = EvidenceReporter(self.settings)
        summary_path, rejected_path, report_path = reporter.export(summary)
        self._emit(
            "report_done",
            summary_path=str(summary_path),
            rejected_path=str(rejected_path),
            report_path=str(report_path),
        )
        return summary
