"""Stage 4a: Reference Solution Generator — creates verified patch.diff via AST-scoped edits."""

from __future__ import annotations

import ast
import difflib
import subprocess
import tempfile
import textwrap
from pathlib import Path

from pydantic import BaseModel, Field

from factory.config import FactorySettings
from factory.llm import StructuredLLMClient
from factory.schemas import FileChange, GeneratedSolution, TaskSpec


class SymbolSnippetEdit(BaseModel):
    """Surgical search-and-replace scoped inside one existing Python symbol (class/function/method)."""

    path: str
    symbol: str = Field(..., description="Target symbol, e.g. 'Option.__init__' or 'Command.parse_args'")
    search: str = Field(..., min_length=1, description="Exact 1-8 line snippet inside that symbol.")
    replace: str = Field(..., description="Replacement snippet preserving exact indentation.")


class SymbolReplacement(BaseModel):
    """Replace an entire small Python function or method located by AST."""

    path: str
    symbol: str = Field(..., description="Exact symbol name, e.g. 'DurationParamType' or 'Command.format_usage'")
    code: str = Field(..., description="Complete replacement definition for this symbol (valid Python).")


class ClassMethodAddition(BaseModel):
    """Append a new method or attribute block inside an existing Python class."""

    path: str
    class_name: str = Field(..., description="Existing top-level class name, e.g. 'Command' or 'Group'")
    code: str = Field(..., description="New method(s) to append at the end of the class.")


class ModuleAppend(BaseModel):
    """Add import lines and/or top-level classes/functions to an existing Python file."""

    path: str
    add_imports: list[str] = Field(default_factory=list)
    append_code: str = ""


class CreatedFile(BaseModel):
    """A brand-new file created by the solution."""

    path: str
    content: str


class PatchPlan(BaseModel):
    """AST-scoped patch plan that preserves existing code safely."""

    summary: str
    created_files: list[CreatedFile] = Field(default_factory=list)
    module_additions: list[ModuleAppend] = Field(default_factory=list)
    class_additions: list[ClassMethodAddition] = Field(default_factory=list)
    snippet_edits: list[SymbolSnippetEdit] = Field(default_factory=list)
    symbol_replacements: list[SymbolReplacement] = Field(default_factory=list)


