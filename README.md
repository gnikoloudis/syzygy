<div align="center">

<img src="docs/assets/banner.svg" alt="Syzygy Harness Multi-Harness Agent Studio" width="100%" />

<h1>Syzygy Harness</h1>

<p><strong>Design multi-agent architectures visually or in YAML. Compile with dual-mode guardrails across Claude Code, Antigravity, OpenCode v1, and OpenCode v2. Benchmark, compare A/B, and evolve specs automatically.</strong></p>

<p>
  <a href="https://github.com/gnikoloudis/syzygy/releases/tag/v2.0.0"><img src="https://img.shields.io/badge/Release-v2.0.0-38bdf8.svg?style=flat-square" alt="Release v2.0.0" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-10b981.svg?style=flat-square" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/Python-%3E%3D3.10-3776ab.svg?style=flat-square&logo=python&logoColor=white" alt="Python >=3.10" />
  <img src="https://img.shields.io/badge/FastAPI-Pydantic%20v2-009688.svg?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI + Pydantic v2" />
  <img src="https://img.shields.io/badge/React%2018-React%20Flow%2012-61dafb.svg?style=flat-square&logo=react&logoColor=black" alt="React 18 + React Flow" />
  <img src="https://img.shields.io/badge/FastMCP-23%20Tools-a855f7.svg?style=flat-square" alt="FastMCP 23 Tools" />
  <a href="https://github.com/gnikoloudis/syzygy/stargazers"><img src="https://img.shields.io/github/stars/gnikoloudis/syzygy?style=flat-square&color=f59e0b" alt="GitHub Stars" /></a>
  <a href="https://github.com/gnikoloudis/syzygy/issues"><img src="https://img.shields.io/github/issues/gnikoloudis/syzygy?style=flat-square&color=ef4444" alt="GitHub Issues" /></a>
  <a href="https://github.com/gnikoloudis/syzygy/commits/main"><img src="https://img.shields.io/github/last-commit/gnikoloudis/syzygy?style=flat-square&color=6366f1" alt="Last Commit" /></a>
</p>

<p>
  <a href="docs/GETTING_STARTED.md">Getting Started</a> &bull;
  <a href="docs/ARCHITECTURE_AND_CAPABILITIES.md">Architecture</a> &bull;
  <a href="docs/COMPILERS_AND_IMPORTER.md">Compilers &amp; Importer</a> &bull;
  <a href="docs/KIT_DEPLOYMENT.md">Deploy as a Kit</a> &bull;
  <a href="docs/REFERENCE_CATALOGS.md">Catalogs &amp; API</a> &bull;
  <a href="docs/CONFIGURATION_AND_CONTRIBUTING.md">Config &amp; Contributing</a> &bull;
  <a href="docs/README.md">All Docs</a> &bull;
  <a href="RELEASE_NOTES.md">Release Notes</a> &bull;
  <a href="CHANGELOG.md">Changelog</a>
</p>

</div>

---

## Start Here — Choose Your Path

| If you are… | Start with |
| :--- | :--- |
| **New to Syzygy Harness** and want Studio running in 5 minutes | **[Getting Started](docs/GETTING_STARTED.md)** |
| **Business Analyst, PM, or Consultant** (zero code) | **[Non-Technical User Manual](docs/NON_TECHNICAL_USER_MANUAL.md)** |
| **Designing patterns, memory, skills, or slash commands** | **[Architecture & Capabilities](docs/ARCHITECTURE_AND_CAPABILITIES.md)** |
| **Compiling or reverse-compiling harness configs** | **[Compilers & Reverse-Compiler](docs/COMPILERS_AND_IMPORTER.md)** |
| **Packaging reusable Antigravity / OpenCode v1 & v2 kits** | **[Deploy as a Kit](docs/KIT_DEPLOYMENT.md)** |
| **Looking up blueprints, tasks, verifiers, CLI, REST, or FastMCP** | **[Reference Catalogs](docs/REFERENCE_CATALOGS.md)** |
| **Engineers & operators wanting deep per-tab workflows** | **[Full Technical User Guide](docs/USER_GUIDE.md)** |
| **Adding standalone semantic retry memory (LM Studio / Ollama)** | **[TaskOutcomeMemory Guide](docs/TASK_OUTCOME_MEMORY.md)** |
| **Configuring env vars, Judge modes, pricing, tests, or contributing** | **[Configuration & Contributing](docs/CONFIGURATION_AND_CONTRIBUTING.md)** |
| **Browsing every guide in one place** | **[Documentation Hub](docs/README.md)** |

