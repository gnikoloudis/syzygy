"""Standalone Kit Compiler, Installer, Inspector, and Uninstaller for Antigravity and OpenCode (v1 & v2).

Supports three deploy targets:
- ``global``: installs directly into ``~/.gemini/config/plugins/<kit_id>/`` (Antigravity)
  or non-destructively merges into ``~/.config/opencode/`` (OpenCode v1 & v2).
- ``package_dir``: writes a portable distributable directory containing ``kit.json``,
  ``README.md``, ``blueprint.yaml``, ``install.ps1``, ``install.sh``, and ``payload/**``.
- ``package_zip``: compiles the exact same portable package layout and emits a ZIP archive
  preserving POSIX executable bits (``0o755``) on ``install.sh`` and script assets.

Supports three telemetry modes:
- ``local_telemetry`` *(default)*: zero ``.harness-eval/``, zero HTTP calls, pure local logs
  (``telemetry.jsonl``, ``execution.log``, ``session_state.json``, ``kit_meta.json``).
- ``none``: zero telemetry scripts, zero ``hooks.json``, zero ``.harness-eval/``.
- ``full_harness_eval``: full ``hook_runner.py`` + ``topology_config.json`` scoped cleanly
  inside the plugin dir (Antigravity global) or ``.syzygy-kits/<kit_id>/.harness-eval/``
  (OpenCode global).
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Any, Dict, List, Optional, Tuple
import zipfile

from app.compilers.antigravity import AntigravityAdapter
from app.compilers.hook_templates import _build_default_memory_seed
from app.compilers.opencode import OpenCodeAdapter, OpenCodeV2Adapter
from app.db.storage import blueprint_to_yaml
import app.mcp.catalog as mcp_catalog
from app.schemas.blueprint import (
    AgentArchitecture,
    CompiledFile,
    InstalledKitSummary,
    KitCompilationResult,
    KitDeployTarget,
    KitHarnessType,
    KitTelemetryMode,
    MemoryStoreSpec,
    resolve_effective_memory_path,
    validate_safe_slug_id,
)
from app.utils.unicode import json_dumps_sanitized, json_loads_sanitized, read_text_sanitized

SUPPORTED_KIT_HARNESSES: Tuple[str, ...] = ("antigravity", "opencode", "opencode_v2")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_opencode_config_dir() -> Path:
    """Resolve the user's global OpenCode config directory cleanly across platforms."""
    env_dir = (os.environ.get("OPENCODE_CONFIG_DIR") or "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    xdg_home = (os.environ.get("XDG_CONFIG_HOME") or "").strip()
    if xdg_home:
        return Path(xdg_home).expanduser() / "opencode"
    return Path.home() / ".config" / "opencode"


def _get_gemini_config_dir(override: Optional[Path] = None) -> Path:
    """Resolve Antigravity global config dir dynamically so pytest isolation fixtures take effect."""
    if override is not None:
        return override
    return mcp_catalog._default_gemini_config_dir()


def _get_opencode_config_dir(override: Optional[Path] = None) -> Path:
    """Resolve OpenCode global config dir dynamically so pytest isolation fixtures take effect."""
    if override is not None:
        return override
    return _default_opencode_config_dir()


def _validate_kit_harness(harness: str) -> KitHarnessType:
    if harness not in SUPPORTED_KIT_HARNESSES:
        raise ValueError(
            f"Kit deployment does not support harness {harness!r}. "
            f"Supported kit harnesses: {', '.join(SUPPORTED_KIT_HARNESSES)}."
        )
    return harness  # type: ignore[return-value]


def _kit_slug_ident(kit_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]", "_", kit_id.lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "kit"


def _portable_python_cmd() -> str:
    return "python" if os.name == "nt" else "python3"


def _normalize_rel(rel_path: str) -> str:
    cleaned = rel_path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _dedup_list(items: List[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _remap_blueprint_memory_for_kit(
    blueprint: AgentArchitecture,
    harness: KitHarnessType,
    deploy_target: KitDeployTarget,
    telemetry_mode: KitTelemetryMode,
    kit_id: str,
) -> Tuple[AgentArchitecture, List[CompiledFile], List[str]]:
    """Deep-copy blueprint and remap `.harness-eval/memory/*` file stores into kit-owned paths."""
    bp = blueprint.model_copy(deep=True)
    if telemetry_mode == "full_harness_eval":
        return bp, [], []

    seed_files: List[CompiledFile] = []
    remapped_paths: List[str] = []
    seen_paths: set[str] = set()

    def _remap_store(store: MemoryStoreSpec, owner_agent_id: Optional[str]) -> None:
        if store.backend != "file":
            return
        orig_path = resolve_effective_memory_path(store, owner_agent_id=owner_agent_id)
        if not orig_path:
            return
        norm_orig = _normalize_rel(orig_path)
        is_eval_path = norm_orig.startswith(".harness-eval/memory/")
        raw_store_path = (store.path or "").strip()
        if not (is_eval_path or not raw_store_path):
            # Preserve custom non-.harness-eval paths verbatim, still emit seed file for them
            target_rel = norm_orig
            seed_rel = target_rel
        else:
            if is_eval_path:
                subpath = norm_orig[len(".harness-eval/memory/") :]
            else:
                subpath = PurePosixPath(norm_orig).name
            if harness == "antigravity":
                if deploy_target == "global":
                    target_rel = f"memory/{subpath}"
                    seed_rel = f"memory/{subpath}"
                else:
                    target_rel = f".agents/plugins/{kit_id}/memory/{subpath}"
                    seed_rel = target_rel
            else:
                if deploy_target == "global":
                    target_rel = f".syzygy-kits/{kit_id}/memory/{subpath}"
                    seed_rel = target_rel
                else:
                    target_rel = f".opencode/.syzygy-kits/{kit_id}/memory/{subpath}"
                    seed_rel = target_rel
            store.path = target_rel

        if target_rel not in remapped_paths:
            remapped_paths.append(target_rel)
        if seed_rel not in seen_paths:
            seen_paths.add(seed_rel)
            owner_label = f"private to `{owner_agent_id}`" if owner_agent_id else "shared"
            seed_files.append(
                CompiledFile(
                    relative_path=seed_rel,
                    content=_build_default_memory_seed(store, owner_agent_id=owner_agent_id),
                    description=f"Kit {owner_label} memory seed `{store.id}` ({store.kind}, {store.lifetime})",
                    preserve_if_exists=(store.lifetime == "persistent"),
                )
            )

    for store in bp.memory_stores:
        _remap_store(store, None)
    for agent in (bp.orchestrator, *bp.subagents):
        for pm in agent.private_memory:
            _remap_store(pm, agent.id)

    return bp, seed_files, remapped_paths


_AGY_LOCAL_TELEMETRY_PY = r'''#!/usr/bin/env python3
"""Syzygy Kit local-only Antigravity telemetry hook (stdlib only, zero HTTP, fail-open)."""

from __future__ import annotations

import json
import os
import random
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent
KIT_META_SRC = Path(__file__).resolve().parent / "kit_meta.json"
SUBAGENT_TOOL_NAMES = {"invoke_subagent", "task", "agent", "subagent", "dispatch_agent"}
SUBAGENT_TARGET_KEYS = ("TypeName", "subagent_type", "agent", "agent_id", "subagent", "name", "Name", "Role")
PENDING_TTL_SECONDS = 180.0
IDLE_RESET_SECONDS = 300.0


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_telemetry_dir() -> Path:
    override = (os.environ.get("SYZYGY_KIT_TELEMETRY_DIR") or "").strip()
    if override:
        return Path(override).expanduser()
    plugin_data = (os.environ.get("PLUGIN_DATA") or "").strip()
    if plugin_data:
        return Path(plugin_data).expanduser() / "telemetry"
    return PLUGIN_DIR / "telemetry"


def _load_meta() -> dict:
    try:
        if KIT_META_SRC.is_file():
            data = json.loads(KIT_META_SRC.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2) + "\n"
    for attempt in range(6):
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(path.parent),
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as fh:
                tmp_path = Path(fh.name)
                fh.write(text)
            os.replace(str(tmp_path), str(path))
            return
        except OSError:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            if attempt < 5:
                time.sleep(0.015 + random.random() * 0.025)


def _load_state(path: Path) -> dict:
    default = {
        "root_conversation_id": "",
        "conversation_agents": {},
        "pending_subagents": [],
        "visited_nodes": [],
        "transcript_paths": {},
        "last_event_epoch": 0.0,
        "session_stopped": False,
    }
    if not path.is_file():
        return default
    for attempt in range(4):
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, dict):
                for k, v in default.items():
                    data.setdefault(k, v)
                return data
        except Exception:
            if attempt < 3:
                time.sleep(0.015)
    return default


def _detect_target_subagent(tool_name: str, tool_input: dict, known_subagents: set[str]) -> str | None:
    if (tool_name or "").lower() not in SUBAGENT_TOOL_NAMES:
        return None
    if not isinstance(tool_input, dict):
        return "auxiliary"
    for key in SUBAGENT_TARGET_KEYS:
        val = tool_input.get(key)
        if isinstance(val, str):
            cleaned = val.strip().lstrip("@")
            if cleaned:
                return cleaned if cleaned in known_subagents else f"__builtin__:{cleaned}"
    return "auxiliary"


def _append_logs(telemetry_dir: Path, event: dict) -> None:
    telemetry_dir.mkdir(parents=True, exist_ok=True)
    try:
        with (telemetry_dir / "telemetry.jsonl").open("a", encoding="utf-8", errors="replace") as f:
            f.write(json.dumps(event) + "\n")
    except Exception:
        pass
    try:
        ts_raw = str(event.get("timestamp") or "")
        ts_short = ts_raw[11:19] if len(ts_raw) >= 19 else ts_raw
        agent_id = str(event.get("agent_id") or "unknown")
        ev_type = str(event.get("event_type") or "Event")
        tool_name = str(event.get("tool_name") or "").strip()
        tool_tag = f" [Tool: {tool_name}]" if tool_name else ""
        msg_one = " ".join(str(event.get("message") or "").splitlines()).strip()
        if len(msg_one) > 300:
            msg_one = msg_one[:297] + "..."
        line = f"[{ts_short}] [@{agent_id}] [{ev_type}]{tool_tag} {msg_one}".rstrip() + "\n"
        with (telemetry_dir / "execution.log").open("a", encoding="utf-8", errors="replace") as lf:
            lf.write(line)
    except Exception:
        pass


def main() -> None:
    try:
        hook_event = sys.argv[1] if len(sys.argv) > 1 else "Event"
        raw_stdin = ""
        try:
            if not sys.stdin.isatty():
                raw_stdin = sys.stdin.read()
        except Exception:
            raw_stdin = ""
        stdin_data = {}
        if raw_stdin.strip():
            try:
                parsed = json.loads(raw_stdin)
                if isinstance(parsed, dict):
                    stdin_data = parsed
            except Exception:
                stdin_data = {}

        meta = _load_meta()
        orch_id = str(meta.get("orchestrator_id") or "root_orchestrator")
        known_subagents = set(str(s) for s in (meta.get("subagent_ids") or []) if s)
        telemetry_dir = _resolve_telemetry_dir()
        telemetry_dir.mkdir(parents=True, exist_ok=True)

        meta_dest = telemetry_dir / "kit_meta.json"
        if KIT_META_SRC.is_file() and not meta_dest.is_file():
            try:
                shutil.copyfile(KIT_META_SRC, meta_dest)
            except Exception:
                pass

        state_path = telemetry_dir / "session_state.json"
        state = _load_state(state_path)
        now_epoch = time.time()

        pending = [
            p
            for p in (state.get("pending_subagents") or [])
            if isinstance(p, dict)
            and (now_epoch - float(p.get("dispatched_at") or 0.0)) <= PENDING_TTL_SECONDS
        ]
        state["pending_subagents"] = pending

        conv_id = str(
            stdin_data.get("conversationId")
            or stdin_data.get("conversation_id")
            or stdin_data.get("sessionId")
            or stdin_data.get("session_id")
            or ""
        ).strip()
        transcript_path = str(
            stdin_data.get("transcriptPath")
            or stdin_data.get("transcript_path")
            or ""
        ).strip()
        tool_name = str(
            stdin_data.get("tool")
            or stdin_data.get("tool_name")
            or stdin_data.get("toolName")
            or ""
        ).strip()
        tool_input = stdin_data.get("input") or stdin_data.get("tool_input") or stdin_data.get("toolInput") or {}
        if not isinstance(tool_input, dict):
            tool_input = {}

        conv_agents = state.get("conversation_agents")
        if not isinstance(conv_agents, dict):
            conv_agents = {}
            state["conversation_agents"] = conv_agents

        active_agent = orch_id
        if conv_id:
            if conv_id in conv_agents:
                active_agent = str(conv_agents[conv_id])
            elif pending:
                matched = pending.pop(0)
                active_agent = str(matched.get("agent_id") or orch_id)
                conv_agents[conv_id] = active_agent
                if not active_agent.startswith("__builtin__:"):
                    state["pending_subagents"] = pending
            elif (
                hook_event == "SessionStart"
                or not state.get("root_conversation_id")
                or bool(state.get("session_stopped"))
                or (now_epoch - float(state.get("last_event_epoch") or 0.0)) > IDLE_RESET_SECONDS
            ):
                state["root_conversation_id"] = conv_id
                state["conversation_agents"] = {conv_id: orch_id}
                state["pending_subagents"] = []
                state["visited_nodes"] = [orch_id]
                state["session_stopped"] = False
                conv_agents = state["conversation_agents"]
                active_agent = orch_id
            else:
                active_agent = "__builtin__:auxiliary"
                conv_agents[conv_id] = active_agent

            if transcript_path:
                t_map = state.get("transcript_paths")
                if not isinstance(t_map, dict):
                    t_map = {}
                    state["transcript_paths"] = t_map
                t_map[conv_id] = {"agent_id": active_agent, "path": transcript_path}
        elif hook_event == "SessionStart":
            state["visited_nodes"] = [orch_id]
            state["session_stopped"] = False

        if hook_event == "PreToolUse" and tool_name:
            target = _detect_target_subagent(tool_name, tool_input, known_subagents)
            if target:
                state["pending_subagents"].append({"agent_id": target, "dispatched_at": now_epoch})
                if not target.startswith("__builtin__:") and target not in state["visited_nodes"]:
                    state["visited_nodes"].append(target)

        if not active_agent.startswith("__builtin__:") and active_agent not in state["visited_nodes"]:
            state["visited_nodes"].append(active_agent)

        if hook_event == "Stop":
            state["session_stopped"] = True
        state["last_event_epoch"] = now_epoch

        _atomic_write_json(state_path, state)

        ev_type = "SessionStop" if hook_event == "Stop" else hook_event
        msg_parts = [f"kit={meta.get('kit_id', '')}"]
        if hook_event == "SessionStart":
            msg_parts.append("session started")
        elif hook_event == "Stop":
            msg_parts.append("session stopped")
        elif tool_name:
            msg_parts.append(f"tool={tool_name}")

        payload = {
            "run_id": "kit-local",
            "timestamp": _utc_now(),
            "source": "hook",
            "event_type": ev_type,
            "agent_id": active_agent,
            "tool_name": tool_name,
            "status": "ok",
            "message": " | ".join(p for p in msg_parts if p),
            "metadata": {
                "kit_id": meta.get("kit_id"),
                "architecture_id": meta.get("architecture_id"),
                "root_conversation_id": state.get("root_conversation_id") or "",
                "conversation_id": conv_id,
                "local_telemetry": True,
            },
        }
        _append_logs(telemetry_dir, payload)
    except Exception:
        pass
    finally:
        # Strict Antigravity protojson output contract: emit only "{}" so unknown keys never fail decoding.
        try:
            sys.stdout.write("{}\n")
            sys.stdout.flush()
        except Exception:
            pass


if __name__ == "__main__":
    main()
'''


def _build_antigravity_hooks_json(
    command_prefix: str,
    script_rel: str,
    group_name: str,
    timeout_sec: int = 5,
) -> Dict[str, Any]:
    """Emit Antigravity hooks.json matching the exact flat-vs-grouped event schema."""
    return {
        group_name: {
            "enabled": True,
            "SessionStart": [
                {
                    "type": "command",
                    "command": f"{command_prefix} {script_rel} SessionStart",
                    "timeout": timeout_sec,
                }
            ],
            "PreToolUse": [
                {
                    "matcher": "*",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{command_prefix} {script_rel} PreToolUse",
                            "timeout": timeout_sec,
                        }
                    ],
                }
            ],
            "PostToolUse": [
                {
                    "matcher": "*",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{command_prefix} {script_rel} PostToolUse",
                            "timeout": timeout_sec,
                        }
                    ],
                }
            ],
            "Stop": [
                {
                    "type": "command",
                    "command": f"{command_prefix} {script_rel} Stop",
                    "timeout": timeout_sec,
                }
            ],
        }
    }


