# Innodata AI Hackathon — Track 1: Coding Task Factory

An automated, reusable, multi-stage Python pipeline that clones a target open-source repository at a verified stable release commit, analyzes its architecture, generates **5 substantively diverse feature-development task packages** conforming strictly to **Harbor v0.25.x**, validates them with `harbor lint`, `nop` (reward `0.0`), `oracle` (reward `1.0`), and **mutation testing**, and exposes a **React Bits** powered Studio Dashboard for interactive triggering and inspection.

---

## Demo Video, Solution Deck & Verified Deliverables

- **Walkthrough Demo Video (MP4):** [Watch / Download `output/demo/walkthrough_demo.mp4`](https://github.com/Yogesh994501/Coding_task_factory/blob/main/output/demo/walkthrough_demo.mp4) ([Direct Raw MP4](https://github.com/Yogesh994501/Coding_task_factory/raw/main/output/demo/walkthrough_demo.mp4))
- **Solution Deck (PDF):** [View `output/deck/Coding_Task_Factory_Solution_Deck.pdf`](output/deck/Coding_Task_Factory_Solution_Deck.pdf)
- **Harbor v0.25.0 Validation Evidence (5/5 Validated):** [Validation Report (`VALIDATION_REPORT.md`)](output/evidence/VALIDATION_REPORT.md) | [JSON Ledger (`validation_summary.json`)](output/evidence/validation_summary.json)
- **Generated Task Packages:** [`output/tasks/`](output/tasks) (`mutually-exclusive-option-groups`, `structured-paramtype-union`, `group-command-lifecycle-hooks`, `layered-default-map-resolution`, `structured-help-section-groups`)

---

## Supported Target Repositories (Adapter Pattern)

| Repository | Language | Install / Build | Test Runner | 5 Variation Axes |
|---|---|---|---|---|
| `pallets/click` *(default)* | Python | `pip install -e .` | `pytest` | CLI Parsing & Option Interaction, Custom ParamType & Coercion, Group Routing & Lifecycle Hooks, Context / Env / Default-Map Resolution, Formatting / Help / Shell Completion |
| `colinhacks/zod` | TypeScript | `pnpm install && pnpm build` | `vitest` | Schema Refinement & Cross-Field Rules, Coercion & Error Reporting, Union & Discriminated Routing, Transform / Pipe / Default Context, JSON Schema & Introspection |
| `open-source-parsers/jsoncpp` | C++ | `cmake -B build && cmake --build build` | `ctest` | Reader Parser Strictness, Value Coercion & Error Diagnostics, JSON Path / Pointer Navigation, Builder Settings Precedence, StreamWriter Formatting Contract |

---

## 7-Stage Zero-Leakage Pipeline Architecture

```text
[1. Repo Indexer] (factory/indexer.py)
   └─ Clones target repo, resolves latest stable release tag, verifies baseline tests pass,
      records 40-char base_commit, extracts AST module map, extension seams, and pass_to_pass pool.
          │
          ▼
[2. Feature Ideator & Diversity Gate] (factory/ideator.py)
   └─ Proposes novel feature specs across 5 distinct behavioral axes, blocks bug-fixes/exploits
      and upstream symbol collisions, and enforces Jaccard + axis uniqueness diversity gating.
          │
          ▼
[3. Contract & Spec Writer] (factory/spec_writer.py)
   └─ Produces strict FeatureContractSpec + self-contained instruction.md
      (verified free of grader/reward/solution leakage).
          │
          ├────────────────────────────────────────────────────┐
          ▼                                                    ▼
[4a. Solution Generator] (solution_gen.py)          [4b. Isolated Test Generator] (test_gen.py)
   └─ Generates surgical hunk edits ->                 └─ Sees ONLY repo index + instruction.md
      clean unified solution/patch.diff.                  (NEVER sees patch.diff or solve.sh).
          │                                                    │
          └────────────────────────┬───────────────────────────┘
                                   ▼
[5. Harbor v0.25.x Packager] (factory/packager.py)
   └─ Emits output/tasks/<task_slug>/:
      task.toml (schema_version="1.4", separate verifier + artifact collect),
      instruction.md, environment/Dockerfile, solution/{patch.diff,solve.sh},
      tests/{test_feature_*.py, fail_to_pass.json, pass_to_pass.json, test.sh}
                                   │
                                   ▼
[6. Automated Validator & Mutation Gate] (factory/validator.py + mutator.py)
   └─ Runs `harbor lint`, `nop` check (must = 0.0), `oracle` check (must = 1.0),
      and 2-3 deliberately broken AST/semantic mutants (must all be killed: reward < 1.0).
      Auto-repairs up to 2 iterations on failure and logs rejected attempts.
                                   │
                                   ▼
[7. Evidence & Report Exporter] (factory/reporter.py)
   └─ Writes output/evidence/validation_summary.json, rejected_tasks.json, VALIDATION_REPORT.md.
```

---

## Setup & Installation

### Prerequisites
- **Python 3.11+** (tested on Python 3.13.5)
- **Git** on `PATH`
- **Harbor CLI v0.25.x** (`pip install "harbor==0.25.*"`)
- **Docker Desktop / Docker Engine** (required for containerized `harbor run` execution; when Docker is absent, the factory runs `harbor lint` natively and falls back to isolated local git-clone verification while recording `docker_available: false` in evidence)
- **Node.js 20+** (for building/running the React Bits dashboard)

### Install Dependencies

```bash
pip install -r requirements.txt
pip install "harbor==0.25.*"
cp .env.example .env
# Edit .env and set NVIDIA_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY, or GEMINI_API_KEY
```

---

## Running the Factory CLI

### 1. Smoke Test (1 Task End-to-End)
```bash
python -m factory.cli run --repo pallets/click --count 1
```

### 2. Full 5-Task Generation & Validation
```bash
python -m factory.cli run --repo pallets/click --count 5
```

### 3. Run Against Other Configured Adapters
```bash
python -m factory.cli run --repo colinhacks/zod --count 5
python -m factory.cli run --repo open-source-parsers/jsoncpp --count 5
```

### 4. Lint Generated Tasks with Harbor v0.25.0
```bash
python -m factory.cli lint --tasks-dir output/tasks
```

### 5. Manual Harbor Docker Verification
```bash
harbor run -p output/tasks/<task_slug> -a nop -k 1 -o output/harbor_runs --no-delete -y
harbor run -p output/tasks/<task_slug> -a oracle -k 1 -o output/harbor_runs --no-delete -y
```

---

## Running the Web Dashboard (React Bits UI)

```bash
# Build frontend
cd dashboard
npm install
npm run build
cd ..

# Launch FastAPI server + static UI on http://127.0.0.1:8765
python -m factory.cli serve --port 8765
```

---

## Tool & Model Disclosure

In accordance with Innodata AI Hackathon transparency rules, all models and tools used in this submission are disclosed below:

- **Agentic Coding & Scaffolding Assistant:** Antigravity IDE coding agent (`Gemini 4 Hydrogen`) used to design, implement, and verify the factory pipeline and dashboard.
- **Pipeline LLM Inference Backend:** Configurable via `.env` (`nvidia`, `openai`, `anthropic`, `gemini`). Default submission runs use NVIDIA NIM (`nvidia/nemotron-3-ultra-550b-a55b`) via the OpenAI-compatible SDK (`openai` Python package) with strict Pydantic v2 structured schema validation.
- **Evaluation & Packaging Framework:** Harbor CLI `v0.25.0` (`harbor lint`, `TaskConfig` schema v1.4, `OracleAgent` / `NopAgent` / `Verifier` contract).
- **Dashboard Stack:** React 18, Vite, Tailwind CSS, Framer Motion, Lucide React, and custom React Bits-inspired components (`AuroraGridBackground`, `SpotlightCard`, `DockNav`, `ClickSparkWrapper`, `MagnetButton`, `BlurText`, `DecryptedText`, `CountUp`, `ShinyText`).
