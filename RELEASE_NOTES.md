# Syzygy Harness v2.0.0 Release Notes

**Release Date:** 2026-12-20

**Syzygy Harness v2.0.0** (formerly **HarnessForge**) is a major release introducing full **Blueprint Library Management**, first-class **OpenCode v2 (`opencode_v2`)** parity alongside **OpenCode v1 (`opencode`)**, **Claude Code**, and **Antigravity (`agy`)**, **unified single-box Memory & Memory-to-Memory Flows** with **Obsidian MCP** support and smart startup-context preloading, **portable multi-file Skill Bundles**, **unified Built-In & Custom Slash Commands**, a visual **Shell Command Policy Editor**, standalone **`TaskOutcomeMemory` MCP** with async agent retry loops, and a redesigned **two-tier Studio header & collapsible right rail**.

---

## Release Highlights

### 1. Project Rename: HarnessForge → Syzygy Harness
- Rebranded repository and package metadata to **Syzygy Harness** (`https://github.com/gnikoloudis/syzygy`, `syzygy-harness`, `syzygy-harness-studio`).
- Ships dual CLI entrypoints (`syzygy-harness`, `syzygy-harness-mcp`) while preserving backward-compatible `harnessforge` / `harnessforge-mcp` aliases and `task-outcome-mcp`.
- Updated default `api_version` on `AgentArchitecture` and `TaskSpec` to `"syzygy-harness/v1"` while continuing to accept legacy `"harnessforge/v1"` YAML files on load.

### 2. Blueprint Library Management (Categories, Ordering, Pinning, Search & Clone)
- **Hybrid Persistence:** Portable blueprint metadata (`category`, `tags`, `description`, `version`, `name`) lives in `blueprints/*.yaml` (compacting `category: None`), while workspace-local organization (`categories`, `order`, `pinned`) persists atomically in `.harness-data/app_config.json`—so reordering or pinning never dirties preset YAML files.
- **Fast Retrieval & Sidebar UX (`BlueprintSidebar.tsx`):** Instant search across name, ID, description, category, and tags; horizontally scrollable filter chips (`All`, `Pinned`, categories with total counts, `Uncategorized`); inline **Category Manager** (create, rename, non-destructive delete, separate drag-and-drop and `↑`/`↓` reorder); persisted collapsible groups; pin-to-top; and native HTML5 drag-and-drop + `↑`/`↓` reordering.
- **Details & Clone Modal (`BlueprintMetadataModal.tsx`):** Diff-only metadata patching (`PATCH /api/blueprints/{id}/metadata`), quick inline category creation, tag pill editor, pin toggle, and collision-free cloning (`POST /api/blueprints/{id}/clone`) inserted right after the source blueprint.
- **REST API & Lifecycle Hygiene:** Added `/api/blueprints/organization`, `/api/blueprints/order`, `/api/blueprints/categories`, `/api/blueprints/categories/order`, `/api/blueprints/categories/{category_name}`, `/metadata`, and `/clone`, plus deterministic `list_blueprints()` sorting and automatic delete/rename ID migration.

### 3. 4 Target Harnesses, OpenCode v1/v2 Parity & Hardening
- **Claude Code, Antigravity (`agy`), OpenCode v1 (`opencode`), and OpenCode v2 (`opencode_v2`):** Compile one declarative blueprint into native layouts—V1 emits `.opencode/{agent,command,plugin}/` (`HarnessForgeEvalPlugin`), while V2 emits `.opencode/{agents,commands,plugins}/`, `default_agent`, ordered `permissions` rules (`shell`), `mcp.servers`, and `setup(ctx)` telemetry (`experimental.stopping`).
- **Least-Privilege & Shell Hardening:** Standardized `steps` turn budgets and `mode: primary`/`subagent`, scoped file-memory `write`/`edit` exceptions for read-only agents, narrowed read-only MCP tool allowlists/denies, swept orphan root `mcp.json` on OpenCode deployments, and added `SHELL_CHAIN_METACHAR_RE` guards.
- **Windows Console Suppression:** Added `windowsHide: true` and `backend/.venv` lookup in OpenCode plugins, startup `session.idle` guard (`lastHandledStopSeq = 0`), `-WindowStyle Hidden` PowerShell `cwd` wrappers, and `CREATE_NO_WINDOW` flags across Python subprocess calls.

