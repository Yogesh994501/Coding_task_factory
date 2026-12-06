"""Stage 4b: Isolated Test Suite Generator — ZERO LEAKAGE (never sees reference patch)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from factory.adapters.base import RepoAdapter
from factory.llm import StructuredLLMClient
from factory.schemas import GeneratedTestSuite, RepoIndex, RepoLanguage, TaskSpec


def _sample_existing_tests(repo_path: Path, adapter: RepoAdapter) -> str:
    """Provide small test style examples so generated tests match repo conventions."""
    snippets: list[str] = []
    for root_rel in adapter.test_roots():
        root = repo_path / root_rel
        if not root.is_dir():
            continue
        pattern = "*.py" if adapter.language == RepoLanguage.PYTHON else "*"
        for tf in sorted(root.glob(pattern))[:2]:
            if tf.is_file():
                lines = tf.read_text(encoding="utf-8", errors="ignore").splitlines()[:90]
                snippets.append(f"### Example existing test ({tf.name}):\n" + "\n".join(lines))
    return "\n\n".join(snippets)


def _clean_code_content(content: str) -> str:
    text = content.replace("\r\n", "\n").strip()
    fence = re.match(r"^```(?:python|py)?\s*\n(.*)\n```$", text, flags=re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    return text + "\n" if text else ""


def _extract_python_test_node_ids(test_file_relpath: str, content: str) -> tuple[list[str], str | None]:
    """Parse exact pytest node IDs (top-level or Test* class methods) from Python test code."""
    try:
        tree = ast.parse(content)
    except SyntaxError as exc:
        return [], f"SyntaxError at line {exc.lineno}: {exc.msg}"
    nodes: list[str] = []
    for item in tree.body:
        if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
            nodes.append(f"{test_file_relpath}::{item.name}")
        elif isinstance(item, ast.ClassDef) and item.name.startswith("Test"):
            for sub in item.body:
                if isinstance(sub, ast.FunctionDef) and sub.name.startswith("test_"):
                    nodes.append(f"{test_file_relpath}::{item.name}::{sub.name}")
    return nodes, None


def _check_test_anti_patterns(content: str) -> list[str]:
    """Reject tests that inspect/grep source files instead of testing behavior."""
    issues: list[str] = []
    forbidden = (
        "inspect.getsource",
        "pathlib.path(\"src",
        "open(\"src/",
        "open('src/",
        "ast.parse(",
    )
    lower = content.lower()
    for pat in forbidden:
        if pat in lower:
            issues.append(f"Test uses forbidden source-inspection pattern {pat!r}")
    return issues


class IsolatedTestGenerator:
    """Generates tests ONLY from repo index + instruction.md (never shown patch.diff or solve.sh)."""

    def __init__(self, llm: StructuredLLMClient, adapter: RepoAdapter):
        self.llm = llm
        self.adapter = adapter

    def generate(self, spec: TaskSpec) -> GeneratedTestSuite:
        """Note: spec contains ONLY repo_index, proposal, and contract/instruction_markdown — NO solution!"""
        repo_path = Path(spec.repo.local_repo_path)
        test_relpath = self.adapter.feature_test_path_hint(spec.contract.slug)
        style_examples = _sample_existing_tests(repo_path, self.adapter)
        p2p_pool = spec.repo.pass_to_pass_candidates[:40]

        system_prompt = (
            f"You are an independent QA test engineer writing an automated feature test suite for {spec.repo.repo_slug}.\n"
            "CRITICAL ISOLATION & QUALITY RULES:\n"
            "1. Write tests STRICTLY from the specification in `instruction.md` and public APIs.\n"
            "2. NEVER grep, read, or inspect source code files (`src/...`, `inspect.getsource`, etc.) in tests; "
            "test runtime behavior and public APIs only.\n"
            "3. Every test function MUST be a top-level standalone function (`def test_...`, NOT inside a `class Test...`) "
            "and NOT parametrized, so each node ID in `fail_to_pass_node_ids` maps 1-to-1 to a real test function.\n"
            "4. Write ONLY 5 or 6 focused feature tests directly verifying the explicit requirements and error conditions "
            "stated in instruction.md (never write >6 tests, and NEVER invent extra kwargs/APIs not specified in instruction.md). "
            "CRITICAL: Every single test in this file MUST test the NEW feature behavior and MUST FAIL on the unmodified baseline repository! "
            "Never write tests that only check existing baseline behavior (baseline compatibility belongs in pass_to_pass.json).\n"
            "5. Click/CliRunner rules (when testing click): ALWAYS use `click.echo(...)` inside `@click.command()` callbacks "
            "(returning a string does NOT write to `result.output`). Always declare `envvar='VAR'` on `@click.option(...)` "
            "when testing envvars (`runner.invoke(..., env={...})` alone does not bind envvars). Never call `cmd.invoke(ctx, args)` "
            "(use `runner.invoke(cmd, args)` or `cmd.main(args, standalone_mode=False)`), and remember `make_formatter()` lives on "
            "`Context` (`ctx.make_formatter()`), NOT `Command`. Remember `CliRunner().invoke(cmd, args)` "
            "uses `standalone_mode=True` by default, converting `UsageError`/`BadParameter` into `result.exit_code == 2` + text in "
            "`result.output` (use `standalone_mode=False` if you want `pytest.raises(click.UsageError)`). "
            "NEVER assert exact multi-word error sentences or brittle `match=...` regexes unless quoted verbatim in instruction.md — "
            "instead check `result.exit_code != 0` (or exception type) and key option/symbol names case-insensitively.\n"
            "6. Select 12 to 18 existing regression test node IDs from the provided `pass_to_pass_candidates` list "
            "(choose tests related to affected subsystems plus core behavior)."
        )

        symbols_ctx = "\n".join(spec.repo.existing_symbols_summary[:12])
        prompt = (
            f"Target test file path: {test_relpath}\n\n"
            f"=== SPECIFICATION (instruction.md) ===\n{spec.contract.instruction_markdown}\n\n"
            f"=== EXISTING PUBLIC SYMBOLS (use exact existing Click APIs) ===\n{symbols_ctx}\n\n"
            f"=== EXISTING PASS-TO-PASS CANDIDATES (choose 12-18 exact IDs from this list) ===\n"
            + "\n".join(p2p_pool)
            + f"\n\n=== REPOSITORY TEST STYLE EXAMPLES ===\n{style_examples}\n\n"
            "Keep the test file concise (~80-150 lines, 5-6 standalone `def test_*` functions, no boilerplate)."
        )

        last_err = ""
        for attempt in range(2):
            suite = self.llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=prompt if attempt == 0 else f"{prompt}\n\nPREVIOUS ERROR:\n{last_err}",
                response_model=GeneratedTestSuite,
                temperature=0.15,
                max_tokens=8192,
            )
            suite.test_file_path = test_relpath
            try:
                return self._normalize_suite(suite, spec.repo)
            except Exception as exc:
                last_err = str(exc)
        raise RuntimeError(f"IsolatedTestGenerator failed after 2 attempts: {last_err}")

    def repair(
        self,
        spec: TaskSpec,
        previous_suite: GeneratedTestSuite,
        failure_log: str,
    ) -> GeneratedTestSuite:
        """Repair tests ONLY using instruction.md and test execution error logs (still zero solution leakage)."""
        repo_path = Path(spec.repo.local_repo_path)
        p2p_pool = spec.repo.pass_to_pass_candidates[:40]

        system_prompt = (
            f"You are repairing an isolated test suite for {spec.repo.repo_slug}.\n"
            "You ONLY see the specification (`instruction.md`) and test failure logs — align tests strictly with the spec. "
            "Write ONLY 5 or 6 top-level standalone `def test_...` functions (no `class Test...`, no unrequested kwargs/APIs, "
            "no brittle exact error-message string assertions unless quoted verbatim in instruction.md). "
            "If testing Click with `CliRunner`, use `click.echo(...)` in callbacks and remember `standalone_mode=True` "
            "exits with `exit_code == 2` + message in `result.output` instead of leaving `UsageError` in `result.exception`."
        )
        user_prompt = (
            f"Target test file path: {previous_suite.test_file_path}\n\n"
            f"=== SPECIFICATION (instruction.md) ===\n{spec.contract.instruction_markdown}\n\n"
            f"=== PREVIOUS TEST FILE ===\n{previous_suite.test_file_content}\n\n"
            f"=== FAILURE LOG ===\n{failure_log[-3000:]}\n\n"
            f"=== PASS-TO-PASS CANDIDATES ===\n" + "\n".join(p2p_pool)
        )
        repaired = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=GeneratedTestSuite,
            temperature=0.1,
            max_tokens=10000,
        )
        repaired.test_file_path = previous_suite.test_file_path
        return self._normalize_suite(repaired, spec.repo)

    def _normalize_suite(self, suite: GeneratedTestSuite, repo_index: RepoIndex) -> GeneratedTestSuite:
        suite.test_file_content = _clean_code_content(suite.test_file_content)
        issues = _check_test_anti_patterns(suite.test_file_content)
        if issues:
            raise RuntimeError(f"Generated tests violated behavioral-only testing: {issues}")

        # Validate pass_to_pass IDs belong to the real candidate pool
        valid_pool = set(repo_index.pass_to_pass_candidates)
        filtered_p2p = [nid for nid in suite.pass_to_pass_node_ids if nid in valid_pool]
        if len(filtered_p2p) < 8:
            for cand in repo_index.pass_to_pass_candidates:
                if cand not in filtered_p2p:
                    filtered_p2p.append(cand)
                if len(filtered_p2p) >= 12:
                    break
        suite.pass_to_pass_node_ids = filtered_p2p[:18]

        if repo_index.language == RepoLanguage.PYTHON:
            parsed_nodes, err = _extract_python_test_node_ids(
                suite.test_file_path, suite.test_file_content
            )
            if err:
                raise RuntimeError(f"Generated test file has invalid Python syntax: {err}")
            if len(parsed_nodes) < 3:
                raise RuntimeError(
                    f"Expected >= 3 test functions in {suite.test_file_path}, found {len(parsed_nodes)}"
                )
            suite.fail_to_pass_node_ids = parsed_nodes
        return suite
