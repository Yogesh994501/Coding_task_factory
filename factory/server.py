"""FastAPI server exposing the Coding Task Factory pipeline, tasks, and evidence for the Web Dashboard."""

from __future__ import annotations

import json
import threading
import tomllib
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from factory.adapters import list_adapters
from factory.config import FactorySettings, ProviderName
from factory.pipeline import TaskFactoryPipeline
from factory.validator import is_docker_available


class RunPipelineRequest(BaseModel):
    repo: str = "pallets/click"
    count: int = 5
    tag: str | None = None
    provider: ProviderName | None = None
    model: str | None = None
    skip_baseline_suite: bool = False


def create_app(project_root: Path | None = None) -> FastAPI:
    settings = FactorySettings.from_env(project_root=project_root)

    app = FastAPI(title="Innodata Coding Task Factory API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    state: dict[str, Any] = {
        "running": False,
        "events": [],
        "last_error": None,
    }

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "docker_available": is_docker_available(),
            "provider": settings.provider,
            "model": settings.model,
            "api_key_configured": bool(settings.api_key),
            "running": state["running"],
        }

    @app.get("/api/adapters")
    def adapters() -> list[dict[str, str]]:
        return list_adapters()

    @app.get("/api/summary")
    def get_summary() -> dict[str, Any]:
        summary_file = settings.output_dir / "evidence" / "validation_summary.json"
        if not summary_file.is_file():
            return {"exists": False, "summary": None}
        return {"exists": True, "summary": json.loads(summary_file.read_text(encoding="utf-8"))}

    @app.get("/api/rejected")
    def get_rejected() -> list[dict[str, Any]]:
        rej_file = settings.output_dir / "evidence" / "rejected_tasks.json"
        if not rej_file.is_file():
            return []
        return json.loads(rej_file.read_text(encoding="utf-8"))

    @app.get("/api/tasks")
    def list_tasks() -> list[dict[str, Any]]:
        tasks_dir = settings.output_dir / "tasks"
        if not tasks_dir.is_dir():
            return []
        items: list[dict[str, Any]] = []
        for task_dir in sorted(p for p in tasks_dir.iterdir() if p.is_dir()):
            toml_path = task_dir / "task.toml"
            cfg = tomllib.loads(toml_path.read_text(encoding="utf-8")) if toml_path.is_file() else {}
            meta = cfg.get("metadata", {})
            items.append(
                {
                    "slug": task_dir.name,
                    "name": cfg.get("task", {}).get("name", task_dir.name),
                    "description": cfg.get("task", {}).get("description", ""),
                    "variation_axis": meta.get("variation_axis", ""),
                    "variation_axis_name": meta.get("variation_axis_name", ""),
                    "difficulty": meta.get("difficulty", ""),
                    "base_commit": meta.get("base_commit", ""),
                    "base_tag": meta.get("base_tag", ""),
                    "repo_slug": meta.get("repo_slug", ""),
                }
            )
        return items

    @app.get("/api/tasks/{slug}")
    def get_task_detail(slug: str) -> dict[str, Any]:
        task_dir = settings.output_dir / "tasks" / slug
        if not task_dir.is_dir():
            raise HTTPException(status_code=404, detail=f"Task {slug!r} not found")

        def read_opt(rel: str) -> str:
            p = task_dir / rel
            return p.read_text(encoding="utf-8", errors="ignore") if p.is_file() else ""

        tests_files = {}
        tests_dir = task_dir / "tests"
        if tests_dir.is_dir():
            for tf in sorted(tests_dir.iterdir()):
                if tf.is_file():
                    tests_files[tf.name] = tf.read_text(encoding="utf-8", errors="ignore")

        return {
            "slug": slug,
            "task_toml": read_opt("task.toml"),
            "instruction_md": read_opt("instruction.md"),
            "dockerfile": read_opt("environment/Dockerfile"),
            "patch_diff": read_opt("solution/patch.diff"),
            "solve_sh": read_opt("solution/solve.sh"),
            "tests": tests_files,
        }

    @app.get("/api/run/status")
    def run_status() -> dict[str, Any]:
        return {
            "running": state["running"],
            "last_error": state["last_error"],
            "events": state["events"][-80:],
        }

    @app.post("/api/run")
    def start_run(req: RunPipelineRequest) -> dict[str, str]:
        if state["running"]:
            raise HTTPException(status_code=409, detail="Pipeline run already in progress")

        state["running"] = True
        state["events"] = []
        state["last_error"] = None

        run_settings = FactorySettings.from_env(
            project_root=settings.project_root,
            output_dir=settings.output_dir,
            provider=req.provider or settings.provider,
            model=req.model or settings.model,
        )

        def on_event(stage: str, payload: dict[str, Any]) -> None:
            state["events"].append({"stage": stage, "payload": payload})

        def worker() -> None:
            try:
                pipeline = TaskFactoryPipeline(settings=run_settings, on_event=on_event)
                pipeline.run(
                    repo=req.repo,
                    count=req.count,
                    explicit_tag=req.tag,
                    verify_full_baseline=not req.skip_baseline_suite,
                )
            except Exception as exc:
                state["last_error"] = str(exc)
                state["events"].append({"stage": "error", "payload": {"error": str(exc)}})
            finally:
                state["running"] = False

        threading.Thread(target=worker, daemon=True).start()
        return {"status": "started"}

    dist_dir = settings.project_root / "dashboard" / "dist"
    if dist_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="dashboard")

    return app