### 4. Unified Single-Box Memory, Obsidian MCP & Startup Preload Policy
- **Embedded Single-Box Memory Stores & Memory-to-Memory Flows:** Embed `mcp_server` directly inside Rose `Memory Store` nodes (no duplicate standalone MCP boxes) and connect `MemoryFlowSpec` edges (`promote`, `summarize`, `sync`, `archive`) with `PreCompact` reminders, `written_memory_store_ids` tracking, and optional `Stop` write gates.
- **First-Class Obsidian MCP Memory:** Added `memory-obsidian-vault` and `memory-obsidian-rest` presets (13 total built-in MCP presets) and fail-closed `mcp_write_scope` subfolder protection.
- **Startup Context Preload Policy (`preload_in_context`):** Auto mode preloads only compact (`<= 64 KiB`) persistent non-`working` Markdown file stores into startup instructions while keeping JSON, `working`, `session`, and `> 64 KiB` stores on demand via `/recall` or `read` (and strips `seed_content > 8 KiB` from `topology_config.json` while keeping full seed files and `memory_seed_hashes` intact).
- **Safe Memory Preservation & Purge:** `preserve_existing_memory` (default `True` on deploy, `False` in sandboxes) exposed across Studio **Deploy & Evaluate**, API, CLI, and FastMCP with traversal/reparse-link-safe cleanup.
- **Contradiction Reconciliation:** Automatic wording reconciliation and 1-click **Fix Wording** action in `MemoryManagerPanel.tsx` when `read_write` grants conflict with read-only instructions.

### 5. Portable Skill Bundles, Unified Slash Commands, Shell Policy Editor & Conditional Routing
- **Portable Multi-File Skill Bundles (`SkillFileSpec`, `SkillBundleEditor`):** Embed UTF-8 or base64 binary assets (`1 MB`/file, `5 MB`/bundle, `100` files) inside blueprints via browser folder upload, local **Import & Embed**, or the **21st FastMCP tool** `import_skill_directory`, with missing-reference `+ Create` stubs, binary preview, traversal-safe deploy, and 4-harness stale sweeps.
- **Unified Built-In & Custom Slash Commands (`CommandSpec`):** Shipped `/verify-setup` (splitting *Configuration Integrity* vs. *Workspace Environment Preconditions*) and `/evaluate-project` alongside blueprint-defined custom commands (such as `/generate-tba-pack`), sparse overrides, single-pass `{{var}}` templating, `$ARGUMENTS` pass-through, dynamic Stop-gate bypasses, and Amber `/<slug>` canvas badges.
- **Visual Shell Command Policy Editor:** Reusable `ShellCommandsPolicyEditor` across Orchestrator, Subagent, Role, and Create Subagent flows with newline-only parsing (preserving Windows backslashes), canvas/role count badges, and importer diagnostic previews.
- **Conditional Skill Routing:** Custom edge conditions emit `*Trigger*` routing clauses while keeping `SkillSpec.description` clean across 4-harness round-trip imports.

### 6. Standalone `TaskOutcomeMemory` MCP, Antigravity Guards & Transcript Accounting
- **Standalone `TaskOutcomeMemory` MCP Server (3 tools) & Async Agent Retry Loop:** Zero-extra-dependency stdio `MCPServer("TaskOutcomeMemory")` exposing `record_outcome`, `recall_outcomes`, and `prepare_retry_plan` backed by SQLite float32 vectors, Ollama/LM Studio OpenAI-compatible client, `syzygy-harness mcp memory-start` / `task-outcome-mcp` entrypoints, and `docs/examples/` templates.
- **Antigravity 64-Char Tool-Name Guard & Top-Level MCP `timeout`:** Post-deduplication `check_antigravity_mcp_tool_name_limits()` checks `^[a-zA-Z0-9_-]+$`, the 64-character `mcp_<plugin>_<server>_<tool>` limit, and misplaced `env.timeout` keys; first-class `MCPServerSpec.timeout` (integer ms) compiles cleanly across Claude Code, Antigravity, and OpenCode v1/v2.
- **Global MCP Deduplication & Plugin-Local Transcript Accounting:** Reuses `~/.gemini/config` global MCPs by default (`skip_global_mcp_duplicates=True`), emits plugin-local `.harness-eval/`, attributes child conversations per `conversationId`, and overlays real `PLANNER_RESPONSE` token/cost usage.