def _read_relevant_sources(
    repo_path: Path, target_files: list[str], keywords: list[str] | None = None
) -> str:
    """Read target files cleanly; for large Python files, include COMPLETE key methods (never truncated)."""
    blocks: list[str] = []
    kw_lower = {k.lower() for k in (keywords or []) if len(k) >= 3}
    core_methods = {
        "__init__",
        "parse_args",
        "invoke",
        "resolve_command",
        "get_command",
        "list_commands",
        "format_help",
        "format_help_text",
        "format_options",
        "format_usage",
        "format_epilog",
        "get_help",
        "get_help_record",
        "lookup_default",
        "process_value",
        "type_cast_value",
        "handle_parse_result",
        "resolve_envvar_value",
        "shell_complete",
        "make_context",
        "convert",
    }

    for rel in target_files:
        p = repo_path / rel
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        lines = text.splitlines()
        if len(lines) <= 500:
            blocks.append(f"=== FILE: {rel} ({len(lines)} lines) ===\n{text}")
            continue

        selected_ranges: list[tuple[int, int, str]] = [
            (1, min(60, len(lines)), "module imports")
        ]
        symbol_directory: list[str] = []
        if rel.endswith(".py"):
            try:
                tree = ast.parse(text)
                for node in tree.body:
                    if isinstance(node, ast.ClassDef):
                        start = node.lineno
                        end = getattr(node, "end_lineno", start + 40)
                        methods = [
                            item.name
                            for item in node.body
                            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                        ]
                        symbol_directory.append(f"#   class {node.name}: {', '.join(methods)}")
                        if (end - start) <= 120:
                            selected_ranges.append((start, end, f"class {node.name}"))
                            continue
                        selected_ranges.append((start, min(end, start + 20), f"class {node.name} header"))
                        cls_budget = 0
                        for item in node.body:
                            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                m_start = item.lineno
                                m_end = getattr(item, "end_lineno", m_start + 30)
                                m_l = item.name.lower()
                                if (
                                    m_l in core_methods
                                    or any(k in m_l or m_l in k for k in kw_lower)
                                ):
                                    if cls_budget < 320 or item.name == "__init__":
                                        selected_ranges.append((m_start, m_end, f"{node.name}.{item.name}"))
                                        cls_budget += (m_end - m_start + 1)
                    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        start = node.lineno
                        end = getattr(node, "end_lineno", start + 40)
                        symbol_directory.append(f"#   def {node.name}")
                        name_l = node.name.lower()
                        if any(k in name_l or name_l in k for k in kw_lower) or len(selected_ranges) < 4:
                            selected_ranges.append((start, end, node.name))
            except SyntaxError:
                pass

        parts: list[str] = []
        if symbol_directory:
            parts.append("# === EXACT AVAILABLE SYMBOLS (do not invent other symbol names) ===\n" + "\n".join(symbol_directory))
        seen_lines: set[int] = set()
        prev_end = 0
        for s, e, label in selected_ranges:
            if prev_end and s > prev_end + 1:
                parts.append(f"# ... [{s - prev_end - 1} lines omitted] ...")
            chunk = []
            for ln in range(s, min(e, len(lines)) + 1):
                if ln not in seen_lines:
                    seen_lines.add(ln)
                    chunk.append(lines[ln - 1])
            if chunk:
                parts.append(f"# --- {label} (lines {s}-{min(e, len(lines))}) ---\n" + "\n".join(chunk))
                prev_end = max(prev_end, min(e, len(lines)))
            if len(seen_lines) >= 2200:
                break
        blocks.append(f"=== FILE: {rel} ({len(lines)} lines; AST excerpts) ===\n" + "\n\n".join(parts))

    return "\n\n".join(blocks)


def _find_python_symbol(tree: ast.Module, symbol: str) -> tuple[int, int, int] | None:
    """Return (start_lineno, end_lineno, col_offset) for 'Name' or 'Class.method'."""
    if "." in symbol:
        cls_name, method_name = symbol.split(".", 1)
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == cls_name:
                for item in node.body:
                    if (
                        isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and item.name == method_name
                    ):
                        start = (
                            min(d.lineno for d in item.decorator_list)
                            if item.decorator_list
                            else item.lineno
                        )
                        return start, getattr(item, "end_lineno", item.lineno), item.col_offset
    else:
        for node in tree.body:
            if (
                isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == symbol
            ):
                dec = getattr(node, "decorator_list", [])
                start = min(d.lineno for d in dec) if dec else node.lineno
                return start, getattr(node, "end_lineno", node.lineno), node.col_offset
    return None


def _reindent_to(code: str, col_offset: int) -> list[str]:
    dedented = textwrap.dedent(code.replace("\r\n", "\n")).strip("\n")
    if not dedented:
        return []
    prefix = " " * col_offset
    return [(prefix + ln if ln.strip() else "") for ln in dedented.splitlines()]


