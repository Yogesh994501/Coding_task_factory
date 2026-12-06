"""Stage 7: Evidence & Validation Report Exporter."""

from __future__ import annotations

import json
from pathlib import Path

from factory.config import FactorySettings
from factory.schemas import RejectedTaskRecord, ValidationSummary


class EvidenceReporter:
    """Exports validation_summary.json, rejected_tasks.json, and VALIDATION_REPORT.md."""

    def __init__(self, settings: FactorySettings):
        self.settings = settings

    def export(self, summary: ValidationSummary) -> tuple[Path, Path, Path]:
        evidence_dir = (self.settings.output_dir / "evidence").resolve()
        evidence_dir.mkdir(parents=True, exist_ok=True)

        summary_path = evidence_dir / "validation_summary.json"
        rejected_path = evidence_dir / "rejected_tasks.json"
        report_path = evidence_dir / "VALIDATION_REPORT.md"

        summary_path.write_text(
            summary.model_dump_json(indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        rejected_path.write_text(
            json.dumps(
                [r.model_dump(mode="json") for r in summary.rejected_attempts],
                indent=2,
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )

        lines = [
            "# Coding Task Factory — Validation & Mutation Evidence Report",
            "",
            f"- **Generated At:** `{summary.generated_at}`",
            f"- **Target Repository:** `{summary.repo_slug}` (`{summary.repo_url}`)",
            f"- **Baseline Tag / Commit:** `{summary.base_tag}` (`{summary.base_commit}`)",
            f"- **Harbor CLI Version:** `{summary.harbor_version}`",
            f"- **Docker Daemon Available:** `{summary.docker_available}`",
            f"- **LLM Provider / Model:** `{summary.llm_provider}` / `{summary.llm_model}`",
            f"- **Validated Tasks:** `{summary.validated_count} / {summary.requested_count}`",
            f"- **Rejected / Repaired Attempts Logged:** `{summary.rejected_attempts_count}`",
            "",
            "## Task Validation Matrix",
            "",
            "| Task Slug | Variation Axis | Harbor Lint | Backend | NOP Reward | Oracle Reward | Regression | Feature | Mutation Kill Rate | Attempts | Status |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]

        for t in summary.tasks:
            lines.append(
                f"| `{t.task_slug}` | {t.axis_name} | "
                f"{'PASS' if t.harbor_lint_passed else 'FAIL'} | `{t.execution_backend}` | "
                f"`{t.nop_reward}` | `{t.oracle_reward}` | "
                f"`{t.regression_passed}/{t.regression_total}` | "
                f"`{t.feature_passed}/{t.feature_total}` | "
                f"`{t.mutation_killed}/{t.mutation_total} ({t.mutation_kill_rate*100:.0f}%)` | "
                f"{t.attempts_used} | **{t.status}** |"
            )

        if summary.rejected_attempts:
            lines.extend(
                [
                    "",
                    "## Rejected & Auto-Repaired Attempts",
                    "",
                ]
            )
            for rej in summary.rejected_attempts:
                lines.append(
                    f"- **{rej.task_slug}** (attempt {rej.attempt_number}, `{rej.stage}`): "
                    f"{'; '.join(rej.reasons)} — *Action:* {rej.repair_action_taken}"
                )

        if not summary.docker_available:
            lines.extend(
                [
                    "",
                    "> **Note on Docker Execution:** Docker daemon was not available on the host during this run, "
                    "so `harbor lint` ran via Harbor v0.25.0 directly and behavioral `nop`/`oracle`/mutation verification "
                    "executed inside isolated local git clones (`local_worktree_fallback`). To execute the full "
                    "containerized Harbor matrix, start Docker and run:\n"
                    "> ```bash\n"
                    "> harbor run -p output/tasks/<task_slug> -a nop -k 1 -o output/harbor_runs --no-delete -y\n"
                    "> harbor run -p output/tasks/<task_slug> -a oracle -k 1 -o output/harbor_runs --no-delete -y\n"
                    "> ```",
                ]
            )

        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        return summary_path, rejected_path, report_path
