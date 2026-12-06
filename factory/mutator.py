"""Stage 6b: Mutation Testing Gate — generates 2-3 deliberately broken mutants and checks test sensitivity."""

from __future__ import annotations

import ast
import copy
import re
from pathlib import Path

from factory.config import FactorySettings
from factory.llm import StructuredLLMClient
from factory.schemas import FileChange, GeneratedSolution, MutantSpec, RepoLanguage, TaskSpec
from factory.solution_gen import apply_file_changes_to_contents, compute_git_diff
from pydantic import BaseModel, Field


class MutantBatch(BaseModel):
    mutants: list[MutantSpec] = Field(..., min_length=2, max_length=3)


def _generate_python_ast_mutants(
    settings: FactorySettings,
    base_repo_path: Path,
    solution: GeneratedSolution,
) -> list[MutantSpec]:
    """Deterministically mutate Python files modified in solution compared to baseline."""
    mutants: list[MutantSpec] = []

    def _add_mutant(fc: FileChange, mut_type: str, desc: str, line_no: int, new_lines: list[str]) -> bool:
        new_content = "\n".join(new_lines) + "\n"
        try:
            ast.parse(new_content)
        except SyntaxError:
            return False
        mutated_files = [
            FileChange(
                path=other.path,
                action=other.action,
                content=new_content if other.path == fc.path else other.content,
            )
            for other in solution.files
        ]
        try:
            diff_text = compute_git_diff(settings, base_repo_path, mutated_files)
        except Exception:
            return False
        mutants.append(
            MutantSpec(
                mutant_id=f"mutant_{len(mutants) + 1}_{mut_type}",
                mutation_type=mut_type,
                description=f"{desc} at {fc.path}:{line_no}",
                mutated_files=mutated_files,
                patch_diff=diff_text,
            )
        )
        return True

    for fc in solution.files:
        if not fc.path.endswith(".py") or len(mutants) >= 3:
            continue
        base_file = base_repo_path / fc.path
        base_lines = (
            set(base_file.read_text(encoding="utf-8", errors="ignore").splitlines())
            if base_file.is_file()
            else set()
        )
        lines = fc.content.splitlines()
        candidate_indices = [idx for idx, ln in enumerate(lines) if ln not in base_lines]

        # 1. Drop multi-line or single-line validation `raise` statements added in solution
        try:
            tree = ast.parse(fc.content)
        except SyntaxError:
            tree = None
        if tree is not None and len(mutants) < 3:
            cand_set = set(candidate_indices)
            for node in ast.walk(tree):
                if isinstance(node, ast.Raise):
                    s_idx = node.lineno - 1
                    e_idx = (getattr(node, "end_lineno", node.lineno) or node.lineno) - 1
                    if s_idx in cand_set and "MUTANT" not in lines[s_idx]:
                        indent = lines[s_idx][: len(lines[s_idx]) - len(lines[s_idx].lstrip())]
                        new_lines = list(lines[:s_idx]) + [f"{indent}pass  # MUTANT: dropped raise"] + list(lines[e_idx + 1 :])
                        if _add_mutant(
                            fc,
                            "drop_validation_raise",
                            "Replace raised exception with pass to simulate missing error validation",
                            node.lineno,
                            new_lines,
                        ):
                            break

        # 2. Single-line AST-safe semantic mutation operators on newly added lines
        operators: list[tuple[str, str, callable]] = [
            (
                "flip_equality",
                "Invert equality/inequality comparison in added logic",
                lambda ln: ln.replace(" == ", " != ", 1)
                if " == " in ln and not ln.strip().startswith("#")
                else (
                    ln.replace(" != ", " == ", 1)
                    if " != " in ln and not ln.strip().startswith("#")
                    else None
                ),
            ),
            (
                "invert_boolean_or_condition",
                "Flip boolean literal or negate conditional branch",
                lambda ln: ln.replace("True", "False", 1)
                if "True" in ln and "=" in ln and not ln.strip().startswith("#") and not ln.lstrip().startswith("def ")
                else (
                    ln.replace("False", "True", 1)
                    if "False" in ln and "=" in ln and not ln.strip().startswith("#") and not ln.lstrip().startswith("def ")
                    else None
                ),
            ),
            (
                "strip_not_condition",
                "Remove negation in added if-not guard",
                lambda ln: ln.replace("if not ", "if ", 1)
                if ln.lstrip().startswith("if not ")
                else None,
            ),
            (
                "flip_boundary_gt_lt",
                "Alter boundary comparison operator in added branch",
                lambda ln: ln.replace(" > ", " < ", 1)
                if " > " in ln and not ln.strip().startswith("#") and "->" not in ln
                else (
                    ln.replace(" >= ", " > ", 1)
                    if " >= " in ln and not ln.strip().startswith("#")
                    else None
                ),
            ),
        ]

        for mut_type, desc, fn in operators:
            if len(mutants) >= 3:
                break
            for idx in candidate_indices:
                mutated_line = fn(lines[idx])
                if mutated_line is None or mutated_line == lines[idx]:
                    continue
                new_lines = list(lines)
                new_lines[idx] = mutated_line
                if _add_mutant(fc, mut_type, desc, idx + 1, new_lines):
                    break

    return mutants


