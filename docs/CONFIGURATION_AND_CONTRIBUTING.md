← [Back to README](../README.md) · [Docs Hub](README.md) · [Getting Started](GETTING_STARTED.md) · [Architecture](ARCHITECTURE_AND_CAPABILITIES.md) · [Compilers](COMPILERS_AND_IMPORTER.md) · [Kits](KIT_DEPLOYMENT.md) · [Catalogs](REFERENCE_CATALOGS.md) · **Config & Contributing**

# Configuration, Contributing & Repository Structure

Environment variables, LLM-as-a-Judge configuration, token pricing & harness lock, development/test workflow, extension points, roadmap, and full directory map.

## Contents
- [Environment Variables & Configuration](#environment-variables--configuration)
- [Contributing & Development Guide](#contributing--development-guide)
- [Roadmap](#roadmap)
- [Repository Structure](#repository-structure)

---

## Environment Variables & Configuration

### Custom Harness CLI Paths
If your CLI binaries live outside standard `PATH` locations, override them before starting the backend:

| Environment Variable | Default | Purpose |
| :--- | :--- | :--- |
| `CLAUDE_BINARY` | `claude` | Path or binary name for Claude Code CLI |
| `OPENCODE_BINARY` | `opencode` | Path or binary name for OpenCode CLI |
| `AGY_BINARY` | `agy` | Path or binary name for Antigravity CLI |

### LLM-as-a-Judge Modes (`GET/PUT /api/evaluations/settings/judge`)
`JudgeProviderConfig` supports three evaluation modes in `../backend/app/evaluator/judge.py`:
- **`harness_cli`** *(default)*: Invokes the configured installed harness CLI (`claude_code`, `opencode`, or `antigravity`).
- **`api_key`**: Calls Anthropic, OpenAI, Gemini, OpenRouter, or Ollama directly via `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, or explicit `api_key` + optional `base_url` (e.g., `http://localhost:11434/v1`).
- **`heuristic_fallback`** *(auto-fallback when offline)*: Uses the deterministic `analytic_rubric_engine` (`harnessforge-rubric-v1`) for zero-latency, zero-cost scoring.

### Per-Provider Token Pricing & Harness Lock (`.harness-data/app_config.json`)
`AppUserConfig` persists `target_harness`, `harness_locked`, and `token_pricing` across `anthropic`, `google`, `opencode`, and `openai` tiers (`default`, `reasoning`, `coding`, `fast`, `free`) plus per-model ID overrides—editable via the Studio Settings modal or `PUT /api/config` (`POST /api/config/reset-pricing` restores defaults).

---

## Contributing & Development Guide

### Running the Test Suite & Build Checks

```bash
# Backend unit & integration test suite
# (backend/pyproject.toml sets testpaths = ["tests"] and asyncio_mode = "auto";
#  run from backend/ or pass `-c backend/pyproject.toml`. backend/tests/conftest.py
#  automatically isolates ~/.gemini/config and ~/.config/opencode for deterministic host-config tests.)
cd backend
pytest -v

# Frontend TypeScript check & production Vite build
cd ../frontend
npm run build
```

### Extension Points
- **New Blueprints:** Add validated YAML specs to `blueprints/` (schema in [`../backend/app/schemas/blueprint.py`](../backend/app/schemas/blueprint.py)).
- **New Canonical Patterns:** Register `PatternDefinition` metadata and scaffold wiring in [`../backend/app/patterns/registry.py`](../backend/app/patterns/registry.py).
- **New Deterministic Verifiers:** Extend `VerificationCheck` in [`../backend/app/schemas/task.py`](../backend/app/schemas/task.py) and `run_deterministic_verifiers` in [`../backend/app/evaluator/deterministic.py`](../backend/app/evaluator/deterministic.py).
- **New Harness Compilers:** Implement `HarnessAdapter` in `../backend/app/compilers/`.

---

## Roadmap

- [ ] Additional harness adapters (Cursor, Codex CLI, Windsurf)
- [ ] Containerized `Dockerfile` & `docker-compose.yml` multi-service startup
- [ ] Headless CI/CD GitHub Action runner for pull-request regression gates
- [ ] Live WebSocket/SSE trace replay scrubbing and multi-run trend charts

---

## Repository Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (blueprints, tasks, runs, evaluations)
│   │   ├── commands/       # Universal built-in slash command catalog, {{var}} renderer & scope resolver
│   │   ├── compilers/      # Claude Code, Antigravity, OpenCode v1 & v2 compilers, kits.py & hook_templates.py
│   │   ├── db/             # SQLite run/telemetry DB & YAML storage
│   │   ├── evaluator/      # 4-layer engine: deterministic, trajectory, judge, advisor + A/B matrix
│   │   ├── importers/      # Directory-to-architecture reverse-compiler + secret redaction
│   │   ├── mcp/            # FastMCP server (23 tools), standalone memory_mcp_server.py (3 tools) & 13-preset catalog
│   │   ├── patterns/       # 7 canonical + 6 legacy pattern registry & scaffolder
│   │   ├── runner/         # Isolated Git sandbox runner, transcript parsers & agent_loop.py (MCP retry loop)
│   │   ├── schemas/        # Pydantic v2 models (blueprint, task, evaluation)
│   │   ├── cli.py          # Typer CLI entrypoint (`syzygy-harness`, `syzygy-harness-mcp`, `task-outcome-mcp`, legacy `harnessforge`)
│   │   ├── config.py       # AppUserConfig, token pricing, JudgeProviderConfig & binary overrides
│   │   └── main.py         # FastAPI app & /api/health, /api/config routes
│   ├── tests/              # End-to-end pytest suites (conftest.py isolates ~/.gemini/config & ~/.config/opencode)
│   └── pyproject.toml
├── frontend/               # React 18 + TypeScript + Vite + Tailwind + React Flow 12 Studio
├── blueprints/             # Starter & custom YAML multi-agent blueprints
├── tasks/                  # Code & no-code benchmark tasks + sample_repos/ (9 starter repos)
├── demos/                  # 3 runnable end-to-end MCP workflow scripts
├── docs/
│   ├── assets/             # SVG hero banner & live Studio showcase screenshots
│   ├── examples/           # TaskOutcomeMemory client templates (Antigravity Ollama & OpenCode v1/v2 LM Studio)
│   ├── Agents Architecture.md
│   ├── Architecite-call.png
│   ├── Architecture-call.md
│   ├── Architecture.md
│   ├── ARCHITECTURE_AND_CAPABILITIES.md
│   ├── COMPILERS_AND_IMPORTER.md
│   ├── CONFIGURATION_AND_CONTRIBUTING.md
│   ├── GETTING_STARTED.md
│   ├── KIT_DEPLOYMENT.md
│   ├── NON_TECHNICAL_USER_MANUAL.md
│   ├── README.md
│   ├── REFERENCE_CATALOGS.md
│   ├── TASK_OUTCOME_MEMORY.md
│   └── USER_GUIDE.md
├── CHANGELOG.md            # Keep a Changelog release history
├── LICENSE                 # MIT License
├── README.md               # Scannable landing hub linking all docs pages
├── RELEASE_NOTES.md        # GitHub release summary for v2.0.0
└── start_studio.bat        # Windows one-click Studio launcher
```

---

**Navigation:** ← [Reference Catalogs](REFERENCE_CATALOGS.md) · [Docs Hub](README.md) · [Back to README](../README.md)
