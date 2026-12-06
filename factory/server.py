"""FastAPI server exposing the Coding Task Factory pipeline, tasks, and evidence for the Web Dashboard."""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import tomllib
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from factory.adapters import list_adapters
from factory.config import FactorySettings, ProviderName
from factory.pipeline import TaskFactoryPipeline
from factory.validator import is_docker_available

_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,80}$")


class RunPipelineRequest(BaseModel):
    repo: str = "pallets/click"
    count: int = Field(default=5, ge=1, le=5)
    tag: str | None = None
    provider: ProviderName | None = None
    model: str | None = None
    skip_baseline_suite: bool = False


class PipelineRunManager:
    """Thread-safe coordinator for single-flight pipeline execution and bounded event history."""

    def __init__(self, max_events: int = 500):
        self._lock = threading.RLock()
        self._running = False
        self._cancel_event = threading.Event()
        self._run_id: str | None = None
        self._started_at: str | None = None
        self._repo: str | None = None
        self._last_error: str | None = None
        self._events: deque[dict[str, Any]] = deque(maxlen=max_events)

    def try_start(self, repo: str) -> str:
        with self._lock:
            if self._running:
                raise HTTPException(status_code=409, detail="Pipeline run already in progress")
            self._running = True
            self._cancel_event.clear()
            self._run_id = uuid.uuid4().hex[:12]
            self._started_at = datetime.now(timezone.utc).isoformat()
            self._repo = repo
            self._last_error = None
            self._events.clear()
            return self._run_id

    def append_event(self, stage: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._events.append(
                {
                    "seq": len(self._events) + 1,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "stage": stage,
                    "payload": payload,
                }
            )

    def finish(self, error: str | None = None) -> None:
        with self._lock:
            if error is not None:
                self._last_error = error
                self._events.append(
                    {
                        "seq": len(self._events) + 1,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "stage": "error",
                        "payload": {"error": error},
                    }
                )
            self._running = False

    def request_cancel(self) -> bool:
        with self._lock:
            if not self._running:
                return False
            self._cancel_event.set()
            self._events.append(
                {
                    "seq": len(self._events) + 1,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "stage": "cancel_requested",
                    "payload": {"run_id": self._run_id},
                }
            )
            return True

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def snapshot(self, limit: int = 120) -> dict[str, Any]:
        with self._lock:
            events_list = list(self._events)[-limit:]
            return {
                "running": self._running,
                "run_id": self._run_id,
                "repo": self._repo,
                "started_at": self._started_at,
                "cancel_requested": self._cancel_event.is_set(),
                "last_error": self._last_error,
                "events": events_list,
            }


def _resolve_task_dir(tasks_root: Path, slug: str) -> Path:
    """Resolve task subdirectory safely, blocking path traversal."""
    if not _SLUG_RE.match(slug) or ".." in slug:
        raise HTTPException(status_code=400, detail="Invalid task slug")
    root_resolved = tasks_root.resolve()
    candidate = (root_resolved / slug).resolve()
    if not candidate.is_relative_to(root_resolved) or not candidate.is_dir():
        raise HTTPException(status_code=404, detail=f"Task {slug!r} not found")
    return candidate


def _allowed_cors_origins() -> list[str]:
    env_val = os.getenv("FACTORY_CORS_ORIGINS", "").strip()
    if env_val:
        return [o.strip() for o in env_val.split(",") if o.strip()]
    return [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8765",
        "http://localhost:8765",
    ]


def create_app(project_root: Path | None = None) -> FastAPI:
    settings = FactorySettings.from_env(project_root=project_root)

    app = FastAPI(title="Innodata Coding Task Factory API", version="0.2.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    manager = PipelineRunManager(max_events=500)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        snap = manager.snapshot(limit=0)
        return {
            "status": "ok",
            "docker_available": is_docker_available(),
            "provider": settings.provider,
            "model": settings.model,
            "api_key_configured": bool(settings.api_key),
            "running": snap["running"],
            "run_id": snap["run_id"],
            "last_error": snap["last_error"],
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
            if not toml_path.is_file():
                continue
            cfg = tomllib.loads(toml_path.read_text(encoding="utf-8"))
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
        task_dir = _resolve_task_dir(settings.output_dir / "tasks", slug)

        def read_opt(rel: str) -> str:
            p = task_dir / rel
            return p.read_text(encoding="utf-8", errors="ignore") if p.is_file() else ""

        tests_files: dict[str, str] = {}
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
        return manager.snapshot(limit=120)

    @app.get("/api/run/stream")
    async def run_stream() -> StreamingResponse:
        async def event_gen() -> AsyncIterator[str]:
            sent = 0
            while True:
                snap = manager.snapshot(limit=500)
                evs = snap["events"]
                while sent < len(evs):
                    ev = evs[sent]
                    sent += 1
                    yield f"event: pipeline_event\ndata: {json.dumps(ev)}\n\n"
                if not snap["running"]:
                    yield f"event: status\ndata: {json.dumps({'running': False, 'run_id': snap['run_id'], 'last_error': snap['last_error']})}\n\n"
                    break
                await asyncio.sleep(0.5)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    @app.post("/api/run/cancel")
    def cancel_run() -> dict[str, Any]:
        cancelled = manager.request_cancel()
        return {"cancel_requested": cancelled}

    @app.post("/api/run")
    def start_run(req: RunPipelineRequest) -> dict[str, str]:
        run_id = manager.try_start(req.repo)

        run_settings = FactorySettings.from_env(
            project_root=settings.project_root,
            output_dir=settings.output_dir,
            provider=req.provider or settings.provider,
            model=req.model or settings.model,
        )

        def on_event(stage: str, payload: dict[str, Any]) -> None:
            if manager.is_cancelled():
                raise RuntimeError("Pipeline run cancelled by user")
            manager.append_event(stage, payload)

        def worker() -> None:
            try:
                pipeline = TaskFactoryPipeline(settings=run_settings, on_event=on_event)
                pipeline.run(
                    repo=req.repo,
                    count=req.count,
                    explicit_tag=req.tag,
                    verify_full_baseline=not req.skip_baseline_suite,
                )
                manager.finish(error=None)
            except Exception as exc:
                manager.finish(error=str(exc))

        threading.Thread(target=worker, daemon=True).start()
        return {"status": "started", "run_id": run_id}

    dist_dir = settings.project_root / "dashboard" / "dist"
    if dist_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="dashboard")

    return app