### 7. Studio UX Overhaul: Two-Tier Header & Collapsible Right Rail
- **Two-Tier Header (`AppHeader.tsx`):** Responsive command bar + scrollable pipeline navigation strip.
- **Collapsible & Drag-Resizable Right Rail (`StudioRightRail.tsx`):** Always-visible `60px` outer-right icon rail (`Inspect` | `Roles`, `Memory`, `Cmds`, `Models` | `YAML`, `Compile`) with `360–780px` drag-resizable pane persisted in `localStorage` and split **`Preview Files` / `Deploy & Evaluate`** sub-tabs.

---

## At-a-Glance Numbers

| Metric | Verified v2.0.0 Count | Details |
| :--- | :---: | :--- |
| **Target Harnesses** | **4** | Claude Code, Antigravity (`agy`), OpenCode v1 (`opencode`), OpenCode v2 (`opencode_v2`) |
| **Architecture Patterns** | **7 + 6** | 7 canonical patterns + 6 classic/legacy topologies |
| **Canvas Node Types** | **6** | Orchestrator, Subagent, Skill, Guardrail Hook, Independent/Embedded MCP, Memory Store |
| **Deterministic Verifiers** | **11** | Code (`pytest_pass`, `command_exit_code`, git diff), files, BA/INVEST/Mermaid, `memory_updated` |
| **FastMCP Server Tools** | **21 + 3** | 21 core `syzygy-harness` FastMCP tools + 3 standalone `TaskOutcomeMemory` tools |
| **Built-In MCP Presets** | **13** | 8 general/dev presets + `memory-kg`, `memory-sqlite`, `memory-mem0`, `memory-obsidian-vault`, `memory-obsidian-rest` |
| **Git-Tracked Blueprints** | **22** | Declarative starter & showcase blueprints under `blueprints/` |
| **Benchmark Tasks** | **9** | Code, security, TDD, financial, consulting, and no-code BA tasks across 8 sample repos |
| **Automated Test Suite** | **254** | Passing `pytest` integration & unit tests across compilers, memory, importer, management, evaluator, API & MCP |

---

## Quick Start

```bash
git clone https://github.com/gnikoloudis/syzygy.git
cd syzygy
```

**Backend (Windows PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
syzygy-harness serve
```

**Backend (macOS / Linux):**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
syzygy-harness serve
```

**Frontend (second terminal, all platforms):**
```bash
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** (or double-click `start_studio.bat` on Windows), select **`SDLC`** (`planner-coder-verifier`) or **`Memory-Augmented SDLC (React+Python)`**, and run your first **Simulated Sandbox Benchmark** without needing any external CLI or API key.

---

## Documentation & Links

- **[Changelog](CHANGELOG.md)** — Full `v2.0.0` and historical `v1.0.0` release history
- **[README](README.md)** — Architecture overview, quick start, and complete reference catalogs
- **[Non-Technical User Manual](docs/NON_TECHNICAL_USER_MANUAL.md)** — Plain-English guide for BAs, PMs, and consultants
- **[Full Technical User Guide](docs/USER_GUIDE.md)** — Deep-dive YAML, CLI, API, and FastMCP manual
- **[TaskOutcomeMemory Guide](docs/TASK_OUTCOME_MEMORY.md)** — Standalone outcome-recall MCP server & retry loop setup
- **[MIT License](LICENSE)** — Open-source license
