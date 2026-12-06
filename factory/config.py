"""Configuration and environment resolution for the Coding Task Factory."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field


ProviderName = Literal["nvidia", "openai", "anthropic", "gemini"]

DEFAULT_MODELS: dict[ProviderName, str] = {
    "nvidia": "nvidia/nemotron-3-ultra-550b-a55b",
    "openai": "gpt-4.1",
    "anthropic": "claude-sonnet-4-20250514",
    "gemini": "gemini-2.5-pro",
}

DEFAULT_BASE_URLS: dict[ProviderName, str | None] = {
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "openai": None,
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
}


def find_git_executable() -> str:
    """Locate git executable across PATH and standard Windows install locations."""
    found = shutil.which("git")
    if found:
        return found
    candidates = [
        r"C:\Users\yy003\AppData\Local\Programs\Git\cmd\git.exe",
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    return "git"


def find_harbor_executable() -> str:
    """Locate harbor CLI executable."""
    found = shutil.which("harbor")
    if found:
        return found
    py_scripts = Path(os.sys.executable).parent / "Scripts" / "harbor.exe"
    if py_scripts.is_file():
        return str(py_scripts)
    return "harbor"


class FactorySettings(BaseModel):
    """Runtime settings loaded from environment variables and CLI flags."""

    project_root: Path = Field(default_factory=lambda: Path.cwd().resolve())
    output_dir: Path = Field(default_factory=lambda: Path("output"))
    work_dir: Path = Field(default_factory=lambda: Path(".factory_work"))

    provider: ProviderName = "nvidia"
    model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    base_url: str | None = None
    api_key: str = ""

    max_retries: int = 2
    verifier_timeout_sec: float = 300.0
    agent_timeout_sec: float = 600.0
    build_timeout_sec: float = 600.0

    git_bin: str = Field(default_factory=find_git_executable)
    harbor_bin: str = Field(default_factory=find_harbor_executable)
    allow_local_verify: bool = True

    @classmethod
    def from_env(
        cls,
        project_root: Path | None = None,
        output_dir: Path | None = None,
        provider: ProviderName | None = None,
        model: str | None = None,
    ) -> "FactorySettings":
        root = (project_root or Path(__file__).resolve().parent.parent).resolve()
        load_dotenv(root / ".env", override=False)

        detected_provider = provider or os.getenv("LLM_PROVIDER", "").strip().lower()
        if not detected_provider:
            if os.getenv("ANTHROPIC_API_KEY"):
                detected_provider = "anthropic"
            elif os.getenv("OPENAI_API_KEY"):
                detected_provider = "openai"
            elif os.getenv("GEMINI_API_KEY"):
                detected_provider = "gemini"
            elif os.getenv("NVIDIA_API_KEY"):
                detected_provider = "nvidia"
            else:
                detected_provider = "nvidia"

        prov: ProviderName = detected_provider  # type: ignore[assignment]
        key_map: dict[ProviderName, str] = {
            "nvidia": os.getenv("NVIDIA_API_KEY", ""),
            "openai": os.getenv("OPENAI_API_KEY", ""),
            "anthropic": os.getenv("ANTHROPIC_API_KEY", ""),
            "gemini": os.getenv("GEMINI_API_KEY", ""),
        }
        resolved_model = model or os.getenv("LLM_MODEL") or DEFAULT_MODELS[prov]
        resolved_base_url = os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URLS[prov]

        out = output_dir or Path(os.getenv("FACTORY_OUTPUT_DIR", "output"))
        if not out.is_absolute():
            out = root / out
        work = Path(os.getenv("FACTORY_WORKDIR", ".factory_work"))
        if not work.is_absolute():
            work = root / work

        return cls(
            project_root=root,
            output_dir=out,
            work_dir=work,
            provider=prov,
            model=resolved_model,
            base_url=resolved_base_url,
            api_key=key_map.get(prov, ""),
            max_retries=int(os.getenv("FACTORY_MAX_RETRIES", "2")),
            verifier_timeout_sec=float(os.getenv("FACTORY_VERIFIER_TIMEOUT_SEC", "300")),
            agent_timeout_sec=float(os.getenv("FACTORY_AGENT_TIMEOUT_SEC", "600")),
        )
