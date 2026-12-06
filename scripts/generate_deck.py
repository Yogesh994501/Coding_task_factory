"""Generate a submission-ready Solution Deck PDF aligned with hackathon_deck.txt and live evidence."""

from __future__ import annotations

import html
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def build_deck_html(summary: dict | None) -> str:
    tasks = (summary or {}).get("tasks", [])
    repo_slug = (summary or {}).get("repo_slug", "pallets/click")
    base_tag = (summary or {}).get("base_tag", "8.5.1")
    base_commit = (summary or {}).get("base_commit", "")[:12]
    validated_count = (summary or {}).get("validated_count", 0)
    requested_count = (summary or {}).get("requested_count", 5)
    harbor_ver = (summary or {}).get("harbor_version", "0.25.0")
    model = (summary or {}).get("llm_model", "nvidia/nemotron-3-ultra-550b-a55b")

    task_rows = ""
    for t in tasks:
        task_rows += f"""
        <tr>
          <td><code>{html.escape(t.get('task_slug', ''))}</code></td>
          <td>{html.escape(t.get('axis_name', ''))}</td>
          <td><span class="badge {'ok' if t.get('status') == 'VALIDATED' else 'warn'}">{html.escape(t.get('status', ''))}</span></td>
          <td>{t.get('nop_reward')}</td>
          <td>{t.get('oracle_reward')}</td>
          <td>{t.get('mutation_killed')}/{t.get('mutation_total')} ({int((t.get('mutation_kill_rate') or 0)*100)}%)</td>
        </tr>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @page {{ size: 1280px 720px; margin: 0; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: 'Inter', 'Segoe UI', system-ui, sans-serif;
    background: #06080f;
    color: #e6edf7;
  }}
  .slide {{
    width: 1280px;
    height: 720px;
    padding: 54px 64px;
    position: relative;
    page-break-after: always;
    background: radial-gradient(circle at 85% 15%, rgba(56, 189, 248, 0.14), transparent 45%),
                radial-gradient(circle at 15% 85%, rgba(16, 185, 129, 0.12), transparent 45%),
                #06080f;
    border-bottom: 1px solid #131b2e;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .slide:last-child {{ page-break-after: auto; }}
  .eyebrow {{
    font-size: 13px;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    color: #38bdf8;
    font-weight: 700;
  }}
  h1 {{
    font-size: 46px;
    margin: 14px 0 12px;
    line-height: 1.12;
    color: #ffffff;
  }}
  h2 {{
    font-size: 32px;
    margin: 8px 0 18px;
    color: #ffffff;
  }}
  .subtitle {{
    font-size: 20px;
    color: #94a3b8;
    max-width: 920px;
    line-height: 1.5;
  }}
  .grid-2 {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;
    margin-top: 12px;
  }}
  .grid-3 {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 20px;
    margin-top: 12px;
  }}
  .card {{
    background: rgba(15, 23, 42, 0.78);
    border: 1px solid rgba(56, 189, 248, 0.22);
    border-radius: 16px;
    padding: 22px 24px;
  }}
  .card h3 {{
    margin: 0 0 10px;
    font-size: 18px;
    color: #38bdf8;
  }}
  .card p, .card li {{
    font-size: 15px;
    line-height: 1.55;
    color: #cbd5e1;
    margin: 6px 0;
  }}
  ul {{ padding-left: 20px; margin: 8px 0; }}
  .flow {{
    display: grid;
    grid-template-columns: repeat(7, 1fr);
    gap: 10px;
    margin: 22px 0;
  }}
  .step {{
    background: rgba(15, 23, 42, 0.9);
    border: 1px solid rgba(16, 185, 129, 0.35);
    border-radius: 12px;
    padding: 14px 12px;
    text-align: center;
  }}
  .step .num {{
    font-size: 11px;
    color: #10b981;
    font-weight: 700;
    letter-spacing: 0.1em;
  }}
  .step .title {{
    font-size: 14px;
    font-weight: 700;
    color: #fff;
    margin: 6px 0;
  }}
  .step .desc {{
    font-size: 12px;
    color: #94a3b8;
    line-height: 1.35;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin-top: 12px;
    font-size: 14px;
  }}
  th, td {{
    padding: 11px 14px;
    border-bottom: 1px solid #1e293b;
    text-align: left;
  }}
  th {{
    color: #38bdf8;
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    background: rgba(15, 23, 42, 0.9);
  }}
  code {{
    font-family: 'Cascadia Code', Consolas, monospace;
    color: #7dd3fc;
    font-size: 13px;
  }}
  .badge {{
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
  }}
  .badge.ok {{ background: rgba(16, 185, 129, 0.18); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.4); }}
  .badge.warn {{ background: rgba(245, 158, 11, 0.18); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.4); }}
  .kpi-row {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 18px;
    margin: 18px 0;
  }}
  .kpi {{
    background: rgba(15, 23, 42, 0.85);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 14px;
    padding: 18px 20px;
  }}
  .kpi .val {{ font-size: 30px; font-weight: 800; color: #ffffff; }}
  .kpi .lbl {{ font-size: 12px; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.08em; margin-top: 4px; }}
  .footer {{
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    color: #64748b;
    border-top: 1px solid #1e293b;
    padding-top: 12px;
  }}
</style>
</head>
<body>

<!-- Slide 1: Cover -->
<section class="slide">
  <div>
    <div class="eyebrow">Innodata AI Hackathon • Track 1: Coding Task Factory</div>
    <h1>Automated Harbor v0.25.x Coding Task Factory</h1>
    <p class="subtitle">
      A reusable 7-stage, zero-leakage software engineering benchmark factory that turns any pinned open-source repository
      into diverse, mutation-tested feature-development tasks conforming strictly to Harbor v{html.escape(harbor_ver)}.
    </p>
  </div>
  <div class="kpi-row">
    <div class="kpi"><div class="val">7 Stages</div><div class="lbl">Indexer to Evidence Export</div></div>
    <div class="kpi"><div class="val">{validated_count}/{requested_count}</div><div class="lbl">Validated Tasks ({html.escape(repo_slug)})</div></div>
    <div class="kpi"><div class="val">5 Axes</div><div class="lbl">Behavioral Diversity Coverage</div></div>
    <div class="kpi"><div class="val">v{html.escape(harbor_ver)}</div><div class="lbl">Harbor Strict Packaging</div></div>
  </div>
  <div class="grid-3">
    <div class="card"><h3>Problem Statement</h3><p>Manual AI coding benchmarks quickly saturate, leak hints, and lack reproducible regression &amp; mutation guarantees.</p></div>
    <div class="card"><h3>Target Repo &amp; Adapters</h3><p>Multi-repo adapter architecture supporting <code>pallets/click</code> (Python), <code>colinhacks/zod</code> (TS), and <code>jsoncpp</code> (C++).</p></div>
    <div class="card"><h3>Team &amp; Repo</h3><p>GitHub: <code>Yogesh994501/Coding_task_factory</code><br/>Pinned Baseline: <code>{html.escape(repo_slug)}@{html.escape(base_tag)}</code> (<code>{html.escape(base_commit)}</code>)</p></div>
  </div>
  <div class="footer"><span>Track 1 — Coding Task Factory</span><span>Slide 1 / 7</span></div>
</section>

<!-- Slide 2: Idea, USP & Differentiation -->
<section class="slide">
  <div>
    <div class="eyebrow">Solution Overview &amp; USP</div>
    <h2>Zero-Leakage Automated Benchmark Engineering</h2>
    <div class="grid-2">
      <div class="card">
        <h3>Why Manual Benchmarks Fail</h3>
        <ul>
          <li>Static hand-written tasks suffer from training data contamination over time.</li>
          <li>Weak test suites accept broken implementations if mutants aren't tested.</li>
          <li>Tests written alongside solutions leak implementation names and private helpers.</li>
          <li>Unpinned dependencies or missing baseline checks cause flaky evaluation environments.</li>
        </ul>
      </div>
      <div class="card">
        <h3>Our Differentiation &amp; USP</h3>
        <ul>
          <li><strong>Structural Zero-Leakage:</strong> Solution &amp; Test generators run concurrently without sharing patches or helper symbols.</li>
          <li><strong>AST-Scoped Patch Compilation:</strong> Edits target verified AST nodes cleanly against clean stable release tags.</li>
          <li><strong>Automated Quality Gates:</strong> Every task must satisfy <code>harbor lint</code>, <code>nop = 0.0</code>, <code>oracle = 1.0</code>, and 100% AST mutant kill rate.</li>
          <li><strong>Multi-Repo Adapter Pattern:</strong> Swappable repo adapters for Python, TypeScript, and C++ codebases.</li>
        </ul>
      </div>
    </div>
  </div>
  <div class="footer"><span>Track 1 — Coding Task Factory</span><span>Slide 2 / 7</span></div>
</section>

<!-- Slide 3: 7-Stage Process Flow Diagram -->
<section class="slide">
  <div>
    <div class="eyebrow">Process Flow Diagram</div>
    <h2>7-Stage Autonomous Generation &amp; Validation Pipeline</h2>
    <div class="flow">
      <div class="step"><div class="num">STAGE 1</div><div class="title">Repo Indexer</div><div class="desc">Clones repo, resolves release tag &amp; 40-char SHA, builds AST map.</div></div>
      <div class="step"><div class="num">STAGE 2</div><div class="title">Feature Ideator</div><div class="desc">Generates 5 novel features across 5 behavioral variation axes + novelty gate.</div></div>
      <div class="step"><div class="num">STAGE 3</div><div class="title">Spec Writer</div><div class="desc">Writes self-contained instruction.md with strict leakage scanning.</div></div>
      <div class="step"><div class="num">STAGE 4</div><div class="title">Split Gen (4a/4b)</div><div class="desc">Parallel Solution Patch &amp; Isolated Test Suite (zero shared patch).</div></div>
      <div class="step"><div class="num">STAGE 5</div><div class="title">Harbor Packager</div><div class="desc">Builds task.toml v1.4, Dockerfile, solve.sh, test.sh, JSON test manifests.</div></div>
      <div class="step"><div class="num">STAGE 6</div><div class="title">Verify &amp; Mutate</div><div class="desc">Harbor lint + nop (0.0) + oracle (1.0) + AST mutation testing + repair.</div></div>
      <div class="step"><div class="num">STAGE 7</div><div class="title">Evidence Export</div><div class="desc">Writes validation_summary.json, rejected_tasks.json, and Markdown report.</div></div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Zero-Leakage Guarantees</h3>
        <p><code>Dockerfile</code> never copies <code>tests/</code>, strips future git tags/history above <code>base_commit</code>, and configures Harbor <code>verifier.environment_mode = "separate"</code> with <code>agent_changes.patch</code> extraction.</p>
      </div>
      <div class="card">
        <h3>Behavioral Diversity Enforcement</h3>
        <p>Jaccard similarity &amp; axis-uniqueness checks prevent duplicate task patterns; every run covers 5 distinct architectural seams across the target codebase.</p>
      </div>
    </div>
  </div>
  <div class="footer"><span>Track 1 — Coding Task Factory</span><span>Slide 3 / 7</span></div>
</section>

<!-- Slide 4: Architecture Diagram & Components -->
<section class="slide">
  <div>
    <div class="eyebrow">System Architecture &amp; Technology Stack</div>
    <h2>Modular Factory + Studio Dashboard Architecture</h2>
    <div class="grid-2">
      <div class="card">
        <h3>Backend Factory &amp; Adapters (<code>factory/</code>)</h3>
        <ul>
          <li><code>adapters/</code>: RepoAdapter interface + ClickAdapter, ZodAdapter, JsonCppAdapter</li>
          <li><code>llm.py</code>: OpenAI/NVIDIA NIM &amp; Anthropic streaming client + Pydantic v2 repair retries</li>
          <li><code>validator.py</code> &amp; <code>mutator.py</code>: Harbor lint API + nop/oracle checks + AST mutation operators</li>
          <li><code>server.py</code>: FastAPI REST endpoints for live runs, task inspection, and evidence graphs</li>
        </ul>
      </div>
      <div class="card">
        <h3>Technologies Used &amp; Execution Cost</h3>
        <ul>
          <li><strong>Core Stack:</strong> Python 3.13, Pydantic v2, Git, Harbor CLI v{html.escape(harbor_ver)}, pytest</li>
          <li><strong>Inference Backend:</strong> <code>{html.escape(model)}</code> (pluggable OpenAI / Anthropic / Gemini)</li>
          <li><strong>Web Studio UI:</strong> React 18, TypeScript, Vite, Tailwind CSS, Framer Motion, React Bits UI components</li>
          <li><strong>Implementation Cost:</strong> Near-zero infrastructure footprint using open-source tooling and token-efficient AST excerpts.</li>
        </ul>
      </div>
    </div>
  </div>
  <div class="footer"><span>Track 1 — Coding Task Factory</span><span>Slide 4 / 7</span></div>
</section>

<!-- Slide 5: Web Dashboard UI -->
<section class="slide">
  <div>
    <div class="eyebrow">Interactive Dashboard (React Bits UI)</div>
    <h2>Studio UI Wireframe &amp; Live Inspection Workflows</h2>
    <div class="grid-2">
      <div class="card">
        <h3>4 Interactive Studio Views</h3>
        <ul>
          <li><strong>Overview:</strong> Live run KPIs (validated count, mean duration, mutation kill rate, baseline SHA) &amp; axis matrix.</li>
          <li><strong>Task Inspector:</strong> Side-by-side viewer for <code>task.toml</code>, <code>instruction.md</code>, <code>Dockerfile</code>, <code>solution/patch.diff</code>, and <code>tests/</code>.</li>
          <li><strong>Evidence Ledger:</strong> Harbor lint checks, NOP/Oracle rewards, mutant kill matrices, and auto-repair rejection logs.</li>
          <li><strong>Pipeline Runner:</strong> One-click execution across Click, Zod, or JsonCpp adapters with real-time event streaming.</li>
        </ul>
      </div>
      <div class="card">
        <h3>React Bits Design &amp; Micro-Interactions</h3>
        <ul>
          <li><code>AuroraGridBackground</code> spatial atmospheric backdrop</li>
          <li><code>SpotlightCard</code> cursor-reactive telemetry cards &amp; floating <code>DockNav</code></li>
          <li><code>BlurText</code>, <code>DecryptedText</code>, and animated <code>CountUp</code> metrics</li>
          <li><code>ClickSparkWrapper</code> &amp; <code>MagnetButton</code> tactile controls</li>
        </ul>
      </div>
    </div>
  </div>
  <div class="footer"><span>Track 1 — Coding Task Factory</span><span>Slide 5 / 7</span></div>
</section>

<!-- Slide 6: Live Validation Evidence -->
<section class="slide">
  <div>
    <div class="eyebrow">Empirical Validation Results</div>
    <h2>Verified Harbor v{html.escape(harbor_ver)} &amp; Mutation Gate Evidence</h2>
    <table>
      <thead>
        <tr>
          <th>Task Slug</th>
          <th>Variation Axis</th>
          <th>Status</th>
          <th>NOP</th>
          <th>Oracle</th>
          <th>Mutants Killed</th>
        </tr>
      </thead>
      <tbody>
        {task_rows}
      </tbody>
    </table>
    <div class="card" style="margin-top: 18px;">
      <h3>Environment Transparency</h3>
      <p>Harbor CLI <code>v{html.escape(harbor_ver)}</code> static schema lint executes natively on all packages (<code>DEFAULT_RULES</code>). Execution gates run via Harbor Docker when Docker Engine is available, or isolated worktree verification when Docker is absent on host (logged transparently as <code>local_worktree_fallback</code>).</p>
    </div>
  </div>
  <div class="footer"><span>Track 1 — Coding Task Factory</span><span>Slide 6 / 7</span></div>
</section>

<!-- Slide 7: Deliverables & Transparency -->
<section class="slide">
  <div>
    <div class="eyebrow">Hackathon Deliverables &amp; Disclosure</div>
    <h2>Submission Checklist &amp; Model Transparency</h2>
    <div class="grid-2">
      <div class="card">
        <h3>Repository Deliverables</h3>
        <ul>
          <li>Runnable 7-stage Python factory CLI &amp; unit tests (<code>pytest</code>)</li>
          <li>5 Harbor v{html.escape(harbor_ver)} validated feature packages under <code>output/tasks/</code></li>
          <li>Audit evidence logs in <code>output/evidence/</code> (JSON + Markdown report)</li>
          <li>React Bits FastAPI Studio Dashboard + MP4 Walkthrough Demo</li>
        </ul>
      </div>
      <div class="card">
        <h3>Tool &amp; Model Disclosure</h3>
        <ul>
          <li><strong>Pipeline LLM:</strong> <code>{html.escape(model)}</code> via OpenAI-compatible SDK with schema-validated retries</li>
          <li><strong>Agentic Tooling:</strong> Antigravity IDE coding agent assisted architecture &amp; test scaffolding</li>
          <li><strong>Packaging Standard:</strong> Harbor <code>v{html.escape(harbor_ver)}</code> (<code>schema_version="1.4"</code>, separate verifier collect)</li>
        </ul>
      </div>
    </div>
  </div>
  <div class="footer"><span>Track 1 — Coding Task Factory • GitHub: Yogesh994501/Coding_task_factory</span><span>Slide 7 / 7</span></div>
</section>

</body>
</html>"""


def main() -> None:
    summary_path = PROJECT_ROOT / "output" / "evidence" / "validation_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
    out_pdf = PROJECT_ROOT / "output" / "deck" / "Coding_Task_Factory_Solution_Deck.pdf"
    out_html = PROJECT_ROOT / "output" / "deck" / "solution_deck.html"
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    html_text = build_deck_html(summary)
    out_html.write_text(html_text, encoding="utf-8")

    with sync_playwright() as p:
        chrome_exe = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        if chrome_exe.is_file():
            browser = p.chromium.launch(executable_path=str(chrome_exe), headless=True)
        else:
            browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_content(html_text, wait_until="load")
        page.pdf(
            path=str(out_pdf),
            width="1280px",
            height="720px",
            print_background=True,
            margin={"top": "0px", "right": "0px", "bottom": "0px", "left": "0px"},
        )
        browser.close()
    print(f"Generated Solution Deck PDF: {out_pdf} ({out_pdf.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
