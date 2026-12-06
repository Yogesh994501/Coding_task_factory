"""Adapter for pallets/click (Python CLI toolkit)."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from factory.adapters.base import RepoAdapter
from factory.schemas import (
    ExtensionSeam,
    ModuleInfo,
    PublicSymbol,
    RepoLanguage,
    VariationAxis,
)


class ClickAdapter(RepoAdapter):
    """Target adapter for https://github.com/pallets/click."""

    repo_slug = "pallets/click"
    repo_url = "https://github.com/pallets/click"
    language = RepoLanguage.PYTHON
    license_name = "BSD-3-Clause"
    preferred_tag_prefixes = ("8.", "9.")

    def variation_axes(self) -> list[VariationAxis]:
        return [
            VariationAxis(
                axis_id="cli_parsing_option_interaction",
                name="CLI Parsing & Option Interaction Rules",
                description=(
                    "Conditional mutual exclusivity, grouped option constraints, "
                    "repeatable/counted option interaction semantics, or argument "
                    "cardinality validation during Parameter/Command parsing."
                ),
                target_modules=["src/click/core.py", "src/click/parser.py"],
                example_patterns=[
                    "mutually_exclusive_group",
                    "required_if / conflicts_with option declarations",
                    "conditional option dependency validation",
                ],
            ),
            VariationAxis(
                axis_id="custom_param_type_coercion",
                name="Custom Parameter Type, Value Coercion & Error Reporting",
                description=(
                    "New ParamType classes, structured coercion rules, range/choice "
                    "extensions, or enriched BadParameter/UsageError diagnostics."
                ),
                target_modules=["src/click/types.py", "src/click/exceptions.py"],
                example_patterns=[
                    "Structured ParamType (e.g., Duration, KeyValue, SemVer, ByteSize)",
                    "Multi-type fallback / union coercion",
                    "Rich BadParameter suggestions or contextual error formatting",
                ],
            ),
            VariationAxis(
                axis_id="group_routing_lifecycle_hooks",
                name="Command Group Routing & Lifecycle Hook Behavior",
                description=(
                    "Subcommand resolution, aliasing/prefix matching, command-tree "
                    "execution hooks (before/after/on-error), or Group dispatch rules."
                ),
                target_modules=["src/click/core.py", "src/click/decorators.py"],
                example_patterns=[
                    "Group command alias / fallback routing",
                    "Post-invocation / teardown / error lifecycle hooks on Group/Command",
                    "Scoped subcommand filtering or lazy resolution contract",
                ],
            ),
            VariationAxis(
                axis_id="context_env_default_map",
                name="Context, Environment & Default-Map Resolution Semantics",
                description=(
                    "Context inheritance, default_map nested/callable/layered "
                    "resolution, ParameterSource tracking, or auto_envvar_prefix rules."
                ),
                target_modules=["src/click/core.py", "src/click/globals.py"],
                example_patterns=[
                    "Layered/hierarchical default_map precedence or callback resolution",
                    "Context parameter source inspection or scoped override",
                    "Environment variable prefix/separator inheritance rules",
                ],
            ),
            VariationAxis(
                axis_id="formatting_help_shell_completion",
                name="Formatting, Help Output & Shell Completion Contract",
                description=(
                    "HelpFormatter layout, structured help sections/JSON help export, "
                    "epilog/usage rendering, or shell_completion candidate metadata."
                ),
                target_modules=[
                    "src/click/formatting.py",
                    "src/click/shell_completion.py",
                    "src/click/core.py",
                ],
                example_patterns=[
                    "Help section grouping/sorting or deprecation badge formatting",
                    "Structured machine-readable help metadata / formatter hooks",
                    "Filtered or enriched CompletionItem generation contract",
                ],
            ),
        ]

    def source_roots(self) -> list[str]:
        return ["src/click"]

    def test_roots(self) -> list[str]:
        return ["tests"]

    def parse_modules(self, repo_path: Path) -> list[ModuleInfo]:
        modules: list[ModuleInfo] = []
        src_dir = repo_path / "src" / "click"
        for py_file in sorted(src_dir.glob("*.py")):
            rel = py_file.relative_to(repo_path).as_posix()
            text = py_file.read_text(encoding="utf-8")
            lines = text.splitlines()
            symbols: list[PublicSymbol] = []
            imports: list[str] = []
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue

            for node in tree.body:
                if isinstance(node, ast.Import):
                    imports.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.append(node.module)
                elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                    doc = (ast.get_docstring(node) or "").splitlines()[0:1]
                    symbols.append(
                        PublicSymbol(
                            name=node.name,
                            kind="class",
                            module_path=rel,
                            signature=f"class {node.name}",
                            docstring_summary=doc[0] if doc else "",
                        )
                    )
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef) and (
                            not item.name.startswith("_") or item.name == "__init__"
                        ):
                            args = [a.arg for a in item.args.args]
                            sig = f"{node.name}.{item.name}({', '.join(args[:8])})"
                            symbols.append(
                                PublicSymbol(
                                    name=f"{node.name}.{item.name}",
                                    kind="method",
                                    module_path=rel,
                                    signature=sig,
                                )
                            )
                elif isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                    args = [a.arg for a in node.args.args]
                    doc = (ast.get_docstring(node) or "").splitlines()[0:1]
                    symbols.append(
                        PublicSymbol(
                            name=node.name,
                            kind="function",
                            module_path=rel,
                            signature=f"def {node.name}({', '.join(args[:8])})",
                            docstring_summary=doc[0] if doc else "",
                        )
                    )

            modules.append(
                ModuleInfo(
                    path=rel,
                    line_count=len(lines),
                    public_symbols=symbols,
                    imports=sorted(set(imports)),
                )
            )
        return modules

    def find_extension_seams(
        self, repo_path: Path, modules: list[ModuleInfo]
    ) -> list[ExtensionSeam]:
        seams = [
            ExtensionSeam(
                module_path="src/click/core.py",
                symbol="Command.parse_args / Parameter.process_value",
                seam_type="argument_parsing_and_validation",
                rationale="Central command argument parsing and cross-parameter validation pipeline.",
            ),
            ExtensionSeam(
                module_path="src/click/types.py",
                symbol="ParamType.convert",
                seam_type="parameter_type_coercion",
                rationale="Extensible base class and built-in types for CLI value coercion and errors.",
            ),
            ExtensionSeam(
                module_path="src/click/core.py",
                symbol="Group.resolve_command / Group.invoke",
                seam_type="group_dispatch_and_hooks",
                rationale="Subcommand lookup, routing, and execution lifecycle inside Group.",
            ),
            ExtensionSeam(
                module_path="src/click/core.py",
                symbol="Context.lookup_default / Parameter.resolve_envvar_value",
                seam_type="context_and_default_resolution",
                rationale="Precedence chain for defaults, default_map, and environment variables.",
            ),
            ExtensionSeam(
                module_path="src/click/formatting.py",
                symbol="HelpFormatter / Command.format_help",
                seam_type="help_and_completion_formatting",
                rationale="Structured help rendering and shell completion item emission.",
            ),
        ]
        return seams

    def discover_pass_to_pass_candidates(
        self, repo_path: Path, limit: int = 80
    ) -> list[str]:
        candidates: list[str] = []
        tests_dir = repo_path / "tests"
        for py_file in sorted(tests_dir.glob("test_*.py")):
            rel = py_file.relative_to(repo_path).as_posix()
            try:
                tree = ast.parse(py_file.read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    # Skip parameterized tests that need bracketed IDs; collect clean node IDs
                    has_parametrize = any(
                        isinstance(dec, ast.Call)
                        and (
                            (isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize")
                            or (isinstance(dec.func, ast.Name) and dec.func.id == "parametrize")
                        )
                        for dec in node.decorator_list
                    )
                    if not has_parametrize:
                        candidates.append(f"{rel}::{node.name}")
                        if len(candidates) >= limit:
                            return candidates
        return candidates

    def baseline_test_command(self) -> list[str]:
        return [sys.executable, "-m", "pytest", "-q"]

    def setup_local_env(self, repo_path: Path, python_bin: str) -> None:
        # Install click in editable mode without network downloads if already cached,
        # or point PYTHONPATH at src/ as fallback.
        subprocess.run(
            [python_bin, "-m", "pip", "install", "--no-deps", "--no-build-isolation", "-e", "."],
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=False,
        )

    def run_test_nodes(
        self,
        repo_path: Path,
        node_ids: list[str],
        python_bin: str,
        extra_test_files: dict[str, str] | None = None,
        timeout_sec: int = 180,
    ) -> tuple[int, int, str]:
        if not node_ids:
            return 0, 0, ""

        created_paths: list[Path] = []
        try:
            if extra_test_files:
                for rel_path, content in extra_test_files.items():
                    target = repo_path / rel_path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
                    created_paths.append(target)

            env = os.environ.copy()
            src_path = str((repo_path / "src").resolve())
            existing_pp = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path

            report_file = repo_path / ".pytest_factory_report.json"
            # Run pytest with -v and parse summary line + per-node PASSED/FAILED lines
            cmd = [python_bin, "-m", "pytest", "-v", "--tb=short", *node_ids]
            proc = subprocess.run(
                cmd,
                cwd=repo_path,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            passed, failed_or_err = self._parse_pytest_counts(combined, len(node_ids))
            if proc.returncode == 0 and passed == 0 and len(node_ids) > 0:
                passed = len(node_ids)
            return passed, len(node_ids), combined
        finally:
            for p in created_paths:
                if p.exists():
                    p.unlink()

    @staticmethod
    def _parse_pytest_counts(output: str, expected_total: int) -> tuple[int, int]:
        passed = 0
        failed = 0
        # Count explicit PASSED lines first
        passed_matches = re.findall(r"\bPASSED\b", output)
        failed_matches = re.findall(r"\b(?:FAILED|ERROR)\b", output)
        if passed_matches or failed_matches:
            # Prefer summary line if present for exact count
            summary_m = re.search(
                r"(\d+)\s+passed", output
            )
            fail_m = re.search(r"(\d+)\s+(?:failed|error)", output)
            if summary_m:
                passed = int(summary_m.group(1))
            if fail_m:
                failed = int(fail_m.group(1))
            if summary_m or fail_m:
                return min(passed, expected_total), failed
            return min(len(passed_matches), expected_total), len(failed_matches)
        summary_m = re.search(r"(\d+)\s+passed", output)
        if summary_m:
            passed = int(summary_m.group(1))
        return min(passed, expected_total), expected_total - min(passed, expected_total)

    def feature_test_path_hint(self, slug: str) -> str:
        safe = slug.replace("-", "_")
        return f"tests/test_feature_{safe}.py"

    def render_dockerfile(self, base_commit: str) -> str:
        return f"""FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git=1:2.* \\
    ca-certificates \\
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git init /app \\
 && git -C /app remote add origin {self.repo_url}.git \\
 && git -C /app fetch --depth 1 origin {base_commit} \\
 && git -C /app checkout --detach FETCH_HEAD \\
 && git -C /app tag -l | xargs -r git -C /app tag -d \\
 && git -C /app remote remove origin \\
 && git -C /app config user.email "factory@innodata.local" \\
 && git -C /app config user.name "Task Factory"

RUN pip install --no-cache-dir -e . \\
 && pip install --no-cache-dir pytest==8.4.2
"""

    def render_solve_sh(self) -> str:
        return """#!/usr/bin/env bash
set -euo pipefail

cd /app
git apply --check /solution/patch.diff
git apply /solution/patch.diff
echo "Applied reference patch successfully."
"""

    def render_test_sh(
        self,
        feature_test_relpath: str,
        pass_to_pass_ids: list[str],
        fail_to_pass_ids: list[str],
    ) -> str:
        feature_filename = Path(feature_test_relpath).name
        return f"""#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
REWARD_TXT="/logs/verifier/reward.txt"
REWARD_JSON="/logs/verifier/reward.json"

write_reward() {{
  local val="$1"
  printf "%s\\n" "$val" > "$REWARD_TXT"
  printf '{{"reward": %s}}\\n' "$val" > "$REWARD_JSON"
}}

on_exit() {{
  if [ ! -s "$REWARD_TXT" ]; then
    write_reward "0.0"
  fi
}}
trap on_exit EXIT

cd /app

# Support separate-verifier mode: apply collected agent changes if /app is still clean
PATCH_FILE="/logs/artifacts/tmp/harbor_collect/agent_changes.patch"
if [ ! -f "$PATCH_FILE" ] && [ -f "/tmp/harbor_collect/agent_changes.patch" ]; then
  PATCH_FILE="/tmp/harbor_collect/agent_changes.patch"
fi
if [ -f "$PATCH_FILE" ] && [ -s "$PATCH_FILE" ] && [ -z "$(git -C /app status --porcelain)" ]; then
  git -C /app apply --binary "$PATCH_FILE" || {{
    echo "Failed to apply collected agent patch" >&2
    write_reward "0.0"
    exit 0
  }}
fi

# Stage hidden feature test file only at verification time
mkdir -p "$(dirname "/app/{feature_test_relpath}")"
cp "/tests/{feature_filename}" "/app/{feature_test_relpath}"

export PYTHONPATH="/app/src:${{PYTHONPATH:-}}"

# 1. Run regression suite (pass_to_pass)
python3 - <<'PY'
import json
import re
import subprocess
import sys

with open("/tests/pass_to_pass.json", "r", encoding="utf-8") as f:
    reg_tests = json.load(f)

with open("/tests/fail_to_pass.json", "r", encoding="utf-8") as f:
    feat_tests = json.load(f)

def write_reward(val: float) -> None:
    val = round(float(val), 6)
    with open("/logs/verifier/reward.txt", "w", encoding="utf-8") as f:
        f.write(f"{{val}}\\n")
    with open("/logs/verifier/reward.json", "w", encoding="utf-8") as f:
        json.dump({{"reward": val}}, f)

try:
    if reg_tests:
        reg_proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", *reg_tests],
            cwd="/app",
            capture_output=True,
            text=True,
        )
        print("=== REGRESSION OUTPUT ===")
        print(reg_proc.stdout)
        print(reg_proc.stderr, file=sys.stderr)
        if reg_proc.returncode != 0:
            write_reward(0.0)
            sys.exit(0)

    total_feat = len(feat_tests)
    if total_feat == 0:
        write_reward(0.0)
        sys.exit(0)

    # Run each feature node individually or via -v to compute exact passed count
    passed = 0
    for node_id in feat_tests:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", node_id],
            cwd="/app",
            capture_output=True,
            text=True,
        )
        print(f"FEATURE {{node_id}} -> rc={{proc.returncode}}")
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
        else:
            passed += 1

    if passed == total_feat:
        write_reward(1.0)
    else:
        write_reward(passed / total_feat)
except Exception as exc:
    print(f"Verifier exception: {{exc}}", file=sys.stderr)
    write_reward(0.0)
PY
"""
