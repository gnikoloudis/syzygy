"""Comprehensive tests for Deploy as a Kit (Antigravity, OpenCode v1 & v2)."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from fastapi.testclient import TestClient
import pytest
from typer.testing import CliRunner

from app.cli import app as cli_app
from app.compilers.kits import (
    build_kit_zip_bytes,
    compile_kit,
    install_kit,
    list_installed_kits,
    uninstall_kit,
)
from app.db.storage import get_blueprint, save_blueprint
from app.main import app as fastapi_app
from app.mcp.catalog import get_antigravity_global_mcp_sources
from app.mcp.server import deploy_kit as mcp_deploy_kit
from app.mcp.server import manage_installed_kits as mcp_manage_installed_kits
from app.mcp.server import mcp_server
from app.runner.transcript_parsers import load_harness_eval_state, locate_harness_eval_file
from app.schemas.blueprint import (
    AgentArchitecture,
    AgentMemoryBinding,
    BlueprintMetadata,
    MCPServerSpec,
    MemoryStoreSpec,
    OrchestratorSpec,
    SkillFileSpec,
    SkillSpec,
    SubagentSpec,
    TopologyEdge,
    TopologySpec,
)


def _sample_blueprint(bp_id: str = "kit-demo") -> AgentArchitecture:
    png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\nFAKE").decode("ascii")
    return AgentArchitecture(
        metadata=BlueprintMetadata(
            id=bp_id,
            name="Kit Demo System",
            version="1.2.0",
            description="Standalone kit test architecture",
        ),
        orchestrator=OrchestratorSpec(
            id="lead",
            name="Lead",
            role="Coordinates research and coding",
            mcp_servers=["kit-srv"],
            memory_access=[AgentMemoryBinding(memory_id="proj_mem", access="read_write")],
        ),
        subagents=[
            SubagentSpec(
                id="coder",
                name="Coder",
                role="Writes code",
                system_prompt="You implement clean code and tests.",
                max_turns=8,
                private_memory=[
                    MemoryStoreSpec(
                        id="coder_notes",
                        name="Coder Notes",
                        backend="file",
                        kind="procedural",
                        lifetime="persistent",
                        format="json",
                    )
                ],
                memory_access=[AgentMemoryBinding(memory_id="proj_mem", access="read_write")],
            )
        ],
        topology=TopologySpec(
            pattern="orchestrator-workers",
            edges=[TopologyEdge(id="e1", source="lead", target="coder", order=1)],
        ),
        mcp_servers=[
            MCPServerSpec(
                id="kit-srv",
                description="Kit demo MCP",
                transport="stdio",
                command="npx",
                args=["-y", "@example/kit-mcp"],
            )
        ],
        memory_stores=[
            MemoryStoreSpec(
                id="proj_mem",
                name="Project Memory",
                backend="file",
                kind="semantic",
                lifetime="persistent",
                format="markdown",
            ),
            MemoryStoreSpec(
                id="custom_mem",
                name="Custom Memory",
                backend="file",
                kind="semantic",
                lifetime="persistent",
                format="markdown",
                path="docs/custom_notes.md",
            ),
        ],
        skills=[
            SkillSpec(
                id="helper-skill",
                name="Helper Skill",
                description="Includes binary asset and executable script",
                instructions="Use scripts/run.sh and assets/icon.png",
                files=[
                    SkillFileSpec(path="scripts/run.sh", content="#!/usr/bin/env bash\necho ok\n", executable=True),
                    SkillFileSpec(path="assets/icon.png", content=png_b64, encoding="base64"),
                ],
            )
        ],
    )


def test_antigravity_global_local_telemetry_runtime_and_strict_manifest(tmp_path: Path):
    bp = _sample_blueprint()
    gemini_dir = tmp_path / "gemini-config"
    res = install_kit(
        blueprint=bp,
        harness="antigravity",
        deploy_target="global",
        telemetry_mode="local_telemetry",
        start_disabled=True,
        gemini_config_dir=gemini_dir,
    )
    plugin_dir = gemini_dir / "plugins" / "kit-demo"
    assert plugin_dir.is_dir()
    assert not (gemini_dir / "config.json").exists()
    assert not (plugin_dir / ".harness-eval").exists()
    assert not (gemini_dir / ".harness-eval").exists()

    # Strict plugin.json fields only
    manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == {"name", "displayName", "version", "description", "author", "disabled"}
    assert manifest["disabled"] is True

    # Kit metadata & memory remapping (custom path kept verbatim)
    assert (plugin_dir / "kit.json").is_file()
    assert (plugin_dir / "runtime" / "kit_meta.json").is_file()
    assert (plugin_dir / "memory" / "proj_mem.md").is_file()
    assert (plugin_dir / "memory" / "coder" / "coder_notes.json").is_file()
    assert (plugin_dir / "docs" / "custom_notes.md").is_file()

    # Exact Antigravity hooks.json flat-vs-grouped schema & portable python command
    hooks = json.loads((plugin_dir / "hooks.json").read_text(encoding="utf-8"))
    group = next(iter(hooks.values()))
    assert isinstance(group["SessionStart"], list) and "type" in group["SessionStart"][0]
    assert isinstance(group["Stop"], list) and "type" in group["Stop"][0]
    assert "matcher" in group["PreToolUse"][0] and isinstance(group["PreToolUse"][0]["hooks"], list)
    assert "matcher" in group["PostToolUse"][0] and isinstance(group["PostToolUse"][0]["hooks"], list)
    assert ".venv" not in json.dumps(hooks)

    # Zero HTTP / third-party deps in runtime/kit_telemetry.py
    telem_src = (plugin_dir / "runtime" / "kit_telemetry.py").read_text(encoding="utf-8")
    assert "urllib" not in telem_src and "httpx" not in telem_src and "requests" not in telem_src

    # Execute runtime/kit_telemetry.py for SessionStart, PreToolUse(invoke_subagent), child PostToolUse, Stop
    custom_telem = tmp_path / "telem-out"
    env = {**os.environ, "SYZYGY_KIT_TELEMETRY_DIR": str(custom_telem)}
    for event_name, payload in [
        ("SessionStart", {"conversationId": "root-1", "transcriptPath": "/tmp/root.jsonl"}),
        ("PreToolUse", {"conversationId": "root-1", "tool": "invoke_subagent", "input": {"TypeName": "coder"}}),
        ("PostToolUse", {"conversationId": "child-1", "tool": "read_file", "input": {"Path": "a.py"}}),
        ("Stop", {"conversationId": "root-1"}),
    ]:
        proc = subprocess.run(
            [sys.executable, str(plugin_dir / "runtime" / "kit_telemetry.py"), event_name],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        assert proc.returncode == 0
        assert json.loads(proc.stdout.strip()) == {}

    assert (custom_telem / "kit_meta.json").is_file()
    assert (custom_telem / "execution.log").is_file()
    state = json.loads((custom_telem / "session_state.json").read_text(encoding="utf-8"))
    assert state["root_conversation_id"] == "root-1"
    assert state["conversation_agents"]["child-1"] == "coder"
    assert "lead" in state["visited_nodes"] and "coder" in state["visited_nodes"]
    assert state["session_stopped"] is True
    events = [json.loads(line) for line in (custom_telem / "telemetry.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [e["event_type"] for e in events] == ["SessionStart", "PreToolUse", "PostToolUse", "SessionStop"]

    # Disabled plugin is ignored by global MCP detection; enabled plugin is detected unless excluded (self-dedup)
    assert "kit-srv" not in get_antigravity_global_mcp_sources(gemini_config_dir=gemini_dir)
    (plugin_dir / "memory" / "proj_mem.md").write_text("USER PERSISTED\n", encoding="utf-8")
    re_res = install_kit(
        blueprint=bp,
        harness="antigravity",
        deploy_target="global",
        telemetry_mode="local_telemetry",
        start_disabled=False,
        gemini_config_dir=gemini_dir,
    )
    assert "memory/proj_mem.md" in re_res["preserved_memory_files"]
    assert (plugin_dir / "memory" / "proj_mem.md").read_text(encoding="utf-8") == "USER PERSISTED\n"
    assert (plugin_dir / "mcp_config.json").is_file()
    assert "kit-srv" in get_antigravity_global_mcp_sources(gemini_config_dir=gemini_dir)
    assert "kit-srv" not in get_antigravity_global_mcp_sources(
        gemini_config_dir=gemini_dir, exclude_plugin_dir_name="kit-demo"
    )
    re_res2 = install_kit(
        blueprint=bp,
        harness="antigravity",
        deploy_target="global",
        telemetry_mode="local_telemetry",
        start_disabled=False,
        gemini_config_dir=gemini_dir,
    )
    assert (plugin_dir / "mcp_config.json").is_file()
    assert "kit-srv" not in re_res2["skipped_global_mcps"]

    # Decode base64 skill asset cleanly
    assert (plugin_dir / "skills" / "helper-skill" / "assets" / "icon.png").read_bytes().startswith(b"\x89PNG")

    # list_installed_kits finds it
    listed = list_installed_kits(gemini_config_dir=gemini_dir, opencode_config_dir=tmp_path / "empty-oc")
    assert len(listed) == 1 and listed[0].kit_id == "kit-demo"

    # Uninstall refuses non-kit plugin dirs without kit.json
    foreign = gemini_dir / "plugins" / "foreign-plugin"
    foreign.mkdir(parents=True)
    (foreign / "plugin.json").write_text('{"name":"foreign-plugin"}', encoding="utf-8")
    with pytest.raises(ValueError, match="kit.json"):
        uninstall_kit("antigravity", "foreign-plugin", gemini_config_dir=gemini_dir)
    assert foreign.is_dir()

    # Uninstall removes kit cleanly without touching config.json
    uninstall_kit("antigravity", "kit-demo", gemini_config_dir=gemini_dir)
    assert not plugin_dir.exists()
    assert not (gemini_dir / "config.json").exists()
    assert res["installed"] is True


def test_antigravity_none_and_global_full_harness_eval_scoping(tmp_path: Path):
    bp = _sample_blueprint("agy-modes")
    gdir = tmp_path / "gemini"

    none_res = compile_kit(bp, harness="antigravity", deploy_target="global", telemetry_mode="none", gemini_config_dir=gdir)
    none_paths = {f.relative_path for f in none_res.files}
    assert "hooks.json" not in none_paths
    assert "runtime/kit_telemetry.py" not in none_paths
    assert not any(".harness-eval" in p for p in none_paths)

    install_kit(
        bp,
        harness="antigravity",
        deploy_target="global",
        telemetry_mode="full_harness_eval",
        gemini_config_dir=gdir,
    )
    plugin_dir = gdir / "plugins" / "agy-modes"
    assert not (gdir / ".harness-eval").exists()
    assert (plugin_dir / ".harness-eval" / "hook_runner.py").is_file()
    hr = (plugin_dir / ".harness-eval" / "hook_runner.py").read_text(encoding="utf-8")
    assert "ROOT_EVAL_DIR = EVAL_DIR" in hr
    assert "EVAL_DIR.parents[3]" not in hr
    hooks = json.loads((plugin_dir / "hooks.json").read_text(encoding="utf-8"))
    assert ".harness-eval/hook_runner.py" in json.dumps(hooks)


@pytest.mark.parametrize("harness,agent_key,plugin_dir", [
    ("opencode", "agent", "plugin"),
    ("opencode_v2", "agents", "plugins"),
])
def test_opencode_v1_v2_global_merge_uninstall_and_local_ts(
    tmp_path: Path, harness: str, agent_key: str, plugin_dir: str
):
    oc_dir = tmp_path / f"oc-{harness}"
    oc_dir.mkdir(parents=True)
    # Seed pre-existing user config using opposite schema to verify mismatch warning
    if harness == "opencode_v2":
        existing = {
            "agent": {"user_agent": {"mode": "primary"}},
            "mcp": {"user_mcp": {"type": "local", "command": ["echo", "hi"]}},
            "provider": {"user_prov": {"name": "User Prov"}},
            "instructions": ["USER.md"],
            "default_agent": "user_agent",
        }
    else:
        existing = {
            "agents": {"user_agent": {"mode": "primary"}},
            "mcp": {"servers": {"user_mcp": {"type": "local", "command": ["echo", "hi"]}}},
            "provider": {"user_prov": {"name": "User Prov"}},
            "instructions": ["USER.md"],
        }
    (oc_dir / "opencode.json").write_text(json.dumps(existing, indent=2), encoding="utf-8")
    (oc_dir / "USER.md").write_text("user instructions\n", encoding="utf-8")

    bp = _sample_blueprint(f"oc-kit-{harness.replace('_', '-')}")
    res = install_kit(
        bp,
        harness=harness,  # type: ignore[arg-type]
        deploy_target="global",
        telemetry_mode="local_telemetry",
        set_default_agent=(harness == "opencode_v2"),
        opencode_config_dir=oc_dir,
    )
    assert any("appears to use" in w for w in res["warnings"])
    assert (oc_dir / "opencode.json.bak").is_file()
    assert not (oc_dir / ".harness-eval").exists()

    # Pure TS plugin: zero spawnSync, zero HTTP, startup idle guard
    ts_files = list((oc_dir / plugin_dir).glob("syzygy_kit_*.ts"))
    assert len(ts_files) == 1
    ts_src = ts_files[0].read_text(encoding="utf-8")
    assert "spawnSync" not in ts_src
    assert "fetch(" not in ts_src
    assert "lastHandledStopSeq = 0" in ts_src
    if harness == "opencode_v2":
        assert "export default" in ts_src and "async setup(ctx" in ts_src
    else:
        assert "export const SyzygyKitTelemetryPlugin" in ts_src

    # Remapped memory path
    mem_path = oc_dir / ".syzygy-kits" / bp.metadata.id / "memory" / "proj_mem.md"
    assert mem_path.is_file()

    # Full uninstall removes only owned keys & files, preserves user config & restores default_agent
    uninstall_kit(harness, bp.metadata.id, opencode_config_dir=oc_dir)  # type: ignore[arg-type]
    assert (oc_dir / "USER.md").is_file()
    assert not (oc_dir / ".syzygy-kits" / bp.metadata.id).exists()
    assert not ts_files[0].exists()
    oc_after = json.loads((oc_dir / "opencode.json").read_text(encoding="utf-8"))
    assert "USER.md" in oc_after["instructions"]
    assert "user_prov" in oc_after["provider"]
    if harness == "opencode_v2":
        assert oc_after["default_agent"] == "user_agent"
        assert "lead" not in oc_after.get("agents", {})
        assert "kit-srv" not in oc_after.get("mcp", {}).get("servers", {})
    else:
        assert "lead" not in oc_after.get("agent", {})
        assert "kit-srv" not in oc_after.get("mcp", {})


def test_package_dir_zip_exec_bits_and_validation(tmp_path: Path):
    bp = _sample_blueprint("pkg-kit")

    # Reject claude_code and traversal kit_id
    with pytest.raises(ValueError, match="claude_code"):
        compile_kit(bp, harness="claude_code")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compile_kit(bp, harness="antigravity", kit_id="../escape")

    # Antigravity ZIP
    zip_comp = compile_kit(bp, harness="antigravity", deploy_target="package_zip", telemetry_mode="local_telemetry")
    zbytes = build_kit_zip_bytes(zip_comp)
    with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
        names = set(zf.namelist())
        assert {"kit.json", "README.md", "blueprint.yaml", "install.ps1", "install.sh"}.issubset(names)
        assert "payload/plugin/plugin.json" in names
        assert "payload/workspace/GEMINI.md" in names
        assert not any(".harness-eval" in n for n in names)
        sh_info = zf.getinfo("install.sh")
        assert (sh_info.external_attr >> 16) == 0o100755
        png_data = zf.read("payload/plugin/skills/helper-skill/assets/icon.png")
        assert png_data.startswith(b"\x89PNG")

    # OpenCode V2 full_harness_eval global rename avoids collisions
    oc_full = compile_kit(bp, harness="opencode_v2", deploy_target="global", telemetry_mode="full_harness_eval")
    oc_paths = {f.relative_path for f in oc_full.files}
    assert "plugins/syzygy_kit_pkg_kit.ts" in oc_paths
    assert ".syzygy-kits/pkg-kit/.harness-eval/hook_runner.py" in oc_paths
    assert not any(p.startswith(".harness-eval/") for p in oc_paths)


def test_kit_rest_cli_mcp_and_eval_discovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bp = _sample_blueprint("api-kit")
    # Save into isolated temp blueprints dir
    bp_dir = tmp_path / "blueprints"
    bp_dir.mkdir()
    import app.db.storage as storage_mod
    import app.mcp.server as mcp_mod

    monkeypatch.setattr(storage_mod, "BLUEPRINTS_DIR", bp_dir)
    monkeypatch.setattr(mcp_mod, "BLUEPRINTS_DIR", bp_dir)
    save_blueprint(bp)

    client = TestClient(fastapi_app)
    # Route ordering: GET /kits/installed must NOT hit /{architecture_id}
    r_list = client.get("/api/blueprints/kits/installed")
    assert r_list.status_code == 200 and isinstance(r_list.json(), list)

    # Reject claude_code with 400
    r_bad = client.post(
        "/api/blueprints/api-kit/kit/preview",
        json={"harness": "claude_code", "deploy_target": "global"},
    )
    assert r_bad.status_code == 400

    # Preview + download ZIP + deploy global + uninstall
    r_prev = client.post(
        "/api/blueprints/api-kit/kit/preview",
        json={"harness": "antigravity", "deploy_target": "global"},
    )
    assert r_prev.status_code == 200 and r_prev.json()["kit_id"] == "api-kit"

    r_zip = client.post(
        "/api/blueprints/api-kit/kit/download",
        json={"harness": "opencode_v2", "deploy_target": "package_zip"},
    )
    assert r_zip.status_code == 200 and r_zip.headers["content-type"] == "application/zip"

    r_dep = client.post(
        "/api/blueprints/api-kit/kit/deploy",
        json={"harness": "antigravity", "deploy_target": "global"},
    )
    assert r_dep.status_code == 200 and r_dep.json()["installed"] is True

    r_list2 = client.get("/api/blueprints/kits/installed")
    assert any(k["kit_id"] == "api-kit" for k in r_list2.json())

    # CLI list & uninstall
    runner = CliRunner()
    cli_list = runner.invoke(cli_app, ["kit", "list"])
    assert cli_list.exit_code == 0 and "api-kit" in cli_list.output
    cli_un = runner.invoke(cli_app, ["kit", "uninstall", "antigravity", "api-kit"])
    assert cli_un.exit_code == 0

    # MCP tools (23 total)
    tools = asyncio.run(mcp_server.list_tools())
    assert len(tools) == 23
    m_dep = mcp_deploy_kit(architecture_id="api-kit", harness="antigravity", deploy_target="global")
    assert m_dep["status"] == "success"
    m_ls = mcp_manage_installed_kits(action="list")
    assert m_ls["status"] == "success" and any(k["kit_id"] == "api-kit" for k in m_ls["kits"])
    m_un = mcp_manage_installed_kits(action="uninstall", harness="antigravity", kit_id="api-kit")
    assert m_un["status"] == "success"

    # transcript_parsers local kit telemetry fallback preserves .harness-eval/ priority
    eval_ws = tmp_path / "eval-ws"
    telem_dir = eval_ws / "telemetry"
    telem_dir.mkdir(parents=True)
    (telem_dir / "kit_meta.json").write_text(
        json.dumps({"architecture_id": "api-kit", "harness": "antigravity"}),
        encoding="utf-8",
    )
    (telem_dir / "session_state.json").write_text(
        json.dumps({"root_conversation_id": "r1", "transcript_paths": {}}),
        encoding="utf-8",
    )
    assert locate_harness_eval_file(eval_ws, "kit_meta.json") == telem_dir / "kit_meta.json"
    assert load_harness_eval_state(eval_ws)["root_conversation_id"] == "r1"
    # Higher-priority .harness-eval/ wins when present
    he_dir = eval_ws / ".harness-eval"
    he_dir.mkdir()
    (he_dir / "state.json").write_text(
        json.dumps({"root_conversation_id": "r-he", "transcript_paths": {"c": {"agent_id": "lead", "path": "x"}}}),
        encoding="utf-8",
    )
    assert load_harness_eval_state(eval_ws)["root_conversation_id"] == "r-he"
