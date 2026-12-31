← [Back to README](../README.md) · [Docs Hub](README.md) · **Getting Started** · [Architecture](ARCHITECTURE_AND_CAPABILITIES.md) · [Compilers](COMPILERS_AND_IMPORTER.md) · [Kits](KIT_DEPLOYMENT.md) · [Catalogs](REFERENCE_CATALOGS.md) · [Config & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)

# Getting Started & 5-Minute Quick-Start

Go from clone to running your first isolated multi-agent benchmark—and deploying blueprints into external workspaces—in five minutes.

## Contents
- [Prerequisites](#prerequisites)
- [1. Clone & Install](#1-clone--install)
- [2. Launch Syzygy Harness Studio](#2-launch-syzygy-harness-studio)
- [3. Your First 60-Second Zero-API-Key Benchmark](#3-your-first-60-second-zero-api-key-benchmark)
- [Dual-Track External Project Workspace Deploy & Evaluate](#dual-track-external-project-workspace-deploy--evaluate)
- [Troubleshooting & Quick FAQ](#troubleshooting--quick-faq)

---

## Prerequisites
- **Python** `>= 3.10`
- **Node.js** `>= 18` and **npm** `>= 9`
- **Git** `>= 2.30`
- *(Optional)* Any supported harness CLI for live headless/interactive runs: **`claude`** (Claude Code), **`agy`** (Antigravity), or **`opencode`** (OpenCode).

> **No API key or external CLI required to start!** Syzygy Harness ships with a **Simulated Sandbox Benchmark** mode that executes your architecture in real Git worktree sandboxes and runs real Layer 1 deterministic verifiers offline.

---

## 1. Clone & Install

```bash
git clone https://github.com/gnikoloudis/syzygy.git
cd syzygy
```

**Backend Setup — Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
cd ..
```

**Backend Setup — macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cd ..
```

**Frontend Setup (all platforms):**
```bash
cd frontend
npm install
cd ..
```

---

## 2. Launch Syzygy Harness Studio

- **Option A — Windows One-Click Launcher:** Double-click **[`start_studio.bat`](../start_studio.bat)** (or run `.\start_studio.bat`). It launches the FastAPI backend on `http://127.0.0.1:8765`, the React Flow studio on `http://localhost:5173`, and opens your browser.
- **Option B — Manual Two-Terminal Launch (Cross-Platform):**

```bash
# Terminal 1 — FastAPI Backend (http://127.0.0.1:8765)
cd backend
# Windows: .\.venv\Scripts\syzygy-harness.exe serve
# macOS/Linux: ./.venv/bin/syzygy-harness serve
syzygy-harness serve

# Terminal 2 — React Flow Web Studio (http://localhost:5173)
cd frontend
npm run dev
```

---

## 3. Your First 60-Second Zero-API-Key Benchmark
1. Open **`http://localhost:5173`** and select **`SDLC`** (`planner-coder-verifier`) in **Tab 1 (`1. Architecture Studio`)**.
2. Switch to **Tab 3 (`3. Execute & Trace`)**, confirm **Execution Mode** is **`Simulated Sandbox Benchmark`**, and verify **Pre-Flight Checks** shows **`READY`**.
3. Click **`Start Execution Run`** (Task: `feature-rate-limiter` — or `fullstack-incident-tracker` for a full-stack React + FastAPI benchmark with memory checks) and watch the live telemetry cards stream as `planner` → `coder` → `verifier` work inside `.harness-workspaces/run-...`.
4. Click **`View Full Evaluation`** to inspect the **4-Layer Scorecard**, then run **`Solo Generalist Agent (Baseline)`** (`solo-generalist`) on the same task to compare both in **Tab 5 (`5. A/B Matrix`)** and inspect the `v1.0.0 -> v1.1.0` upgrade diff in **Tab 6 (`6. AI Advisor`)**.

---

## Dual-Track External Project Workspace Deploy & Evaluate

You can deploy any blueprint directly into an external project directory, link an external documentation folder without copying files into your repo, and evaluate the real deliverables back inside Syzygy Harness. *(To install reusable user-level plugins or shareable `.zip` kits without `.harness-eval/`, see [Deploy as a Kit](KIT_DEPLOYMENT.md).)*

### Track A — Software Engineering (SDLC + MCP)
1. In **Tab 1 → `Compile` → `Deploy & Evaluate`**, pick **`Claude Code`**, **`Antigravity (AGY)`**, **`OpenCode v1`** (`opencode`), or **`OpenCode v2`** (`opencode_v2`) and deploy **`planner-coder-verifier`** (or **`security-bugfix-triage`** with `code-graph` MCP) to your target repo folder via **`1. Deploy & Link Docs`** (or `syzygy-harness compile <id> --harness <harness> --output /path/to/repo`, adding `--no-preserve-existing-memory` when a clean workspace memory reset is needed).
2. Inside the target workspace, verify installation with the universal built-in **`/verify-setup`** command (Claude Code / OpenCode) or *"Run the `verify-setup` skill"* (Antigravity), run your engineering prompt (or any custom slash command configured in **`Cmds`**), and wrap up with built-in **`/evaluate-project`** if desired.
3. Click **`2. Evaluate Project`** in Studio (or run `syzygy-harness evaluate-dir /path/to/repo`) to ingest `.harness-eval/telemetry.jsonl` (or local kit telemetry), auto-synthesize or run task verifiers (`pytest_pass`, `command_exit_code`, `git_diff_*`), and generate AI Advisor diagnoses.

### Track B — No-Code Business Analysis & Consulting (Zero Python Required in Target Folder)
1. In **Tab 1 → `Compile` → `Deploy & Evaluate`**, select **`technical-business-analyst`** (or **`business-consulting-firm`**).
2. Set **Target Project Workspace Folder** (e.g., `/path/to/ba-workspace`), optionally attach your own **External Reference Documentation Folder** (e.g., stakeholder notes, workshops, and governance docs), and pick a custom/no-code **Evaluation Benchmark Task** created in **Tab 2** (or leave task auto-detection enabled).
3. Click **`1. Deploy & Link Docs`**, then run the universal built-in **`/verify-setup`** command and `technical-business-analyst`'s blueprint-defined custom **`/generate-tba-pack`** command inside your harness (or *"Run the `verify-setup` / `generate-tba-pack` skill"* in Antigravity) to author your BA deliverables (`BOR_*.md`, `WORKFLOWS_AND_DELIVERY_DOCS.md`, `EPICS_AND_USER_STORIES.md`), followed by built-in **`/evaluate-project`**.
4. Click **`2. Evaluate Project`** (or `syzygy-harness evaluate-dir /path/to/ba-workspace --task <your-ba-task-id>`) to score **Connextra / Ron Jeffries' 3 Cs / Bill Wake's INVEST / BDD (`Given/When/Then`)**, **Mermaid diagram validity**, and **Markdown section & RTM coverage**—no Python installation needed in the target BA folder.

---

## Troubleshooting & Quick FAQ

- **"Failed to connect to backend" in Web Studio:** Confirm the FastAPI server is running and `http://127.0.0.1:8765/api/health` returns `{"status": "ok"}`.
- **No Claude/Antigravity/OpenCode CLI installed or no API key?** Select **`Simulated Sandbox Benchmark`** in Tab 3—runs still execute inside real Git worktrees with real Layer 1 deterministic checks and the offline `analytic_rubric_engine` judge.
- **`Start Execution Run` is locked / 409 Conflict:** Syzygy Harness enforces a single-flight execution lock so overlapping sandboxes cannot corrupt telemetry. Wait for the active run to finish, click **`Stop & Evaluate Now`**, or click **`Clear Stale`** (`DELETE /api/runs/stale`) in Tab 3.
- **Resetting local run history & sandboxes:** Delete `.harness-data/harnessforge.db` and `.harness-workspaces/` to clear historical runs while keeping all `blueprints/*.yaml` and `tasks/*.yaml` untouched.

---

**Navigation:** ← [Docs Hub](README.md) · Next: [Architecture & Capabilities →](ARCHITECTURE_AND_CAPABILITIES.md)
