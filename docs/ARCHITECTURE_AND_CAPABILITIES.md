← [Back to README](../README.md) · [Docs Hub](README.md) · [Getting Started](GETTING_STARTED.md) · **Architecture** · [Compilers](COMPILERS_AND_IMPORTER.md) · [Kits](KIT_DEPLOYMENT.md) · [Catalogs](REFERENCE_CATALOGS.md) · [Config & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)

# Architecture & Core Capabilities

Deep overview of Syzygy Harness's declarative `AgentArchitecture` building blocks: topology patterns, semantic edges, first-class memory, portable multi-file skill bundles, library organization, and unified slash commands.

## Contents
- [7 Canonical Architecture Patterns (+ 6 Classic Patterns)](#7-canonical-architecture-patterns--6-classic-patterns)
- [8 Semantic Edge Types](#8-semantic-edge-types)
- [First-Class Blueprint Memory](#first-class-blueprint-memory)
- [Portable Multi-File Skill Bundles](#portable-multi-file-skill-bundles)
- [Blueprint Library Management](#blueprint-library-management)
- [Unified Built-In & Custom Slash Commands](#unified-built-in--custom-slash-commands)

---

## 7 Canonical Architecture Patterns (+ 6 Classic Patterns)

Scaffold any canonical pattern in one click from **`+ New`** in the Studio, via `POST /api/blueprints/from-pattern`, or through the `list_architecture_patterns` / `describe_and_build_system` MCP tools:

| Pattern ID | Pattern Name | Control Topology | Core Strength & Tunable `pattern_config` |
| :--- | :--- | :--- | :--- |
| `orchestrator-workers` | **Orchestrator–Workers** | Centralised Top-Down | Parallel fan-out, shared task ledger, `synthesized_merge` aggregation |
| `gated-verification` | **Gated / Continuous Verification** | Conditional Loop | Objective score gate (`score_threshold=0.70`), `max_iterations=5`, human escalation |
| `planner-worker` | **Planner–Worker (Context-Bounded)** | Two-Phase Hierarchy | Partitioned root goals into isolated `AND` / `OR` / `LEAF` subtrees (`max_tree_depth=3`) |
| `artifact-only-pipeline` | **Artifact-Only Staged Pipeline** | Staged Sequential | Strict compact schema handoffs (`WHAT/WHY/HOW`), `no_shared_history=True` (~84% token savings) |
| `swarm-p2p` | **Swarm / Decentralized (P2P)** | Decentralised | Direct peer handoffs, shared `.harness-eval/blackboard.md`, `deadlock_guard` & handoff cap (`8`) |
| `debate-consensus` | **Debate / Multi-Agent Consensus** | Competitive / Deliberative | Red/Blue adversarial challenge rounds (`max_debate_rounds=3`) adjudicated by a Consensus Judge |
| `neuro-symbolic` | **Hybrid Neuro-Symbolic (LLM + Harness)** | Tool-Execution Loop | Tightly coupled LLM synthesis + deterministic compiler/pytest/SAST/OPA repair cycles (`max_repair_cycles=5`) |

> **6 Classic / Legacy Patterns** are also supported for backwards compatibility and quick templates: `solo`, `sequential-pipeline`, `generator-verifier-loop`, `parallel-swarm`, `router-dispatcher`, and `hierarchical-custom`.

---

## 8 Semantic Edge Types

Every directed workflow arrow (`TopologyEdge`) carries an explicit `order` (`1..N`), `required` vs. conditional flag, `max_loops` cap (`1–100`), optional `artifact_schema`, and one of **8 semantic edge types**:
`handoff` &bull; `return` &bull; `loopback` &bull; `peer` &bull; `gate_pass` &bull; `gate_escalate` &bull; `artifact` &bull; `tool_signal`

---

## First-Class Blueprint Memory

Syzygy Harness models persistent and ephemeral agent memory directly inside `AgentArchitecture` YAML and on the Studio canvas:
- **3 Backends, Single-Box Embedded MCPs & 4 Memory Kinds:** Declare `file` (`.md`/`.json`), `native` (`project`/`user`/`local` harness memory), or self-contained single-box `mcp` (`MemoryStoreSpec.mcp_server` inline—supporting optional top-level `timeout` in ms—for Obsidian Vault, Obsidian REST API, Knowledge Graph, SQLite, Mem0, or custom MCP backends such as standalone [`TaskOutcomeMemory`](TASK_OUTCOME_MEMORY.md) with no duplicate Purple `MCP` canvas node required) across **`semantic`**, **`episodic`**, **`working`**, and **`procedural`** memory kinds (`persistent` or `session` lifetime).
- **Shared + Agent-Private Scoping, Memory-to-Memory Flows (`memory_flows`) & Least-Privilege `R` / `RW` Enforcement:** Share stores via `memory_stores` + `memory_access` (`read` [`R`] or `read_write` [`RW`]) or scope private stores inside an agent (`private_memory`). Connect Memory → Memory edges (`MemoryFlowSpec`: `promote`, `summarize`, `sync`, `archive`) with triggers (`on_stop_or_compact`, `on_stop`, `on_compact`, `on_demand`), optional executor assignment, and hard Stop write gates (`require_target_write_on_stop`). Optional `mcp_write_scope` enforces full-store reads alongside fail-closed subfolder-scoped writes across `.harness-eval/hook_runner.py`, OpenCode's TS plugin, and `trajectory.py`.
- **Smart Startup-Context Preloading, `/remember` & `/recall` Skills + Compaction/Stop Flush Lifecycle:** `should_preload_memory_store()` (`preload_in_context`, mirrored in `shouldPreloadMemoryStore`) auto-preloads compact (`<= 64 KiB`) persistent non-`working` Markdown stores at startup while keeping `json`, `working`, `session`, and `> 64 KiB` file stores on-demand via `/recall` or `read` (and capping `topology_config.json` `seed_content` at `8 KiB` while keeping full seed files on disk). Automatically synthesizes `/recall` and `/remember` skills (including active Memory-to-Memory Flow instructions) when enabled, injects `SessionStart` recall reminders, surfaces active flows in `PreCompact`, and tracks `written_memory_store_ids` at runtime for `Stop` flow verification.
- **Safe Workspace Persistence vs. Clean Sandbox Seeding:** Re-deploying into an existing workspace preserves persistent memory files by default (`preserve_existing_memory=True`), configurable via Studio **Deploy & Evaluate** (**Preserve existing memory** toggle), REST API (`POST /api/blueprints/{id}/export`), CLI (`--preserve-existing-memory/--no-preserve-existing-memory`), and MCP (`compile_and_deploy_system`). Disabling it safely purges `.harness-eval/memory/` and stale workspace file-backed memory paths (with path-traversal, `.git`, and symlink protections) before re-seeding, while benchmark sandboxes always seed fresh initial state (`preserve_existing_memory=False`) and exclude `track_in_git: false` non-`.harness-eval` memory from task diff scoring.
- **Studio Canvas & Inspector Integration:** Adds the **Rose/Pink 6th canvas node family (`Memory Store`)** with a unified **Storage / Memory Type** selector, a right-hand **`Memory`** sub-tab with **5 one-click self-contained templates** (*Project Knowledge*, *Episodic Lessons*, *Session Scratchpad*, *Knowledge Graph MCP*, *Obsidian Vault MCP*), a **Startup Context Preload** selector (`Auto` / `Never preload` / `Always preload` + amber overflow warning banner for JSON or `> 64 KiB` forced preloads), and 1-click **Fix Wording** contradiction cleanup (`MemoryManagerPanel`), drag-to-connect **Memory → Memory Flows** edges (click any flow arrow to open the **Memory Flow Editor** in the right panel, or press `Delete`/`Backspace` to remove it), and an **Agent Memory** configuration panel inside the Node Inspector.

---

## Portable Multi-File Skill Bundles

Author skills inline or bundle `references/`, `scripts/`, and `assets/` directly inside blueprints (`SkillSpec.files` / `SkillFileSpec`, UTF-8 or base64 binary assets up to `1 MB`/file, `5 MB`/bundle, `100` files) via:
- Studio's **Import Skill** browser folder picker and **SkillBundleEditor** (missing-reference `+ Create` stubs, inline editor, link insertion, image previewer),
- REST endpoint `POST /api/blueprints/parse-skill-upload` (and `POST /api/blueprints/inspect-skill-dir`), or
- FastMCP tool `import_skill_directory`,

with traversal-hardened deployment (`0o755` POSIX executables) and 4-harness stale cleanup.

---

## Blueprint Library Management

Organize growing blueprint collections with:
- Managed categories, instant search across name/ID/description/category/tags,
- Scrollable filter chips (`All`, `Pinned`, categories with counts, `Uncategorized`),
- Pin-to-top, native HTML5 drag-and-drop & `↑`/`↓` reordering, collapsible groups, and
- Diff-only **Edit Details & Clone** modal,

backed by hybrid persistence (`BlueprintMetadata.category` in `blueprints/*.yaml`, `categories`/`order`/`pinned` written atomically in `.harness-data/app_config.json`) so reordering and pinning never dirty preset YAML files.

---

## Unified Built-In & Custom Slash Commands

Syzygy Harness manages universal built-in commands and blueprint-specific custom slash commands through a single unified pipeline (`../backend/app/commands/catalog.py`):
- **2 Universal Built-In Commands + Blueprint Custom `commands:`:** Every blueprint ships with **`/verify-setup`** and **`/evaluate-project`** enabled (`default_bypass_stop_gates=True`, `default_assigned_agents=[]`). Blueprint-specific workflows like **`/generate-tba-pack`** live cleanly in the blueprint YAML's `commands:` list (e.g., `blueprints/technical-business-analyst.yaml` and `technical-business-analyst-v1_1_0.yaml` targeting `root_orchestrator` with `bypass_stop_gates: false`) rather than hardcoded compiler branches.
- **Sparse Overrides & Compact YAML Serialization:** Customize a built-in command's `description`, `prompt`, `agent` (primary target), `assigned_agents`, `enabled` toggle, or `bypass_stop_gates` override (`None` inherits `True` for built-ins and `False` for custom commands). `resolve_effective_commands(bp)` merges defaults with overrides while `blueprint_to_yaml` compacts unchanged fields (`agent: null`, `assigned_agents: []`, `enabled: true`, `bypass_stop_gates: null`, and empty built-in description/prompt overrides).
- **Single-Pass `{{var}}` Templating & `$ARGUMENTS` Pass-Through:** `render_command_template` interpolates 10 `{{var}}` tokens (`{{architecture_name}}`, `{{architecture_id}}`, `{{orchestrator}}`, `{{subagents}}`, `{{skills}}`, `{{commands}}`, `{{config_file}}`, `{{plugin_prefix}}`, `{{plugin_manifest_note}}`, `{{harness}}`) in a single regex pass while preserving `$ARGUMENTS`, `${ENV}`, `{env:KEY}`, JSON braces, and unknown `{{tokens}}` verbatim.
- **4-Harness Compilation, Collision Override & Routing Contracts:** Compiles enabled commands via `upsert_compiled_file` *after* skill mirrors (so explicit commands cleanly override colliding skill slugs with zero duplicate `relative_path` entries) into `.claude/commands/<slug>.md` (Claude Code), `.opencode/command/<slug>.md` (OpenCode v1) or `.opencode/commands/<slug>.md` (OpenCode v2, setting `agent:` frontmatter when a single primary entry agent resolves via `resolve_primary_entry_agent`), and `.agents/plugins/<id>/skills/<slug>/SKILL.md` (`# Command: /<slug>` on Antigravity). Emits `## 5b. Executable Slash Commands` and per-agent `## Assigned Commands` (keeping Section 1's `- **Tools**: ... | **Assigned Skills**: ... | **MCP Servers**: ...` line intact with `- **Assigned Commands**: ...` on a separate line below, plus Section 3's 10-column subagent table).
- **Dynamic Stop-Gate Bypass & Studio Authoring (`Cmds` + Inspector + Canvas Badges):** `.harness-eval/topology_config.json` persists `commands` and `bypass_stop_gate_commands` (`resolve_bypass_stop_gate_commands`), and `.harness-eval/hook_runner.py` evaluates Stop-gate bypasses with boundary-safe regex across `/<slug>`, bare `<slug>`, and space-separated forms (without substring false matches like `/verify-setup-v2`). In Tab 1 Studio, manage Built-In & Custom commands with clickable variable chips and **Live Compiled Preview** in the **`Cmds`** right-rail panel (`CommandsManagerPanel`), toggle per-agent participation under **Assigned Slash Commands** (`AgentCommandsConfigPanel`) in the Node Inspector, and view Amber `/<slug>` pills directly on Orchestrator and Subagent canvas cards.

---

**Navigation:** ← [Getting Started](GETTING_STARTED.md) · Next: [Compilers & Reverse-Compiler →](COMPILERS_AND_IMPORTER.md)
