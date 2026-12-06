"""Stage 1: Repo Indexer — clones target repo at a verified stable release commit and builds architectural index."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from factory.adapters.base import RepoAdapter
from factory.config import FactorySettings
from factory.schemas import RepoIndex


class RepoIndexer:
    """Clones repository, pins a verified stable release tag, checks baseline tests, and indexes symbols."""

    def __init__(self, settings: FactorySettings, adapter: RepoAdapter):
        self.settings = settings
        self.adapter = adapter

    def _git(self, args: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [self.settings.git_bin, *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=check,
        )

    def _resolve_stable_tag(self, repo_path: Path, explicit_tag: str | None = None) -> tuple[str, str]:
        if explicit_tag:
            sha = self._git(["rev-list", "-n", "1", explicit_tag], cwd=repo_path).stdout.strip()
            return explicit_tag, sha

        tags_raw = self._git(["tag", "--sort=-v:refname"], cwd=repo_path).stdout.splitlines()
        # Filter out pre-releases (a/b/rc/dev/alpha/beta)
        stable_tags = [
            t.strip()
            for t in tags_raw
            if t.strip()
            and not re.search(r"(?:a|b|rc|alpha|beta|dev|pre)\d*$", t.strip(), re.IGNORECASE)
            and "-" not in t.strip()
        ]
        for prefix in self.adapter.preferred_tag_prefixes:
            for tag in stable_tags:
                if tag.startswith(prefix):
                    sha = self._git(["rev-list", "-n", "1", tag], cwd=repo_path).stdout.strip()
                    if len(sha) == 40:
                        return tag, sha

        if stable_tags:
            tag = stable_tags[0]
            sha = self._git(["rev-list", "-n", "1", tag], cwd=repo_path).stdout.strip()
            return tag, sha

        head_sha = self._git(["rev-parse", "HEAD"], cwd=repo_path).stdout.strip()
        return "HEAD", head_sha

    def index(
        self,
        *,
        explicit_tag: str | None = None,
        verify_full_baseline: bool = True,
    ) -> RepoIndex:
        """Clone or reuse clean baseline clone, verify baseline tests pass, and parse architectural index."""
        self.settings.work_dir.mkdir(parents=True, exist_ok=True)
        safe_name = self.adapter.repo_slug.replace("/", "__")
        repo_path = (self.settings.work_dir / f"base_{safe_name}").resolve()

        if not (repo_path / ".git").is_dir():
            if repo_path.exists():
                shutil.rmtree(repo_path)
            self._git(["clone", "--tags", self.adapter.repo_url, str(repo_path)])
        else:
            # Ensure clean untouched baseline
            self._git(["reset", "--hard", "HEAD"], cwd=repo_path)
            self._git(["clean", "-fdx"], cwd=repo_path)

        base_tag, base_commit = self._resolve_stable_tag(repo_path, explicit_tag=explicit_tag)
        self._git(["checkout", "--detach", base_commit], cwd=repo_path)
        self._git(["clean", "-fdx"], cwd=repo_path)

        # Verify repo is clean before packaging
        dirty = self._git(["status", "--porcelain"], cwd=repo_path).stdout.strip()
        if dirty:
            raise RuntimeError(f"Base repository is dirty after checkout: {dirty}")

        python_bin = sys.executable
        self.adapter.setup_local_env(repo_path, python_bin)

        start = time.perf_counter()
        baseline_passed = True
        baseline_count = 0
        if verify_full_baseline:
            cmd = self.adapter.baseline_test_command()
            env = os.environ.copy()
            src_dir = repo_path / "src"
            if src_dir.is_dir():
                existing_pp = env.get("PYTHONPATH", "")
                env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{existing_pp}" if existing_pp else str(src_dir)
            proc = subprocess.run(
                cmd,
                cwd=repo_path,
                env=env,
                capture_output=True,
                text=True,
                timeout=300,
            )
            combined = proc.stdout + "\n" + proc.stderr
            baseline_passed = proc.returncode == 0
            m = re.search(r"(\d+)\s+passed", combined)
            if m:
                baseline_count = int(m.group(1))
            if not baseline_passed:
                raise RuntimeError(
                    f"Baseline test suite failed at {base_tag} ({base_commit}):\n{combined[-1500:]}"
                )
            self._git(["clean", "-fdx"], cwd=repo_path)
        duration = round(time.perf_counter() - start, 2)

        modules = self.adapter.parse_modules(repo_path)
        seams = self.adapter.find_extension_seams(repo_path, modules)
        p2p_candidates = self.adapter.discover_pass_to_pass_candidates(repo_path, limit=80)

        symbols_summary: list[str] = []
        for mod in modules:
            names = [s.name for s in mod.public_symbols[:25]]
            symbols_summary.append(f"{mod.path} ({mod.line_count} lines): {', '.join(names)}")

        return RepoIndex(
            repo_slug=self.adapter.repo_slug,
            repo_url=self.adapter.repo_url,
            language=self.adapter.language,
            license_name=self.adapter.license_name,
            base_tag=base_tag,
            base_commit=base_commit,
            local_repo_path=str(repo_path),
            baseline_tests_passed=baseline_passed,
            baseline_test_count=baseline_count or len(p2p_candidates),
            baseline_test_duration_sec=duration,
            modules=modules,
            extension_seams=seams,
            pass_to_pass_candidates=p2p_candidates,
            existing_symbols_summary=symbols_summary,
        )