def _replace_snippet_in_block(block_lines: list[str], search: str, replace: str) -> list[str] | None:
    """Replace search inside block_lines with exact, stripped, or whitespace-normalized matching."""
    block_text = "\n".join(block_lines)
    s_norm = search.replace("\r\n", "\n").strip("\n")
    r_norm = replace.replace("\r\n", "\n").strip("\n")
    if s_norm in block_text:
        return block_text.replace(s_norm, r_norm, 1).splitlines()

    # Try indentation-adjusted search if LLM dedented the snippet
    s_lines = s_norm.splitlines()
    if not s_lines:
        return None
    for idx in range(len(block_lines) - len(s_lines) + 1):
        window = block_lines[idx : idx + len(s_lines)]
        if [w.strip() for w in window] == [s.strip() for s in s_lines]:
            # Preserve indent of first matching line if replace was dedented
            base_indent = len(window[0]) - len(window[0].lstrip())
            s_indent = len(s_lines[0]) - len(s_lines[0].lstrip())
            rep_lines = r_norm.splitlines()
            if s_indent == 0 and base_indent > 0:
                rep_lines = [(" " * base_indent + ln if ln.strip() else "") for ln in rep_lines]
            return block_lines[:idx] + rep_lines + block_lines[idx + len(s_lines) :]

    # Try matching non-empty stripped lines sequentially (tolerates blank-line count differences)
    non_empty_s = [s.strip() for s in s_lines if s.strip()]
    if non_empty_s:
        block_non_empty = [(i, ln.strip()) for i, ln in enumerate(block_lines) if ln.strip()]
        for bi in range(len(block_non_empty) - len(non_empty_s) + 1):
            if [t for _, t in block_non_empty[bi : bi + len(non_empty_s)]] == non_empty_s:
                start_i = block_non_empty[bi][0]
                end_i = block_non_empty[bi + len(non_empty_s) - 1][0] + 1
                base_indent = len(block_lines[start_i]) - len(block_lines[start_i].lstrip())
                s_indent = len(s_lines[0]) - len(s_lines[0].lstrip())
                rep_lines = r_norm.splitlines()
                if s_indent == 0 and base_indent > 0:
                    rep_lines = [(" " * base_indent + ln if ln.strip() else "") for ln in rep_lines]
                return block_lines[:start_i] + rep_lines + block_lines[end_i:]

    # High-confidence difflib window match
    best_idx = None
    best_ratio = 0.0
    s_joined = "\n".join(s.strip() for s in s_lines)
    for idx in range(len(block_lines) - len(s_lines) + 1):
        w_joined = "\n".join(w.strip() for w in block_lines[idx : idx + len(s_lines)])
        ratio = difflib.SequenceMatcher(None, s_joined, w_joined).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_idx = idx
    if best_idx is not None and best_ratio >= 0.85:
        rep_lines = r_norm.splitlines()
        return block_lines[:best_idx] + rep_lines + block_lines[best_idx + len(s_lines) :]
    return None


def _extract_python_signatures(text: str) -> dict[str, list[str]]:
    """Collect parameter name lists for all top-level functions and class methods."""
    sigs: dict[str, list[str]] = {}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return sigs

    def _params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
        names = [a.arg for a in fn.args.posonlyargs] + [a.arg for a in fn.args.args]
        names.extend(a.arg for a in fn.args.kwonlyargs)
        return names

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sigs[node.name] = _params(node)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    sigs[f"{node.name}.{item.name}"] = _params(item)
    return sigs


def _check_signature_compatibility(base_text: str, modified_text: str, rel_path: str) -> None:
    """Verify patched Python functions/methods do not drop pre-existing baseline parameters."""
    old_sigs = _extract_python_signatures(base_text)
    new_sigs = _extract_python_signatures(modified_text)
    for sym, old_params in old_sigs.items():
        if sym not in new_sigs:
            continue
        new_set = set(new_sigs[sym])
        missing = [p for p in old_params if p not in new_set]
        if missing:
            raise ValueError(
                f"Signature regression in {rel_path}::{sym}: dropped baseline parameters {missing}"
            )


