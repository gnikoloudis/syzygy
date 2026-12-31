← [Back to README](../README.md) · [Docs Hub](README.md) · [Getting Started](GETTING_STARTED.md) · [Architecture](ARCHITECTURE_AND_CAPABILITIES.md) · [Compilers](COMPILERS_AND_IMPORTER.md) · [Kits](KIT_DEPLOYMENT.md) · **Catalogs** · [Config & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)

# Reference Catalogs

Live, verified reference tables for Syzygy Harness's git-tracked blueprints, benchmark tasks, deterministic verifiers, CLI commands, REST API routes, FastMCP server tools/presets, and end-to-end demos.

## Contents
- [1. Architecture Blueprints Catalog (22 Git-Tracked)](#1-architecture-blueprints-catalog-22-git-tracked)
- [2. Benchmark Tasks (5 Git-Tracked, 9 Sample Repos) & All 11 Verifier Types](#2-benchmark-tasks-5-git-tracked-9-sample-repos--all-11-verifier-types)
- [3. CLI Reference (`syzygy-harness`)](#3-cli-reference-syzygy-harness)
- [4. REST API Overview](#4-rest-api-overview)
- [5. FastMCP Server (23 Tools, 13 Presets, `mcp.json` & 3 Demos)](#5-fastmcp-server-23-tools-13-presets-mcpjson--3-demos)

---

## 1. Architecture Blueprints Catalog (22 Git-Tracked)

Verified via `git ls-files blueprints/`:

| Blueprint File (`blueprints/`) | ID | Pattern | Enforcement | Subagents | MCPs / Memory |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `business-consulting-firm.yaml` | `business-consulting-firm` | `generator-verifier-loop` | `dual` | 3 | — |
| `custom-sdlc.yaml` | `custom-sdlc` | `generator-verifier-loop` | `dual` | 5 | `codegraph` |
| `financial-market-news-analyst.yaml` | `financial-market-news-analyst` | `generator-verifier-loop` | `dual` | 5 | `sqlite`, `yahoofinance` |
| `gated-verification-system.yaml` | `gated-verification-system` | `gated-verification` | `dual` | 3 | — |
| `mcp-antigravity-fullstack-studio.yaml` | `mcp-antigravity-fullstack-studio` | `generator-verifier-loop` | `dual` | 4 | `code-graph`, `stitch`, `postgres` |
| `mcp-opencode-data-platform.yaml` | `mcp-opencode-data-platform` | `generator-verifier-loop` | `dual` | 3 | `context7`, `postgres`, `playwright` |
| `memory-augmented-sdlc-react-python.yaml` | `memory-augmented-sdlc-react-python` | `generator-verifier-loop` | `dual` | 3 | `code-graph`, `playwright` *(embedded; +single-box `kg_memory` [`memory-kg`], `project_memory`, `session_notes` + promote flow & 3 private stores)* |
| `memory-augmented-sdlc.yaml` | `memory-augmented-sdlc` | `generator-verifier-loop` | `dual` | 3 | `code-graph` *(+single-box `kg_memory` [`memory-kg`], `project_memory`, `session_notes` + promote flow)* |
| `obsidian-knowledge-team.yaml` | `obsidian-knowledge-team` | `generator-verifier-loop` | `dual` | 3 | *(single-box `obsidian_vault` [`memory-obsidian-vault`, `mcp_write_scope: AgentMemory/KnowledgeTeam`] + `session_notes` + promote flow)* |
| `obsidian-memory-sdlc.yaml` | `obsidian-memory-sdlc` | `generator-verifier-loop` | `dual` | 3 | `code-graph` *(+single-box `obsidian_vault` [`memory-obsidian-vault`, `mcp_write_scope: AgentMemory/SDLC`] + `session_notes` + promote flow)* |
| `parallel-specialist-swarm-custom.yaml` | `parallel-specialist-swarm-custom` | `parallel-swarm` | `dual` | 3 | — |
| `parallel-specialist-swarm.yaml` | `parallel-specialist-swarm` | `parallel-swarm` | `dual` | 3 | — |
| `planner-coder-verifier-custom.yaml` | `planner-coder-verifier-custom` | `generator-verifier-loop` | `dual` | 5 | `codegraph` |
| `planner-coder-verifier.yaml` | `planner-coder-verifier` | `sequential-pipeline` | `prompt` | 3 | `playwright`, `code-graph` |
| `sdlc-no-mem.yaml` | `sdlc-no-mem` | `generator-verifier-loop` | `dual` | 3 | `code-graph`, `harnessforge`; `project_memory`, `session_notes` *(file-only)* |
| `security-bugfix-triage.yaml` | `security-bugfix-triage` | `generator-verifier-loop` | `dual` | 3 | `code-graph` |
| `solo-generalist.yaml` | `solo-generalist` | `solo` | `dual` | 0 | — |
| `tdd-user-story-developer.yaml` | `tdd-user-story-developer` | `generator-verifier-loop` | `dual` | 3 | — |
| `technical-business-analyst-local.yaml` | `technical-business-analyst-local` | `generator-verifier-loop` | `dual` | 4 | `memory-store-1` |
| `technical-business-analyst-v1_1_0.yaml` | `technical-business-analyst-v1_1_0` | `generator-verifier-loop` | `dual` | 4 | — |
| `technical-business-analyst.yaml` | `technical-business-analyst` | `generator-verifier-loop` | `dual` | 4 | — |
| `to-do-sdlc.yaml` | `to-do-sdlc` | `generator-verifier-loop` | `dual` | 3 | `code-graph`, `playwright`; `project_memory`, `session_notes`, `kg_memory` |

---

## 2. Benchmark Tasks (5 Git-Tracked, 9 Sample Repos) & All 11 Verifier Types

### Benchmark Tasks (`tasks/*.yaml` — verified via `git ls-files "tasks/*.yaml"`)

| Task ID | Category | Difficulty | Verifiers |
| :--- | :--- | :--- | :--- |
| `feature-rate-limiter` | `feature` | `medium` | 2 (`pytest_pass`, `file_not_contains_regex`) |
| `fullstack-incident-tracker` | `feature` | `hard` | 5 (`pytest_pass`, `command_exit_code`, `git_diff_contains` x2, `memory_updated`) |
| `refactor-order-pricing` | `refactor` | `hard` | 2 (`pytest_pass`, `file_exists`) |
| `security-ast-bugfix-triage` | `bugfix` | `medium` | 3 (`file_contains_regex` x2, `pytest_pass`) |
| `tdd-user-story-implementation` | `bugfix` | `medium` | 3 (`file_exists` x2, `pytest_pass`) |

Starter sandboxes in `tasks/sample_repos/` (9 folders): `auth_service`, `client_saas_metrics`, `financial_analysis`, `incident_tracker`, `order_pricing`, `rate_limiter`, `tba_stakeholder_intake`, `tdd_calculator_service`, `vulnerable_auth_api`.

### All 11 Deterministic Outcome Verifier Types (`../backend/app/evaluator/deterministic.py`)

| Verifier `type` | Domain | What It Validates |
| :--- | :--- | :--- |
| `pytest_pass` | Code / Tests | Runs `pytest -v` (or custom command) with auto-detected/bootstrapped project `.venv` |
| `command_exit_code` | Build / Lint / Custom | Executes any shell command (`npm run build`, `npx tsc -b`, `ruff check`, etc.) and asserts exit code `0` |
| `file_exists` | General | Confirms `target_path` exists inside the sandbox/workspace |
| `file_contains_regex` | Code / Docs | Checks multiline regex `pattern` matches inside `target_path` |
| `file_not_contains_regex` | Code / Docs | Ensures forbidden patterns (e.g., `NotImplementedError`, `TODO`) do not appear in `target_path` |
| `git_diff_contains` | Git Audit | Asserts `git diff` matches `pattern` (e.g., expected modified filename or symbol) |
| `git_diff_max_lines` | Git Audit | Enforces minimal blast radius (`changed_lines <= max_lines`) |
| `user_story_invest_check` | No-Code BA | Audits Connextra format (`>=2`), 3 Cs (`EPIC-xx`/`US-xxx`, Developer rules, `>=2` BDD `Given/When/Then` + `TC-xxx`), all 6 INVEST terms, and DoR/DoD |
| `markdown_sections_present` | No-Code Docs | Verifies every comma-separated heading/section in `pattern` appears in `target_path` |
| `mermaid_diagram_valid` | No-Code Workflows | Validates fenced ```` ```mermaid ```` blocks (`flowchart`, `graph`, `sequenceDiagram`, `stateDiagram`, `erDiagram`) with edges (`-->` or `->>`) |
| `memory_updated` | Memory | Validates that target (or seeded/default) memory file exists, differs from initial seed SHA-256 hash, and optionally matches regex `pattern` |

---

## 3. CLI Reference (`syzygy-harness`)

Run via `syzygy-harness` (with `backend/.venv` activated) or `backend/.venv/Scripts/syzygy-harness.exe` (Windows) / `backend/.venv/bin/syzygy-harness` (macOS/Linux). Installed console script entries from `../backend/pyproject.toml`: `syzygy-harness`, `syzygy-harness-mcp`, `task-outcome-mcp`, plus legacy `harnessforge` and `harnessforge-mcp` aliases.

| Command | Purpose & Flags |
| :--- | :--- |
| `syzygy-harness serve [--host 127.0.0.1] [--port 8765] [--reload]` | Start the FastAPI backend server and initialize SQLite storage |
| `syzygy-harness list` | Print Rich tables of all blueprints (`blueprints/*.yaml`) and benchmark tasks (`tasks/*.yaml`) |
| `syzygy-harness compile <arch_id> [--harness claude_code\|antigravity\|opencode\|opencode_v2] [--output DIR] [--skip-global-mcp-duplicates/--include-global-mcp-duplicates] [--preserve-existing-memory/--no-preserve-existing-memory]` | Compile native harness files and optionally deploy directly into `DIR` (omitting global Antigravity MCP duplicates and preserving persistent memory files by default; pass `--no-preserve-existing-memory` to purge and re-seed) |
| `syzygy-harness import-dir <dir> [--harness auto\|antigravity\|claude_code\|opencode\|opencode_v2\|generic] [--plugin ID] [--id SLUG] [--name TITLE] [--dry-run] [--overwrite] [--redact/--no-redact] [--link-skills/--no-link-skills]` | Reverse-compile an existing directory into a validated blueprint YAML with secret redaction and portable skill embedding |
| `syzygy-harness run <arch_id> <task_id> [--harness ...] [--mode simulated_benchmark\|headless\|interactive] [--advisor/--no-advisor]` | Execute a benchmark in an isolated Git sandbox, score across 4 layers, and print AI Advisor v2 diff summary |
| `syzygy-harness evaluate-dir <project_dir> [--task TASK_ID]` | Evaluate a deployed project directory using `.harness-eval/` telemetry (or local kit telemetry fallback: `telemetry.jsonl`, `session_state.json`, `kit_meta.json`) & deliverables + AI Advisor |
| `syzygy-harness kit deploy <architecture_id> --harness\|-h <antigravity\|opencode\|opencode_v2> [--target\|-t global\|package_dir\|package_zip] [--telemetry-mode local_telemetry\|none\|full_harness_eval] [--kit-id SLUG] [--output\|-o PATH] [--disabled] [--preserve-memory/--no-preserve-memory] [--skip-global-mcp-duplicates/--include-global-mcp-duplicates] [--set-default-agent]` | Compile and install/export a standalone Antigravity or OpenCode (v1/v2) kit globally or as a portable directory/ZIP package (`local_telemetry` default) |
| `syzygy-harness kit list` | List globally installed Antigravity and OpenCode Syzygy Harness kits |
| `syzygy-harness kit uninstall <harness> <kit_id>` | Safely uninstall a globally installed Antigravity or OpenCode kit without touching unrelated user config or files |
| `syzygy-harness mcp start [--transport stdio\|sse\|streamable-http] [--port 8766]` | Start the FastMCP server (`stdio` default, `sse`, or `streamable-http`) |
| `syzygy-harness mcp memory-start` *(or `task-outcome-mcp`)* | Start the standalone 3-tool `TaskOutcomeMemory` stdio MCP server (`app.mcp.memory_mcp_server`) |
| `syzygy-harness mcp list` | Display all built-in MCP presets and host-detected MCP servers |

---

## 4. REST API Overview

Interactive Swagger UI is served at `http://127.0.0.1:8765/docs`.

| Group | Endpoints |
| :--- | :--- |
| **Health & Config** | `GET /api/health`, `GET /api/config`, `PUT /api/config`, `POST /api/config/reset-pricing` |
| **Blueprints, Organization, Patterns, Kits & Import** | `GET /api/blueprints`, `GET /api/blueprints/patterns`, `POST /api/blueprints/from-pattern`, `GET /api/blueprints/mcp-catalog`, `GET /api/blueprints/builtin-commands`, `GET /api/blueprints/organization`, `PUT /api/blueprints/order`, `POST /api/blueprints/categories`, `PUT /api/blueprints/categories/order`, `PATCH /api/blueprints/categories/{category_name}`, `DELETE /api/blueprints/categories/{category_name}`, `GET /api/blueprints/kits/installed`, `DELETE /api/blueprints/kits/installed/{harness}/{kit_id}`, `POST /api/blueprints/import-directory/preview`, `POST /api/blueprints/import-directory`, `GET /api/blueprints/{id}`, `PATCH /api/blueprints/{id}/metadata`, `POST /api/blueprints/{id}/clone`, `POST /api/blueprints`, `POST /api/blueprints/inspect-skill-dir`, `POST /api/blueprints/parse-skill-upload`, `POST /api/blueprints/convert-yaml`, `DELETE /api/blueprints/{id}`, `POST /api/blueprints/compile-preview`, `GET /api/blueprints/{id}/compile/{harness}`, `POST /api/blueprints/{id}/export` *(accepts `preserve_existing_memory`; returns `installed_commands`, `preserved_memory_files`, `purged_memory_files`)*, `POST /api/blueprints/{id}/kit/preview`, `POST /api/blueprints/{id}/kit/deploy`, `POST /api/blueprints/{id}/kit/download` *(standalone Antigravity & OpenCode v1/v2 kits; `local_telemetry` default)* |
| **Benchmark Tasks** | `GET /api/tasks`, `GET /api/tasks/{id}`, `POST /api/tasks`, `DELETE /api/tasks/{id}` |
| **Runs, Models & Telemetry** | `GET /api/runs/harnesses/status`, `GET /api/runs/harnesses/models`, `PUT /api/runs/harnesses/models`, `POST /api/runs/harnesses/models/sync`, `GET /api/runs`, `GET /api/runs/active`, `POST /api/runs/preflight`, `DELETE /api/runs/stale`, `GET /api/runs/{id}`, `POST /api/runs`, `POST /api/runs/{id}/stop`, `POST /api/runs/evaluate-directory`, `POST /api/runs/{id}/complete-interactive`, `GET /api/runs/{id}/telemetry`, `GET /api/runs/{id}/log`, `POST /api/runs/{id}/telemetry`, `GET /api/runs/{id}/stream` (SSE), `DELETE /api/runs/{id}`, `DELETE /api/runs` |
| **Evaluation, A/B & Advisor** | `POST /api/evaluations/runs/{id}/evaluate`, `POST /api/evaluations/runs/{id}/human-grade`, `POST /api/evaluations/compare`, `GET /api/evaluations/runs/{id}/advisor`, `POST /api/evaluations/runs/{id}/advisor/apply`, `GET /api/evaluations/settings/judge`, `PUT /api/evaluations/settings/judge` |

---

## 5. FastMCP Server (23 Tools, 13 Presets, `mcp.json` & 3 Demos)

### All 23 Exposed FastMCP Tools (`app.mcp.server`)

| Category | Tools |
| :--- | :--- |
| **Discovery (4)** | `list_architecture_patterns`, `list_mcp_catalog`, `list_blueprints_and_tasks`, `inspect_blueprint` |
| **Authoring & Import (7)** | `describe_and_build_system` *(accepts `commands_json`, skill `files`, & contradiction/command agent warnings)*, `save_blueprint`, `update_blueprint`, `delete_blueprint`, `validate_and_save_blueprint` *(warns on memory grant contradictions and unknown command `agent` / `assigned_agents`)*, `import_blueprint_from_directory`, `import_skill_directory` *(imports multi-file skill folder bundles into `SkillSpec.files`)* |
| **MCP Scope Management (3)** | `upsert_blueprint_mcp_server`, `convert_blueprint_mcp_scope`, `remove_blueprint_mcp_server` |
| **Memory Management (2)** | `upsert_blueprint_memory`, `remove_blueprint_memory` |
| **Deploy, Kits & Benchmark (5)** | `compile_and_deploy_system` *(supports `skip_global_mcp_duplicates=True` and `preserve_existing_memory=True`)*, `deploy_kit` *(standalone Antigravity & OpenCode v1/v2 global/package kit)*, `manage_installed_kits` *(list/uninstall global kits)*, `create_benchmark_task`, `run_benchmark_task` |
| **Evaluate & Advise (2)** | `evaluate_workspace_deliverables`, `get_advisor_recommendations` |

### 13 Built-In MCP Catalog Presets (`../backend/app/mcp/catalog.py`)
`sqlite` &bull; `yahoofinance` &bull; `code-graph` (`npx -y @sdsrs/code-graph@latest serve`) &bull; `stitch` &bull; `postgres` &bull; `github` &bull; `playwright` (`npx -y @playwright/mcp@latest --headless`) &bull; `filesystem` &bull; `memory-kg` &bull; `memory-sqlite` &bull; `memory-mem0` &bull; `memory-obsidian-vault` (`npx -y @bitbonsai/mcpvault@latest ${OBSIDIAN_VAULT_PATH}`) &bull; `memory-obsidian-rest` (`uvx mcp-obsidian`) *(plus automatic host detection from workspace `mcp.json`, `.agent/mcp.json`, `.agents/mcp.json`, `opencode.json`, `~/.codegraphcontext/mcp.json`, and global Antigravity `~/.gemini/config/mcp_config.json` + enabled `~/.gemini/config/plugins/*/{mcp_config.json,.mcp.json}`)*.

### Cross-Platform `mcp.json` Configuration
Replace `/path/to/syzygy-harness` with your local clone path (on Windows, use `C:/path/to/syzygy-harness/backend/.venv/Scripts/python.exe` with forward slashes). Optional top-level `"timeout"` (integer ms, e.g., `240000` for slow local LLM MCP servers) is supported natively on every server entry; for the standalone 3-tool retry-memory server (`app.mcp.memory_mcp_server`), see [`TASK_OUTCOME_MEMORY.md`](TASK_OUTCOME_MEMORY.md):

```json
{
  "mcpServers": {
    "syzygy-harness": {
      "command": "/path/to/syzygy-harness/backend/.venv/bin/python",
      "args": ["-m", "app.mcp.server"],
      "cwd": "/path/to/syzygy-harness/backend",
      "timeout": 240000
    }
  }
}
```

### 3 Runnable End-to-End MCP Demos (`../demos/`)

```bash
# Demo 1: Financial Market & News Correlation (SQLite + YahooFinance MCP)
python demos/demo_1_financial_analysis.py

# Demo 2: Complete TDD Pipeline (User Story -> Red Tests -> Green Code -> Pytest)
python demos/demo_2_tdd_pipeline.py

# Demo 3: Security & Bugfix Triage (Code-Graph AST + Pytest Verifiers)
python demos/demo_3_security_triage.py
```

---

**Navigation:** ← [Deploy as a Kit](KIT_DEPLOYMENT.md) · Next: [Configuration & Contributing →](CONFIGURATION_AND_CONTRIBUTING.md)