def _generate_generic_mutants(
    settings: FactorySettings,
    base_repo_path: Path,
    solution: GeneratedSolution,
) -> list[MutantSpec]:
    """Deterministic structural mutators for TypeScript/JavaScript and C/C++ source files."""
    mutants: list[MutantSpec] = []
    supported_exts = (".ts", ".tsx", ".js", ".cpp", ".cc", ".h", ".hpp")
    operators: list[tuple[str, str, callable]] = [
        (
            "flip_equality",
            "Invert strict/value equality check in added logic",
            lambda ln: ln.replace(" === ", " !== ", 1)
            if " === " in ln and not ln.strip().startswith("//")
            else (
                ln.replace(" == ", " != ", 1)
                if " == " in ln and not ln.strip().startswith("//")
                else (
                    ln.replace(" !== ", " === ", 1)
                    if " !== " in ln and not ln.strip().startswith("//")
                    else None
                )
            ),
        ),
        (
            "drop_validation_throw",
            "Neutralize thrown validation error in added guard",
            lambda ln: (
                ln[: len(ln) - len(ln.lstrip())] + "/* MUTANT: dropped throw */"
            )
            if ln.strip().startswith("throw ") and ln.strip().endswith(";")
            else None,
        ),
        (
            "invert_boolean",
            "Invert boolean literal in added configuration/logic",
            lambda ln: ln.replace("true", "false", 1)
            if re.search(r"\btrue\b", ln) and not ln.strip().startswith("//")
            else (
                ln.replace("false", "true", 1)
                if re.search(r"\bfalse\b", ln) and not ln.strip().startswith("//")
                else None
            ),
        ),
        (
            "flip_boundary",
            "Alter relational boundary operator",
            lambda ln: ln.replace(" > ", " < ", 1)
            if " > " in ln and "=>" not in ln and not ln.strip().startswith("//")
            else (
                ln.replace(" >= ", " > ", 1)
                if " >= " in ln and not ln.strip().startswith("//")
                else None
            ),
        ),
    ]

    for fc in solution.files:
        if not fc.path.endswith(supported_exts) or len(mutants) >= 3:
            continue
        base_file = base_repo_path / fc.path
        base_lines = (
            set(base_file.read_text(encoding="utf-8", errors="ignore").splitlines())
            if base_file.is_file()
            else set()
        )
        lines = fc.content.splitlines()
        cand_indices = [idx for idx, ln in enumerate(lines) if ln not in base_lines]

        for mut_type, desc, fn in operators:
            if len(mutants) >= 3:
                break
            for idx in cand_indices:
                mutated_line = fn(lines[idx])
                if mutated_line is None or mutated_line == lines[idx]:
                    continue
                new_lines = list(lines)
                new_lines[idx] = mutated_line
                new_content = "\n".join(new_lines) + "\n"
                mutated_files = [
                    FileChange(
                        path=other.path,
                        action=other.action,
                        content=new_content if other.path == fc.path else other.content,
                    )
                    for other in solution.files
                ]
                try:
                    diff_text = compute_git_diff(settings, base_repo_path, mutated_files)
                except Exception:
                    continue
                mutants.append(
                    MutantSpec(
                        mutant_id=f"mutant_{len(mutants) + 1}_{mut_type}",
                        mutation_type=mut_type,
                        description=f"{desc} at {fc.path}:{idx + 1}",
                        mutated_files=mutated_files,
                        patch_diff=diff_text,
                    )
                )
                break

    return mutants


def re_raise_match(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("raise ") and not stripped.startswith("raise RuntimeError(\"MUTANT")


class MutationGenerator:
    """Produces 2-3 deliberately broken mutants of solution/patch.diff."""

    def __init__(self, settings: FactorySettings, llm: StructuredLLMClient | None = None):
        self.settings = settings
        self.llm = llm

    def generate_mutants(
        self,
        spec: TaskSpec,
        solution: GeneratedSolution,
        count: int = 3,
    ) -> list[MutantSpec]:
        repo_path = Path(spec.repo.local_repo_path)
        mutants: list[MutantSpec] = []

        if spec.repo.language == RepoLanguage.PYTHON:
            mutants = _generate_python_ast_mutants(self.settings, repo_path, solution)
        else:
            mutants = _generate_generic_mutants(self.settings, repo_path, solution)

        if len(mutants) < 2 and self.llm is not None:
            needed = count - len(mutants)
            system_prompt = (
                "You are generating deliberately broken code mutants to test whether a feature test suite "
                "catches subtle implementation bugs (mutation testing).\n"
                "For each mutant, introduce ONE realistic subtle defect in the solution's new behavior "
                "(e.g., omit a validation check, flip an edge-case boundary, break default precedence, "
                "or return the wrong error/value), returning COMPLETE modified file contents."
            )
            user_prompt = (
                f"Feature: {spec.contract.title}\n"
                f"Reference Patch:\n{solution.patch_diff[:6000]}\n\n"
                f"Generate {max(2, needed)} distinct syntactically valid broken mutants."
            )
            batch = self.llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=MutantBatch,
                temperature=0.25,
                max_tokens=12000,
            )
            for idx, m in enumerate(batch.mutants):
                if len(mutants) >= count:
                    break
                try:
                    resolved = apply_file_changes_to_contents(repo_path, m.mutated_files)
                    diff_text = compute_git_diff(self.settings, repo_path, resolved)
                    m.mutated_files = resolved
                    m.patch_diff = diff_text
                    m.mutant_id = f"mutant_{len(mutants) + 1}_{m.mutation_type}"
                    mutants.append(m)
                except Exception:
                    continue

        return mutants[:count]