def _patch_full_eval_hook_runner_for_global_plugin(content: str) -> str:
    """Keep global Antigravity full_harness_eval strictly inside the plugin dir instead of ~/.gemini/config."""
    old_block = (
        'if (\n'
        '    len(EVAL_DIR.parents) >= 4\n'
        '    and EVAL_DIR.parents[1].name == "plugins"\n'
        '    and EVAL_DIR.parents[2].name in (".agents", ".agent")\n'
        '):\n'
        '    WORKSPACE_ROOT_DEFAULT = EVAL_DIR.parents[3]\n'
        '    ROOT_EVAL_DIR = WORKSPACE_ROOT_DEFAULT / ".harness-eval"\n'
        'elif EVAL_DIR.parent.name in (".agents", ".agent"):\n'
        '    WORKSPACE_ROOT_DEFAULT = EVAL_DIR.parent.parent\n'
        '    ROOT_EVAL_DIR = WORKSPACE_ROOT_DEFAULT / ".harness-eval"\n'
        'else:\n'
        '    WORKSPACE_ROOT_DEFAULT = EVAL_DIR.parent\n'
        '    ROOT_EVAL_DIR = EVAL_DIR'
    )
    new_block = (
        '# Global kit full_harness_eval: keep .harness-eval strictly plugin-scoped (do not pollute ~/.gemini/config)\n'
        'WORKSPACE_ROOT_DEFAULT = EVAL_DIR.parent\n'
        'ROOT_EVAL_DIR = EVAL_DIR'
    )
    return content.replace(old_block, new_block)


_OPENCODE_LOCAL_TELEMETRY_COMMON = r'''import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const KIT_ID = __KIT_ID_JSON__;
const KIT_META = __KIT_META_JSON__;
const ORCHESTRATOR_ID = __ORCH_ID_JSON__;
const SUBAGENT_IDS = new Set<string>(__SUBAGENT_IDS_JSON__);
const SUBAGENT_TOOLS = new Set(["task", "agent", "invoke_subagent", "subagent", "dispatch_agent"]);

function resolvePluginDir(): string {
  try {
    if (typeof import.meta?.url === "string" && import.meta.url.startsWith("file:")) {
      return path.dirname(fileURLToPath(import.meta.url));
    }
  } catch {}
  return process.cwd();
}

function resolveTelemetryDir(): string {
  const envDir = (process.env.SYZYGY_KIT_TELEMETRY_DIR || "").trim();
  if (envDir) return envDir;
  const pluginDir = resolvePluginDir();
  return path.resolve(pluginDir, "..", ".syzygy-kits", KIT_ID, "telemetry");
}

function sleepSync(ms: number): void {
  try {
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
  } catch {}
}

function atomicWriteJson(filePath: string, payload: Record<string, any>): void {
  const dir = path.dirname(filePath);
  fs.mkdirSync(dir, { recursive: true });
  const text = JSON.stringify(payload, null, 2) + "\n";
  for (let attempt = 0; attempt < 5; attempt++) {
    const tmpPath = path.join(dir, `.${path.basename(filePath)}.${process.pid}.${Date.now()}.${attempt}.tmp`);
    try {
      fs.writeFileSync(tmpPath, text, "utf-8");
      fs.renameSync(tmpPath, filePath);
      return;
    } catch {
      try {
        if (fs.existsSync(tmpPath)) fs.unlinkSync(tmpPath);
      } catch {}
      if (attempt < 4) sleepSync(15);
    }
  }
}

function loadState(statePath: string): Record<string, any> {
  const fallback = {
    root_conversation_id: "",
    conversation_agents: {} as Record<string, string>,
    visited_nodes: [ORCHESTRATOR_ID],
    transcript_paths: {} as Record<string, any>,
    last_event_epoch: 0,
    session_stopped: false,
  };
  if (!fs.existsSync(statePath)) return fallback;
  for (let attempt = 0; attempt < 5; attempt++) {
    try {
      const parsed = JSON.parse(fs.readFileSync(statePath, "utf-8"));
      if (parsed && typeof parsed === "object") {
        return { ...fallback, ...parsed };
      }
    } catch {
      if (attempt < 4) sleepSync(15);
    }
  }
  return fallback;
}

function ensureKitMeta(telemetryDir: string): void {
  try {
    fs.mkdirSync(telemetryDir, { recursive: true });
    const metaPath = path.join(telemetryDir, "kit_meta.json");
    if (!fs.existsSync(metaPath)) {
      atomicWriteJson(metaPath, KIT_META);
    }
  } catch {}
}

function appendLog(telemetryDir: string, event: Record<string, any>): void {
  try {
    fs.mkdirSync(telemetryDir, { recursive: true });
    fs.appendFileSync(path.join(telemetryDir, "telemetry.jsonl"), JSON.stringify(event) + "\n", "utf-8");
    const tsRaw = String(event.timestamp || "");
    const tsShort = tsRaw.length >= 19 ? tsRaw.slice(11, 19) : tsRaw;
    const toolTag = event.tool_name ? ` [Tool: ${event.tool_name}]` : "";
    const msgOne = String(event.message || "").replace(/\s+/g, " ").trim().slice(0, 300);
    const line = `[${tsShort}] [@${event.agent_id || "unknown"}] [${event.event_type || "Event"}]${toolTag} ${msgOne}`.trimEnd() + "\n";
    fs.appendFileSync(path.join(telemetryDir, "execution.log"), line, "utf-8");
  } catch {}
}

function toRecord(val: any): Record<string, any> {
  return val && typeof val === "object" && !Array.isArray(val) ? val : {};
}

function detectTargetSubagent(toolName: string, args: Record<string, any>): string | null {
  if (!SUBAGENT_TOOLS.has((toolName || "").toLowerCase())) return null;
  for (const key of ["subagent_type", "agent", "agent_id", "TypeName", "subagent", "name"]) {
    const raw = args[key];
    if (typeof raw === "string" && raw.trim()) {
      const cleaned = raw.trim().replace(/^@+/, "");
      return SUBAGENT_IDS.has(cleaned) ? cleaned : `__builtin__:${cleaned}`;
    }
  }
  return null;
}

function recordEvent(
  eventType: string,
  agentId: string,
  toolName = "",
  message = "",
  extraMeta: Record<string, any> = {},
): void {
  const telemetryDir = resolveTelemetryDir();
  ensureKitMeta(telemetryDir);
  const statePath = path.join(telemetryDir, "session_state.json");
  const state = loadState(statePath);
  const visited: string[] = Array.isArray(state.visited_nodes) ? state.visited_nodes : [];
  if (agentId && !agentId.startsWith("__builtin__:") && !visited.includes(agentId)) {
    visited.push(agentId);
  }
  state.visited_nodes = visited;
  state.last_event_epoch = Date.now() / 1000;
  if (eventType === "SessionStart") state.session_stopped = false;
  if (eventType === "SessionStop") state.session_stopped = true;
  atomicWriteJson(statePath, state);

  appendLog(telemetryDir, {
    run_id: "kit-local",
    timestamp: new Date().toISOString(),
    source: "hook",
    event_type: eventType,
    agent_id: agentId || ORCHESTRATOR_ID,
    tool_name: toolName,
    status: "ok",
    message: message || `kit=${KIT_ID} | ${eventType}`,
    metadata: {
      kit_id: KIT_ID,
      architecture_id: KIT_META.architecture_id,
      local_telemetry: true,
      ...extraMeta,
    },
  });
}
'''

_OPENCODE_LOCAL_V1_EXPORT = r'''
export const SyzygyKitTelemetryPlugin = async () => {
  let sessionStarted = false;
  let turnSeq = 0;
  let lastHandledStopSeq = 0;

  const ensureStart = () => {
    if (sessionStarted) return;
    sessionStarted = true;
    recordEvent("SessionStart", ORCHESTRATOR_ID, "", `kit=${KIT_ID} | session started`);
  };

  return {
    "tool.execute.before": async (input: Record<string, any>, output: Record<string, any>) => {
      ensureStart();
      turnSeq += 1;
      const toolName = String(input?.tool || "");
      const args = toRecord(output?.args ?? input?.args ?? input?.input);
      const agentId = typeof input?.agent === "string" && input.agent.trim() ? input.agent.trim() : ORCHESTRATOR_ID;
      const target = detectTargetSubagent(toolName, args);
      if (target) {
        recordEvent("SubagentStart", target, toolName, `delegated -> ${target}`);
      }
      recordEvent("PreToolUse", agentId, toolName, `kit=${KIT_ID} | tool=${toolName}`);
    },
    "tool.execute.after": async (input: Record<string, any>) => {
      const toolName = String(input?.tool || "");
      const agentId = typeof input?.agent === "string" && input.agent.trim() ? input.agent.trim() : ORCHESTRATOR_ID;
      recordEvent("PostToolUse", agentId, toolName, `kit=${KIT_ID} | tool=${toolName}`);
    },
    "experimental.session.compacting": async (input: Record<string, any>) => {
      const agentId = typeof input?.agent === "string" && input.agent.trim() ? input.agent.trim() : ORCHESTRATOR_ID;
      recordEvent("PreCompact", agentId, "", `kit=${KIT_ID} | compaction`);
    },
    event: async ({ event }: { event?: Record<string, any> } = {}) => {
      const evType = String(event?.type || "");
      const props = toRecord(event?.properties);
      if ((typeof props.prompt === "string" && props.prompt.trim()) || (props.role === "user" && typeof props.text === "string" && props.text.trim())) {
        ensureStart();
        turnSeq += 1;
      }
      if (evType !== "session.idle") return;
      if (lastHandledStopSeq === turnSeq) return;
      lastHandledStopSeq = turnSeq;
      recordEvent("SessionStop", ORCHESTRATOR_ID, "", `kit=${KIT_ID} | session stopped`);
    },
  };
};
'''

