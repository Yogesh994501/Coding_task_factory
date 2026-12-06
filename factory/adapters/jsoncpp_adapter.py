"""Adapter for open-source-parsers/jsoncpp (C++ JSON library)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from factory.adapters.base import RepoAdapter
from factory.schemas import (
    ExtensionSeam,
    ModuleInfo,
    PublicSymbol,
    RepoLanguage,
    VariationAxis,
)


class JsonCppAdapter(RepoAdapter):
    """Target adapter for https://github.com/open-source-parsers/jsoncpp."""

    repo_slug = "open-source-parsers/jsoncpp"
    repo_url = "https://github.com/open-source-parsers/jsoncpp"
    language = RepoLanguage.CPP
    license_name = "MIT"
    preferred_tag_prefixes = ("1.",)

    def variation_axes(self) -> list[VariationAxis]:
        return [
            VariationAxis(
                axis_id="reader_parser_strictness",
                name="CharReader / Parser Strictness & Feature Flags",
                description="New CharReaderBuilder settings, strict JSON compliance modes, or depth/duplicate-key policies.",
                target_modules=["include/json/reader.h", "src/lib_json/json_reader.cpp"],
                example_patterns=["maxDepth limit", "allowTrailingCommas / duplicateKeyPolicy", "structured parse diagnostics"],
            ),
            VariationAxis(
                axis_id="value_coercion_error_diagnostics",
                name="Value Type Coercion & Error Reporting",
                description="Safe value conversion helpers, checked numeric extraction, or enriched LogicError messages.",
                target_modules=["include/json/value.h", "src/lib_json/json_value.cpp"],
                example_patterns=["tryAsInt / checked conversion", "path-annotated type mismatch errors"],
            ),
            VariationAxis(
                axis_id="path_pointer_resolution",
                name="JSON Path / Pointer Navigation & Mutation",
                description="RFC 6901 JSON Pointer or Json::Path resolution, existence checks, or merge/patch helpers.",
                target_modules=["include/json/value.h", "src/lib_json/json_value.cpp"],
                example_patterns=["resolvePointer", "mergePatch", "hasPath"],
            ),
            VariationAxis(
                axis_id="builder_settings_context",
                name="Builder Settings & Configuration Precedence",
                description="Reader/Writer builder preset profiles, settings validation, or hierarchical defaults.",
                target_modules=["include/json/reader.h", "include/json/writer.h"],
                example_patterns=["strictDefaults preset", "builder settings validation"],
            ),
            VariationAxis(
                axis_id="writer_formatting_contract",
                name="StreamWriter & Styled Formatting Output Contract",
                description="New indentation, key sorting, canonical JSON, or float formatting options on StreamWriterBuilder.",
                target_modules=["include/json/writer.h", "src/lib_json/json_writer.cpp"],
                example_patterns=["sortKeys formatting", "compact / canonical writer option", "escape policy"],
            ),
        ]

    def source_roots(self) -> list[str]:
        return ["include/json", "src/lib_json"]

    def test_roots(self) -> list[str]:
        return ["src/test_lib_json"]

    def parse_modules(self, repo_path: Path) -> list[ModuleInfo]:
        modules: list[ModuleInfo] = []
        for root_rel in self.source_roots():
            root = repo_path / root_rel
            if not root.is_dir():
                continue
            for cpp_file in sorted(list(root.glob("*.h")) + list(root.glob("*.cpp"))):
                rel = cpp_file.relative_to(repo_path).as_posix()
                text = cpp_file.read_text(encoding="utf-8", errors="ignore")
                symbols: list[PublicSymbol] = []
                for m in re.finditer(r"\b(?:class|struct)\s+(?:JSON_API\s+)?([A-Za-z0-9_]+)", text):
                    symbols.append(
                        PublicSymbol(name=m.group(1), kind="class", module_path=rel, signature=m.group(0))
                    )
                modules.append(
                    ModuleInfo(path=rel, line_count=len(text.splitlines()), public_symbols=symbols)
                )
        return modules

    def find_extension_seams(
        self, repo_path: Path, modules: list[ModuleInfo]
    ) -> list[ExtensionSeam]:
        return [
            ExtensionSeam(
                module_path="src/lib_json/json_reader.cpp",
                symbol="OurReader / CharReaderBuilder",
                seam_type="parser_settings_and_validation",
                rationale="Central JSON tokenization, settings map, and parse error diagnostics.",
            ),
            ExtensionSeam(
                module_path="src/lib_json/json_writer.cpp",
                symbol="BuiltStyledStreamWriter / StreamWriterBuilder",
                seam_type="writer_formatting",
                rationale="Configurable JSON serialization and formatting rules.",
            ),
        ]

    def discover_pass_to_pass_candidates(
        self, repo_path: Path, limit: int = 80
    ) -> list[str]:
        candidates: list[str] = []
        test_main = repo_path / "src" / "test_lib_json" / "main.cpp"
        if test_main.is_file():
            text = test_main.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"JSONTEST_FIXTURE\w*\(\s*([A-Za-z0-9_]+)\s*,\s*([A-Za-z0-9_]+)", text):
                candidates.append(f"{m.group(1)}/{m.group(2)}")
                if len(candidates) >= limit:
                    break
        return candidates or ["jsoncpp_test"]

    def baseline_test_command(self) -> list[str]:
        return ["ctest", "--test-dir", "build", "--output-on-failure"]

    def setup_local_env(self, repo_path: Path, python_bin: str) -> None:
        subprocess.run(
            ["cmake", "-B", "build", "-DCMAKE_BUILD_TYPE=Release", "-DJSONCPP_WITH_TESTS=ON"],
            cwd=repo_path,
            check=False,
        )
        subprocess.run(["cmake", "--build", "build", "-j4"], cwd=repo_path, check=False)

    def run_test_nodes(
        self,
        repo_path: Path,
        node_ids: list[str],
        python_bin: str,
        extra_test_files: dict[str, str] | None = None,
        timeout_sec: int = 180,
    ) -> tuple[int, int, str]:
        created_paths: list[Path] = []
        try:
            if extra_test_files:
                for rel_path, content in extra_test_files.items():
                    target = repo_path / rel_path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
                    created_paths.append(target)

            build_proc = subprocess.run(
                ["cmake", "--build", "build", "-j4"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            if build_proc.returncode != 0:
                return 0, len(node_ids), build_proc.stdout + "\n" + build_proc.stderr

            passed = 0
            logs: list[str] = []
            for node_id in node_ids:
                proc = subprocess.run(
                    ["ctest", "--test-dir", "build", "-R", node_id, "--output-on-failure"],
                    cwd=repo_path,
                    env=os.environ.copy(),
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec,
                )
                logs.append(proc.stdout + "\n" + proc.stderr)
                if proc.returncode == 0:
                    passed += 1
            return passed, len(node_ids), "\n".join(logs)
        finally:
            for p in created_paths:
                if p.exists():
                    p.unlink()

    def feature_test_path_hint(self, slug: str) -> str:
        safe = slug.replace("-", "_")
        return f"src/test_lib_json/test_feature_{safe}.cpp"

    def render_dockerfile(self, base_commit: str) -> str:
        return f"""FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git=1:2.* \\
    ca-certificates \\
    cmake \\
    g++ \\
    make \\
    python3 \\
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

RUN cmake -B build -DCMAKE_BUILD_TYPE=Release -DJSONCPP_WITH_TESTS=ON \\
 && cmake --build build -j"$(nproc)"
"""

    def render_solve_sh(self) -> str:
        return """#!/usr/bin/env bash
set -euo pipefail

cd /app
git apply --check /solution/patch.diff
git apply /solution/patch.diff
cmake --build build -j"$(nproc)"
echo "Applied reference patch and rebuilt jsoncpp successfully."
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

PATCH_FILE="/logs/artifacts/tmp/harbor_collect/agent_changes.patch"
if [ ! -f "$PATCH_FILE" ] && [ -f "/tmp/harbor_collect/agent_changes.patch" ]; then
  PATCH_FILE="/tmp/harbor_collect/agent_changes.patch"
fi
if [ -f "$PATCH_FILE" ] && [ -s "$PATCH_FILE" ] && [ -z "$(git -C /app status --porcelain)" ]; then
  git -C /app apply --binary "$PATCH_FILE" || {{
    write_reward "0.0"
    exit 0
  }}
fi

mkdir -p "$(dirname "/app/{feature_test_relpath}")"
cp "/tests/{feature_filename}" "/app/{feature_test_relpath}"

cmake --build build -j"$(nproc)" || {{
  write_reward "0.0"
  exit 0
}}

python3 - <<'PY'
import json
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

def run_test(node_id: str) -> int:
    return subprocess.run(
        ["ctest", "--test-dir", "build", "-R", node_id, "--output-on-failure"],
        cwd="/app",
    ).returncode

try:
    for reg_id in reg_tests:
        if run_test(reg_id) != 0:
            write_reward(0.0)
            sys.exit(0)

    total = len(feat_tests)
    if total == 0:
        write_reward(0.0)
        sys.exit(0)

    passed = sum(1 for feat_id in feat_tests if run_test(feat_id) == 0)
    write_reward(1.0 if passed == total else passed / total)
except Exception as exc:
    print(f"Verifier exception: {{exc}}", file=sys.stderr)
    write_reward(0.0)
PY
"""
