← [Back to README](../README.md) · **Docs Hub** · [Getting Started](GETTING_STARTED.md) · [Architecture](ARCHITECTURE_AND_CAPABILITIES.md) · [Compilers](COMPILERS_AND_IMPORTER.md) · [Kits](KIT_DEPLOYMENT.md) · [Catalogs](REFERENCE_CATALOGS.md) · [Config & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)

# Syzygy Harness Documentation Hub

Complete documentation index and persona-based reading paths for **Syzygy Harness**.

## Contents
- [Reading Paths by Role](#reading-paths-by-role)
- [Core Guide Pages](#core-guide-pages)
- [Manuals, Deep Dives & Release Docs](#manuals-deep-dives--release-docs)
- [Architecture Notes & Example Configs](#architecture-notes--example-configs)

---

## Reading Paths by Role

- **First-Time Evaluator (5 min):**
  1. [README Overview](../README.md)
  2. [Getting Started](GETTING_STARTED.md) *(run an offline Simulated Sandbox Benchmark in 60 seconds)*
  3. [Architecture & Capabilities](ARCHITECTURE_AND_CAPABILITIES.md)
- **Business Analyst, PM, or Consultant (No Code):**
  1. [Non-Technical User Manual](NON_TECHNICAL_USER_MANUAL.md)
  2. [Getting Started — Track B](GETTING_STARTED.md#track-b--no-code-business-analysis--consulting-zero-python-required-in-target-folder)
- **Multi-Agent Architect / Platform Engineer:**
  1. [Architecture & Capabilities](ARCHITECTURE_AND_CAPABILITIES.md)
  2. [Compilers & Reverse-Compiler](COMPILERS_AND_IMPORTER.md)
  3. [Deploy as a Kit](KIT_DEPLOYMENT.md)
  4. [Reference Catalogs](REFERENCE_CATALOGS.md)
  5. [Full Technical User Guide](USER_GUIDE.md)
- **Contributor / Operator:**
  1. [Configuration & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)
  2. [Reference Catalogs](REFERENCE_CATALOGS.md)
  3. [TaskOutcomeMemory Guide](TASK_OUTCOME_MEMORY.md)

---

## Core Guide Pages

| Page | Covers |
| :--- | :--- |
| **[Getting Started](GETTING_STARTED.md)** | Prerequisites, clone & install, launching Studio (`start_studio.bat` or manual), 60-second offline benchmark, dual-track external deploy/evaluate, and troubleshooting FAQ |
| **[Architecture & Capabilities](ARCHITECTURE_AND_CAPABILITIES.md)** | 7 canonical + 6 classic patterns, 8 semantic edge types, first-class blueprint memory, portable multi-file skill bundles, blueprint library management, and unified built-in & custom slash commands |
| **[Compilers & Reverse-Compiler](COMPILERS_AND_IMPORTER.md)** | Multi-harness compilation diagram, enforcement modes (`prompt`/`hook`/`dual`), OpenCode v1 vs v2 & least-privilege hardening, native memory targets, Antigravity global MCP dedup / 64-char tool-name guard / top-level `timeout`, and directory-to-architecture reverse-compiler |
| **[Deploy as a Kit](KIT_DEPLOYMENT.md)** | Packaging and installing reusable Antigravity & OpenCode (v1/v2) kits globally or as portable directories/ZIPs with `local_telemetry`, `full_harness_eval`, or `none` |
| **[Reference Catalogs](REFERENCE_CATALOGS.md)** | 22 git-tracked blueprints, 5 git-tracked benchmark tasks (+ 9 sample repos), all 11 deterministic verifiers, `syzygy-harness` CLI reference (incl. `kit`), REST API overview, FastMCP server (23 tools, 13 presets, `mcp.json`, 3 demos) |
| **[Configuration & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)** | Custom harness CLI env vars, LLM-as-a-Judge modes, per-provider token pricing & harness lock, test/build checks, extension points, roadmap, and repository structure |

---

## Manuals, Deep Dives & Release Docs

- **Business Analysts, Product Managers & Consultants (Zero Code):** **[Non-Technical User Manual](NON_TECHNICAL_USER_MANUAL.md)** — plain-English walkthrough of visual team design, copy-paste prompt playbooks, and no-code grading.
- **Engineers, Architects & Operators:** **[Full Technical User Guide](USER_GUIDE.md)** — YAML schemas, per-tab workflows, CLI automation, and FastMCP integration.
- **TaskOutcomeMemory & Agent Retry Loop:** **[`TASK_OUTCOME_MEMORY.md`](TASK_OUTCOME_MEMORY.md)** — standalone semantic outcome recall and LM Studio / Ollama retry planning.
- **v2.0.0 Release Highlights:** **[`RELEASE_NOTES.md`](../RELEASE_NOTES.md)**
- **Version History:** **[`CHANGELOG.md`](../CHANGELOG.md)**
- **License:** **[`LICENSE`](../LICENSE)**

---

## Architecture Notes & Example Configs

- **Additional Docs in `docs/`:**
  - [`Architecture.md`](Architecture.md)
  - [`Architecture-call.md`](Architecture-call.md)
  - [`Agents Architecture.md`](Agents%20Architecture.md)
  - [`Architecite-call.png`](Architecite-call.png)
- **TaskOutcomeMemory Client Example Configs:**
  - [Antigravity (`antigravity.mcp_config.json`)](examples/antigravity.mcp_config.json)
  - [OpenCode v1 (`opencode.v1.json`)](examples/opencode.v1.json)
  - [OpenCode v2 (`opencode.v2.json`)](examples/opencode.v2.json)

---

**Navigation:** ← [README](../README.md) · Next: [Getting Started →](GETTING_STARTED.md)