---

## Why Syzygy Harness?

Designing production multi-agent systems by hand breaks down for three reasons:
1. **Fragmented Harness Configs:** **Claude Code** (`CLAUDE.md`, `.claude/`), **Antigravity** (`GEMINI.md`, `.agents/plugins/`), **OpenCode v1** (`opencode`, `.opencode/{agent,command,plugin}/`), and **OpenCode v2** (`opencode_v2`, `.opencode/{agents,commands,plugins}/`) each expect different directory layouts, frontmatter, hook payloads, permissions, and MCP schemas.
2. **Unenforced Prompt Diagrams:** Drawing an org chart in markdown does not stop a coordinator from bypassing a planner or skipping QA verification under token pressure.
3. **Guesswork Benchmarking:** Without deterministic outcome checks, per-node telemetry, and A/B baselines, you cannot prove whether a 4-agent team outperforms a solo prompt—or which change fixed a regression.

Syzygy Harness closes the entire loop in one local-first studio:

```mermaid
flowchart LR
    Design["1. Visual Studio or YAML\n(React Flow + 2-Way Sync)"] --> Compile["2. Multi-Harness Compiler\n(Claude Code / Antigravity / OpenCode v1 & v2\n+ .harness-eval/hook_runner.py)"]
    Compile --> Execute["3. Isolated Git Sandbox\nor External Workspace\n(Simulated / Headless / Interactive)"]
    Execute --> Evaluate["4. 4-Layer Evaluation Engine\n(45% Det + 20% Topo + 15% Eff + 20% Judge)"]
    Evaluate --> Matrix["5. Tab 5 A/B Matrix &\nTab 6 AI Advisor v2 YAML Diff"]
    Matrix -. "Apply Patch or Save v2" .-> Design
```

---

## Studio Visual Showcase

Syzygy Harness Studio is a 6-tab React 18 + React Flow workspace featuring **`2. Benchmark Tasks`**, a collapsible drag-resizable right rail (**`Inspect`** | **`Roles`**, **`Memory`**, **`Cmds`**, **`Models`** | **`YAML`**, **`Compile`** with **`Preview Files`**, **`Deploy & Evaluate`**, and **`Deploy Kit`** sub-tabs), the **Pattern Gallery (`+ New`)**, **Import Folder**, and an interactive **`? Guide`** drawer (shortcut `?`).