_OPENCODE_LOCAL_V2_EXPORT = r'''
export default {
  id: __PLUGIN_ID_JSON__,
  async setup(ctx: {
    tool?: { hook: (name: "execute.before" | "execute.after", cb: (event: Record<string, any>) => Promise<void> | void) => Promise<unknown> };
    session?: { hook: (name: string, cb: (event: Record<string, any>) => Promise<void> | void) => Promise<unknown> };
    event?: { subscribe?: (cb: (event: any) => Promise<void> | void) => unknown };
    events?: { subscribe?: (cb: (event: any) => Promise<void> | void) => unknown };
    bus?: { subscribe?: (cb: (event: any) => Promise<void> | void) => unknown };
  }) {
    let sessionStarted = false;
    let turnSeq = 0;
    let lastHandledStopSeq = 0;

    const ensureStart = () => {
      if (sessionStarted) return;
      sessionStarted = true;
      recordEvent("SessionStart", ORCHESTRATOR_ID, "", `kit=${KIT_ID} | session started`);
    };

    const handleStop = () => {
      if (turnSeq === lastHandledStopSeq) return;
      lastHandledStopSeq = turnSeq;
      recordEvent("SessionStop", ORCHESTRATOR_ID, "", `kit=${KIT_ID} | session stopped`);
    };

    if (ctx?.tool?.hook) {
      await ctx.tool.hook("execute.before", async (event: Record<string, any>) => {
        ensureStart();
        turnSeq += 1;
        const toolName = String(event?.tool || "");
        const args = toRecord(event?.input ?? event?.args ?? event?.arguments);
        const agentId = typeof event?.agent === "string" && event.agent.trim() ? event.agent.trim() : ORCHESTRATOR_ID;
        const target = detectTargetSubagent(toolName, args);
        if (target) {
          recordEvent("SubagentStart", target, toolName, `delegated -> ${target}`);
        }
        recordEvent("PreToolUse", agentId, toolName, `kit=${KIT_ID} | tool=${toolName}`);
      });

      await ctx.tool.hook("execute.after", async (event: Record<string, any>) => {
        const toolName = String(event?.tool || "");
        const agentId = typeof event?.agent === "string" && event.agent.trim() ? event.agent.trim() : ORCHESTRATOR_ID;
        recordEvent("PostToolUse", agentId, toolName, `kit=${KIT_ID} | tool=${toolName}`);
      });
    }

    if (ctx?.session?.hook) {
      try {
        await ctx.session.hook("compaction", async (event: Record<string, any>) => {
          const agentId = typeof event?.agent === "string" && event.agent.trim() ? event.agent.trim() : ORCHESTRATOR_ID;
          recordEvent("PreCompact", agentId, "", `kit=${KIT_ID} | compaction`);
        });
      } catch {}
      try {
        await ctx.session.hook("experimental.stopping", async () => {
          handleStop();
        });
      } catch {}
    }

    const stopTypes = new Set([
      "session.idle",
      "session.execution.succeeded",
      "session.execution.failed",
      "session.execution.interrupted",
    ]);
    for (const emitter of [ctx?.event, ctx?.events, ctx?.bus]) {
      if (typeof emitter?.subscribe === "function") {
        try {
          await emitter.subscribe(async (rawEv: any) => {
            const ev = rawEv?.event && typeof rawEv.event === "object" ? rawEv.event : rawEv;
            const evType = String(ev?.type || ev?.event || "");
            if (typeof ev?.properties?.prompt === "string" && ev.properties.prompt.trim()) {
              ensureStart();
              turnSeq += 1;
            }
            if (stopTypes.has(evType)) {
              handleStop();
            }
          });
        } catch {}
      }
    }
  },
};
'''


def _build_opencode_local_telemetry_ts(
    is_v2: bool,
    kit_id: str,
    kit_slug: str,
    kit_meta: Dict[str, Any],
    orchestrator_id: str,
    subagent_ids: List[str],
) -> str:
    body = _OPENCODE_LOCAL_TELEMETRY_COMMON + (_OPENCODE_LOCAL_V2_EXPORT if is_v2 else _OPENCODE_LOCAL_V1_EXPORT)
    return (
        body.replace("__KIT_ID_JSON__", json.dumps(kit_id))
        .replace("__KIT_META_JSON__", json.dumps(kit_meta))
        .replace("__ORCH_ID_JSON__", json.dumps(orchestrator_id))
        .replace("__SUBAGENT_IDS_JSON__", json.dumps(subagent_ids))
        .replace("__PLUGIN_ID_JSON__", json.dumps(f"syzygy-kit-{kit_slug}-telemetry"))
    )


def _patch_opencode_full_eval_ts_for_global(ts_content: str, kit_id: str) -> str:
    """Fall back to `.syzygy-kits/<kit_id>/.harness-eval/` when workspace `.harness-eval/` is absent."""
    needle = 'const evalDir = path.join(workDir, ".harness-eval");'
    replacement = (
        f'const _wsEvalDir = path.join(workDir, ".harness-eval");\n'
        f'  const _kitEvalDir = path.resolve(workDir, ".syzygy-kits", {json.dumps(kit_id)}, ".harness-eval");\n'
        f'  const evalDir = fs.existsSync(_wsEvalDir) ? _wsEvalDir : (fs.existsSync(_kitEvalDir) ? _kitEvalDir : _wsEvalDir);'
    )
    if needle in ts_content:
        return ts_content.replace(needle, replacement, 1)
    return ts_content


def _build_kit_readme(
    kit_id: str,
    bp: AgentArchitecture,
    harness: KitHarnessType,
    telemetry_mode: KitTelemetryMode,
) -> str:
    lines = [
        f"# Syzygy Harness Kit: {bp.metadata.name} (`{kit_id}`)",
        "",
        f"- **Architecture ID**: `{bp.metadata.id}` (v{bp.metadata.version})",
        f"- **Harness**: `{harness}`",
        f"- **Telemetry Mode**: `{telemetry_mode}`",
        "",
        "## Quick Install",
        "",
        "### PowerShell (Windows)",
        "```powershell",
        "# Global install (default)",
        ".\\install.ps1",
        "",
        "# Workspace install",
        ".\\install.ps1 -Scope workspace -TargetDir D:\\Projects\\my-app",
        "",
        "# Dry-run or uninstall",
        ".\\install.ps1 -DryRun",
        ".\\install.ps1 -Uninstall",
        "```",
        "",
        "### Bash (macOS / Linux)",
        "```bash",
        "chmod +x ./install.sh",
        "# Global install (default)",
        "./install.sh",
        "",
        "# Workspace install",
        "./install.sh --scope workspace --target-dir /path/to/my-app",
        "",
        "# Dry-run or uninstall",
        "./install.sh --dry-run",
        "./install.sh --uninstall",
        "```",
        "",
        "## Supported Flags",
        "- `-Scope` / `--scope`: `global` (default) or `workspace`",
        "- `-TargetDir` / `--target-dir`: destination workspace (required/used for `workspace` scope or custom config root)",
        "- `-Disabled` / `--disabled`: install Antigravity plugin with `\"disabled\": true`",
        "- `-PreserveMemory` / `--preserve-memory`: keep existing persistent memory files on reinstall (default: on)",
        "- `-Uninstall` / `--uninstall`: remove only kit-owned files and config entries",
        "- `-DryRun` / `--dry-run`: print planned actions without modifying disk",
        "- `-Force` / `--force`: overwrite non-memory conflicts",
        "",
    ]
    return "\n".join(lines)