def _apply_ast_patch_plan(base_repo_path: Path, plan: PatchPlan) -> list[FileChange]:
    """Apply AST-targeted (Python) or structural snippet (TS/C++) edits cleanly."""
    file_texts: dict[str, str] = {}
    base_texts: dict[str, str] = {}

    def get_text(rel: str) -> str:
        rel_norm = rel.lstrip("/").replace("\\", "/")
        if rel_norm not in file_texts:
            p = base_repo_path / rel_norm
            if not p.is_file():
                raise FileNotFoundError(f"Missing target file {rel_norm!r}")
            raw = p.read_text(encoding="utf-8").replace("\r\n", "\n")
            file_texts[rel_norm] = raw
            base_texts[rel_norm] = raw
        return file_texts[rel_norm]

    # 1. Module-level imports & top-level additions FIRST (so symbols are available)
    for madd in plan.module_additions:
        rel = madd.path.lstrip("/").replace("\\", "/")
        text = get_text(rel)
        lines = text.splitlines()
        if madd.add_imports:
            clean_imports = [
                imp.strip() for imp in madd.add_imports if imp.strip() and imp.strip() not in text
            ]
            if clean_imports:
                insert_at = 0
                if rel.endswith(".py"):
                    tree = ast.parse(text)
                    for node in tree.body:
                        if isinstance(node, (ast.Import, ast.ImportFrom)):
                            insert_at = getattr(node, "end_lineno", node.lineno)
                        elif isinstance(node, ast.Expr) and insert_at == 0:
                            insert_at = getattr(node, "end_lineno", node.lineno)
                else:
                    for idx, ln in enumerate(lines):
                        stripped = ln.strip()
                        if stripped.startswith(("import ", "#include ")):
                            insert_at = idx + 1
                lines[insert_at:insert_at] = clean_imports
        if madd.append_code.strip():
            indent_code = _reindent_to(madd.append_code, 0) if rel.endswith(".py") else madd.append_code.replace("\r\n", "\n").splitlines()
            lines.extend(["", *indent_code])
        file_texts[rel] = "\n".join(lines) + "\n"

    # 2. Class method additions (before snippet_edits so repair edits to new methods also resolve)
    replaced_symbols: set[tuple[str, str]] = set()
    for cadd in plan.class_additions:
        rel = cadd.path.lstrip("/").replace("\\", "/")
        text = get_text(rel)
        tree = ast.parse(text)
        loc = _find_python_symbol(tree, cadd.class_name)
        if loc is None:
            raise ValueError(f"Class {cadd.class_name!r} not found in {rel!r}")

        dedented = textwrap.dedent(cadd.code.replace("\r\n", "\n")).strip("\n")
        try:
            sub_tree = ast.parse(dedented)
        except SyntaxError:
            sub_tree = None

        if sub_tree and all(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in sub_tree.body):
            sub_lines = dedented.splitlines()
            for node in sub_tree.body:
                sym_key = f"{cadd.class_name}.{node.name}"
                if (rel, sym_key) in replaced_symbols:
                    continue
                dec = getattr(node, "decorator_list", [])
                n_start = min(d.lineno for d in dec) if dec else node.lineno
                n_end = getattr(node, "end_lineno", node.lineno)
                node_code = "\n".join(sub_lines[n_start - 1 : n_end])
                text = get_text(rel)
                tree = ast.parse(text)
                existing_loc = _find_python_symbol(tree, sym_key)
                lines = text.splitlines()
                if existing_loc is not None:
                    s_ln, e_ln, col_off = existing_loc
                    lines[s_ln - 1 : e_ln] = _reindent_to(node_code, col_off)
                else:
                    cls_loc = _find_python_symbol(tree, cadd.class_name)
                    assert cls_loc is not None
                    _cs, c_end, c_col = cls_loc
                    lines[c_end:c_end] = [""] + _reindent_to(node_code, c_col + 4)
                file_texts[rel] = "\n".join(lines) + "\n"
                replaced_symbols.add((rel, sym_key))
        else:
            _start_ln, end_ln, cls_col = loc
            lines = text.splitlines()
            lines[end_ln:end_ln] = [""] + _reindent_to(cadd.code, cls_col + 4)
            file_texts[rel] = "\n".join(lines) + "\n"

    # 3. Surgical snippet edits inside existing (or newly added) symbols
    for snip_idx, snip in enumerate(plan.snippet_edits, start=1):
        rel = snip.path.lstrip("/").replace("\\", "/")
        text = get_text(rel)
        if rel.endswith(".py"):
            tree = ast.parse(text)
            loc = _find_python_symbol(tree, snip.symbol)
        else:
            loc = None
        if loc is None:
            lines = text.splitlines()
            updated_file = _replace_snippet_in_block(lines, snip.search, snip.replace)
            if updated_file is None:
                raise ValueError(
                    f"Symbol/snippet {snip.symbol!r} not found in {rel!r}."
                )
            candidate_text = "\n".join(updated_file) + "\n"
        else:
            start_ln, end_ln, _col = loc
            lines = text.splitlines()
            sym_lines = lines[start_ln - 1 : end_ln]
            updated_sym = _replace_snippet_in_block(sym_lines, snip.search, snip.replace)
            if updated_sym is not None:
                lines[start_ln - 1 : end_ln] = updated_sym
            else:
                updated_file = _replace_snippet_in_block(lines, snip.search, snip.replace)
                if updated_file is None:
                    raise ValueError(
                        f"Snippet search failed inside {snip.symbol!r} in {rel!r}: {snip.search[:100]!r}"
                    )
                lines = updated_file
            candidate_text = "\n".join(lines) + "\n"
        if rel.endswith(".py"):
            try:
                ast.parse(candidate_text)
            except SyntaxError as exc:
                c_lines = candidate_text.splitlines()
                ctx = "\n".join(
                    f"{i+1}: {c_lines[i]}"
                    for i in range(max(0, (exc.lineno or 1) - 4), min(len(c_lines), (exc.lineno or 1) + 3))
                )
                raise SyntaxError(
                    f"snippet_edit #{snip_idx} ({snip.symbol} in {rel}) caused SyntaxError ({exc.msg}):\n{ctx}"
                ) from exc
        file_texts[rel] = candidate_text

    # 4. Full symbol replacements (only when explicitly requested)
    for rep in plan.symbol_replacements:
        rel = rep.path.lstrip("/").replace("\\", "/")
        text = get_text(rel)
        tree = ast.parse(text)
        loc = _find_python_symbol(tree, rep.symbol)
        if loc is not None:
            start_ln, end_ln, col_offset = loc
            lines = text.splitlines()
            lines[start_ln - 1 : end_ln] = _reindent_to(rep.code, col_offset)
            file_texts[rel] = "\n".join(lines) + "\n"
            replaced_symbols.add((rel, rep.symbol))
        elif "." in rep.symbol:
            cls_name, _ = rep.symbol.split(".", 1)
            cls_loc = _find_python_symbol(tree, cls_name)
            if cls_loc is None:
                raise ValueError(f"Symbol {rep.symbol!r} and class {cls_name!r} not found in {rel!r}")
            _s, end_ln, cls_col = cls_loc
            lines = text.splitlines()
            lines[end_ln:end_ln] = [""] + _reindent_to(rep.code, cls_col + 4)
            file_texts[rel] = "\n".join(lines) + "\n"
            replaced_symbols.add((rel, rep.symbol))
        else:
            lines = text.splitlines()
            lines.extend(["", *_reindent_to(rep.code, 0)])
            file_texts[rel] = "\n".join(lines) + "\n"
            replaced_symbols.add((rel, rep.symbol))

    resolved: list[FileChange] = []
    for rel, content in file_texts.items():
        if rel.endswith(".py"):
            try:
                ast.parse(content)
            except SyntaxError as exc:
                raise SyntaxError(f"Modified {rel} has syntax error at line {exc.lineno}: {exc.msg}") from exc
            if rel in base_texts:
                _check_signature_compatibility(base_texts[rel], content, rel)
        resolved.append(FileChange(path=rel, action="modify", content=content))

    for cf in plan.created_files:
        rel = cf.path.lstrip("/").replace("\\", "/")
        content = cf.content.replace("\r\n", "\n")
        if content and not content.endswith("\n"):
            content += "\n"
        if rel.endswith(".py"):
            try:
                ast.parse(content)
            except SyntaxError as exc:
                raise SyntaxError(f"Created {rel} has syntax error at line {exc.lineno}: {exc.msg}") from exc
        resolved.append(FileChange(path=rel, action="create", content=content))

    return resolved