<table>
  <tr>
    <td width="50%" valign="top">
      <p><strong>1. Architecture Studio (Tab 1)</strong><br/><sub>Interactive React Flow canvas with <strong>6 color-coded node families</strong> (Orchestrator, Subagent, Skill, Guardrail Hook, Independent/Embedded MCP, and Rose <strong>Memory Store</strong>), Amber <code>/&lt;slug&gt;</code> command badges, 2-way YAML sync, <strong>Memory</strong> &amp; <strong>Cmds</strong> panels, and Node Inspectors.</sub></p>
      <a href="docs/assets/01-architecture-studio.png"><img src="docs/assets/01-architecture-studio.png" alt="Tab 1 Architecture Studio" width="100%" /></a>
    </td>
    <td width="50%" valign="top">
      <p><strong>2. Execute &amp; Trace (Tab 3)</strong><br/><sub>Pre-Flight readiness checks (<code>READY</code>), single-flight concurrency lock, and live coalesced timeline cards (<code>SessionStart</code>, <code>SubagentStart</code>, <code>PostToolUse</code>, <code>PreCompact</code>, <code>SessionStop</code>) plus copyable <code>execution.log</code>.</sub></p>
      <a href="docs/assets/02-execute-trace.png"><img src="docs/assets/02-execute-trace.png" alt="Tab 3 Execute and Trace" width="100%" /></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <p><strong>3. 4-Layer Evaluation Scorecard (Tab 4)</strong><br/><sub>Composite 0–100 KPI cards, Per-Node token/cost/latency breakdown, <strong>Blueprint Memory Telemetry (Layer 2)</strong>, 11 Layer 1 Deterministic Verifiers, and Layer 3 Rubric Judge + Human 1–5 star grading.</sub></p>
      <a href="docs/assets/03-evaluation-scorecard.png"><img src="docs/assets/03-evaluation-scorecard.png" alt="Tab 4 Evaluation Scorecard" width="100%" /></a>
    </td>
    <td width="50%" valign="top">
      <p><strong>4. A/B Matrix &amp; AI Advisor v2 Diff (Tabs 5 &amp; 6)</strong><br/><sub>Side-by-side multi-run A/B matrix with automated <code>WINNER</code> detection feeding Tab 6 AI Architecture Advisor diagnoses (<code>CRITICAL</code> / <code>WARNING</code> / memory) and color-coded Unified YAML Patches.</sub></p>
      <a href="docs/assets/04-ab-matrix-advisor.png"><img src="docs/assets/04-ab-matrix-advisor.png" alt="Tab 6 AI Architecture Advisor Unified YAML Diff" width="100%" /></a>
    </td>
  </tr>
</table>

---

## Quick Start (TL;DR)

No API key or external CLI is required—use **Simulated Sandbox Benchmark** mode offline.

```bash
git clone https://github.com/gnikoloudis/syzygy.git
cd syzygy
```

- **Windows One-Click Launcher:** Double-click **[`start_studio.bat`](start_studio.bat)** (starts backend `:8765`, Studio `:5173`, and opens your browser).
- **Manual Two-Terminal Launch (Cross-Platform):**

```bash
# Terminal 1 — FastAPI Backend (after creating backend/.venv & running `pip install -e ".[dev]"`)
cd backend && syzygy-harness serve

# Terminal 2 — React Flow Web Studio (after running `npm install` in frontend/)
cd frontend && npm run dev
```

See **[Getting Started](docs/GETTING_STARTED.md)** for full platform-specific install steps, your first 60-second benchmark, external workspace deploy/evaluate tracks, and troubleshooting.

---

## Documentation Map

- **Guides:** [Documentation Hub](docs/README.md) &bull; [Getting Started](docs/GETTING_STARTED.md) &bull; [Architecture & Capabilities](docs/ARCHITECTURE_AND_CAPABILITIES.md) &bull; [Compilers & Reverse-Compiler](docs/COMPILERS_AND_IMPORTER.md) &bull; [Deploy as a Kit](docs/KIT_DEPLOYMENT.md) &bull; [Configuration & Contributing](docs/CONFIGURATION_AND_CONTRIBUTING.md)
- **Manuals & Deep Dives:** [Full Technical User Guide](docs/USER_GUIDE.md) &bull; [Non-Technical User Manual](docs/NON_TECHNICAL_USER_MANUAL.md) &bull; [TaskOutcomeMemory Guide](docs/TASK_OUTCOME_MEMORY.md) ([Antigravity](docs/examples/antigravity.mcp_config.json) · [OpenCode v1](docs/examples/opencode.v1.json) · [OpenCode v2](docs/examples/opencode.v2.json))
- **Reference & Releases:** [Reference Catalogs](docs/REFERENCE_CATALOGS.md) &bull; [Release Notes (v2.0.0)](RELEASE_NOTES.md) &bull; [Changelog](CHANGELOG.md)

---

## License

Released under the **MIT License** — see [`LICENSE`](LICENSE) for details.

`Copyright (c) 2026 George Nikoloudis (@gnikoloudis)`
