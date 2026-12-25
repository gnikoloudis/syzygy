"""Tests for the fullstack-incident-tracker benchmark task and offline TS checker."""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

from app.compilers import compile_architecture
from app.config import ROOT_DIR
from app.db.storage import get_blueprint, get_task
from app.evaluator.deterministic import run_deterministic_verifiers
from app.runner.executor import _apply_task_reference_solution
from app.runner.sandbox import (
    create_isolated_sandbox,
    extract_sandbox_git_diff,
    remove_isolated_sandbox,
)
from app.schemas.blueprint import effective_memory_bindings_for_agent
from app.schemas.task import TaskSpec

TASK_ID = "fullstack-incident-tracker"
STARTER_REPO = (ROOT_DIR / "tasks" / "sample_repos" / "incident_tracker").resolve()


def test_task_spec_loads_and_validates() -> None:
    loaded = get_task(TASK_ID)
    assert loaded is not None, f"Task '{TASK_ID}' should be discoverable via get_task()"
    task, _raw_yaml, _path = loaded
    validated = TaskSpec.model_validate(task.model_dump())

    assert validated.id == TASK_ID
    assert validated.category == "feature"
    assert validated.difficulty == "hard"
    assert validated.workspace_source == "tasks/sample_repos/incident_tracker"
    assert validated.expected_subagents == ["planner", "coder", "verifier"]

    verifier_ids = [v.id for v in validated.verifiers]
    assert verifier_ids == [
        "backend_and_contract_pytest",
        "frontend_tsc_typecheck",
        "backend_files_modified",
        "frontend_files_modified",
        "project_memory_promoted",
    ]
    assert len(validated.rubric) == 4


def test_starter_repo_fails_pytest_and_typecheck() -> None:
    pytest_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-v"],
        cwd=str(STARTER_REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert pytest_proc.returncode != 0

    tsc_proc = subprocess.run(
        [sys.executable, "scripts/typecheck_frontend.py"],
        cwd=str(STARTER_REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert tsc_proc.returncode != 0
    combined_tsc = f"{tsc_proc.stdout}\n{tsc_proc.stderr}"
    assert "TS2345" in combined_tsc or "TS7006" in combined_tsc or "error TS" in combined_tsc


def test_sdlc_no_mem_sandbox_passes_all_verifiers_without_temp_tsconfig() -> None:
    loaded_task = get_task(TASK_ID)
    assert loaded_task is not None
    task, _, _ = loaded_task

    loaded_bp = get_blueprint("sdlc-no-mem")
    assert loaded_bp is not None
    bp, _, _ = loaded_bp

    compilation = compile_architecture(bp, harness="antigravity")
    run_id = f"run-test-incident-sdlc-{uuid.uuid4().hex[:8]}"
    sandbox_dir = create_isolated_sandbox(
        run_id=run_id,
        workspace_source=task.workspace_source,
        compilation=compilation,
        base_commit=task.base_commit,
    )
    try:
        _apply_task_reference_solution(task.id, sandbox_dir, quality_tier="high")

        # Mirror executor._run_architecture_simulation first read_write memory flush
        first_binding = None
        for ag in (bp.orchestrator, *bp.subagents):
            for binding in effective_memory_bindings_for_agent(bp, ag.id):
                if binding.access == "read_write" and binding.resolved_path:
                    first_binding = binding
                    break
            if first_binding is not None:
                break
        assert first_binding is not None
        assert first_binding.resolved_path == ".harness-eval/memory/project_memory.md"

        mem_file = sandbox_dir / first_binding.resolved_path
        mem_file.parent.mkdir(parents=True, exist_ok=True)
        existing = mem_file.read_text(encoding="utf-8", errors="replace") if mem_file.exists() else ""
        mem_file.write_text(
            existing.rstrip()
            + "\n\n- **Incident Tracker**: Enforced 201/404/409/422 API contract and React 18 strict TS hooks.\n",
            encoding="utf-8",
        )

        git_diff, _changed = extract_sandbox_git_diff(sandbox_dir)
        results, deterministic_score, all_required_passed = run_deterministic_verifiers(
            task.verifiers, sandbox_dir, git_diff
        )

        by_id = {r.check_id: r for r in results}
        assert len(results) == 5
        assert all_required_passed is True, {k: (v.passed, v.output) for k, v in by_id.items()}
        assert deterministic_score == 100.0
        for vid in (
            "backend_and_contract_pytest",
            "frontend_tsc_typecheck",
            "backend_files_modified",
            "frontend_files_modified",
            "project_memory_promoted",
        ):
            assert by_id[vid].passed is True, f"{vid} failed: {by_id[vid].output}"

        tsconfig_files = [
            str(p.relative_to(sandbox_dir)).replace("\\", "/")
            for p in sandbox_dir.rglob("*tsconfig*.json")
        ]
        assert tsconfig_files == ["frontend/tsconfig.json"]
    finally:
        remove_isolated_sandbox(sandbox_dir)


def test_solo_generalist_sandbox_fails_only_project_memory_promoted() -> None:
    loaded_task = get_task(TASK_ID)
    assert loaded_task is not None
    task, _, _ = loaded_task

    loaded_bp = get_blueprint("solo-generalist")
    assert loaded_bp is not None
    bp, _, _ = loaded_bp
    assert not bp.has_memory_configuration()

    compilation = compile_architecture(bp, harness="antigravity")
    run_id = f"run-test-incident-solo-{uuid.uuid4().hex[:8]}"
    sandbox_dir = create_isolated_sandbox(
        run_id=run_id,
        workspace_source=task.workspace_source,
        compilation=compilation,
        base_commit=task.base_commit,
    )
    try:
        _apply_task_reference_solution(task.id, sandbox_dir, quality_tier="high")
        git_diff, _changed = extract_sandbox_git_diff(sandbox_dir)
        results, _deterministic_score, all_required_passed = run_deterministic_verifiers(
            task.verifiers, sandbox_dir, git_diff
        )

        by_id = {r.check_id: r for r in results}
        assert all_required_passed is False
        assert by_id["project_memory_promoted"].passed is False
        for vid in (
            "backend_and_contract_pytest",
            "frontend_tsc_typecheck",
            "backend_files_modified",
            "frontend_files_modified",
        ):
            assert by_id[vid].passed is True, f"{vid} failed: {by_id[vid].output}"
    finally:
        remove_isolated_sandbox(sandbox_dir)