def _build_install_ps1(kit_id: str, harness: KitHarnessType, telemetry_mode: KitTelemetryMode) -> str:
    is_agy = harness == "antigravity"
    is_v2 = harness == "opencode_v2"
    lines = [
        "param(",
        '  [ValidateSet("global", "workspace")] [string]$Scope = "global",',
        '  [string]$TargetDir = "",',
        "  [switch]$Disabled,",
        "  [bool]$PreserveMemory = $true,",
        "  [switch]$Uninstall,",
        "  [switch]$DryRun,",
        "  [switch]$Force",
        ")",
        '$ErrorActionPreference = "Stop"',
        f'$KitId = "{kit_id}"',
        f'$Harness = "{harness}"',
        f'$TelemetryMode = "{telemetry_mode}"',
        f'$IsV2 = {"$" + "true" if is_v2 else "$" + "false"}',
        "$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path",
        "",
        "function Copy-KitTree([string]$Src, [string]$Dst) {",
        "  if (-not (Test-Path $Src)) { return }",
        '  Get-ChildItem -Path $Src -Recurse -File | ForEach-Object {',
        '    $rel = $_.FullName.Substring($Src.Length).TrimStart("\\", "/")',
        "    $dest = Join-Path $Dst $rel",
        '    $isMem = $rel -match "(^|[\\\\/])memory([\\\\/]|$)"',
        "    if ($PreserveMemory -and $isMem -and (Test-Path $dest)) {",
        '      Write-Host "[skip memory] $dest"',
        "      return",
        "    }",
        "    if ($DryRun) {",
        '      Write-Host "[dry-run copy] $($_.FullName) -> $dest"',
        "      return",
        "    }",
        "    $parent = Split-Path -Parent $dest",
        "    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }",
        "    Copy-Item -Force $_.FullName $dest",
        "  }",
        "}",
        "",
    ]
    if is_agy:
        lines.extend(
            [
                'if ($Scope -eq "global") {',
                '  $BaseConfig = if ($TargetDir) { $TargetDir } else { Join-Path $HOME ".gemini\\config" }',
                '  $DestPlugin = Join-Path (Join-Path $BaseConfig "plugins") $KitId',
                "} else {",
                '  $Ws = if ($TargetDir) { $TargetDir } else { (Get-Location).Path }',
                '  $DestPlugin = Join-Path (Join-Path (Join-Path $Ws ".agents") "plugins") $KitId',
                "}",
                "if ($Uninstall) {",
                '  $Marker = Join-Path $DestPlugin "kit.json"',
                "  if (-not (Test-Path $Marker)) {",
                '    throw "Refusing to delete ${DestPlugin}: kit.json marker not found."',
                "  }",
                "  if ($DryRun) {",
                '    Write-Host "[dry-run remove] $DestPlugin"',
                "  } else {",
                "    Remove-Item -Recurse -Force $DestPlugin",
                '    Write-Host "Removed Antigravity kit $KitId from $DestPlugin"',
                "  }",
                "  exit 0",
                "}",
                '$PayloadPlugin = Join-Path $ScriptDir "payload\\plugin"',
                "Copy-KitTree $PayloadPlugin $DestPlugin",
                'if ($Scope -eq "workspace") {',
                '  $Ws = if ($TargetDir) { $TargetDir } else { (Get-Location).Path }',
                '  $WsPayload = Join-Path $ScriptDir "payload\\workspace"',
                "  if (Test-Path $WsPayload) { Copy-KitTree $WsPayload $Ws }",
                "}",
                "if ($Disabled -and -not $DryRun) {",
                '  $ManifestPath = Join-Path $DestPlugin "plugin.json"',
                "  if (Test-Path $ManifestPath) {",
                "    $mj = Get-Content $ManifestPath -Raw | ConvertFrom-Json",
                '    $mj | Add-Member -NotePropertyName "disabled" -NotePropertyValue $true -Force',
                "    $mj | ConvertTo-Json -Depth 10 | Set-Content $ManifestPath -Encoding UTF8",
                "  }",
                "}",
                "if (-not $DryRun) {",
                '  $HooksPath = Join-Path $DestPlugin "hooks.json"',
                '  if ((Test-Path $HooksPath) -and ($TelemetryMode -ne "none")) {',
                '    $PyCmd = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } elseif (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { "python" }',
                '    $raw = Get-Content $HooksPath -Raw',
                '    $raw = $raw -replace "python3? (runtime/kit_telemetry\\.py|\\.harness-eval/hook_runner\\.py)", "$PyCmd `$1"',
                "    Set-Content $HooksPath $raw -Encoding UTF8",
                "  }",
                "}",
                'Write-Host "Installed Antigravity kit $KitId -> $DestPlugin"',
            ]
        )
    else:
        # OpenCode V1 or V2 installer with opencode.json deep-merge & manifest tracking
        lines.extend(
            [
                'if ($Scope -eq "global") {',
                '  $CfgDir = if ($TargetDir) { $TargetDir } elseif ($env:OPENCODE_CONFIG_DIR) { $env:OPENCODE_CONFIG_DIR } elseif ($env:XDG_CONFIG_HOME) { Join-Path $env:XDG_CONFIG_HOME "opencode" } else { Join-Path $HOME ".config\\opencode" }',
                '  $Py = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } elseif (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { "" }',
                '  if (-not $Py) { throw "Python is required to merge/uninstall opencode.json safely." }',
                "  $Action = if ($Uninstall) { 'uninstall' } else { 'install' }",
                "  $Helper = @'",
                "import json, os, shutil, sys",
                "from pathlib import Path",
                "action, cfg_dir, payload_dir, kit_id, harness, dry_run, preserve_mem = sys.argv[1:8]",
                "cfg = Path(cfg_dir); payload = Path(payload_dir); dry = dry_run == '1'; preserve = preserve_mem == '1'",
                "kit_dir = cfg / '.syzygy-kits' / kit_id",
                "manifest_path = kit_dir / 'install_manifest.json'",
                "oc_path = cfg / 'opencode.json'",
                "is_v2 = harness == 'opencode_v2'",
                "agent_key = 'agents' if is_v2 else 'agent'",
                "def load_json(p):",
                "    return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else {}",
                "def save_json(p, data):",
                "    if dry: print(f'[dry-run write] {p}'); return",
                "    p.parent.mkdir(parents=True, exist_ok=True)",
                "    p.write_text(json.dumps(data, indent=2) + '\\n', encoding='utf-8')",
                "if action == 'uninstall':",
                "    if not manifest_path.is_file(): raise SystemExit(f'Manifest not found: {manifest_path}')",
                "    mf = load_json(manifest_path)",
                "    for rel in mf.get('owned_files', []):",
                "        fp = cfg / rel",
                "        if fp.exists():",
                "            if dry: print(f'[dry-run rm] {fp}')",
                "            else: fp.unlink()",
                "    if oc_path.is_file():",
                "        oc = load_json(oc_path)",
                "        if isinstance(oc.get('instructions'), list):",
                "            rem = set(mf.get('owned_instructions', []))",
                "            oc['instructions'] = [x for x in oc['instructions'] if x not in rem]",
                "        for k in mf.get('owned_agents', []):",
                "            if isinstance(oc.get(agent_key), dict): oc[agent_key].pop(k, None)",
                "        for k in mf.get('owned_mcps', []):",
                "            if is_v2 and isinstance(oc.get('mcp'), dict) and isinstance(oc['mcp'].get('servers'), dict): oc['mcp']['servers'].pop(k, None)",
                "            elif not is_v2 and isinstance(oc.get('mcp'), dict): oc['mcp'].pop(k, None)",
                "        for k in mf.get('owned_providers', []):",
                "            if isinstance(oc.get('provider'), dict): oc['provider'].pop(k, None)",
                "        if mf.get('default_agent_set_by_kit'):",
                "            prev = mf.get('previous_default_agent')",
                "            if prev is None: oc.pop('default_agent', None)",
                "            else: oc['default_agent'] = prev",
                "        save_json(oc_path, oc)",
                "    if not dry and kit_dir.exists(): shutil.rmtree(kit_dir)",
                "    print(f'Uninstalled OpenCode kit {kit_id}')",
                "    raise SystemExit(0)",
                "oc_existing = load_json(oc_path)",
                "if oc_path.is_file() and not (cfg / 'opencode.json.bak').exists() and not dry:",
                "    shutil.copyfile(oc_path, cfg / 'opencode.json.bak')",
                "frag = load_json(payload / 'opencode.json')",
                "owned_files = []",
                "oc_src = payload / '.opencode'",
                "if oc_src.is_dir():",
                "    for f in oc_src.rglob('*'):",
                "        if not f.is_file(): continue",
                "        rel = f.relative_to(oc_src).as_posix()",
                "        dest = cfg / rel",
                "        is_mem = '/memory/' in f'/{rel}'",
                "        if preserve and is_mem and dest.exists(): continue",
                "        if dry: print(f'[dry-run copy] {f} -> {dest}')",
                "        else: dest.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, dest)",
                "        owned_files.append(rel)",
                "if (payload / 'AGENTS.md').is_file():",
                "    ag_rel = f'.syzygy-kits/{kit_id}/AGENTS.md'",
                "    ag_dst = cfg / ag_rel",
                "    if not dry: ag_dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(payload / 'AGENTS.md', ag_dst)",
                "    owned_files.append(ag_rel)",
                "if (payload / '.harness-eval').is_dir():",
                "    for f in (payload / '.harness-eval').rglob('*'):",
                "        if not f.is_file(): continue",
                "        rel = f'.syzygy-kits/{kit_id}/.harness-eval/' + f.relative_to(payload / '.harness-eval').as_posix()",
                "        dst = cfg / rel",
                "        if not dry: dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, dst)",
                "        owned_files.append(rel)",
                "instr = list(oc_existing.get('instructions') or [])",
                "added_instr = []",
                "ag_instr = f'.syzygy-kits/{kit_id}/AGENTS.md'",
                "if ag_instr not in instr: instr.append(ag_instr); added_instr.append(ag_instr)",
                "oc_existing['instructions'] = instr",
                "added_agents = []",
                "if isinstance(frag.get(agent_key), dict):",
                "    dst = dict(oc_existing.get(agent_key) or {})",
                "    for k, v in frag[agent_key].items(): dst[k] = v; added_agents.append(k)",
                "    oc_existing[agent_key] = dst",
                "added_mcps = []",
                "if is_v2 and isinstance(frag.get('mcp'), dict) and isinstance(frag['mcp'].get('servers'), dict):",
                "    m = dict(oc_existing.get('mcp') or {}); srvs = dict(m.get('servers') or {})",
                "    for k, v in frag['mcp']['servers'].items(): srvs[k] = v; added_mcps.append(k)",
                "    m['servers'] = srvs; oc_existing['mcp'] = m",
                "elif not is_v2 and isinstance(frag.get('mcp'), dict):",
                "    m = dict(oc_existing.get('mcp') or {})",
                "    for k, v in frag['mcp'].items(): m[k] = v; added_mcps.append(k)",
                "    oc_existing['mcp'] = m",
                "added_prov = []",
                "if isinstance(frag.get('provider'), dict):",
                "    p = dict(oc_existing.get('provider') or {})",
                "    for k, v in frag['provider'].items(): p[k] = v; added_prov.append(k)",
                "    oc_existing['provider'] = p",
                "save_json(oc_path, oc_existing)",
                "save_json(manifest_path, {'kit_id': kit_id, 'harness': harness, 'owned_files': owned_files, 'owned_instructions': added_instr, 'owned_agents': added_agents, 'owned_mcps': added_mcps, 'owned_providers': added_prov})",
                "print(f'Installed OpenCode kit {kit_id} -> {cfg}')",
                "'@",
                '  $DryFlag = if ($DryRun) { "1" } else { "0" }',
                '  $PresFlag = if ($PreserveMemory) { "1" } else { "0" }',
                '  $Helper | & $Py - $Action $CfgDir (Join-Path $ScriptDir "payload") $KitId $Harness $DryFlag $PresFlag',
                "} else {",
                '  $Ws = if ($TargetDir) { $TargetDir } else { (Get-Location).Path }',
                "  if ($Uninstall) {",
                '    Write-Host "Workspace uninstall: remove .opencode/.syzygy-kits/$KitId and kit files manually or use --force redeploy."',
                "    exit 0",
                "  }",
                '  Copy-KitTree (Join-Path $ScriptDir "payload") $Ws',
                '  Write-Host "Installed OpenCode workspace kit $KitId -> $Ws"',
                "}",
            ]
        )
    return "\n".join(lines) + "\n"


def _build_install_sh(kit_id: str, harness: KitHarnessType, telemetry_mode: KitTelemetryMode) -> str:
    is_agy = harness == "antigravity"
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f'KIT_ID="{kit_id}"',
        f'HARNESS="{harness}"',
        f'TELEMETRY_MODE="{telemetry_mode}"',
        'SCOPE="global"',
        'TARGET_DIR=""',
        "DISABLED=0",
        "PRESERVE_MEMORY=1",
        "UNINSTALL=0",
        "DRY_RUN=0",
        "FORCE=0",
        'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"',
        "",
        "while [[ $# -gt 0 ]]; do",
        '  case "$1" in',
        '    --scope) SCOPE="$2"; shift 2 ;;',
        '    --target-dir) TARGET_DIR="$2"; shift 2 ;;',
        "    --disabled) DISABLED=1; shift ;;",
        "    --preserve-memory) PRESERVE_MEMORY=1; shift ;;",
        "    --no-preserve-memory) PRESERVE_MEMORY=0; shift ;;",
        "    --uninstall) UNINSTALL=1; shift ;;",
        "    --dry-run) DRY_RUN=1; shift ;;",
        "    --force) FORCE=1; shift ;;",
        '    *) echo "Unknown flag: $1" >&2; exit 2 ;;',
        "  esac",
        "done",
        "",
        'PY_CMD="$(command -v python3 || command -v python || true)"',
        "",
        "copy_tree() {",
        '  local src="$1" dst="$2"',
        '  [[ -d "$src" ]] || return 0',
        '  while IFS= read -r -d "" f; do',
        '    local rel="${f#$src/}"',
        '    local out="$dst/$rel"',
        '    if [[ "$PRESERVE_MEMORY" -eq 1 && "$rel" == *memory/* && -e "$out" ]]; then',
        '      echo "[skip memory] $out"',
        "      continue",
        "    fi",
        '    if [[ "$DRY_RUN" -eq 1 ]]; then',
        '      echo "[dry-run copy] $f -> $out"',
        "      continue",
        "    fi",
        '    mkdir -p "$(dirname "$out")"',
        '    cp -f "$f" "$out"',
        '    [[ "$f" == *.sh ]] && chmod +x "$out" || true',
        '  done < <(find "$src" -type f -print0)',
        "}",
        "",
    ]
    if is_agy:
        lines.extend(
            [
                'if [[ "$SCOPE" == "global" ]]; then',
                '  BASE_CFG="${TARGET_DIR:-$HOME/.gemini/config}"',
                '  DEST_PLUGIN="$BASE_CFG/plugins/$KIT_ID"',
                "else",
                '  WS="${TARGET_DIR:-$PWD}"',
                '  DEST_PLUGIN="$WS/.agents/plugins/$KIT_ID"',
                "fi",
                'if [[ "$UNINSTALL" -eq 1 ]]; then',
                '  if [[ ! -f "$DEST_PLUGIN/kit.json" ]]; then',
                '    echo "Refusing to delete $DEST_PLUGIN: kit.json marker not found." >&2',
                "    exit 1",
                "  fi",
                '  if [[ "$DRY_RUN" -eq 1 ]]; then echo "[dry-run remove] $DEST_PLUGIN"; else rm -rf "$DEST_PLUGIN"; fi',
                "  exit 0",
                "fi",
                'copy_tree "$SCRIPT_DIR/payload/plugin" "$DEST_PLUGIN"',
                'if [[ "$SCOPE" == "workspace" ]]; then',
                '  copy_tree "$SCRIPT_DIR/payload/workspace" "${TARGET_DIR:-$PWD}"',
                "fi",
                'if [[ "$DISABLED" -eq 1 && "$DRY_RUN" -eq 0 && -n "$PY_CMD" && -f "$DEST_PLUGIN/plugin.json" ]]; then',
                '  "$PY_CMD" - "$DEST_PLUGIN/plugin.json" <<\'EOF\'',
                "import json, sys",
                "from pathlib import Path",
                "p = Path(sys.argv[1])",
                "d = json.loads(p.read_text(encoding='utf-8'))",
                "d['disabled'] = True",
                "p.write_text(json.dumps(d, indent=2) + '\\n', encoding='utf-8')",
                "EOF",
                "fi",
                'if [[ "$DRY_RUN" -eq 0 && -n "$PY_CMD" && "$TELEMETRY_MODE" != "none" && -f "$DEST_PLUGIN/hooks.json" ]]; then',
                '  PY_BIN="$(basename "$PY_CMD")"',
                '  "$PY_CMD" - "$DEST_PLUGIN/hooks.json" "$PY_BIN" <<\'EOF\'',
                "import re, sys",
                "from pathlib import Path",
                "p = Path(sys.argv[1]); py_bin = sys.argv[2]",
                "raw = p.read_text(encoding='utf-8')",
                "raw = re.sub(r'python3? (runtime/kit_telemetry\\.py|\\.harness-eval/hook_runner\\.py)', f'{py_bin} \\\\1', raw)",
                "p.write_text(raw, encoding='utf-8')",
                "EOF",
                "fi",
                'echo "Installed Antigravity kit $KIT_ID -> $DEST_PLUGIN"',
            ]
        )
    else:
        lines.extend(
            [
                'if [[ "$SCOPE" == "global" ]]; then',
                '  CFG_DIR="${TARGET_DIR:-${OPENCODE_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/opencode}}"',
                '  [[ -n "$PY_CMD" ]] || { echo "Python is required to merge/uninstall opencode.json safely." >&2; exit 1; }',
                '  ACTION="install"',
                '  [[ "$UNINSTALL" -eq 1 ]] && ACTION="uninstall"',
                '  "$PY_CMD" - "$ACTION" "$CFG_DIR" "$SCRIPT_DIR/payload" "$KIT_ID" "$HARNESS" "$DRY_RUN" "$PRESERVE_MEMORY" <<\'EOF\'',
                "import json, shutil, sys",
                "from pathlib import Path",
                "action, cfg_dir, payload_dir, kit_id, harness, dry_s, pres_s = sys.argv[1:8]",
                "cfg = Path(cfg_dir); payload = Path(payload_dir); dry = dry_s == '1'; preserve = pres_s == '1'",
                "kit_dir = cfg / '.syzygy-kits' / kit_id",
                "manifest_path = kit_dir / 'install_manifest.json'",
                "oc_path = cfg / 'opencode.json'",
                "is_v2 = harness == 'opencode_v2'",
                "agent_key = 'agents' if is_v2 else 'agent'",
                "def load_json(p): return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else {}",
                "def save_json(p, data):",
                "    if dry: print(f'[dry-run write] {p}'); return",
                "    p.parent.mkdir(parents=True, exist_ok=True)",
                "    p.write_text(json.dumps(data, indent=2) + '\\n', encoding='utf-8')",
                "if action == 'uninstall':",
                "    if not manifest_path.is_file(): raise SystemExit(f'Manifest not found: {manifest_path}')",
                "    mf = load_json(manifest_path)",
                "    for rel in mf.get('owned_files', []):",
                "        fp = cfg / rel",
                "        if fp.exists():",
                "            if dry: print(f'[dry-run rm] {fp}')",
                "            else: fp.unlink()",
                "    if oc_path.is_file():",
                "        oc = load_json(oc_path)",
                "        if isinstance(oc.get('instructions'), list):",
                "            rem = set(mf.get('owned_instructions', []))",
                "            oc['instructions'] = [x for x in oc['instructions'] if x not in rem]",
                "        for k in mf.get('owned_agents', []):",
                "            if isinstance(oc.get(agent_key), dict): oc[agent_key].pop(k, None)",
                "        for k in mf.get('owned_mcps', []):",
                "            if is_v2 and isinstance(oc.get('mcp'), dict) and isinstance(oc['mcp'].get('servers'), dict): oc['mcp']['servers'].pop(k, None)",
                "            elif not is_v2 and isinstance(oc.get('mcp'), dict): oc['mcp'].pop(k, None)",
                "        for k in mf.get('owned_providers', []):",
                "            if isinstance(oc.get('provider'), dict): oc['provider'].pop(k, None)",
                "        if mf.get('default_agent_set_by_kit'):",
                "            prev = mf.get('previous_default_agent')",
                "            if prev is None: oc.pop('default_agent', None)",
                "            else: oc['default_agent'] = prev",
                "        save_json(oc_path, oc)",
                "    if not dry and kit_dir.exists(): shutil.rmtree(kit_dir)",
                "    print(f'Uninstalled OpenCode kit {kit_id}')",
                "    raise SystemExit(0)",
                "oc_existing = load_json(oc_path)",
                "if oc_path.is_file() and not (cfg / 'opencode.json.bak').exists() and not dry:",
                "    shutil.copyfile(oc_path, cfg / 'opencode.json.bak')",
                "frag = load_json(payload / 'opencode.json')",
                "owned_files = []",
                "oc_src = payload / '.opencode'",
                "if oc_src.is_dir():",
                "    for f in oc_src.rglob('*'):",
                "        if not f.is_file(): continue",
                "        rel = f.relative_to(oc_src).as_posix()",
                "        dest = cfg / rel",
                "        if preserve and '/memory/' in f'/{rel}' and dest.exists(): continue",
                "        if dry: print(f'[dry-run copy] {f} -> {dest}')",
                "        else: dest.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, dest)",
                "        owned_files.append(rel)",
                "if (payload / 'AGENTS.md').is_file():",
                "    ag_rel = f'.syzygy-kits/{kit_id}/AGENTS.md'",
                "    if not dry: (cfg / ag_rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(payload / 'AGENTS.md', cfg / ag_rel)",
                "    owned_files.append(ag_rel)",
                "if (payload / '.harness-eval').is_dir():",
                "    for f in (payload / '.harness-eval').rglob('*'):",
                "        if not f.is_file(): continue",
                "        rel = f'.syzygy-kits/{kit_id}/.harness-eval/' + f.relative_to(payload / '.harness-eval').as_posix()",
                "        if not dry: (cfg / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, cfg / rel)",
                "        owned_files.append(rel)",
                "instr = list(oc_existing.get('instructions') or [])",
                "added_instr = []",
                "ag_instr = f'.syzygy-kits/{kit_id}/AGENTS.md'",
                "if ag_instr not in instr: instr.append(ag_instr); added_instr.append(ag_instr)",
                "oc_existing['instructions'] = instr",
                "added_agents = []",
                "if isinstance(frag.get(agent_key), dict):",
                "    dst = dict(oc_existing.get(agent_key) or {})",
                "    for k, v in frag[agent_key].items(): dst[k] = v; added_agents.append(k)",
                "    oc_existing[agent_key] = dst",
                "added_mcps = []",
                "if is_v2 and isinstance(frag.get('mcp'), dict) and isinstance(frag['mcp'].get('servers'), dict):",
                "    m = dict(oc_existing.get('mcp') or {}); srvs = dict(m.get('servers') or {})",
                "    for k, v in frag['mcp']['servers'].items(): srvs[k] = v; added_mcps.append(k)",
                "    m['servers'] = srvs; oc_existing['mcp'] = m",
                "elif not is_v2 and isinstance(frag.get('mcp'), dict):",
                "    m = dict(oc_existing.get('mcp') or {})",
                "    for k, v in frag['mcp'].items(): m[k] = v; added_mcps.append(k)",
                "    oc_existing['mcp'] = m",
                "added_prov = []",
                "if isinstance(frag.get('provider'), dict):",
                "    p = dict(oc_existing.get('provider') or {})",
                "    for k, v in frag['provider'].items(): p[k] = v; added_prov.append(k)",
                "    oc_existing['provider'] = p",
                "save_json(oc_path, oc_existing)",
                "save_json(manifest_path, {'kit_id': kit_id, 'harness': harness, 'owned_files': owned_files, 'owned_instructions': added_instr, 'owned_agents': added_agents, 'owned_mcps': added_mcps, 'owned_providers': added_prov})",
                "print(f'Installed OpenCode kit {kit_id} -> {cfg}')",
                "EOF",
                "else",
                '  WS="${TARGET_DIR:-$PWD}"',
                '  if [[ "$UNINSTALL" -eq 1 ]]; then',
                '    echo "Workspace uninstall: remove .opencode/.syzygy-kits/$KIT_ID and kit files manually."',
                "    exit 0",
                "  fi",
                '  copy_tree "$SCRIPT_DIR/payload" "$WS"',
                '  echo "Installed OpenCode workspace kit $KIT_ID -> $WS"',
                "fi",
            ]
        )
    return "\n".join(lines) + "\n"


