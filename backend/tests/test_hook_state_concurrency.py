"""Concurrency, lock safety, built-in subagent attribution, and atomic I/O tests for generated hooks."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from app.compilers import compile_architecture, deploy_compiled_files
from app.schemas.blueprint import (
    AgentArchitecture,
    AgentMemoryBinding,
    AgentPermissions,
    BlueprintMetadata,
    ExecutionBudgets,
    MemoryStoreSpec,
    OrchestratorSpec,
    SubagentSpec,
    TopologyEdge,
    TopologySpec,
)

if os.name == "nt":
    import msvcrt
else:
    import fcntl


def _build_sdlc_blueprint(arch_id: str = "sdlc-concurrency") -> AgentArchitecture:
    return AgentArchitecture(
        metadata=BlueprintMetadata(
            id=arch_id,
            name="SDLC Concurrency Test",
            version="1.0.0",
            description="Blueprint for testing hook_runner concurrency and atomic state I/O",
        ),
        orchestrator=OrchestratorSpec(
            id="root_orchestrator",
            name="Lead Orchestrator",
            role="Coordinates planner and coder",
            model="reasoning",
            tools=["read", "grep", "subagent"],
            memory_access=[AgentMemoryBinding(memory_id="project_memory", access="read_write")],
            permissions=AgentPermissions(allow_write=False, allow_shell=False),
            budgets=ExecutionBudgets(max_turns=30),
        ),
        subagents=[
            SubagentSpec(
                id="planner",
                name="Planner",
                role="Plans architecture",
                model="reasoning",
                system_prompt="Plan.",
                tools=["read", "grep"],
                memory_access=[AgentMemoryBinding(memory_id="project_memory", access="read")],
                permissions=AgentPermissions(allow_write=False, allow_shell=False),
                max_turns=10,
            ),
            SubagentSpec(
                id="coder",
                name="Coder",
                role="Implements changes",
                model="coding",
                system_prompt="Code.",
                tools=["read", "write", "edit", "bash"],
                memory_access=[AgentMemoryBinding(memory_id="project_memory", access="read_write")],
                permissions=AgentPermissions(allow_write=True, allow_shell=True),
                max_turns=15,
            ),
        ],
        memory_stores=[
            MemoryStoreSpec(
                id="project_memory",
                backend="file",
                kind="semantic",
                lifetime="persistent",
                format="markdown",
            )
        ],
        topology=TopologySpec(
            pattern="generator-verifier-loop",
            enforcement_mode="dual",
            entry_node="root_orchestrator",
            edges=[
                TopologyEdge(id="e1", source="root_orchestrator", target="planner", order=1, required=True),
                TopologyEdge(id="e2", source="planner", target="coder", order=2, required=True),
            ],
        ),
    )


def _deploy_agy(tmp_path: Path, arch_id: str = "sdlc-concurrency") -> tuple[Path, Path, Path]:
    bp = _build_sdlc_blueprint(arch_id=arch_id)
    compiled = compile_architecture(bp, harness="antigravity", run_id="test-run")
    deploy_compiled_files(compiled, tmp_path)
    plugin_eval = tmp_path / ".agents" / "plugins" / arch_id / ".harness-eval"
    root_eval = tmp_path / ".harness-eval"
    return plugin_eval / "hook_runner.py", root_eval, plugin_eval


def _run_hook(
    hook_script: Path,
    hook_event: str,
    payload: dict[str, Any],
    *,
    env_extra: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, Any], str]:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(hook_script), hook_event],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )
    out = (proc.stdout or "").strip()
    parsed = json.loads(out) if out else {}
    return proc.returncode, parsed, proc.stderr or ""


def _load_hook_module(hook_script: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(hook_script))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _assert_no_tmp_files(*dirs: Path) -> None:
    for d in dirs:
        if d.exists():
            leftovers = list(d.glob("*.tmp"))
            assert leftovers == [], f"Unexpected leftover tmp files in {d}: {leftovers}"


def test_parallel_burst_pretooluse_zero_lost_updates_and_no_misattribution(tmp_path: Path) -> None:
    hook_script, root_eval, plugin_eval = _deploy_agy(tmp_path)

    # Seed root -> planner -> coder session
    rc, _, _ = _run_hook(hook_script, "SessionStart", {"conversationId": "root-1"})
    assert rc == 0
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-1", "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "planner", "Prompt": "Plan"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "planner-1", "lastUserInput": "Plan", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-1", "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "coder", "Prompt": "Code"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "coder-1", "lastUserInput": "Code", "toolCall": {"name": "read_file", "args": {"Path": "src/a.py"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"

    before_state = json.loads((root_eval / "state.json").read_text(encoding="utf-8"))
    baseline_calls = before_state["tool_calls_count"]

    # Launch 10 simultaneous coder PreToolUse calls (mix of read_file and edit_file)
    procs: list[subprocess.Popen[str]] = []
    for i in range(10):
        tool_name = "edit_file" if i % 2 == 0 else "read_file"
        payload = {
            "conversationId": "coder-1",
            "toolCall": {"name": tool_name, "args": {"Path": f"src/file_{i}.py"}},
        }
        p = subprocess.Popen(
            [sys.executable, str(hook_script), "PreToolUse"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert p.stdin is not None
        p.stdin.write(json.dumps(payload))
        p.stdin.close()
        procs.append(p)

    for idx, p in enumerate(procs):
        stdout, stderr = p.communicate(timeout=20)
        assert p.returncode == 0, f"proc {idx} failed: {stderr}"
        parsed = json.loads((stdout or "").strip())
        assert parsed.get("decision") == "allow", f"proc {idx} denied: {parsed}"

    state = json.loads((root_eval / "state.json").read_text(encoding="utf-8"))
    assert state["root_conversation_id"] == "root-1"
    assert state["conversation_agents"]["coder-1"] == "coder"
    assert state["conversation_agents"]["planner-1"] == "planner"
    assert "planner" in state["visited_nodes"]
    assert "coder" in state["visited_nodes"]
    assert state["violations_blocked"] == 0
    assert state["tool_calls_count"] == baseline_calls + 10
    _assert_no_tmp_files(root_eval, plugin_eval)


def test_corrupt_state_json_is_never_clobbered(tmp_path: Path) -> None:
    hook_script, root_eval, plugin_eval = _deploy_agy(tmp_path)
    state_path = root_eval / "state.json"
    corrupt_text = "{corrupt-json-content"
    state_path.write_text(corrupt_text, encoding="utf-8")

    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-1", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )
    assert rc == 0
    assert out.get("decision") == "allow"
    assert state_path.read_text(encoding="utf-8") == corrupt_text

    mod = _load_hook_module(hook_script, "hook_runner_corrupt_mod")
    mod._STATE_IO_STATE["can_write"] = True
    data, ok = mod.load_state_json(state_path, {"fallback": True})
    assert ok is False
    assert data == {"fallback": True}
    assert mod._STATE_IO_STATE["can_write"] is False
    mod.save_json(state_path, {"clobbered": True})
    assert state_path.read_text(encoding="utf-8") == corrupt_text
    _assert_no_tmp_files(root_eval, plugin_eval)


def test_lock_timeout_fails_open_and_preserves_state(tmp_path: Path) -> None:
    hook_script, root_eval, plugin_eval = _deploy_agy(tmp_path)
    state_path = root_eval / "state.json"
    seed = {
        "run_id": "test-run",
        "active_agent": "root_orchestrator",
        "visited_nodes": ["root_orchestrator", "planner"],
        "edge_counts": {},
        "tool_calls_count": 7,
        "violations_blocked": 0,
        "root_conversation_id": "root-1",
        "conversation_agents": {"root-1": "root_orchestrator"},
        "pending_subagents": [],
        "transcript_paths": {},
        "session_stopped": False,
        "last_event_epoch": time.time(),
    }
    seed_text = json.dumps(seed, indent=2)
    state_path.write_text(seed_text, encoding="utf-8")

    lock_path = root_eval / "state.json.lock"
    with open(lock_path, "a+b") as lock_file:
        if os.name == "nt":
            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            t0 = time.monotonic()
            rc, out, _ = _run_hook(
                hook_script,
                "PreToolUse",
                {"conversationId": "root-1", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
                env_extra={"HARNESS_STATE_LOCK_TIMEOUT": "0.2"},
                timeout=5.0,
            )
            elapsed = time.monotonic() - t0
        finally:
            if os.name == "nt":
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    assert rc == 0
    assert out.get("decision") == "allow"
    assert elapsed < 3.0
    assert json.loads(state_path.read_text(encoding="utf-8")) == seed
    _assert_no_tmp_files(root_eval, plugin_eval)


def test_builtin_subagent_attribution_and_stop_not_blocked_by_root_guard(tmp_path: Path) -> None:
    hook_script, root_eval, plugin_eval = _deploy_agy(tmp_path)
    cfg_path = plugin_eval / "topology_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["memory_flows"] = [
        {
            "id": "mf-promote",
            "source_memory_id": "session_notes",
            "target_memory_id": "project_memory",
            "flow_type": "promote",
            "trigger": "on_stop_or_compact",
            "require_target_write_on_stop": True,
            "executor_agent_id": "root_orchestrator",
        }
    ]
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

    mod = _load_hook_module(hook_script, "hook_runner_builtin_mod")
    research_args = {
        "TypeName": "research",
        "Prompt": "Inspect how planner and coder coordinate memory updates",
    }
    assert mod.detect_target_subagent("invoke_subagent", research_args, cfg["subagents"]) is None
    assert mod.detect_raw_subagent_name("invoke_subagent", research_args) == "research"

    _run_hook(hook_script, "SessionStart", {"conversationId": "root-1"})
    _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-1", "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "planner", "Prompt": "Plan"}}},
    )
    _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "planner-1", "lastUserInput": "Plan", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )

    # Dispatch built-in research subagent mentioning planner and coder in prompt
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-1", "toolCall": {"name": "invoke_subagent", "args": research_args}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    state_mid = json.loads((root_eval / "state.json").read_text(encoding="utf-8"))
    assert len(state_mid["pending_subagents"]) == 1
    assert state_mid["pending_subagents"][0]["agent_id"] == "__builtin__:research"
    assert state_mid["pending_subagents"][0]["is_auxiliary"] is True
    assert state_mid["visited_nodes"] == ["root_orchestrator", "planner"]

    # Built-in subagent PreToolUse and Stop must preserve root state and bypass root Memory Flow Guard
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "research-1", "lastUserInput": research_args["Prompt"], "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"

    rc, out, _ = _run_hook(hook_script, "Stop", {"conversationId": "research-1", "fullyIdle": True})
    assert rc == 0 and out.get("decision") == "allow"

    state_after_res = json.loads((root_eval / "state.json").read_text(encoding="utf-8"))
    assert state_after_res["root_conversation_id"] == "root-1"
    assert state_after_res["conversation_agents"]["research-1"] == "__builtin__:research"
    assert state_after_res["visited_nodes"] == ["root_orchestrator", "planner"]
    assert state_after_res["session_stopped"] is False

    # Subsequent invoke_subagent("coder") from root-1 succeeds cleanly
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-1", "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "coder", "Prompt": "Implement"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    state_final = json.loads((root_eval / "state.json").read_text(encoding="utf-8"))
    assert "coder" in state_final["visited_nodes"]
    _assert_no_tmp_files(root_eval, plugin_eval)


def test_root_reset_vs_active_session_protection(tmp_path: Path) -> None:
    hook_script, root_eval, plugin_eval = _deploy_agy(tmp_path)
    state_path = root_eval / "state.json"

    _run_hook(hook_script, "SessionStart", {"conversationId": "root-1"})
    _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-1", "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "planner", "Prompt": "Plan"}}},
    )
    _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "planner-1", "lastUserInput": "Plan", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )

    # Unexpected unknown conv_id on PreToolUse during active non-idle root session must NOT wipe state
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "mystery-1", "toolCall": {"name": "read_file", "args": {"Path": "notes.md"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    s = json.loads(state_path.read_text(encoding="utf-8"))
    assert s["root_conversation_id"] == "root-1"
    assert s["conversation_agents"]["mystery-1"] == "__builtin__:auxiliary"
    assert "planner" in s["visited_nodes"]

    # (a) Reset on SessionStart with empty pending_subagents
    rc, _, _ = _run_hook(hook_script, "SessionStart", {"conversationId": "root-2a"})
    assert rc == 0
    s = json.loads(state_path.read_text(encoding="utf-8"))
    assert s["root_conversation_id"] == "root-2a"
    assert s["visited_nodes"] == ["root_orchestrator"]
    assert s["tool_calls_count"] == 0
    assert s["session_stopped"] is False

    # (b) Reset after root Stop (session_stopped == True)
    _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-2a", "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "planner", "Prompt": "Plan 2"}}},
    )
    _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "planner-2a", "lastUserInput": "Plan 2", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )
    rc, out, _ = _run_hook(hook_script, "Stop", {"conversationId": "root-2a", "fullyIdle": True})
    assert rc == 0 and out.get("decision") == "allow"
    assert json.loads(state_path.read_text(encoding="utf-8"))["session_stopped"] is True

    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-2b", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    s = json.loads(state_path.read_text(encoding="utf-8"))
    assert s["root_conversation_id"] == "root-2b"
    assert s["visited_nodes"] == ["root_orchestrator"]
    assert s["session_stopped"] is False

    # (c) Reset after idle > 300s
    s["visited_nodes"] = ["root_orchestrator", "planner"]
    s["last_event_epoch"] = time.time() - 360.0
    state_path.write_text(json.dumps(s, indent=2), encoding="utf-8")
    rc, out, _ = _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-2c", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )
    assert rc == 0 and out.get("decision") == "allow"
    s = json.loads(state_path.read_text(encoding="utf-8"))
    assert s["root_conversation_id"] == "root-2c"
    assert s["visited_nodes"] == ["root_orchestrator"]
    _assert_no_tmp_files(root_eval, plugin_eval)


def test_plugin_nested_mirror_atomicity(tmp_path: Path) -> None:
    hook_script, root_eval, plugin_eval = _deploy_agy(tmp_path)
    _run_hook(hook_script, "SessionStart", {"conversationId": "root-mirror"})
    _run_hook(
        hook_script,
        "PreToolUse",
        {"conversationId": "root-mirror", "toolCall": {"name": "read_file", "args": {"Path": "README.md"}}},
    )
    root_text = (root_eval / "state.json").read_text(encoding="utf-8")
    plugin_text = (plugin_eval / "state.json").read_text(encoding="utf-8")
    assert json.loads(root_text) == json.loads(plugin_text)
    assert root_text == plugin_text
    assert json.loads(root_text)["tool_calls_count"] == 1
    _assert_no_tmp_files(root_eval, plugin_eval)


def test_opencode_v1_and_v2_plugins_use_atomic_write_and_retry_read() -> None:
    bp = _build_sdlc_blueprint(arch_id="oc-atomic")
    for harness in ("opencode", "opencode_v2"):
        compiled = compile_architecture(bp, harness=harness, run_id="oc-test")
        plugin_files = [f for f in compiled.files if f.relative_path.endswith(".ts")]
        assert plugin_files, f"No .ts plugin generated for {harness}"
        src = "\n".join(f.content for f in plugin_files)
        assert "function _sleepSync(ms: number)" in src
        assert "Atomics.wait" in src
        assert "for (let attempt = 0; attempt < 5; attempt++)" in src
        assert "err instanceof SyntaxError" in src
        assert "fs.renameSync(tmpPath, filePath)" in src
        assert "fs.unlinkSync(tmpPath)" in src
        for code in ("EPERM", "EACCES", "EBUSY"):
            assert code in src
