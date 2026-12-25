"""Tests for automatic execution.log persistence, local telemetry merge, CWD guard,
OpenCode V1/V2 memory write reliability, and Required Memory Persistence guidance."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.api.runs import EvaluateDirectoryRequest, api_complete_interactive_run, api_evaluate_deployed_directory
from app.compilers import compile_architecture, deploy_compiled_files
from app.compilers.base import render_agent_memory_access_markdown
from app.db.database import delete_run, init_db, save_run, utc_now_iso
from app.db.storage import get_blueprint, get_task
from app.evaluator.advisor import evaluate_completed_run
from app.importers.directory_importer import preview_import_directory
from app.runner.executor import (
    _execute_headless_or_simulated_run,
    format_run_plain_text_log,
    stop_active_run,
)
from app.runner.sandbox import HARNESS_GENERATED_EXCLUDES
from app.schemas.blueprint import (
    AgentArchitecture,
    AgentMemoryBinding,
    AgentPermissions,
    BlueprintMetadata,
    MemoryFlowSpec,
    MemoryStoreSpec,
    OrchestratorSpec,
    SubagentSpec,
    TopologyEdge,
    TopologySpec,
)
from app.schemas.evaluation import RunRecordSchema, TelemetryEvent


def _make_memory_architecture() -> AgentArchitecture:
    return AgentArchitecture(
        metadata=BlueprintMetadata(
            id="exec-log-mem-arch",
            name="Execution Log & Memory Arch",
            version="1.0.0",
            description="Fixture verifying OpenCode memory write reliability and Required Memory Persistence.",
        ),
        orchestrator=OrchestratorSpec(
            id="lead",
            name="Lead",
            role="Coordinates work and maintains session notes.",
            model="fast",
            system_prompt="Coordinate planner and coder cleanly.",
            tools=["read", "grep", "subagent"],
            memory_access=[
                AgentMemoryBinding(memory_id="session_notes", access="read_write"),
                AgentMemoryBinding(memory_id="project_memory", access="read"),
            ],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
        ),
        subagents=[
            SubagentSpec(
                id="planner",
                name="Planner",
                role="Read-only researcher with writable private scratchpad.",
                model="reasoning",
                system_prompt="Analyze codebase and update private scratchpad.",
                tools=["read", "grep"],
                memory_access=[
                    AgentMemoryBinding(memory_id="project_memory", access="read"),
                ],
                private_memory=[
                    MemoryStoreSpec(
                        id="scratch",
                        name="Scratch",
                        backend="file",
                        kind="working",
                        lifetime="session",
                        path=".harness-eval/memory/planner/scratch.md",
                        format="markdown",
                        flush_on_stop=True,
                    )
                ],
                permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
            ),
            SubagentSpec(
                id="coder",
                name="Coder",
                role="Implements changes and promotes durable insights.",
                model="coding",
                system_prompt="Implement code and promote verified insights.",
                tools=["read", "write", "edit", "bash"],
                memory_access=[
                    AgentMemoryBinding(memory_id="session_notes", access="read_write"),
                    AgentMemoryBinding(memory_id="project_memory", access="read_write"),
                ],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
            ),
        ],
        memory_stores=[
            MemoryStoreSpec(
                id="project_memory",
                name="Project Memory",
                backend="file",
                kind="semantic",
                lifetime="persistent",
                path=".harness-eval/memory/project_memory.md",
                format="markdown",
                flush_on_compact=True,
                flush_on_stop=True,
            ),
            MemoryStoreSpec(
                id="session_notes",
                name="Session Notes",
                backend="file",
                kind="working",
                lifetime="session",
                path=".harness-eval/memory/session_notes.json",
                format="json",
                flush_on_compact=True,
                flush_on_stop=False,
            ),
            MemoryStoreSpec(
                id="passive_notes",
                name="Passive Notes",
                backend="file",
                kind="episodic",
                lifetime="persistent",
                path=".harness-eval/memory/passive_notes.md",
                format="markdown",
                flush_on_compact=False,
                flush_on_stop=False,
            ),
        ],
        memory_flows=[
            MemoryFlowSpec(
                id="promote_on_stop",
                source_memory_id="session_notes",
                target_memory_id="project_memory",
                flow_type="promote",
                trigger="on_stop_or_compact",
                executor_agent_id="coder",
                require_target_write_on_stop=True,
                instructions="Promote verified invariants before finishing.",
            )
        ],
        topology=TopologySpec(
            pattern="orchestrator-workers",
            entry_node="lead",
            edges=[
                TopologyEdge(id="e1", source="lead", target="planner", order=1, required=True),
                TopologyEdge(id="e2", source="planner", target="coder", order=2, required=True),
            ],
        ),
    )


def _save_test_run(run_id: str, sandbox_path: str, architecture_id: str = "solo-generalist", task_id: str = "feature-rate-limiter") -> RunRecordSchema:
    init_db()
    bp_tuple = get_blueprint(architecture_id)
    assert bp_tuple is not None
    bp = bp_tuple[0]
    task_tuple = get_task(task_id)
    assert task_tuple is not None
    task = task_tuple[0]
    record = RunRecordSchema(
        id=run_id,
        architecture_id=bp.metadata.id,
        architecture_name=bp.metadata.name,
        architecture_version=bp.metadata.version,
        task_id=task.id,
        task_name=task.name,
        harness="antigravity",
        mode="interactive",
        status="waiting_for_user",
        sandbox_path=sandbox_path,
        cli_command="agy",
        started_at=utc_now_iso(),
    )
    save_run(record, blueprint_snapshot=bp.model_dump(mode="json"))
    return record


def test_execution_log_in_harness_generated_excludes():
    assert "execution.log" in HARNESS_GENERATED_EXCLUDES


def test_format_run_plain_text_log_merges_local_telemetry_and_guards_empty_sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # 1. Valid sandbox directory receives execution.log with merged unseen .harness-eval/telemetry.jsonl events
    sandbox = tmp_path / "sandbox"
    eval_dir = sandbox / ".harness-eval"
    eval_dir.mkdir(parents=True)
    local_ev = TelemetryEvent(
        run_id="run-log-merge",
        timestamp="2026-01-01T12:00:05Z",
        source="hook",
        event_type="PreToolUse",
        agent_id="coder",
        tool_name="write_file",
        status="ok",
        message="Local telemetry line from disk",
    )
    (eval_dir / "telemetry.jsonl").write_text(json.dumps(local_ev.model_dump(mode="json")) + "\n", encoding="utf-8")

    _save_test_run("run-log-merge", str(sandbox))
    try:
        log_text = format_run_plain_text_log("run-log-merge")
        assert "Local telemetry line from disk" in log_text
        disk_log = sandbox / "execution.log"
        assert disk_log.is_file()
        assert "Local telemetry line from disk" in disk_log.read_text(encoding="utf-8")
    finally:
        delete_run("run-log-merge")

    # 2. Empty sandbox_path must NEVER resolve to CWD and write ./execution.log
    cwd_dir = tmp_path / "fake_cwd"
    cwd_dir.mkdir()
    monkeypatch.chdir(cwd_dir)
    _save_test_run("run-empty-sandbox", "")
    try:
        empty_log = format_run_plain_text_log("run-empty-sandbox")
        assert "run-empty-sandbox" in empty_log
        assert not (cwd_dir / "execution.log").exists()
    finally:
        delete_run("run-empty-sandbox")


def test_execution_log_materialized_across_run_lifecycle_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    init_db()
    bp_tuple = get_blueprint("solo-generalist")
    assert bp_tuple is not None
    bp = bp_tuple[0]
    task_tuple = get_task("feature-rate-limiter")
    assert task_tuple is not None
    task = task_tuple[0]

    created_ids: list[str] = []
    try:
        # 1. Simulated run completion
        sim_dir = tmp_path / "sim_complete"
        sim_dir.mkdir()
        _save_test_run("run-sim-ok", str(sim_dir))
        created_ids.append("run-sim-ok")
        asyncio.run(
            _execute_headless_or_simulated_run(
                run_id="run-sim-ok",
                blueprint=bp,
                task=task,
                harness="claude_code",
                mode="simulated_benchmark",
                sandbox_dir=sim_dir,
                prompt="Say hi",
                auto_evaluate_callback=None,
            )
        )
        assert (sim_dir / "execution.log").is_file()
        assert "COMPLETED" in (sim_dir / "execution.log").read_text(encoding="utf-8")

        # 2. Simulated/headless run failure path
        fail_dir = tmp_path / "sim_fail"
        fail_dir.mkdir()
        _save_test_run("run-sim-fail", str(fail_dir))
        created_ids.append("run-sim-fail")

        def _boom(*args, **kwargs):
            raise RuntimeError("boom during run")

        monkeypatch.setattr("app.runner.executor.extract_sandbox_git_diff", _boom)
        asyncio.run(
            _execute_headless_or_simulated_run(
                run_id="run-sim-fail",
                blueprint=bp,
                task=task,
                harness="claude_code",
                mode="simulated_benchmark",
                sandbox_dir=fail_dir,
                prompt="Trigger failure",
                auto_evaluate_callback=None,
            )
        )
        assert (fail_dir / "execution.log").is_file()
        fail_text = (fail_dir / "execution.log").read_text(encoding="utf-8")
        assert "FAILED" in fail_text
        assert "boom during run" in fail_text
        monkeypatch.undo()

        # 3. stop_active_run()
        stop_dir = tmp_path / "stopped_run"
        stop_dir.mkdir()
        _save_test_run("run-stop-log", str(stop_dir))
        created_ids.append("run-stop-log")
        assert stop_active_run("run-stop-log") is True
        assert (stop_dir / "execution.log").is_file()
        assert "CANCELLED" in (stop_dir / "execution.log").read_text(encoding="utf-8")

        # 4. evaluate_completed_run()
        eval_dir = tmp_path / "eval_run"
        eval_dir.mkdir()
        _save_test_run("run-eval-log", str(eval_dir))
        created_ids.append("run-eval-log")
        evaluate_completed_run("run-eval-log")
        assert (eval_dir / "execution.log").is_file()
        assert "run-eval-log" in (eval_dir / "execution.log").read_text(encoding="utf-8")

        # 5. api_complete_interactive_run()
        int_dir = tmp_path / "interactive_run"
        int_dir.mkdir()
        _save_test_run("run-interactive-log", str(int_dir))
        created_ids.append("run-interactive-log")
        asyncio.run(api_complete_interactive_run("run-interactive-log"))
        assert (int_dir / "execution.log").is_file()
        assert "User completed interactive session" in (int_dir / "execution.log").read_text(encoding="utf-8")

        # 6. api_evaluate_deployed_directory()
        dep_dir = tmp_path / "deployed_eval"
        dep_dir.mkdir()
        comp = compile_architecture(bp, harness="antigravity", run_id="dep-preview")
        deploy_compiled_files(comp, dep_dir)
        dep_run = asyncio.run(
            api_evaluate_deployed_directory(
                EvaluateDirectoryRequest(
                    architecture_id=bp.metadata.id,
                    task_id=task.id,
                    harness="antigravity",
                    project_directory=str(dep_dir),
                )
            )
        )
        created_ids.append(dep_run.id)
        assert (dep_dir / "execution.log").is_file()
        assert dep_run.id in (dep_dir / "execution.log").read_text(encoding="utf-8")
    finally:
        for rid in created_ids:
            delete_run(rid)


def test_hook_runner_appends_live_execution_log(tmp_path: Path):
    bp = _make_memory_architecture()
    comp = compile_architecture(bp, harness="opencode", run_id="run-live-log")
    deploy_compiled_files(comp, tmp_path)
    hook_py = tmp_path / ".harness-eval" / "hook_runner.py"

    proc = subprocess.run(
        [sys.executable, str(hook_py), "SessionStart"],
        input=json.dumps({"cwd": str(tmp_path)}),
        cwd=str(tmp_path),
        text=True,
        capture_output=True,
        check=True,
    )
    assert proc.returncode == 0
    live_log = tmp_path / ".harness-eval" / "execution.log"
    assert live_log.is_file()
    lines = [ln for ln in live_log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
    assert "[@lead]" in lines[0]
    assert "[SessionStart]" in lines[0]
    assert "Recall existing memory" in lines[0]


def test_plugin_nested_hook_runner_appends_root_execution_log(tmp_path: Path):
    bp = _make_memory_architecture()
    comp = compile_architecture(bp, harness="antigravity", run_id="run-live-log-agy")
    deploy_compiled_files(comp, tmp_path)
    plugin_dir = tmp_path / ".agents" / "plugins" / bp.metadata.id
    hook_py = plugin_dir / ".harness-eval" / "hook_runner.py"
    assert hook_py.is_file()

    proc = subprocess.run(
        [sys.executable, str(hook_py), "SessionStart"],
        input=json.dumps({"conversationId": "conv-root-agy", "workspacePaths": [str(tmp_path)]}),
        cwd=str(plugin_dir),
        text=True,
        capture_output=True,
        check=True,
    )
    assert proc.returncode == 0
    root_exec_log = tmp_path / ".harness-eval" / "execution.log"
    root_telemetry = tmp_path / ".harness-eval" / "telemetry.jsonl"
    assert root_exec_log.is_file()
    lines = [ln for ln in root_exec_log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
    assert "[@lead]" in lines[0]
    assert "[SessionStart]" in lines[0]
    assert "Recall existing memory" in lines[0]
    assert root_telemetry.is_file()
    assert not (plugin_dir / ".harness-eval" / "execution.log").exists()
    assert not (plugin_dir / ".harness-eval" / "telemetry.jsonl").exists()

    # Fallback: when root .harness-eval/ does not exist, write next to plugin hook_runner.py
    shutil.rmtree(tmp_path / ".harness-eval")
    proc_fallback = subprocess.run(
        [sys.executable, str(hook_py), "SessionStart"],
        input=json.dumps({"conversationId": "conv-fallback-agy", "workspacePaths": [str(tmp_path)]}),
        cwd=str(plugin_dir),
        text=True,
        capture_output=True,
        check=True,
    )
    assert proc_fallback.returncode == 0
    fallback_exec_log = plugin_dir / ".harness-eval" / "execution.log"
    fallback_telemetry = plugin_dir / ".harness-eval" / "telemetry.jsonl"
    assert fallback_exec_log.is_file()
    fb_lines = [ln for ln in fallback_exec_log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(fb_lines) == 1
    assert "[@lead]" in fb_lines[0]
    assert "[SessionStart]" in fb_lines[0]
    assert "Recall existing memory" in fb_lines[0]
    assert fallback_telemetry.is_file()
    assert not root_exec_log.exists()


@pytest.mark.parametrize("harness", ["opencode", "opencode_v2"])
def test_opencode_v1_v2_memory_write_reliability_and_roundtrip(tmp_path: Path, harness: str):
    bp = _make_memory_architecture()
    comp = compile_architecture(bp, harness=harness, run_id=f"run-{harness}")  # type: ignore[arg-type]
    files = {f.relative_path: f.content for f in comp.files}
    oc_json = json.loads(files["opencode.json"])

    # 1. Both relative and **/ scoped memory permission patterns
    if harness == "opencode":
        assert oc_json["permission"]["write"] == {
            "*": "deny",
            ".harness-eval/memory/session_notes.json": "allow",
            "**/.harness-eval/memory/session_notes.json": "allow",
        }
        assert oc_json["permission"]["edit"] == oc_json["permission"]["write"]
        assert oc_json["agent"]["planner"]["permission"]["write"] == {
            "*": "deny",
            ".harness-eval/memory/planner/scratch.md": "allow",
            "**/.harness-eval/memory/planner/scratch.md": "allow",
        }
        assert oc_json["agent"]["coder"]["permission"]["write"] == "allow"
        plugin_path = ".opencode/plugin/harness_eval_telemetry.ts"
        planner_md = files[".opencode/agent/planner.md"]
        coder_md = files[".opencode/agent/coder.md"]
    else:
        top_rules = oc_json["permissions"]
        assert {"action": "write", "resource": ".harness-eval/memory/session_notes.json", "effect": "allow"} in top_rules
        assert {"action": "write", "resource": "**/.harness-eval/memory/session_notes.json", "effect": "allow"} in top_rules
        assert {"action": "edit", "resource": "**/.harness-eval/memory/session_notes.json", "effect": "allow"} in top_rules
        planner_rules = oc_json["agents"]["planner"]["permissions"]
        assert {"action": "write", "resource": ".harness-eval/memory/planner/scratch.md", "effect": "allow"} in planner_rules
        assert {"action": "write", "resource": "**/.harness-eval/memory/planner/scratch.md", "effect": "allow"} in planner_rules
        assert {"action": "edit", "resource": "**/.harness-eval/memory/planner/scratch.md", "effect": "allow"} in planner_rules
        plugin_path = ".opencode/plugins/harness_eval_telemetry.ts"
        planner_md = files[".opencode/agents/planner.md"]
        coder_md = files[".opencode/agents/coder.md"]

    # 2. Plugin reliability assertions
    plugin_ts = files[plugin_path]
    assert "JSON.stringify({ cwd: paths.workDir, ...(payload || {}) })" in plugin_ts
    assert "const FLUSH_ON_STOP_STORES" in plugin_ts
    assert '".harness-eval/memory/project_memory.md"' in plugin_ts
    assert "async function handleStopFallback(paths: PluginPaths, allowThrow: boolean = false): Promise<void>" in plugin_ts
    assert "require_target_write_on_stop !== true" in plugin_ts
    assert "const ensureSessionStart = async () =>" in plugin_ts
    assert "await ensureSessionStart();" in plugin_ts
    if harness == "opencode":
        assert "await handleStopFallback(paths, false);" in plugin_ts
        assert "[HarnessForge Stop Warning]" in plugin_ts
    else:
        assert "const callCache = new Map" in plugin_ts
        assert "event?.input ?? event?.args ?? event?.arguments" in plugin_ts
        assert "event?.input ?? event?.args ?? event?.arguments ?? cached?.args" in plugin_ts
        assert "await handleStopFallback(paths, allowThrow);" in plugin_ts

    # 3. Required Memory Persistence bullets
    planner_mem_md = render_agent_memory_access_markdown(bp, "planner")
    assert "**Required Memory Persistence**" in planner_mem_md
    assert "`.harness-eval/memory/planner/scratch.md`" in planner_mem_md
    assert "passive_notes.md" not in planner_mem_md
    assert "**Required Memory Persistence**" in planner_md
    assert "**Required Memory Persistence**" in coder_md
    assert "**Required Memory Persistence**" in files["AGENTS.md"]

    # 4. Round-trip import preserves allow_write=False on read-only agents with scoped memory allows
    deploy_compiled_files(comp, tmp_path)
    preview = preview_import_directory(str(tmp_path), harness=harness)  # type: ignore[arg-type]
    imported = preview.blueprint
    assert imported.orchestrator.permissions.allow_write is False
    imp_planner = next(sa for sa in imported.subagents if sa.id == "planner")
    assert imp_planner.permissions.allow_write is False
    imp_coder = next(sa for sa in imported.subagents if sa.id == "coder")
    assert imp_coder.permissions.allow_write is True
