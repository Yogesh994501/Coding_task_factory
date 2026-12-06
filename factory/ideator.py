"""Stage 2: Feature Ideator & Behavioral Diversity Gate."""

from __future__ import annotations

import re
from pathlib import Path

from factory.adapters.base import RepoAdapter
from factory.llm import StructuredLLMClient
from factory.schemas import (
    CandidateProposalBatch,
    DiversityCheckResult,
    FeatureProposal,
    RejectedTaskRecord,
    RepoIndex,
    VariationAxis,
)


def _tokenize(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "into", "when",
        "command", "option", "click", "parameter", "feature", "support", "add",
        "new", "custom", "value", "behavior", "rule", "error", "handling",
    }
    tokens = set(re.findall(r"[a-z][a-z0-9_]{2,}", text.lower()))
    return tokens - stop


def check_proposal_novelty_and_diversity(
    candidate: FeatureProposal,
    accepted: list[FeatureProposal],
    repo_index: RepoIndex,
    enforce_unique_axis: bool = True,
) -> DiversityCheckResult:
    """Reject upstream duplicates, bug fixes, or overly similar feature clones."""
    text_blob = f"{candidate.title} {candidate.summary} {candidate.rationale}".lower()
    bugfix_markers = ("fix bug", "bugfix", "regression fix", "crash fix", "cve-", "exploit")
    if any(marker in text_blob for marker in bugfix_markers):
        return DiversityCheckResult(
            accepted=False,
            axis_unique=True,
            max_similarity_score=1.0,
            reason="Rejected: appears to be a bug-fix or security-exploit task, which is out of scope.",
        )

    # Check if proposed new APIs already exist in the repository's indexed symbols
    repo_path = Path(repo_index.local_repo_path)
    existing_symbol_names = {
        sym.name.lower()
        for mod in repo_index.modules
        for sym in mod.public_symbols
    }
    for api in candidate.new_public_apis:
        leaf = api.split("(")[0].split(".")[-1].strip().lower()
        if leaf and leaf in existing_symbol_names:
            return DiversityCheckResult(
                accepted=False,
                axis_unique=True,
                max_similarity_score=1.0,
                reason=f"Rejected: proposed symbol {leaf!r} already exists upstream in {repo_index.repo_slug}.",
            )

    # Verify target files actually exist in repo
    for tf in candidate.target_files:
        if not (repo_path / tf).exists():
            return DiversityCheckResult(
                accepted=False,
                axis_unique=True,
                max_similarity_score=0.0,
                reason=f"Rejected: target file {tf!r} does not exist in baseline repo.",
            )

    used_axes = {p.axis_id for p in accepted}
    axis_unique = candidate.axis_id not in used_axes
    if enforce_unique_axis and not axis_unique:
        return DiversityCheckResult(
            accepted=False,
            axis_unique=False,
            max_similarity_score=1.0,
            reason=f"Rejected: variation axis {candidate.axis_id!r} already covered.",
            overlapping_with=next(
                (p.slug for p in accepted if p.axis_id == candidate.axis_id), None
            ),
        )

    cand_tokens = _tokenize(
        " ".join(
            [
                candidate.title,
                candidate.summary,
                *candidate.new_public_apis,
                *candidate.behavioral_changes,
            ]
        )
    )
    max_sim = 0.0
    most_similar_slug: str | None = None
    for prev in accepted:
        prev_tokens = _tokenize(
            " ".join(
                [
                    prev.title,
                    prev.summary,
                    *prev.new_public_apis,
                    *prev.behavioral_changes,
                ]
            )
        )
        if not cand_tokens or not prev_tokens:
            continue
        jaccard = len(cand_tokens & prev_tokens) / len(cand_tokens | prev_tokens)
        if jaccard > max_sim:
            max_sim = jaccard
            most_similar_slug = prev.slug

    if max_sim >= 0.42:
        return DiversityCheckResult(
            accepted=False,
            axis_unique=axis_unique,
            max_similarity_score=round(max_sim, 3),
            reason=f"Rejected: high semantic overlap ({max_sim:.2f}) with {most_similar_slug}.",
            overlapping_with=most_similar_slug,
        )

    return DiversityCheckResult(
        accepted=True,
        axis_unique=axis_unique,
        max_similarity_score=round(max_sim, 3),
        reason="Accepted: novel feature on distinct behavioral axis.",
    )