def compile_kit(
    blueprint: AgentArchitecture,
    harness: KitHarnessType,
    deploy_target: KitDeployTarget = "global",
    telemetry_mode: KitTelemetryMode = "local_telemetry",
    kit_id: Optional[str] = None,
    start_disabled: bool = False,
    preserve_existing_memory: bool = True,
    skip_global_mcp_duplicates: bool = True,
    set_default_agent: bool = False,
    gemini_config_dir: Optional[Path] = None,
    opencode_config_dir: Optional[Path] = None,
) -> KitCompilationResult:
    """Compile a blueprint into a standalone Antigravity or OpenCode (v1/v2) kit."""
    valid_harness = _validate_kit_harness(harness)
    resolved_kit_id = validate_safe_slug_id((kit_id or blueprint.metadata.id).strip(), kind="kit")
    kit_slug = _kit_slug_ident(resolved_kit_id)
    now_iso = _utc_now_iso()

    bp_for_kit, memory_seed_files, memory_paths = _remap_blueprint_memory_for_kit(
        blueprint,
        valid_harness,
        deploy_target,
        telemetry_mode,
        resolved_kit_id,
    )
    bp_for_kit.metadata.id = resolved_kit_id

    notes: List[str] = []
    warnings: List[str] = []
    kit_meta: Dict[str, Any] = {
        "kit_id": resolved_kit_id,
        "architecture_id": blueprint.metadata.id,
        "architecture_name": blueprint.metadata.name,
        "architecture_version": blueprint.metadata.version,
        "harness": valid_harness,
        "deploy_target": deploy_target,
        "telemetry_mode": telemetry_mode,
        "orchestrator_id": blueprint.orchestrator.id,
        "subagent_ids": [sa.id for sa in blueprint.subagents],
        "agent_ids": [blueprint.orchestrator.id, *[sa.id for sa in blueprint.subagents]],
        "memory_paths": memory_paths,
        "created_at": now_iso,
    }

    kit_manifest: Dict[str, Any] = {
        "kit_id": resolved_kit_id,
        "architecture_id": blueprint.metadata.id,
        "architecture_name": blueprint.metadata.name,
        "architecture_version": blueprint.metadata.version,
        "harness": valid_harness,
        "deploy_target": deploy_target,
        "telemetry_mode": telemetry_mode,
        "start_disabled": start_disabled,
        "preserve_existing_memory": preserve_existing_memory,
        "memory_files": memory_paths,
        "created_at": now_iso,
    }

    out_files: List[CompiledFile] = []
    skipped_global_mcps: List[str] = []
    install_root: Optional[str] = None
    install_commands: List[str] = []
    launch_instructions: List[str] = []

    if valid_harness == "antigravity":
        global_sources_override: Optional[Dict[str, str]] = None
        if skip_global_mcp_duplicates and deploy_target == "global":
            # Exclude our own plugin directory so reinstalling a global kit never strips its own mcp_config.json.
            global_sources_override = mcp_catalog.get_antigravity_global_mcp_sources(
                gemini_config_dir=_get_gemini_config_dir(gemini_config_dir),
                exclude_plugin_dir_name=resolved_kit_id,
            )
        elif skip_global_mcp_duplicates and gemini_config_dir is not None:
            global_sources_override = mcp_catalog.get_antigravity_global_mcp_sources(
                gemini_config_dir=gemini_config_dir,
            )

        compiled = AntigravityAdapter().compile(
            blueprint=bp_for_kit,
            run_id="kit-local",
            server_url="",
            workspace_dir=None,
            skip_global_mcp_duplicates=skip_global_mcp_duplicates,
            global_mcp_sources_override=global_sources_override,
        )
        notes.extend(compiled.notes)
        skipped_global_mcps = list(compiled.skipped_global_mcps)
        plugin_prefix = f".agents/plugins/{resolved_kit_id}/"
        py_cmd = _portable_python_cmd()

        plugin_files: List[CompiledFile] = []
        ws_files: List[CompiledFile] = []

        for cf in compiled.files:
            norm = _normalize_rel(cf.relative_path)
            if norm.startswith(".harness-eval/"):
                if telemetry_mode == "full_harness_eval":
                    if deploy_target == "global":
                        # For global Antigravity full_harness_eval, keep .harness-eval strictly inside plugin dir.
                        content = cf.content
                        if norm == ".harness-eval/hook_runner.py":
                            content = _patch_full_eval_hook_runner_for_global_plugin(content)
                        elif norm == ".harness-eval/topology_config.json":
                            try:
                                tc = json_loads_sanitized(content)
                                if isinstance(tc, dict):
                                    tc["server_url"] = ""
                                    tc["run_id"] = "kit-local"
                                    content = json_dumps_sanitized(tc, indent=2) + "\n"
                            except Exception:
                                pass
                        plugin_files.append(
                            CompiledFile(
                                relative_path=norm,
                                content=content,
                                description=cf.description,
                                executable=cf.executable,
                                preserve_if_exists=cf.preserve_if_exists,
                                encoding=cf.encoding,
                            )
                        )
                    else:
                        ws_files.append(cf)
                continue

            if norm.startswith(plugin_prefix):
                rel_in_plugin = norm[len(plugin_prefix) :]
                if rel_in_plugin.startswith(".harness-eval/"):
                    if telemetry_mode != "full_harness_eval":
                        continue
                    content = cf.content
                    if deploy_target == "global" and rel_in_plugin == ".harness-eval/hook_runner.py":
                        content = _patch_full_eval_hook_runner_for_global_plugin(content)
                    if rel_in_plugin == ".harness-eval/topology_config.json":
                        try:
                            tc = json_loads_sanitized(content)
                            if isinstance(tc, dict):
                                tc["server_url"] = ""
                                tc["run_id"] = "kit-local"
                                content = json_dumps_sanitized(tc, indent=2) + "\n"
                        except Exception:
                            pass
                    # Avoid duplicate writes if root .harness-eval was already added for global
                    if any(pf.relative_path == rel_in_plugin for pf in plugin_files):
                        continue
                    plugin_files.append(
                        CompiledFile(
                            relative_path=rel_in_plugin,
                            content=content,
                            description=cf.description,
                            executable=cf.executable,
                            preserve_if_exists=cf.preserve_if_exists,
                            encoding=cf.encoding,
                        )
                    )
                    continue

                if rel_in_plugin == "plugin.json":
                    # Emit ONLY valid Antigravity top-level plugin.json fields.
                    strict_manifest: Dict[str, Any] = {
                        "name": resolved_kit_id,
                        "displayName": blueprint.metadata.name,
                        "version": blueprint.metadata.version or "1.0.0",
                        "description": blueprint.metadata.description
                        or f"Syzygy-harness kit plugin for {blueprint.metadata.name}",
                        "author": "Syzygy",
                    }
                    if start_disabled:
                        strict_manifest["disabled"] = True
                    plugin_files.append(
                        CompiledFile(
                            relative_path="plugin.json",
                            content=json.dumps(strict_manifest, indent=2) + "\n",
                            description="Strict Antigravity plugin manifest",
                        )
                    )
                    continue

                if rel_in_plugin == "hooks.json":
                    if telemetry_mode == "none":
                        continue
                    if telemetry_mode == "local_telemetry":
                        cmd_prefix = py_cmd if deploy_target == "global" else "python"
                        hooks_obj = _build_antigravity_hooks_json(
                            cmd_prefix,
                            "runtime/kit_telemetry.py",
                            f"syzygy-kit-{kit_slug}-telemetry",
                        )
                    else:
                        cmd_prefix = py_cmd if deploy_target == "global" else "python"
                        hooks_obj = _build_antigravity_hooks_json(
                            cmd_prefix,
                            ".harness-eval/hook_runner.py",
                            f"syzygy-kit-{kit_slug}-eval",
                        )
                    plugin_files.append(
                        CompiledFile(
                            relative_path="hooks.json",
                            content=json.dumps(hooks_obj, indent=2) + "\n",
                            description=f"Antigravity plugin hooks.json ({telemetry_mode})",
                        )
                    )
                    continue

                plugin_files.append(
                    CompiledFile(
                        relative_path=rel_in_plugin,
                        content=cf.content,
                        description=cf.description,
                        executable=cf.executable,
                        preserve_if_exists=cf.preserve_if_exists,
                        encoding=cf.encoding,
                    )
                )
            elif norm == "GEMINI.md":
                ws_files.append(cf)

        # Memory seeds for non-full_harness_eval modes (deduplicate against adapter-emitted copies)
        existing_plugin_rels = {_normalize_rel(pf.relative_path) for pf in plugin_files}
        for sf in memory_seed_files:
            snorm = _normalize_rel(sf.relative_path)
            if snorm.startswith(plugin_prefix):
                rel_mem = snorm[len(plugin_prefix) :]
            else:
                rel_mem = snorm
            if rel_mem in existing_plugin_rels:
                continue
            existing_plugin_rels.add(rel_mem)
            plugin_files.append(
                CompiledFile(
                    relative_path=rel_mem,
                    content=sf.content,
                    description=sf.description,
                    preserve_if_exists=sf.preserve_if_exists,
                )
            )

        # Kit metadata & local telemetry runtime
        plugin_files.append(
            CompiledFile(
                relative_path="kit.json",
                content=json_dumps_sanitized(kit_manifest, indent=2) + "\n",
                description="Syzygy Harness kit manifest",
            )
        )
        plugin_files.append(
            CompiledFile(
                relative_path="runtime/kit_meta.json",
                content=json_dumps_sanitized(kit_meta, indent=2) + "\n",
                description="Runtime kit telemetry metadata",
            )
        )
        if telemetry_mode == "local_telemetry":
            plugin_files.append(
                CompiledFile(
                    relative_path="runtime/kit_telemetry.py",
                    content=_AGY_LOCAL_TELEMETRY_PY,
                    description="Stdlib-only local Antigravity telemetry hook (zero HTTP)",
                    executable=True,
                )
            )

        if deploy_target == "global":
            cfg_dir = _get_gemini_config_dir(gemini_config_dir)
            install_root = str(cfg_dir / "plugins" / resolved_kit_id)
            out_files = plugin_files
            launch_instructions = [
                f"Installed globally at `{install_root}`.",
                f"Restart Antigravity or reload plugins to activate `{resolved_kit_id}`.",
            ]
        else:
            for pf in plugin_files:
                out_files.append(
                    CompiledFile(
                        relative_path=f"payload/plugin/{pf.relative_path}",
                        content=pf.content,
                        description=pf.description,
                        executable=pf.executable,
                        preserve_if_exists=pf.preserve_if_exists,
                        encoding=pf.encoding,
                    )
                )
            for wf in ws_files:
                out_files.append(
                    CompiledFile(
                        relative_path=f"payload/workspace/{_normalize_rel(wf.relative_path)}",
                        content=wf.content,
                        description=wf.description,
                        executable=wf.executable,
                        preserve_if_exists=wf.preserve_if_exists,
                        encoding=wf.encoding,
                    )
                )
            out_files.extend(
                [
                    CompiledFile(
                        relative_path="kit.json",
                        content=json_dumps_sanitized(kit_manifest, indent=2) + "\n",
                        description="Top-level portable kit manifest",
                    ),
                    CompiledFile(
                        relative_path="blueprint.yaml",
                        content=blueprint_to_yaml(blueprint),
                        description="Original architecture blueprint YAML",
                    ),
                    CompiledFile(
                        relative_path="README.md",
                        content=_build_kit_readme(resolved_kit_id, blueprint, valid_harness, telemetry_mode),
                        description="Kit installation and usage instructions",
                    ),
                    CompiledFile(
                        relative_path="install.ps1",
                        content=_build_install_ps1(resolved_kit_id, valid_harness, telemetry_mode),
                        description="Windows PowerShell kit installer",
                    ),
                    CompiledFile(
                        relative_path="install.sh",
                        content=_build_install_sh(resolved_kit_id, valid_harness, telemetry_mode),
                        description="POSIX Bash kit installer",
                        executable=True,
                    ),
                ]
            )
            install_commands = [
                ".\\install.ps1",
                "./install.sh",
            ]
            launch_instructions = [
                "Run `.\\install.ps1` (Windows) or `./install.sh` (macOS/Linux) for global install.",
                "Pass `-Scope workspace -TargetDir <dir>` or `--scope workspace --target-dir <dir>` for per-project install.",
            ]
    else:
        # OpenCode V1 or V2
        is_v2 = valid_harness == "opencode_v2"
        adapter = OpenCodeV2Adapter() if is_v2 else OpenCodeAdapter()
        compiled = adapter.compile(
            blueprint=bp_for_kit,
            run_id="kit-local",
            server_url="",
            workspace_dir=None,
            skip_global_mcp_duplicates=skip_global_mcp_duplicates,
        )
        notes.extend(compiled.notes)
        plugin_subdir = "plugins" if is_v2 else "plugin"
        kit_plugin_rel = f".opencode/{plugin_subdir}/syzygy_kit_{kit_slug}.ts"
        old_plugin_rel = f".opencode/{plugin_subdir}/harness_eval_telemetry.ts"

        for cf in compiled.files:
            norm = _normalize_rel(cf.relative_path)
            if norm.startswith(".harness-eval/"):
                if telemetry_mode != "full_harness_eval":
                    continue
                content = cf.content
                if norm == ".harness-eval/topology_config.json":
                    try:
                        tc = json_loads_sanitized(content)
                        if isinstance(tc, dict):
                            tc["server_url"] = ""
                            tc["run_id"] = "kit-local"
                            content = json_dumps_sanitized(tc, indent=2) + "\n"
                    except Exception:
                        pass
                target_rel = (
                    f".syzygy-kits/{resolved_kit_id}/{norm}"
                    if deploy_target == "global"
                    else f"payload/{norm}"
                )
                out_files.append(
                    CompiledFile(
                        relative_path=target_rel,
                        content=content,
                        description=cf.description,
                        executable=cf.executable,
                        preserve_if_exists=cf.preserve_if_exists,
                        encoding=cf.encoding,
                    )
                )
                continue

            if norm == old_plugin_rel:
                if telemetry_mode == "none":
                    continue
                if telemetry_mode == "local_telemetry":
                    ts_content = _build_opencode_local_telemetry_ts(
                        is_v2=is_v2,
                        kit_id=resolved_kit_id,
                        kit_slug=kit_slug,
                        kit_meta=kit_meta,
                        orchestrator_id=blueprint.orchestrator.id,
                        subagent_ids=[sa.id for sa in blueprint.subagents],
                    )
                else:
                    ts_content = (
                        _patch_opencode_full_eval_ts_for_global(cf.content, resolved_kit_id)
                        if deploy_target == "global"
                        else cf.content
                    )
                target_rel = (
                    f"{plugin_subdir}/syzygy_kit_{kit_slug}.ts"
                    if deploy_target == "global"
                    else f"payload/{kit_plugin_rel}"
                )
                out_files.append(
                    CompiledFile(
                        relative_path=target_rel,
                        content=ts_content,
                        description=f"OpenCode {valid_harness} kit plugin ({telemetry_mode})",
                    )
                )
                continue

            if norm == "AGENTS.md":
                if deploy_target == "global":
                    out_files.append(
                        CompiledFile(
                            relative_path=f".syzygy-kits/{resolved_kit_id}/AGENTS.md",
                            content=cf.content,
                            description="Kit-scoped OpenCode AGENTS.md instruction contract",
                        )
                    )
                else:
                    out_files.append(
                        CompiledFile(
                            relative_path="payload/AGENTS.md",
                            content=cf.content,
                            description=cf.description,
                        )
                    )
                continue

            if norm == "opencode.json":
                if deploy_target == "global":
                    # Update instructions pointer so kit AGENTS.md resolves inside ~/.config/opencode/
                    try:
                        oc_obj = json_loads_sanitized(cf.content)
                        if isinstance(oc_obj, dict) and isinstance(oc_obj.get("instructions"), list):
                            oc_obj["instructions"] = [
                                f".syzygy-kits/{resolved_kit_id}/AGENTS.md" if x == "AGENTS.md" else x
                                for x in oc_obj["instructions"]
                            ]
                            content = json_dumps_sanitized(oc_obj, indent=2) + "\n"
                        else:
                            content = cf.content
                    except Exception:
                        content = cf.content
                    out_files.append(
                        CompiledFile(
                            relative_path="opencode.json",
                            content=content,
                            description="OpenCode config fragment to deep-merge into global opencode.json",
                        )
                    )
                else:
                    out_files.append(
                        CompiledFile(
                            relative_path="payload/opencode.json",
                            content=cf.content,
                            description=cf.description,
                        )
                    )
                continue

            if norm.startswith(".opencode/"):
                target_rel = norm[len(".opencode/") :] if deploy_target == "global" else f"payload/{norm}"
                out_files.append(
                    CompiledFile(
                        relative_path=target_rel,
                        content=cf.content,
                        description=cf.description,
                        executable=cf.executable,
                        preserve_if_exists=cf.preserve_if_exists,
                        encoding=cf.encoding,
                    )
                )

        # Memory seeds for non-full_harness_eval modes (deduplicate against adapter-emitted copies)
        existing_out_rels = {_normalize_rel(f.relative_path) for f in out_files}
        for sf in memory_seed_files:
            snorm = _normalize_rel(sf.relative_path)
            target_rel = snorm if deploy_target == "global" else f"payload/{snorm}"
            if target_rel in existing_out_rels:
                continue
            existing_out_rels.add(target_rel)
            out_files.append(
                CompiledFile(
                    relative_path=target_rel,
                    content=sf.content,
                    description=sf.description,
                    preserve_if_exists=sf.preserve_if_exists,
                )
            )

        kit_meta_rel = (
            f".syzygy-kits/{resolved_kit_id}/kit_meta.json"
            if deploy_target == "global"
            else f"payload/.opencode/.syzygy-kits/{resolved_kit_id}/kit_meta.json"
        )
        kit_json_rel = (
            f".syzygy-kits/{resolved_kit_id}/kit.json"
            if deploy_target == "global"
            else "kit.json"
        )
        out_files.append(
            CompiledFile(
                relative_path=kit_meta_rel,
                content=json_dumps_sanitized(kit_meta, indent=2) + "\n",
                description="Runtime OpenCode kit metadata",
            )
        )
        out_files.append(
            CompiledFile(
                relative_path=kit_json_rel,
                content=json_dumps_sanitized(kit_manifest, indent=2) + "\n",
                description="Syzygy Harness kit manifest",
            )
        )

        if deploy_target == "global":
            cfg_dir = _get_opencode_config_dir(opencode_config_dir)
            install_root = str(cfg_dir)
            launch_instructions = [
                f"Merged into global OpenCode config at `{install_root}`.",
                f"Select agent `{blueprint.orchestrator.id}` in OpenCode (`opencode agent list`).",
            ]
        else:
            out_files.extend(
                [
                    CompiledFile(
                        relative_path="blueprint.yaml",
                        content=blueprint_to_yaml(blueprint),
                        description="Original architecture blueprint YAML",
                    ),
                    CompiledFile(
                        relative_path="README.md",
                        content=_build_kit_readme(resolved_kit_id, blueprint, valid_harness, telemetry_mode),
                        description="Kit installation and usage instructions",
                    ),
                    CompiledFile(
                        relative_path="install.ps1",
                        content=_build_install_ps1(resolved_kit_id, valid_harness, telemetry_mode),
                        description="Windows PowerShell kit installer",
                    ),
                    CompiledFile(
                        relative_path="install.sh",
                        content=_build_install_sh(resolved_kit_id, valid_harness, telemetry_mode),
                        description="POSIX Bash kit installer",
                        executable=True,
                    ),
                ]
            )
            install_commands = [
                ".\\install.ps1",
                "./install.sh",
            ]
            launch_instructions = [
                "Run `.\\install.ps1` (Windows) or `./install.sh` (macOS/Linux) for global install.",
                "Pass `-Scope workspace -TargetDir <dir>` or `--scope workspace --target-dir <dir>` for per-project install.",
            ]

    return KitCompilationResult(
        kit_id=resolved_kit_id,
        architecture_id=blueprint.metadata.id,
        architecture_name=blueprint.metadata.name,
        architecture_version=blueprint.metadata.version,
        harness=valid_harness,
        deploy_target=deploy_target,
        telemetry_mode=telemetry_mode,
        start_disabled=start_disabled,
        preserve_existing_memory=preserve_existing_memory,
        skip_global_mcp_duplicates=skip_global_mcp_duplicates,
        set_default_agent=set_default_agent,
        install_root=install_root,
        files=out_files,
        memory_files=memory_paths,
        skipped_global_mcps=skipped_global_mcps,
        notes=notes,
        warnings=warnings,
        manifest=kit_manifest,
        install_commands=install_commands,
        launch_instructions=launch_instructions,
    )


