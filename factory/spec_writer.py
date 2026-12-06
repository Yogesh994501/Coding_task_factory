"""Stage 3: Contract & Spec Writer — produces strict spec and clean, leakage-free instruction.md."""

from __future__ import annotations

import re
from pathlib import Path

from factory.llm import StructuredLLMClient
from factory.schemas import (
    FeatureContractSpec,
    FeatureProposal,
    RepoIndex,
    TaskSpec,
)

_FORBIDDEN_INSTRUCTION_TERMS = (
    "reward.txt",
    "reward.json",
    "fail_to_pass",
    "pass_to_pass",
    "patch.diff",
    "solve.sh",
    "test.sh",
    "/logs/verifier",
    "harbor",
    "oracle",
)


def validate_instruction_cleanliness(instruction_md: str) -> list[str]:
    """Ensure instruction.md never mentions grader/reward internals or solution hints."""
    issues: list[str] = []
    lower = instruction_md.lower()
    for term in _FORBIDDEN_INSTRUCTION_TERMS:
        if term in lower:
            issues.append(f"Forbidden grader/harness term {term!r} found in instruction.md")
    if len(instruction_md.strip()) < 250:
        issues.append("instruction.md is too brief (<250 chars) to be self-contained")
    return issues


class SpecWriter:
    """Transforms a FeatureProposal + RepoIndex into a rigorous contract and instruction.md."""

    def __init__(self, llm: StructuredLLMClient):
        self.llm = llm

    def write_spec(self, repo_index: RepoIndex, proposal: FeatureProposal) -> TaskSpec:
        repo_path = Path(repo_index.local_repo_path)
        context_snippets: list[str] = []
        for rel in proposal.target_files[:3]:
            file_path = repo_path / rel
            if file_path.is_file():
                lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                excerpt = "\n".join(lines[:220])
                context_snippets.append(f"### {rel} (first {min(len(lines), 220)} lines)\n{excerpt}")

        system_prompt = (
            f"You are writing a crystal-clear, production-grade feature specification for {repo_index.repo_slug}.\n"
            "CRITICAL RULES FOR `instruction_markdown`:\n"
            "1. `instruction_markdown` is the ONLY document visible to the evaluated coding agent.\n"
            "2. Specify exact public APIs, function/class/parameter names, signatures, types, defaults, CLI flags, "
            "edge cases, and exact exception/error behavior.\n"
            "3. Describe WHAT to build, NEVER HOW to implement it internally (no line numbers, no internal helper names, "
            "no implementation walkthrough, no code solution).\n"
            "4. NEVER mention tests, test file names, assertions, grader, reward, Harbor, patch.diff, or solve.sh.\n"
            "5. State clearly that backward compatibility with existing behavior must be preserved.\n"
            "6. Keep the feature scope crisp and focused (1-2 public APIs, ~50-150 lines of implementation scope).\n"
            "7. Eliminate all API ambiguities: explicitly specify exact parameter/flag formats (e.g., whether "
            "both `'--opt'` flag strings and `'opt'` parameter names are accepted), exact exception types "
            "(e.g., `ValueError` at construction/registration vs `click.UsageError`/`click.BadParameter` at parse time), "
            "and exact return/output formats."
        )

        user_prompt = (
            f"Repository: {repo_index.repo_slug} ({repo_index.language.value}) @ {repo_index.base_tag}\n"
            f"Feature Proposal:\n{proposal.model_dump_json(indent=2)}\n\n"
            f"Relevant Public Interface Context:\n\n" + "\n\n".join(context_snippets)
        )

        contract = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=FeatureContractSpec,
            temperature=0.15,
            max_tokens=6000,
        )

        issues = validate_instruction_cleanliness(contract.instruction_markdown)
        if issues:
            # Strip or re-generate cleanly once
            repair_prompt = (
                f"Your previous instruction_markdown had cleanliness violations: {issues}.\n"
                "Rewrite ONLY the FeatureContractSpec with a completely clean, self-contained "
                "instruction_markdown (no mention of grader, tests, reward, Harbor, patch, or implementation hints)."
            )
            contract = self.llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt + "\n\n" + repair_prompt,
                response_model=FeatureContractSpec,
                temperature=0.1,
                max_tokens=6000,
            )
            remaining = validate_instruction_cleanliness(contract.instruction_markdown)
            if remaining:
                raise RuntimeError(f"instruction.md failed cleanliness check: {remaining}")

        # Ensure slug/axis match proposal
        contract.slug = proposal.slug
        contract.axis_id = proposal.axis_id
        contract.axis_name = proposal.axis_name
        contract.difficulty = proposal.difficulty

        return TaskSpec(repo=repo_index, proposal=proposal, contract=contract)