class FeatureIdeator:
    """Proposes substantively distinct feature tasks across the adapter's 5 variation axes."""

    def __init__(self, llm: StructuredLLMClient, adapter: RepoAdapter):
        self.llm = llm
        self.adapter = adapter

    def propose_features(
        self,
        repo_index: RepoIndex,
        count: int,
        rejected_log: list[RejectedTaskRecord],
    ) -> list[FeatureProposal]:
        axes = self.adapter.variation_axes()
        target_axes = axes[:count] if count <= len(axes) else axes

        accepted: list[FeatureProposal] = []
        max_rounds = 3
        for round_idx in range(1, max_rounds + 1):
            remaining_axes = [
                a for a in target_axes if a.axis_id not in {p.axis_id for p in accepted}
            ]
            if not remaining_axes and len(accepted) >= count:
                break
            needed = count - len(accepted)
            if needed <= 0:
                break

            batch = self._request_batch(
                repo_index=repo_index,
                axes=remaining_axes or axes,
                already_accepted=accepted,
                num_to_propose=needed + (1 if round_idx == 1 else 2),
            )

            for cand in batch.proposals:
                if len(accepted) >= count:
                    break
                if any(p.slug == cand.slug for p in accepted):
                    rejected_log.append(
                        RejectedTaskRecord(
                            task_slug=cand.slug,
                            axis_id=cand.axis_id,
                            attempt_number=round_idx,
                            stage="ideator_diversity_gate",
                            reasons=["Duplicate slug in accepted proposals"],
                            repair_action_taken="Skipped duplicate slug",
                        )
                    )
                    continue

                check = check_proposal_novelty_and_diversity(
                    candidate=cand,
                    accepted=accepted,
                    repo_index=repo_index,
                    enforce_unique_axis=(count <= len(axes)),
                )
                if check.accepted:
                    accepted.append(cand)
                else:
                    rejected_log.append(
                        RejectedTaskRecord(
                            task_slug=cand.slug,
                            axis_id=cand.axis_id,
                            attempt_number=round_idx,
                            stage="ideator_diversity_gate",
                            reasons=[check.reason],
                            repair_action_taken="Re-prompting ideator for distinct non-overlapping feature",
                        )
                    )

        if len(accepted) < count:
            raise RuntimeError(
                f"Ideator only accepted {len(accepted)}/{count} diverse features after {max_rounds} rounds."
            )
        return accepted[:count]

    def _request_batch(
        self,
        *,
        repo_index: RepoIndex,
        axes: list[VariationAxis],
        already_accepted: list[FeatureProposal],
        num_to_propose: int,
    ) -> CandidateProposalBatch:
        axes_block = "\n".join(
            f"- axis_id={a.axis_id!r} | name={a.name}\n"
            f"  description: {a.description}\n"
            f"  target_modules: {', '.join(a.target_modules)}\n"
            f"  examples: {', '.join(a.example_patterns)}"
            for a in axes
        )
        symbols_block = "\n".join(repo_index.existing_symbols_summary[:18])
        accepted_block = (
            "\n".join(f"- {p.slug} ({p.axis_id}): {p.title}" for p in already_accepted)
            or "None yet"
        )

        system_prompt = (
            f"You are a senior software architect designing benchmark feature-development tasks "
            f"for the open-source repository {repo_index.repo_slug} ({repo_index.language.value}).\n"
            "STRICT RULES:\n"
            "1. Propose REALISTIC NEW FEATURES or intentional behavior extensions that DO NOT already exist upstream.\n"
            "2. NEVER propose bug fixes, vulnerability exploits, or tasks needing network/credentials.\n"
            "3. Each proposal MUST map to a DIFFERENT axis_id from the provided Variation Axes.\n"
            "4. Keep scope CRISP, SINGLE-FOCUS, and self-contained (1-2 source files touched, ~40-100 lines of new code, "
            "1-2 clean public APIs or parameters). Do NOT combine unrelated subsystems (e.g. don't mix option parsing with help formatting and envvar normalization in one feature).\n"
            "5. Avoid introducing new third-party dependencies."
        )

        user_prompt = (
            f"Repository: {repo_index.repo_slug} @ tag {repo_index.base_tag} ({repo_index.base_commit})\n\n"
            f"Existing Module & Public Symbol Summary:\n{symbols_block}\n\n"
            f"Required Variation Axes to cover:\n{axes_block}\n\n"
            f"Already accepted tasks (do NOT overlap):\n{accepted_block}\n\n"
            f"Propose {num_to_propose} distinct, non-overlapping feature proposals covering the required axes."
        )

        return self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=CandidateProposalBatch,
            temperature=0.35,
            max_tokens=6000,
        )
