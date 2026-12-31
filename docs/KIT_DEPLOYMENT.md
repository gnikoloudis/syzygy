← [Back to README](../README.md) · [Docs Hub](README.md) · [Getting Started](GETTING_STARTED.md) · [Architecture](ARCHITECTURE_AND_CAPABILITIES.md) · [Compilers](COMPILERS_AND_IMPORTER.md) · **Kits** · [Catalogs](REFERENCE_CATALOGS.md) · [Config & Contributing](CONFIGURATION_AND_CONTRIBUTING.md)

# Deploy Designed Systems as Portable & Global Kits (Antigravity & OpenCode v1/v2)

Package or install any designed blueprint as a standalone reusable **Antigravity (`antigravity`)** or **OpenCode (`opencode` v1 / `opencode_v2`)** kit via **Studio (`Tab 1 → Compile → Deploy Kit`)**, CLI (`syzygy-harness kit ...`), REST API (`/api/blueprints/{id}/kit/*`, `/api/blueprints/kits/installed`), or FastMCP (`deploy_kit`, `manage_installed_kits`). *(Claude Code uses standard workspace [Deploy & Evaluate](GETTING_STARTED.md#dual-track-external-project-workspace-deploy--evaluate) instead.)*

## Contents
- [Delivery Targets](#delivery-targets)
- [Telemetry & Runtime Modes](#telemetry--runtime-modes)
- [Installer Flags (`install.ps1` / `install.sh`)](#installer-flags-installps1--installsh)
- [Quick Examples (Studio, CLI, REST & FastMCP)](#quick-examples-studio-cli-rest--fastmcp)

---

## Delivery Targets

- **Global / Reusable User-Level Kit (`global`)**:
  - **Antigravity**: Installs to `~/.gemini/config/plugins/<kit_id>/` with a strict `plugin.json` manifest (`name`, `displayName`, `version`, `description`, `author`, optional `disabled: true`) and a separate `kit.json` marker. Never modifies `~/.gemini/config/config.json`; self-dedup exclusion (`exclude_plugin_dir_name=<kit_id>`) prevents reinstalls from stripping the kit's own `mcp_config.json`, and uninstall refuses to remove directories lacking `kit.json`.
  - **OpenCode v1 & v2**: Installs into `~/.config/opencode/` with a non-destructive deep merge into `opencode.json` (creating `opencode.json.bak` on first mutation, warning on V1/V2 schema mismatches, and tracking owned files, config keys, and `previous_default_agent` in `.syzygy-kits/<kit_id>/install_manifest.json` so reinstalls sweep only stale kit files and uninstalls preserve all unrelated user config/files).
- **Portable Shareable Package (`package_dir` / `package_zip`)**:
  - Emits a self-contained directory or downloadable `.zip` (`<kit_id>-<harness>-kit.zip`) containing `kit.json`, `README.md`, `blueprint.yaml`, cross-platform `install.ps1` + executable `install.sh` (`0o755` preserved in ZIP), and `payload/**`:
    - **Antigravity**: `payload/plugin/**` + `payload/workspace/GEMINI.md` *(+ `payload/workspace/.harness-eval/**` only in `full_harness_eval` mode)*.
    - **OpenCode v1 / v2**: `payload/AGENTS.md`, `payload/opencode.json`, `payload/.opencode/**` *(+ `payload/.harness-eval/**` only in `full_harness_eval` mode)*.

---

## Telemetry & Runtime Modes

- **`local_telemetry`** *(default — no Studio required)*: Zero `.harness-eval/`, zero HTTP callbacks, zero host `.venv` paths. Antigravity emits stdlib-only `runtime/kit_telemetry.py` (strict `{}` protojson stdout); OpenCode v1/v2 emits pure TypeScript `syzygy_kit_<slug>.ts` (zero `spawnSync`, `lastHandledStopSeq = 0` idle guard). Writes `telemetry.jsonl`, `execution.log`, `session_state.json`, and `kit_meta.json` locally for later evaluation via Studio **Evaluate Project** or `syzygy-harness evaluate-dir`.
- **`full_harness_eval`** *(opt-in — Studio running locally)*: Full `.harness-eval/` guardrails and live Studio telemetry (plugin-scoped inside the plugin directory for global Antigravity kits so `~/.gemini/config/.harness-eval/` is never polluted; OpenCode stores eval files under `.syzygy-kits/<kit_id>/.harness-eval/`).
- **`none`** *(opt-in)*: Pure native kit with zero hooks and zero telemetry plugins.

---

## Installer Flags (`install.ps1` / `install.sh`)

Both generated cross-platform installers support:
- `-Scope` / `--scope`: `global` *(default)* or `workspace`
- `-TargetDir` / `--target-dir`: destination workspace directory or custom global config root
- `-Disabled` / `--disabled`: emit `"disabled": true` inside Antigravity `plugin.json`
- `-PreserveMemory` / `--preserve-memory`: keep existing persistent memory files on reinstall *(default on; use `-PreserveMemory:$false` or `--no-preserve-memory` to re-seed)*
- `-Force` / `--force`: overwrite non-memory conflicts
- `-Uninstall` / `--uninstall`: remove only kit-owned files and config entries
- `-DryRun` / `--dry-run`: preview actions without modifying disk

---

## Quick Examples (Studio, CLI, REST & FastMCP)

- **Studio UI**: `Tab 1 → Compile → Deploy Kit` *(auto-flushes pending canvas saves before preview/deploy/download, supports global install / package folder / ZIP download, and includes inline two-step uninstall confirmation)*
- **CLI** *(note: `-h` is the short flag for required `--harness` on `kit deploy`)*:

```bash
syzygy-harness kit deploy <arch_id> --harness antigravity --target global --telemetry-mode local_telemetry
syzygy-harness kit deploy <arch_id> --harness opencode_v2 --target package_zip --output ./my-kit.zip
syzygy-harness kit list
syzygy-harness kit uninstall <harness> <kit_id>
```

- **REST API**:
  - `GET /api/blueprints/kits/installed`
  - `DELETE /api/blueprints/kits/installed/{harness}/{kit_id}`
  - `POST /api/blueprints/{architecture_id}/kit/preview`
  - `POST /api/blueprints/{architecture_id}/kit/deploy`
  - `POST /api/blueprints/{architecture_id}/kit/download`
- **FastMCP**: Call `deploy_kit` to compile/install/package a kit and `manage_installed_kits` (`action="list"` or `"uninstall"`) to manage globally installed kits.

---

**Navigation:** ← [Compilers & Reverse-Compiler](COMPILERS_AND_IMPORTER.md) · Next: [Reference Catalogs →](REFERENCE_CATALOGS.md)