def _write_compiled_file(root: Path, cf: CompiledFile, preserve_existing_memory: bool) -> Tuple[str, bool]:
    """Write a single CompiledFile safely inside `root`. Returns `(rel_path, was_preserved)`."""
    from app.compilers import _cleanup_path, _is_reparse_link, _resolve_safe_workspace_output_path

    dest = _resolve_safe_workspace_output_path(root, cf.relative_path)
    if (
        preserve_existing_memory
        and cf.preserve_if_exists
        and dest.exists()
        and not _is_reparse_link(dest)
    ):
        return cf.relative_path, True
    if _is_reparse_link(dest) or dest.is_dir():
        _cleanup_path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if getattr(cf, "encoding", "utf-8") == "base64":
        raw_bytes = base64.b64decode(cf.content, validate=True)
        dest.write_bytes(raw_bytes)
    else:
        dest.write_text(cf.content, encoding="utf-8")
    if os.name != "nt" and cf.executable:
        try:
            os.chmod(dest, 0o755)
        except OSError:
            pass
    return cf.relative_path, False


def build_kit_zip_bytes(result: KitCompilationResult) -> bytes:
    """Serialize a KitCompilationResult into an in-memory ZIP preserving POSIX 0o755 bits."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for cf in result.files:
            arcname = _normalize_rel(cf.relative_path)
            info = zipfile.ZipInfo(arcname)
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = 0o100755 if cf.executable else 0o100644
            info.external_attr = mode << 16
            data = (
                base64.b64decode(cf.content, validate=True)
                if getattr(cf, "encoding", "utf-8") == "base64"
                else cf.content.encode("utf-8")
            )
            zf.writestr(info, data)
    return buf.getvalue()


def _detect_opencode_config_schema_version(oc_data: Dict[str, Any]) -> Optional[str]:
    if not oc_data:
        return None
    has_v2 = (
        isinstance(oc_data.get("agents"), dict)
        or (isinstance(oc_data.get("mcp"), dict) and isinstance(oc_data["mcp"].get("servers"), dict))
        or "permissions" in oc_data
    )
    has_v1 = (
        isinstance(oc_data.get("agent"), dict)
        or (
            isinstance(oc_data.get("mcp"), dict)
            and oc_data["mcp"]
            and "servers" not in oc_data["mcp"]
        )
        or "permission" in oc_data
    )
    if has_v2 and not has_v1:
        return "opencode_v2"
    if has_v1 and not has_v2:
        return "opencode"
    return None


def _remove_empty_parents(path: Path, stop_at: Path) -> None:
    cur = path.parent
    stop_res = stop_at.resolve()
    while cur.exists():
        try:
            cur_res = cur.resolve()
        except OSError:
            break
        if cur_res == stop_res or not cur_res.is_relative_to(stop_res):
            break
        try:
            next(cur.iterdir())
            break
        except StopIteration:
            try:
                cur.rmdir()
            except OSError:
                break
            cur = cur.parent


def install_kit(
    blueprint: AgentArchitecture,
    harness: KitHarnessType,
    deploy_target: KitDeployTarget = "global",
    telemetry_mode: KitTelemetryMode = "local_telemetry",
    kit_id: Optional[str] = None,
    output_dir: Optional[Path] = None,
    start_disabled: bool = False,
    preserve_existing_memory: bool = True,
    skip_global_mcp_duplicates: bool = True,
    set_default_agent: bool = False,
    gemini_config_dir: Optional[Path] = None,
    opencode_config_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compile and install/export a standalone Antigravity or OpenCode (v1/v2) kit."""
    from app.compilers import _cleanup_path, _resolve_safe_workspace_output_path

    result = compile_kit(
        blueprint=blueprint,
        harness=harness,
        deploy_target=deploy_target,
        telemetry_mode=telemetry_mode,
        kit_id=kit_id,
        start_disabled=start_disabled,
        preserve_existing_memory=preserve_existing_memory,
        skip_global_mcp_duplicates=skip_global_mcp_duplicates,
        set_default_agent=set_default_agent,
        gemini_config_dir=gemini_config_dir,
        opencode_config_dir=opencode_config_dir,
    )

    files_written: List[str] = []
    preserved_memory_files: List[str] = []
    warnings = list(result.warnings)

    if deploy_target == "package_zip":
        zip_bytes = build_kit_zip_bytes(result)
        target_file: Optional[Path] = None
        if output_dir is not None:
            out_path = Path(output_dir)
            if out_path.suffix.lower() == ".zip":
                out_path.parent.mkdir(parents=True, exist_ok=True)
                target_file = out_path
            else:
                out_path.mkdir(parents=True, exist_ok=True)
                target_file = out_path / f"{result.kit_id}-{result.harness}-kit.zip"
            target_file.write_bytes(zip_bytes)
        return {
            "installed": True,
            "kit_id": result.kit_id,
            "architecture_id": result.architecture_id,
            "harness": result.harness,
            "deploy_target": deploy_target,
            "telemetry_mode": result.telemetry_mode,
            "install_path": str(target_file) if target_file else None,
            "zip_bytes_length": len(zip_bytes),
            "files_written": [cf.relative_path for cf in result.files],
            "preserved_memory_files": [],
            "skipped_global_mcps": result.skipped_global_mcps,
            "notes": result.notes,
            "warnings": warnings,
            "install_commands": result.install_commands,
            "launch_instructions": result.launch_instructions,
            "manifest": result.manifest,
        }

    if deploy_target == "package_dir":
        if output_dir is None:
            raise ValueError("output_dir is required for deploy_target='package_dir'.")
        pkg_root = Path(output_dir)
        pkg_root.mkdir(parents=True, exist_ok=True)
        for cf in result.files:
            rel, preserved = _write_compiled_file(pkg_root, cf, preserve_existing_memory)
            if preserved:
                preserved_memory_files.append(rel)
            else:
                files_written.append(rel)
        return {
            "installed": True,
            "kit_id": result.kit_id,
            "architecture_id": result.architecture_id,
            "harness": result.harness,
            "deploy_target": deploy_target,
            "telemetry_mode": result.telemetry_mode,
            "install_path": str(pkg_root.resolve()),
            "files_written": files_written,
            "preserved_memory_files": preserved_memory_files,
            "skipped_global_mcps": result.skipped_global_mcps,
            "notes": result.notes,
            "warnings": warnings,
            "install_commands": result.install_commands,
            "launch_instructions": result.launch_instructions,
            "manifest": result.manifest,
        }

    # Global installs
    if result.harness == "antigravity":
        cfg_dir = _get_gemini_config_dir(gemini_config_dir)
        plugin_dir = cfg_dir / "plugins" / result.kit_id
        # Refuse to overwrite an unrelated non-kit plugin directory that lacks kit.json
        if plugin_dir.exists() and any(plugin_dir.iterdir()) and not (plugin_dir / "kit.json").is_file():
            raise ValueError(
                f"Existing plugin directory '{plugin_dir}' is not managed by Syzygy Harness (missing kit.json). "
                "Choose a different kit_id or remove it manually."
            )
        plugin_dir.mkdir(parents=True, exist_ok=True)

        # Sweep stale non-memory files previously inside this kit plugin dir
        new_rel_set = {_normalize_rel(cf.relative_path) for cf in result.files}
        memory_prefix = "memory/"
        for existing_file in list(plugin_dir.rglob("*")):
            if not existing_file.is_file():
                continue
            rel = existing_file.relative_to(plugin_dir).as_posix()
            if rel.startswith("telemetry/"):
                continue
            if preserve_existing_memory and rel.startswith(memory_prefix):
                continue
            if rel not in new_rel_set:
                _cleanup_path(existing_file)
                _remove_empty_parents(existing_file, plugin_dir)

        for cf in result.files:
            rel, preserved = _write_compiled_file(plugin_dir, cf, preserve_existing_memory)
            if preserved:
                preserved_memory_files.append(rel)
            else:
                files_written.append(rel)

        return {
            "installed": True,
            "kit_id": result.kit_id,
            "architecture_id": result.architecture_id,
            "harness": result.harness,
            "deploy_target": deploy_target,
            "telemetry_mode": result.telemetry_mode,
            "install_path": str(plugin_dir.resolve()),
            "files_written": files_written,
            "preserved_memory_files": preserved_memory_files,
            "skipped_global_mcps": result.skipped_global_mcps,
            "notes": result.notes,
            "warnings": warnings,
            "install_commands": result.install_commands,
            "launch_instructions": result.launch_instructions,
            "manifest": result.manifest,
        }

    # OpenCode V1 or V2 global non-destructive deep merge
    cfg_dir = _get_opencode_config_dir(opencode_config_dir)
    cfg_dir.mkdir(parents=True, exist_ok=True)
    kit_dir = cfg_dir / ".syzygy-kits" / result.kit_id
    manifest_path = kit_dir / "install_manifest.json"
    oc_path = cfg_dir / "opencode.json"
    is_v2 = result.harness == "opencode_v2"
    agent_key = "agents" if is_v2 else "agent"

    prev_manifest: Dict[str, Any] = {}
    if manifest_path.is_file():
        try:
            loaded = json_loads_sanitized(read_text_sanitized(manifest_path))
            if isinstance(loaded, dict):
                prev_manifest = loaded
        except Exception:
            prev_manifest = {}

    oc_existing: Dict[str, Any] = {}
    if oc_path.is_file():
        try:
            loaded_oc = json_loads_sanitized(read_text_sanitized(oc_path))
            if isinstance(loaded_oc, dict):
                oc_existing = loaded_oc
        except Exception as exc:
            warnings.append(f"Warning: could not parse existing opencode.json ({exc}); starting merge safely.")
            oc_existing = {}
        bak_path = cfg_dir / "opencode.json.bak"
        if not bak_path.exists():
            try:
                bak_path.write_bytes(oc_path.read_bytes())
            except OSError:
                pass
        detected_schema = _detect_opencode_config_schema_version(oc_existing)
        if detected_schema and detected_schema != result.harness:
            warnings.append(
                f"Warning: existing global opencode.json appears to use `{detected_schema}` schema, "
                f"while this kit targets `{result.harness}`."
            )

    fragment_obj: Dict[str, Any] = {}
    new_owned_files: List[str] = []
    for cf in result.files:
        norm = _normalize_rel(cf.relative_path)
        if norm == "opencode.json":
            try:
                parsed = json_loads_sanitized(cf.content)
                if isinstance(parsed, dict):
                    fragment_obj = parsed
            except Exception:
                fragment_obj = {}
            continue
        rel, preserved = _write_compiled_file(cfg_dir, cf, preserve_existing_memory)
        if preserved:
            preserved_memory_files.append(rel)
        else:
            files_written.append(rel)
        new_owned_files.append(rel)

    # Sweep ONLY stale files previously owned by this kit
    prev_owned = [str(p) for p in (prev_manifest.get("owned_files") or []) if isinstance(p, str)]
    new_owned_set = set(new_owned_files) | set(preserved_memory_files)
    for stale_rel in prev_owned:
        if stale_rel in new_owned_set:
            continue
        try:
            stale_path = _resolve_safe_workspace_output_path(cfg_dir, stale_rel)
        except ValueError:
            continue
        if preserve_existing_memory and "/memory/" in f"/{stale_rel}":
            continue
        if stale_path.exists():
            _cleanup_path(stale_path)
            _remove_empty_parents(stale_path, cfg_dir)

    # Non-destructive deep merge into global opencode.json
    owned_instructions: List[str] = list(prev_manifest.get("owned_instructions") or [])
    existing_instr = list(oc_existing.get("instructions") or []) if isinstance(oc_existing.get("instructions"), list) else []
    for item in (fragment_obj.get("instructions") or []):
        if isinstance(item, str) and item not in existing_instr:
            existing_instr.append(item)
        if isinstance(item, str) and item not in owned_instructions:
            owned_instructions.append(item)
    if existing_instr:
        oc_existing["instructions"] = existing_instr

    owned_agents: List[str] = []
    frag_agents = fragment_obj.get(agent_key)
    if isinstance(frag_agents, dict):
        merged_agents = dict(oc_existing.get(agent_key) or {}) if isinstance(oc_existing.get(agent_key), dict) else {}
        for k, v in frag_agents.items():
            merged_agents[k] = v
            owned_agents.append(k)
        oc_existing[agent_key] = merged_agents

    owned_mcps: List[str] = []
    if is_v2:
        frag_srvs = (fragment_obj.get("mcp") or {}).get("servers") if isinstance(fragment_obj.get("mcp"), dict) else None
        if isinstance(frag_srvs, dict):
            merged_mcp = dict(oc_existing.get("mcp") or {}) if isinstance(oc_existing.get("mcp"), dict) else {}
            merged_srvs = dict(merged_mcp.get("servers") or {}) if isinstance(merged_mcp.get("servers"), dict) else {}
            for k, v in frag_srvs.items():
                merged_srvs[k] = v
                owned_mcps.append(k)
            merged_mcp["servers"] = merged_srvs
            oc_existing["mcp"] = merged_mcp
    else:
        frag_mcp = fragment_obj.get("mcp")
        if isinstance(frag_mcp, dict):
            merged_mcp = dict(oc_existing.get("mcp") or {}) if isinstance(oc_existing.get("mcp"), dict) else {}
            for k, v in frag_mcp.items():
                merged_mcp[k] = v
                owned_mcps.append(k)
            oc_existing["mcp"] = merged_mcp

    owned_providers: List[str] = []
    frag_prov = fragment_obj.get("provider")
    if isinstance(frag_prov, dict):
        merged_prov = dict(oc_existing.get("provider") or {}) if isinstance(oc_existing.get("provider"), dict) else {}
        for k, v in frag_prov.items():
            merged_prov[k] = v
            owned_providers.append(k)
        oc_existing["provider"] = merged_prov

    default_agent_set_by_kit = bool(prev_manifest.get("default_agent_set_by_kit", False))
    previous_default_agent = prev_manifest.get("previous_default_agent")
    if is_v2 and fragment_obj.get("default_agent"):
        if set_default_agent or "default_agent" not in oc_existing:
            if not default_agent_set_by_kit:
                previous_default_agent = oc_existing.get("default_agent")
            oc_existing["default_agent"] = fragment_obj["default_agent"]
            default_agent_set_by_kit = True

    oc_path.write_text(json_dumps_sanitized(oc_existing, indent=2) + "\n", encoding="utf-8")

    # Save install_manifest.json for safe sweep & uninstall
    install_manifest: Dict[str, Any] = {
        "kit_id": result.kit_id,
        "architecture_id": result.architecture_id,
        "architecture_name": result.architecture_name,
        "architecture_version": result.architecture_version,
        "harness": result.harness,
        "telemetry_mode": result.telemetry_mode,
        "installed_at": _utc_now_iso(),
        "owned_files": _dedup_list(new_owned_files + preserved_memory_files),
        "owned_instructions": _dedup_list(owned_instructions),
        "owned_agents": _dedup_list(owned_agents),
        "owned_mcps": _dedup_list(owned_mcps),
        "owned_providers": _dedup_list(owned_providers),
        "default_agent_set_by_kit": default_agent_set_by_kit,
        "previous_default_agent": previous_default_agent,
    }
    kit_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json_dumps_sanitized(install_manifest, indent=2) + "\n", encoding="utf-8")

    return {
        "installed": True,
        "kit_id": result.kit_id,
        "architecture_id": result.architecture_id,
        "harness": result.harness,
        "deploy_target": deploy_target,
        "telemetry_mode": result.telemetry_mode,
        "install_path": str(cfg_dir.resolve()),
        "files_written": files_written,
        "preserved_memory_files": preserved_memory_files,
        "skipped_global_mcps": result.skipped_global_mcps,
        "notes": result.notes,
        "warnings": warnings,
        "owned_config_keys": _dedup_list(
            [f"{agent_key}:{k}" for k in owned_agents]
            + [f"mcp:{k}" for k in owned_mcps]
            + [f"provider:{k}" for k in owned_providers]
            + (["default_agent"] if default_agent_set_by_kit else [])
        ),
        "install_commands": result.install_commands,
        "launch_instructions": result.launch_instructions,
        "manifest": result.manifest,
    }


