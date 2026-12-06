"""Repository adapter registry and base interfaces."""

from factory.adapters.base import RepoAdapter
from factory.adapters.registry import get_adapter, list_adapters

__all__ = ["RepoAdapter", "get_adapter", "list_adapters"]
