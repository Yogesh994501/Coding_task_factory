"""Adapter registry resolving repo URLs or slugs to RepoAdapter instances."""

from __future__ import annotations

from factory.adapters.base import RepoAdapter
from factory.adapters.click_adapter import ClickAdapter
from factory.adapters.jsoncpp_adapter import JsonCppAdapter
from factory.adapters.zod_adapter import ZodAdapter

_ADAPTER_CLASSES: dict[str, type[RepoAdapter]] = {
    "pallets/click": ClickAdapter,
    "click": ClickAdapter,
    "https://github.com/pallets/click": ClickAdapter,
    "https://github.com/pallets/click.git": ClickAdapter,
    "colinhacks/zod": ZodAdapter,
    "zod": ZodAdapter,
    "https://github.com/colinhacks/zod": ZodAdapter,
    "https://github.com/colinhacks/zod.git": ZodAdapter,
    "open-source-parsers/jsoncpp": JsonCppAdapter,
    "jsoncpp": JsonCppAdapter,
    "https://github.com/open-source-parsers/jsoncpp": JsonCppAdapter,
    "https://github.com/open-source-parsers/jsoncpp.git": JsonCppAdapter,
}


def get_adapter(repo: str) -> RepoAdapter:
    """Resolve a repository slug or GitHub URL to its configured adapter."""
    normalized = repo.strip().rstrip("/").lower()
    cls = _ADAPTER_CLASSES.get(normalized)
    if cls is None:
        supported = sorted({a.repo_slug for a in _ADAPTER_CLASSES.values()})
        raise ValueError(
            f"Unsupported repository {repo!r}. Supported repositories: {', '.join(supported)}"
        )
    return cls()


def list_adapters() -> list[dict[str, str]]:
    """Return metadata about all registered adapters."""
    seen: set[str] = set()
    items: list[dict[str, str]] = []
    for cls in _ADAPTER_CLASSES.values():
        if cls.repo_slug in seen:
            continue
        seen.add(cls.repo_slug)
        inst = cls()
        items.append(
            {
                "repo_slug": inst.repo_slug,
                "repo_url": inst.repo_url,
                "language": inst.language.value,
                "license": inst.license_name,
            }
        )
    return items