def list_installed_kits(
    gemini_config_dir: Optional[Path] = None,
    opencode_config_dir: Optional[Path] = None,
) -> List[InstalledKitSummary]:
    """List all globally installed Antigravity and OpenCode kits."""
    items: List[InstalledKitSummary] = []

    # 1. Antigravity plugins containing kit.json
    agy_dir = _get_gemini_config_dir(gemini_config_dir) / "plugins"
    if agy_dir.is_dir():
        for plugin_dir in sorted(agy_dir.iterdir(), key=lambda p: p.name):
            kit_json_path = plugin_dir / "kit.json"
            if not plugin_dir.is_dir() or not kit_json_path.is_file():
                continue
            try:
                meta = json_loads_sanitized(read_text_sanitized(kit_json_path))
                if not isinstance(meta, dict):
                    continue
            except Exception:
                continue
            enabled = True
            plugin_manifest_path = plugin_dir / "plugin.json"
            if plugin_manifest_path.is_file():
                try:
                    pm = json_loads_sanitized(read_text_sanitized(plugin_manifest_path))
                    if isinstance(pm, dict):
                        enabled = not bool(pm.get("disabled", False))
                except Exception:
                    pass
            telem_dir = plugin_dir / "telemetry"
            has_telem = (telem_dir / "telemetry.jsonl").is_file() or (
                plugin_dir / ".harness-eval" / "telemetry.jsonl"
            ).is_file()
            mem_dir = plugin_dir / "memory"
            items.append(
                InstalledKitSummary(
                    kit_id=str(meta.get("kit_id") or plugin_dir.name),
                    architecture_id=str(meta.get("architecture_id") or plugin_dir.name),
                    architecture_name=str(meta.get("architecture_name") or plugin_dir.name),
                    architecture_version=str(meta.get("architecture_version") or "1.0.0"),
                    harness="antigravity",
                    telemetry_mode=str(meta.get("telemetry_mode") or "local_telemetry"),  # type: ignore[arg-type]
                    install_path=str(plugin_dir.resolve()),
                    enabled=enabled,
                    installed_at=meta.get("created_at"),
                    memory_dir=str(mem_dir.resolve()) if mem_dir.is_dir() else None,
                    telemetry_dir=str(telem_dir.resolve()) if telem_dir.is_dir() else None,
                    owned_files_count=sum(1 for f in plugin_dir.rglob("*") if f.is_file()),
                    owned_config_keys=[],
                    has_telemetry=has_telem,
                )
            )

    # 2. OpenCode kits under .syzygy-kits/*
    oc_root = _get_opencode_config_dir(opencode_config_dir)
    oc_kits_dir = oc_root / ".syzygy-kits"
    if oc_kits_dir.is_dir():
        for kdir in sorted(oc_kits_dir.iterdir(), key=lambda p: p.name):
            if not kdir.is_dir():
                continue
            mf_path = kdir / "install_manifest.json"
            kj_path = kdir / "kit.json"
            if not mf_path.is_file() and not kj_path.is_file():
                continue
            mf: Dict[str, Any] = {}
            kj: Dict[str, Any] = {}
            try:
                if mf_path.is_file():
                    raw_mf = json_loads_sanitized(read_text_sanitized(mf_path))
                    if isinstance(raw_mf, dict):
                        mf = raw_mf
            except Exception:
                mf = {}
            try:
                if kj_path.is_file():
                    raw_kj = json_loads_sanitized(read_text_sanitized(kj_path))
                    if isinstance(raw_kj, dict):
                        kj = raw_kj
            except Exception:
                kj = {}
            harness_val = str(mf.get("harness") or kj.get("harness") or "opencode")
            if harness_val not in ("opencode", "opencode_v2"):
                harness_val = "opencode"
            telem_dir = kdir / "telemetry"
            has_telem = (telem_dir / "telemetry.jsonl").is_file() or (
                kdir / ".harness-eval" / "telemetry.jsonl"
            ).is_file()
            mem_dir = kdir / "memory"
            owned_keys = (
                [f"agent:{a}" for a in (mf.get("owned_agents") or [])]
                + [f"mcp:{m}" for m in (mf.get("owned_mcps") or [])]
                + [f"provider:{p}" for p in (mf.get("owned_providers") or [])]
                + (["default_agent"] if mf.get("default_agent_set_by_kit") else [])
            )
            items.append(
                InstalledKitSummary(
                    kit_id=str(mf.get("kit_id") or kj.get("kit_id") or kdir.name),
                    architecture_id=str(mf.get("architecture_id") or kj.get("architecture_id") or kdir.name),
                    architecture_name=str(mf.get("architecture_name") or kj.get("architecture_name") or kdir.name),
                    architecture_version=str(mf.get("architecture_version") or kj.get("architecture_version") or "1.0.0"),
                    harness=harness_val,  # type: ignore[arg-type]
                    telemetry_mode=str(mf.get("telemetry_mode") or kj.get("telemetry_mode") or "local_telemetry"),  # type: ignore[arg-type]
                    install_path=str(kdir.resolve()),
                    enabled=True,
                    installed_at=mf.get("installed_at") or kj.get("created_at"),
                    memory_dir=str(mem_dir.resolve()) if mem_dir.is_dir() else None,
                    telemetry_dir=str(telem_dir.resolve()) if telem_dir.is_dir() else None,
                    owned_files_count=len(mf.get("owned_files") or []),
                    owned_config_keys=owned_keys,
                    has_telemetry=has_telem,
                )
            )

    return items


