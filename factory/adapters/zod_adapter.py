"""Adapter for colinhacks/zod (TypeScript schema-validation library)."""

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


class ZodAdapter(RepoAdapter):
    """Target adapter for https://github.com/colinhacks/zod."""

    repo_slug = "colinhacks/zod"
    repo_url = "https://github.com/colinhacks/zod"
    language = RepoLanguage.TYPESCRIPT
    license_name = "MIT"
    preferred_tag_prefixes = ("v3.", "v4.")

    def variation_axes(self) -> list[VariationAxis]:
        return [
            VariationAxis(
                axis_id="schema_refinement_cross_field",
                name="Schema Refinement & Cross-Field Validation Rules",
                description="New refinement helpers, conditional required/exclusive field rules, or async validation combinators.",
                target_modules=["packages/zod/src/v4/classic/schemas.ts", "src/types.ts"],
                example_patterns=["superRefine helpers", "mutuallyExclusive object keys", "conditional field requirements"],
            ),
            VariationAxis(
                axis_id="coercion_parsing_error_reporting",
                name="Type Coercion, Parsing & Error Map Diagnostics",
                description="Custom coercions, structured issue codes, or contextual error formatting.",
                target_modules=["packages/zod/src/v4/core/errors.ts", "src/ZodError.ts"],
                example_patterns=["strict boolean/date coercion", "issue path formatting", "custom error map rules"],
            ),
            VariationAxis(
                axis_id="union_object_routing",
                name="Union, Discriminated Routing & Schema Composition",
                description="Discriminated union routing enhancements, multi-key discriminators, or schema merge/pick semantics.",
                target_modules=["packages/zod/src/v4/classic/schemas.ts", "src/types.ts"],
                example_patterns=["nested discriminator paths", "fallback union routing", "deepPartial/strict composition"],
            ),
            VariationAxis(
                axis_id="transform_pipe_default_context",
                name="Transform, Pipe & Default Context Resolution",
                description="Parse context propagation, catch/default fallback precedence, or preprocess/pipe semantics.",
                target_modules=["packages/zod/src/v4/core/parse.ts", "src/types.ts"],
                example_patterns=["lazy default factory with context", "pipe error propagation", "context metadata passing"],
            ),
            VariationAxis(
                axis_id="json_schema_introspection_contract",
                name="Schema Introspection, Metadata & JSON Schema Output",
                description="Schema traversal, JSON Schema conversion options, or metadata attachment contracts.",
                target_modules=["packages/zod/src/v4/core/to-json-schema.ts", "src/types.ts"],
                example_patterns=["toJSONSchema dialect options", "schema metadata registry", "format/description export"],
            ),
        ]

    def source_roots(self) -> list[str]:
        return ["packages/zod/src", "src"]

    def test_roots(self) -> list[str]:
        return ["packages/zod/src", "src/__tests__"]

    def parse_modules(self, repo_path: Path) -> list[ModuleInfo]:
        modules: list[ModuleInfo] = []
        ts_files = []
        for root_rel in self.source_roots():
            root = repo_path / root_rel
            if root.is_dir():
                ts_files.extend(
                    p for p in sorted(root.rglob("*.ts")) if ".test." not in p.name
                )
        for ts_file in ts_files[:60]:
            rel = ts_file.relative_to(repo_path).as_posix()
            text = ts_file.read_text(encoding="utf-8", errors="ignore")
            symbols: list[PublicSymbol] = []
            for m in re.finditer(
                r"export\s+(?:async\s+)?(?:function|class|const|type|interface)\s+([A-Za-z0-9_]+)",
                text,
            ):
                symbols.append(
                    PublicSymbol(
                        name=m.group(1),
                        kind="function",
                        module_path=rel,
                        signature=m.group(0),
                    )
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
                module_path=modules[0].path if modules else "src/types.ts",
                symbol="ZodType / parse / safeParse",
                seam_type="schema_validation_pipeline",
                rationale="Core schema parsing, refinement, and error collection seams.",
            )
        ]

    def discover_pass_to_pass_candidates(
        self, repo_path: Path, limit: int = 80
    ) -> list[str]:
        candidates: list[str] = []
        for test_file in sorted(repo_path.rglob("*.test.ts")):
            if "node_modules" in test_file.parts:
                continue
            rel = test_file.relative_to(repo_path).as_posix()
            text = test_file.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"""(?:test|it)\(\s*["']([^"']+)["']""", text):
                candidates.append(f"{rel}::{m.group(1)}")
                if len(candidates) >= limit:
                    return candidates
        return candidates

    def baseline_test_command(self) -> list[str]:
        return ["pnpm", "test", "--", "--run"]

    def setup_local_env(self, repo_path: Path, python_bin: str) -> None:
        subprocess.run(["pnpm", "install"], cwd=repo_path, check=False)
        subprocess.run(["pnpm", "build"], cwd=repo_path, check=False)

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

            passed = 0
            logs: list[str] = []
            for node_id in node_ids:
                file_part, _, test_name = node_id.partition("::")
                cmd = ["npx", "vitest", "run", file_part]
                if test_name:
                    cmd.extend(["-t", test_name])
                proc = subprocess.run(
                    cmd,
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
        return f"src/__tests__/feature_{safe}.test.ts"

    def render_dockerfile(self, base_commit: str) -> str:
        return f"""FROM node:22-slim

ENV CI=true

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git=1:2.* \\
    ca-certificates \\
    python3 \\
 && rm -rf /var/lib/apt/lists/* \\
 && npm install -g pnpm@9.15.4

WORKDIR /app

RUN git init /app \\
 && git -C /app remote add origin {self.repo_url}.git \\
 && git -C /app fetch --depth 1 origin {base_commit} \\
 && git -C /app checkout --detach FETCH_HEAD \\
 && git -C /app tag -l | xargs -r git -C /app tag -d \\
 && git -C /app remote remove origin \\
 && git -C /app config user.email "factory@innodata.local" \\
 && git -C /app config user.name "Task Factory"

RUN pnpm install --frozen-lockfile || pnpm install
RUN pnpm build
"""

    def render_solve_sh(self) -> str:
        return """#!/usr/bin/env bash
set -euo pipefail

cd /app
git apply --check /solution/patch.diff
git apply /solution/patch.diff
pnpm build
echo "Applied reference patch and rebuilt zod successfully."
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
  pnpm build || {{
    write_reward "0.0"
    exit 0
  }}
fi

mkdir -p "$(dirname "/app/{feature_test_relpath}")"
cp "/tests/{feature_filename}" "/app/{feature_test_relpath}"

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

def run_node(node_id: str) -> int:
    file_part, _, test_name = node_id.partition("::")
    cmd = ["npx", "vitest", "run", file_part]
    if test_name:
        cmd.extend(["-t", test_name])
    return subprocess.run(cmd, cwd="/app").returncode

try:
    for reg_id in reg_tests:
        if run_node(reg_id) != 0:
            write_reward(0.0)
            sys.exit(0)

    total = len(feat_tests)
    if total == 0:
        write_reward(0.0)
        sys.exit(0)

    passed = sum(1 for feat_id in feat_tests if run_node(feat_id) == 0)
    write_reward(1.0 if passed == total else passed / total)
except Exception as exc:
    print(f"Verifier exception: {{exc}}", file=sys.stderr)
    write_reward(0.0)
PY
"""