def apply_file_changes_to_contents(
    base_repo_path: Path,
    files: list[FileChange],
) -> list[FileChange]:
    """Compatibility helper resolving FileChange list (used by mutator)."""
    resolved: list[FileChange] = []
    for fc in files:
        rel_path = fc.path.lstrip("/").replace("\\", "/")
        if fc.action == "create" or (fc.content and not fc.hunks):
            content = fc.content.replace("\r\n", "\n")
            if content and not content.endswith("\n"):
                content += "\n"
            resolved.append(FileChange(path=rel_path, action=fc.action, hunks=fc.hunks, content=content))
            continue

        base_file = base_repo_path / rel_path
        text = base_file.read_text(encoding="utf-8").replace("\r\n", "\n")
        for hunk in fc.hunks:
            search = hunk.search.replace("\r\n", "\n")
            replace = hunk.replace.replace("\r\n", "\n")
            if search not in text:
                raise ValueError(f"Hunk mismatch in {rel_path}: {search[:100]!r}")
            text = text.replace(search, replace, 1)
        if text and not text.endswith("\n"):
            text += "\n"
        resolved.append(FileChange(path=rel_path, action="modify", hunks=fc.hunks, content=text))
    return resolved


def compute_git_diff(
    settings: FactorySettings,
    base_repo_path: Path,
    files: list[FileChange],
) -> str:
    """Compute a standard unified git diff for modified/created files in pure Python."""
    chunks: list[str] = []
    for fc in files:
        rel_path = fc.path.lstrip("/").replace("\\", "/")
        base_file = base_repo_path / rel_path
        new_text = fc.content.replace("\r\n", "\n")
        if new_text and not new_text.endswith("\n"):
            new_text += "\n"
        new_lines = new_text.splitlines(keepends=True)

        if base_file.is_file():
            old_text = base_file.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n")
            if old_text and not old_text.endswith("\n"):
                old_text += "\n"
            old_lines = old_text.splitlines(keepends=True)
            udiff = "".join(
                difflib.unified_diff(
                    old_lines,
                    new_lines,
                    fromfile=f"a/{rel_path}",
                    tofile=f"b/{rel_path}",
                    n=3,
                )
            )
            if udiff:
                chunks.append(f"diff --git a/{rel_path} b/{rel_path}\n{udiff}")
        else:
            udiff = "".join(
                difflib.unified_diff(
                    [],
                    new_lines,
                    fromfile="/dev/null",
                    tofile=f"b/{rel_path}",
                    n=3,
                )
            )
            if udiff:
                chunks.append(f"diff --git a/{rel_path} b/{rel_path}\nnew file mode 100644\n{udiff}")

    diff_text = "\n".join(chunks)
    if not diff_text.strip():
        raise RuntimeError("Generated solution produced an empty git diff.")
    return diff_text