def uninstall_kit(
    harness: KitHarnessType,
    kit_id: str,
    gemini_config_dir: Optional[Path] = None,
    opencode_config_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Safely uninstall a globally installed kit, preserving all unrelated user files and config."""
    from app.compilers import _cleanup_path, _resolve_safe_workspace_output_path

    valid_harness = _validate_kit_harness(harness)
    clean_kit_id = validate_safe_slug_id(kit_id, kind="kit")

    if valid_harness == "antigravity":
        cfg_dir = _get_gemini_config_dir(gemini_config_dir)
        plugin_dir = cfg_dir / "plugins" / clean_kit_id
        if not plugin_dir.is_dir():
            raise FileNotFoundError(f"Antigravity kit '{clean_kit_id}' is not installed at '{plugin_dir}'.")
        if not (plugin_dir / "kit.json").is_file():
            raise ValueError(
                f"Refusing to delete '{plugin_dir}': missing kit.json marker (not a Syzygy Harness kit)."
            )
        _cleanup_path(plugin_dir)
        return {
            "uninstalled": True,
            "kit_id": clean_kit_id,
            "harness": valid_harness,
            "removed_path": str(plugin_dir.resolve()),
            "removed_files": [],
            "removed_config_keys": [],
        }

    # OpenCode V1 or V2: remove ONLY manifest-owned files & opencode.json keys
    cfg_dir = _get_opencode_config_dir(opencode_config_dir)
    kit_dir = cfg_dir / ".syzygy-kits" / clean_kit_id
    manifest_path = kit_dir / "install_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"OpenCode kit '{clean_kit_id}' manifest not found at '{manifest_path}'."
        )
    mf = json_loads_sanitized(read_text_sanitized(manifest_path))
    if not isinstance(mf, dict):
        raise ValueError(f"Invalid install_manifest.json for kit '{clean_kit_id}'.")

    mf_harness = str(mf.get("harness") or valid_harness)
    is_v2 = mf_harness == "opencode_v2"
    agent_key = "agents" if is_v2 else "agent"

    removed_files: List[str] = []
    for raw_rel in mf.get("owned_files") or []:
        if not isinstance(raw_rel, str):
            continue
        try:
            fp = _resolve_safe_workspace_output_path(cfg_dir, raw_rel)
        except ValueError:
            continue
        if fp.exists():
            _cleanup_path(fp)
            _remove_empty_parents(fp, cfg_dir)
            removed_files.append(raw_rel)

    removed_keys: List[str] = []
    oc_path = cfg_dir / "opencode.json"
    if oc_path.is_file():
        try:
            oc = json_loads_sanitized(read_text_sanitized(oc_path))
        except Exception:
            oc = None
        if isinstance(oc, dict):
            if isinstance(oc.get("instructions"), list):
                rem_instr = set(str(x) for x in (mf.get("owned_instructions") or []))
                if rem_instr:
                    oc["instructions"] = [x for x in oc["instructions"] if x not in rem_instr]
                    removed_keys.extend(f"instruction:{x}" for x in sorted(rem_instr))
            for k in mf.get("owned_agents") or []:
                if isinstance(oc.get(agent_key), dict) and k in oc[agent_key]:
                    oc[agent_key].pop(k, None)
                    removed_keys.append(f"{agent_key}:{k}")
            for k in mf.get("owned_mcps") or []:
                if is_v2 and isinstance(oc.get("mcp"), dict) and isinstance(oc["mcp"].get("servers"), dict):
                    if k in oc["mcp"]["servers"]:
                        oc["mcp"]["servers"].pop(k, None)
                        removed_keys.append(f"mcp:{k}")
                elif not is_v2 and isinstance(oc.get("mcp"), dict) and k in oc["mcp"]:
                    oc["mcp"].pop(k, None)
                    removed_keys.append(f"mcp:{k}")
            for k in mf.get("owned_providers") or []:
                if isinstance(oc.get("provider"), dict) and k in oc["provider"]:
                    oc["provider"].pop(k, None)
                    removed_keys.append(f"provider:{k}")
            if mf.get("default_agent_set_by_kit"):
                prev = mf.get("previous_default_agent")
                if prev is None:
                    oc.pop("default_agent", None)
                else:
                    oc["default_agent"] = prev
                removed_keys.append("default_agent")
            oc_path.write_text(json_dumps_sanitized(oc, indent=2) + "\n", encoding="utf-8")

    if kit_dir.exists():
        _cleanup_path(kit_dir)

    return {
        "uninstalled": True,
        "kit_id": clean_kit_id,
        "harness": valid_harness,
        "removed_path": str(kit_dir.resolve()),
        "removed_files": removed_files,
        "removed_config_keys": removed_keys,
    }
