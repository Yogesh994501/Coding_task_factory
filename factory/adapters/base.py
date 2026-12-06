"""Abstract base class for target repository adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from factory.schemas import ExtensionSeam, ModuleInfo, RepoLanguage, VariationAxis


class RepoAdapter(ABC):
    """Encapsulates build, test, indexing, and Harbor packaging rules per repo."""

    repo_slug: str
    repo_url: str
    language: RepoLanguage
    license_name: str
    preferred_tag_prefixes: tuple[str, ...] = ("v",)

    @abstractmethod
    def variation_axes(self) -> list[VariationAxis]:
        """Return the 5 distinct behavioral variation axes for this repository."""

    @abstractmethod
    def source_roots(self) -> list[str]:
        """Relative directories containing primary library source code."""

    @abstractmethod
    def test_roots(self) -> list[str]:
        """Relative directories containing existing test suites."""

    @abstractmethod
    def parse_modules(self, repo_path: Path) -> list[ModuleInfo]:
        """Parse source files into structured ModuleInfo summaries."""

    @abstractmethod
    def find_extension_seams(
        self, repo_path: Path, modules: list[ModuleInfo]
    ) -> list[ExtensionSeam]:
        """Identify clean architectural seams for feature development."""

    @abstractmethod
    def discover_pass_to_pass_candidates(
        self, repo_path: Path, limit: int = 80
    ) -> list[str]:
        """Return existing test node IDs suitable for regression checks."""

    @abstractmethod
    def baseline_test_command(self) -> list[str]:
        """Command args to verify the full baseline test suite passes."""

    @abstractmethod
    def setup_local_env(self, repo_path: Path, python_bin: str) -> None:
        """Prepare editable/local build dependencies before running local tests."""

    @abstractmethod
    def run_test_nodes(
        self,
        repo_path: Path,
        node_ids: list[str],
        python_bin: str,
        extra_test_files: dict[str, str] | None = None,
        timeout_sec: int = 180,
    ) -> tuple[int, int, str]:
        """Execute specific test node IDs locally and return (passed, total, log)."""

    @abstractmethod
    def render_dockerfile(self, base_commit: str) -> str:
        """Render deterministic environment/Dockerfile for Harbor."""

    @abstractmethod
    def render_solve_sh(self) -> str:
        """Render executable solution/solve.sh applying patch.diff inside /app."""

    @abstractmethod
    def render_test_sh(
        self,
        feature_test_relpath: str,
        pass_to_pass_ids: list[str],
        fail_to_pass_ids: list[str],
    ) -> str:
        """Render executable tests/test.sh implementing exact Harbor reward math."""

    @abstractmethod
    def feature_test_path_hint(self, slug: str) -> str:
        """Return the canonical relative test file path for a generated task."""

    def render_verify_collect_command(self) -> str:
        """Command run inside agent container before separate verifier starts."""
        return (
            "mkdir -p /tmp/harbor_collect && "
            "git -C /app add -A && "
            "git -C /app diff --cached --binary > /tmp/harbor_collect/agent_changes.patch"
        )
