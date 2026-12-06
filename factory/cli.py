"""CLI entrypoint for the Innodata Track 1 Coding Task Factory."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from harbor.lint import lint_task
from harbor.lint.models import DEFAULT_RULES
from rich.console import Console
from rich.table import Table

from factory.adapters import list_adapters
from factory.config import FactorySettings, ProviderName
from factory.pipeline import TaskFactoryPipeline

app = typer.Typer(
    name="task-factory",
    help="Automated Harbor v0.25.x Coding Task Factory (Innodata AI Hackathon Track 1)",
    add_completion=False,
)
console = Console()


@app.command("adapters")
def cmd_adapters() -> None:
    """List supported target repository adapters."""
    table = Table(title="Supported Target Repository Adapters")
    table.add_column("Repo Slug", style="cyan")
    table.add_column("Language", style="green")
    table.add_column("License")
    table.add_column("URL")
    for item in list_adapters():
        table.add_row(item["repo_slug"], item["language"], item["license"], item["repo_url"])
    console.print(table)


@app.command("run")
def cmd_run(
    repo: str = typer.Option("pallets/click", "--repo", "-r", help="Target repo slug or GitHub URL"),
    count: int = typer.Option(5, "--count", "-n", min=1, max=5, help="Number of tasks to generate (1 for smoke test, 5 for full run)"),
    tag: Optional[str] = typer.Option(None, "--tag", help="Explicit release tag or commit to pin (auto-resolves latest stable tag if omitted)"),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", "-o", help="Output directory for tasks and evidence"),
    provider: Optional[str] = typer.Option(None, "--provider", help="LLM provider override: nvidia | openai | anthropic | gemini"),
    model: Optional[str] = typer.Option(None, "--model", help="LLM model name override"),
    skip_baseline_suite: bool = typer.Option(False, "--skip-baseline-suite", help="Skip running the entire baseline suite before indexing"),
    no_local_verify: bool = typer.Option(False, "--no-local-verify", help="Require Docker daemon (disable local worktree fallback)"),
) -> None:
    """Run the full 7-stage automated Coding Task Factory pipeline."""
    prov_arg: ProviderName | None = provider.lower() if provider else None  # type: ignore[assignment]
    settings = FactorySettings.from_env(
        output_dir=output_dir,
        provider=prov_arg,
        model=model,
    )
    settings.allow_local_verify = not no_local_verify

    console.print(
        f"[bold cyan]Innodata Track 1 Coding Task Factory[/bold cyan] | "
        f"repo=[yellow]{repo}[/yellow] count=[yellow]{count}[/yellow] "
        f"provider=[green]{settings.provider}[/green] model=[green]{settings.model}[/green]"
    )

    def on_event(stage: str, payload: dict) -> None:
        console.print(f"[dim][{stage}][/dim] {payload}")
        import sys
        sys.stdout.flush()

    pipeline = TaskFactoryPipeline(settings=settings, on_event=on_event)
    summary = pipeline.run(
        repo=repo,
        count=count,
        explicit_tag=tag,
        verify_full_baseline=not skip_baseline_suite,
    )

    table = Table(title=f"Validation Summary ({summary.repo_slug} @ {summary.base_tag})")
    table.add_column("Task Slug", style="cyan")
    table.add_column("Axis")
    table.add_column("Lint")
    table.add_column("NOP")
    table.add_column("Oracle")
    table.add_column("Mutants")
    table.add_column("Status")

    for t in summary.tasks:
        table.add_row(
            t.task_slug,
            t.axis_id,
            "PASS" if t.harbor_lint_passed else "FAIL",
            str(t.nop_reward),
            str(t.oracle_reward),
            f"{t.mutation_killed}/{t.mutation_total}",
            f"[green]{t.status}[/green]" if t.status == "VALIDATED" else f"[red]{t.status}[/red]",
        )
    console.print(table)
    if summary.validated_count < summary.requested_count:
        raise typer.Exit(code=1)


@app.command("lint")
def cmd_lint(
    tasks_dir: Path = typer.Option(Path("output/tasks"), "--tasks-dir", help="Directory containing generated task folders"),
) -> None:
    """Run Harbor v0.25.0 lint across all generated tasks."""
    if not tasks_dir.is_dir():
        console.print(f"[red]Tasks directory not found: {tasks_dir}[/red]")
        raise typer.Exit(code=1)

    total_findings = 0
    for task_dir in sorted(p for p in tasks_dir.iterdir() if p.is_dir()):
        findings = lint_task(task_dir, selected_rules=set(DEFAULT_RULES))
        if findings:
            total_findings += len(findings)
            console.print(f"[red]FAIL[/red] {task_dir.name}: {len(findings)} findings")
            for f in findings:
                console.print(f"  - [{f.rule.value}] {f.message}")
        else:
            console.print(f"[green]PASS[/green] {task_dir.name}")
    if total_findings > 0:
        raise typer.Exit(code=1)


@app.command("serve")
def cmd_serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8765, "--port"),
) -> None:
    """Launch the FastAPI backend server for the Task Factory Web Dashboard."""
    import uvicorn
    from factory.server import create_app

    uvicorn.run(create_app(), host=host, port=port)


if __name__ == "__main__":
    app()