class SolutionGenerator:
    """Generates reference solution patches strictly from repo baseline + spec."""

    def __init__(self, settings: FactorySettings, llm: StructuredLLMClient):
        self.settings = settings
        self.llm = llm

    def _compile_solution(
        self,
        repo_path: Path,
        system_prompt: str,
        user_prompt: str,
    ) -> GeneratedSolution:
        last_err = ""
        prompt = user_prompt
        for attempt in range(3):
            plan = self.llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=prompt,
                response_model=PatchPlan,
                temperature=0.1,
                max_tokens=10000,
            )
            if not (
                plan.created_files
                or plan.module_additions
                or plan.class_additions
                or plan.snippet_edits
                or plan.symbol_replacements
            ):
                last_err = "PatchPlan was completely empty."
                continue
            try:
                resolved_files = _apply_ast_patch_plan(repo_path, plan)
                diff_text = compute_git_diff(self.settings, repo_path, resolved_files)
                return GeneratedSolution(
                    summary=plan.summary,
                    files=resolved_files,
                    patch_diff=diff_text,
                )
            except Exception as exc:
                last_err = str(exc)
                prompt = (
                    f"{user_prompt}\n\n"
                    f"PREVIOUS PATCH COMPILATION ERROR (attempt {attempt + 1}):\n{last_err}\n"
                    "Fix the symbol/snippet/syntax and return a clean PatchPlan."
                )
        raise RuntimeError(f"SolutionGenerator failed to compile patch: {last_err}")

    def generate(self, spec: TaskSpec) -> GeneratedSolution:
        repo_path = Path(spec.repo.local_repo_path)
        targets = list(spec.proposal.target_files)
        init_file = repo_path / "src" / "click" / "__init__.py"
        if init_file.is_file() and "src/click/__init__.py" not in targets:
            targets.append("src/click/__init__.py")
        keywords = [
            *spec.contract.public_apis,
            *spec.proposal.slug.split("-"),
            spec.proposal.axis_id,
        ]
        source_context = _read_relevant_sources(repo_path, targets, keywords=keywords)

        system_prompt = (
            f"You are a core maintainer of {spec.repo.repo_slug} implementing a clean, idiomatic reference solution.\n"
            "STRICT RULES:\n"
            "1. Implement every requirement in the Feature Contract & instruction.md accurately.\n"
            "2. Preserve 100% backward compatibility with all existing APIs and tests.\n"
            "3. Prefer `snippet_edits` (2-6 line surgical search/replace inside an existing method whose source IS shown below) "
            "instead of replacing large existing methods wholesale. NEVER guess or reference omitted methods in `snippet_edits`!\n"
            "4. NEVER use `snippet_edits` to insert a new method — ALWAYS use `class_additions` for new methods, "
            "`module_additions` for new imports/top-level classes, and `created_files` for substantial new modules (>35 lines).\n"
            "5. Verify every runtime symbol reference (e.g. `src/click/parser.py` does NOT define `Option`, `Command`, or `Context`, "
            "and `Option` is defined near the bottom of `core.py` after `Command`). Never leave missing imports or `NameError`s.\n"
            "6. Keep the implementation concise, clean, and syntactically valid Python. Never modify test files."
        )

        user_prompt = (
            f"Feature Contract:\n{spec.contract.model_dump_json(indent=2)}\n\n"
            f"Baseline Source Files:\n{source_context}"
        )
        return self._compile_solution(repo_path, system_prompt, user_prompt)

    def repair(
        self,
        spec: TaskSpec,
        previous_solution: GeneratedSolution,
        failure_log: str,
    ) -> GeneratedSolution:
        """Repair reference solution using failure logs from oracle validation."""
        repo_path = Path(spec.repo.local_repo_path)
        targets = list(spec.proposal.target_files)
        init_file = repo_path / "src" / "click" / "__init__.py"
        if init_file.is_file() and "src/click/__init__.py" not in targets:
            targets.append("src/click/__init__.py")
        keywords = [
            *spec.contract.public_apis,
            *spec.proposal.slug.split("-"),
            spec.proposal.axis_id,
        ]
        source_context = _read_relevant_sources(repo_path, targets, keywords=keywords)
        failure_excerpt = (
            failure_log
            if len(failure_log) <= 3500
            else f"{failure_log[:2000]}\n\n... [middle omitted] ...\n\n{failure_log[-1500:]}"
        )

        system_prompt = (
            f"You are repairing the reference implementation for {spec.repo.repo_slug}.\n"
            "CRITICAL: Your `PatchPlan` is applied from scratch to the CLEAN BASELINE files (NOT on top of `Previous Patch`).\n"
            "Therefore:\n"
            "1. Re-emit the COMPLETE corrected patch against baseline (all `created_files`, `module_additions`, `class_additions`, and `snippet_edits`).\n"
            "2. NEVER target methods added in `Previous Patch` inside `snippet_edits` unless you also emit them in `class_additions`.\n"
            "3. Fix ALL regression and feature failures while preserving 100% backward compatibility."
        )
        user_prompt = (
            f"Feature Contract:\n{spec.contract.model_dump_json(indent=2)}\n\n"
            f"Previous Solution Summary: {previous_solution.summary}\n"
            f"Previous Patch:\n{previous_solution.patch_diff[:3500]}\n\n"
            f"Validation Failure Log:\n{failure_excerpt}\n\n"
            f"Baseline Source Files:\n{source_context}"
        )
        return self._compile_solution(repo_path, system_prompt, user_prompt)
