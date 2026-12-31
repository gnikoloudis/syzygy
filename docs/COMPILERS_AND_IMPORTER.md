← [Back to README](../README.md) · [Docs Hub](README.md) · [Getting Started](GETTING_STARTED.md) · [Architecture](ARCHITECTURE_AND_CAPABILITIES.md) · **Compilers** · [Kits](KIT_DEPLOYMENT.md) · [Catalogs](REFERENCE_CATALOGS.md) · [Config & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)

# Multi-Harness Compilation, Dual-Mode Enforcement & Reverse-Compiler

How Syzygy Harness compiles a single `AgentArchitecture` YAML into native harness configurations across **Claude Code**, **Antigravity**, **OpenCode v1**, and **OpenCode v2**—and reverse-compiles existing repositories back into blueprints.

## Contents
- [Compilation Pipeline Overview](#compilation-pipeline-overview)
- [Enforcement Modes (`topology.enforcement_mode`) & Native Memory Compilation](#enforcement-modes-topologyenforcement_mode--native-memory-compilation)
- [OpenCode v1 vs. v2 & Least-Privilege Hardening](#opencode-v1-vs-v2--least-privilege-hardening)
- [Antigravity Global MCP Deduplication, 64-Char Guard & Top-Level `timeout`](#antigravity-global-mcp-deduplication-64-char-guard--top-level-timeout)
- [Directory-to-Architecture Reverse-Compiler](#directory-to-architecture-reverse-compiler)

---

## Compilation Pipeline Overview

A single declarative `AgentArchitecture` YAML specification compiles cleanly to native files across all four targets (`claude_code`, `antigravity`, `opencode`, `opencode_v2`) while injecting a shared `.harness-eval/` state-machine, memory seed, and telemetry runtime:

```mermaid
flowchart TD
    BP["Single AgentArchitecture YAML\n(Orchestrator, Subagents, Roles, Skills,\nHooks, MCPs, Memory Stores)"] --> Mode{"Topology Enforcement Mode\nprompt | hook | dual"}

    Mode --> CC["Claude Code Compiler\nCLAUDE.md (@imports), .claude/agents/*.md (memory:),\n.claude/skills/**, .claude/commands/*.md,\n.claude/settings.local.json (SessionStart/PreCompact), .mcp.json"]
    Mode --> AGY["Antigravity Compiler\nGEMINI.md, .agents/plugins/<id>/plugin.json,\nmcp_config.json, hooks.json, rules/AGENTS.md,\nrules/MEMORY.md, agents/*.md, skills/** (incl. /commands), .harness-eval/"]
    Mode --> OC1["OpenCode v1 (opencode)\nAGENTS.md, opencode.json (agent/permission/mcp),\n.opencode/{agent,command,plugin}/ + HarnessForgeEvalPlugin"]
    Mode --> OC2["OpenCode v2 (opencode_v2)\nAGENTS.md, opencode.json (default_agent/agents/permissions/mcp.servers),\n.opencode/{agents,commands,plugins}/ + setup(ctx) telemetry"]

    CC --> Eval["Shared Runtime Guardrails, Memory & Telemetry (.harness-eval/)\nhook_runner.py | topology_config.json | state.json | telemetry.jsonl | memory/"]
    AGY --> Eval
    OC1 --> Eval
    OC2 --> Eval
```

---

## Enforcement Modes (`topology.enforcement_mode`) & Native Memory Compilation
- **`prompt`**: Compiles explicit routing tables, subagent invocation contracts, permission rules, and memory access policies into `CLAUDE.md` / `rules/AGENTS.md` + `rules/MEMORY.md` / `AGENTS.md`.
- **`hook`**: Enforces tool boundaries, orchestrator write restrictions, edge ordering, retry caps, least-privilege `R`/`RW` memory paths, shell allowlist chaining guards (`SHELL_CHAIN_METACHAR_RE`), and dynamic `bypass_stop_gate_commands` Stop-gate bypasses via `.harness-eval/hook_runner.py`, `.harness-eval/topology_config.json`, and `.harness-eval/state.json`.
- **`dual`** *(default)*: Combines prompt contracts with deterministic runtime hook enforcement and live telemetry emission to `.harness-eval/telemetry.jsonl` (and HTTP SSE when Studio is running).
- **Native Harness Memory Targets:** Compiles `CLAUDE.md` `@import` memory references (strictly for preload-eligible shared file stores passing `should_preload_memory_store`) + subagent `memory:` frontmatter + `autoMemoryEnabled` + `SessionStart`/`PreCompact` hooks for **Claude Code**, `.agents/plugins/<id>/rules/MEMORY.md` for **Antigravity**, `opencode.json["instructions"]` (preload-eligible shared file stores only) + OpenCode V1/V2 compaction/write guards for **OpenCode**, and shared `.harness-eval/memory/` seeds with SHA-256 `memory_seed_hashes` (while keeping non-preloaded stores on-demand and stripping `seed_content` > `8 KiB` from `topology_config.json` with full seed files preserved on disk).

---

## OpenCode v1 vs. v2 & Least-Privilege Hardening

Both V1 (`opencode`) and V2 (`opencode_v2`) compile turn budgets as `steps` (never `max_turns`), subagents as `mode: subagent`, path-scoped file-memory `write`/`edit` exceptions (allowing writes solely to authorized `writable_memory_paths` when `allow_write=False`), narrowed read-only MCP tool permissions (`memory-kg` allowlists or generic write-verb denies), portable workspace-root stdio MCP `cwd` handling, `external_directory: "ask"`, `execute` lockdown when restricted, and orphan root `mcp.json` cleanup (`opencode.json` authoritative).

- **OpenCode v1 (`opencode`)**: Emits `.opencode/{agent,command,plugin}/`, `opencode.json["agent"]`, `permission` map, flat `mcp`, and `HarnessForgeEvalPlugin`.
- **OpenCode v2 (`opencode_v2`)**: Emits `.opencode/{agents,commands,plugins}/`, `default_agent`, `agents`, ordered `permissions` rules (`shell` exact + `cmd *` allowlists with metacharacter denies), `mcp.servers`, and `setup(ctx)` (`experimental.stopping` + `session.idle`/`session.execution.*`) wired directly to `.harness-eval/hook_runner.py`.

---

## Antigravity Global MCP Deduplication, 64-Char Guard & Top-Level `timeout`

- **Global MCP Deduplication:** By default (`skip_global_mcp_duplicates=True`), Antigravity compilation preserves full MCP docs/frontmatter while omitting servers already declared in `~/.gemini/config/mcp_config.json` or enabled `~/.gemini/config/plugins/*` from `.agents/plugins/<id>/mcp_config.json`, emits plugin-local `.agents/plugins/<id>/.harness-eval/` hook runtime files, attributes child conversations per `conversationId`, and overlays real `PLANNER_RESPONSE` token/cost usage from transcripts.
- **64-Char Tool-Name Guard:** Post-deduplication, `check_antigravity_mcp_tool_name_limits()` validates emitted plugin servers without silent renaming—checking `^[a-zA-Z0-9_-]+$`, Antigravity's 64-character `mcp_<plugin>_<server>_<tool>` limit (plus a `24`-character minimum remaining tool budget for unknown/custom servers), and misplaced `env.timeout` keys.
- **First-Class Top-Level `timeout`:** `MCPServerSpec.timeout` (integer ms) compiles cleanly across `.mcp.json` (Claude Code), `mcp_config.json` (Antigravity), and `opencode.json` (`opencode` & `opencode_v2`) for local and remote MCPs, compacts `timeout: None` out of `blueprint_to_yaml`, and round-trips through `frontend/src/utils/mcpJson.ts` and `directory_importer.py`.

---

## Directory-to-Architecture Reverse-Compiler

Already have agents configured in an existing repository? Syzygy Harness includes a deterministic + heuristic reverse-compiler (`../backend/app/importers/directory_importer.py`), invoked via **`Import Folder`** in Studio, `syzygy-harness import-dir`, or FastMCP `import_blueprint_from_directory`:
- **Auto-detects** Antigravity (`.agents/plugins/*`, `GEMINI.md`), Claude Code (`CLAUDE.md`, `.claude/`, `.mcp.json`), **OpenCode v1** (`.opencode/{agent,command,plugin}` / `opencode.json["agent"]`), **OpenCode v2** (`.opencode/{agents,commands,plugins}` / `opencode.json["agents","permissions","mcp.servers"]`), or generic `AGENTS.md` / `mcp.json` layouts.
- **Lossless Round-Trip + Heuristic Memory & Command Detection:** Restores exact topology patterns, `pattern_config`, edge semantics, `commands` (overrides, `assigned_agents`, `bypass_stop_gates`), and shared/private memory configs (including `mcp_write_scope`) when `.harness-eval/topology_config.json` is present—or heuristically detects `MEMORY.md` / `CLAUDE.local.md` / `.claude/MEMORY.md`, subagent `memory:` frontmatter, `autoMemoryEnabled`, OpenCode extra `instructions`, memory MCPs (`memory-kg`, `server-memory`, `mem0`, `obsidian`, `mcpvault`), read-only MCP tool allowlists, scoped `allow_write=False` memory permissions, deduplicated `allowed_commands`, and Section 5b / `## Assigned Commands` / `# Command: /<slug>` slash commands (preserving customized/disabled built-in overrides while omitting unmodified built-ins).
- **Automatic Secret Redaction:** Replaces literal tokens, API keys, passwords, and bearer headers in MCP `env`/`headers` with safe `${ENV_VAR}` placeholders (`--redact` enabled by default).
- **Portable Multi-File Skill Bundles:** Preserves multi-file skill folders (`SKILL.md` + `references/`, `scripts/`, `assets/`) embedded portably inside `SkillSpec.files` (and optionally linked via `SkillSpec.source_dir`).

---

**Navigation:** ← [Architecture & Capabilities](ARCHITECTURE_AND_CAPABILITIES.md) · Next: [Deploy as a Kit →](KIT_DEPLOYMENT.md)
