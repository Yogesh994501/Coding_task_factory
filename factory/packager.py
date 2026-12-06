"""Stage 5: Harbor v0.25.x Task Packager — emits compliant task directories."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from harbor.models.task.config import (
    AgentConfig,
    EnvironmentConfig,
    PackageInfo,
    TaskConfig,
    VerifierCollectConfig,
    VerifierConfig,
    VerifierEnvironmentMode,
)

from factory.adapters.base import RepoAdapter
from factory.config import FactorySettings
from factory.schemas import GeneratedSolution, GeneratedTestSuite, TaskSpec


def _write_lf(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    path.write_text(normalized, encoding="utf-8", newline="\n")
    if executable:
        try:
            mode = os.stat(path).st_mode
            os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            pass


class HarborPackager:
    """Writes and validates the 5-part Harbor v0.25.x task package directory layout."""

    def __init__(self, settings: FactorySettings, adapter: RepoAdapter):
        self.settings = settings
        self.adapter = adapter

    def package(
        self,
        *,
        spec: TaskSpec,
        solution: GeneratedSolution,
        test_suite: GeneratedTestSuite,
    ) -> Path:
        slug = spec.contract.slug
        task_dir = (self.settings.output_dir / "tasks" / slug).resolve()
        env_dir = task_dir / "environment"
        sol_dir = task_dir / "solution"
        tests_dir = task_dir / "tests"

        for d in (env_dir, sol_dir, tests_dir):
            d.mkdir(parents=True, exist_ok=True)

        # 1. task.toml validated directly through Harbor's TaskConfig model
        task_config = TaskConfig(
            schema_version="1.4",
            task=PackageInfo(
                name=f"innodata/{slug}",
                version="1.0.0",
                description=spec.proposal.summary,
                keywords=[
                    self.adapter.repo_slug,
                    spec.repo.language.value,
                    spec.contract.axis_id,
                    spec.contract.difficulty,
                ],
            ),
            metadata={
                "repo_url": self.adapter.repo_url,
                "repo_slug": self.adapter.repo_slug,
                "base_commit": spec.repo.base_commit,
                "base_tag": spec.repo.base_tag,
                "license": self.adapter.license_name,
                "difficulty": spec.contract.difficulty,
                "category": "feature-development",
                "variation_axis": spec.contract.axis_id,
                "variation_axis_name": spec.contract.axis_name,
                "language": spec.repo.language.value,
            },
            verifier=VerifierConfig(
                timeout_sec=self.settings.verifier_timeout_sec,
                environment_mode=VerifierEnvironmentMode.SEPARATE,
                collect=[
                    VerifierCollectConfig(
                        command=self.adapter.render_verify_collect_command(),
                        timeout_sec=60.0,
                    )
                ],
            ),
            agent=AgentConfig(
                timeout_sec=self.settings.agent_timeout_sec,
            ),
            environment=EnvironmentConfig(
                build_timeout_sec=self.settings.build_timeout_sec,
                cpus=2,
                memory_mb=2048,
                storage_mb=4096,
            ),
            artifacts=["/tmp/harbor_collect/agent_changes.patch"],
        )
        _write_lf(task_dir / "task.toml", task_config.model_dump_toml())

        # 2. instruction.md
        _write_lf(task_dir / "instruction.md", spec.contract.instruction_markdown)

        # 3. environment/Dockerfile
        _write_lf(
            env_dir / "Dockerfile",
            self.adapter.render_dockerfile(spec.repo.base_commit),
        )

        # 4. solution/patch.diff & solution/solve.sh
        _write_lf(sol_dir / "patch.diff", solution.patch_diff)
        _write_lf(sol_dir / "solve.sh", self.adapter.render_solve_sh(), executable=True)

        # 5. tests/ (feature test file + fail_to_pass.json + pass_to_pass.json + test.sh)
        feature_filename = Path(test_suite.test_file_path).name
        _write_lf(tests_dir / feature_filename, test_suite.test_file_content)
        _write_lf(
            tests_dir / "fail_to_pass.json",
            json.dumps(test_suite.fail_to_pass_node_ids, indent=2),
        )
        _write_lf(
            tests_dir / "pass_to_pass.json",
            json.dumps(test_suite.pass_to_pass_node_ids, indent=2),
        )
        _write_lf(
            tests_dir / "test.sh",
            self.adapter.render_test_sh(
                feature_test_relpath=test_suite.test_file_path,
                pass_to_pass_ids=test_suite.pass_to_pass_node_ids,
                fail_to_pass_ids=test_suite.fail_to_pass_node_ids,
            ),
            executable=True,
        )

        return task_dir
