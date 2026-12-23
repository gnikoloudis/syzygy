"""Git Worktree & Isolated Clone Sandbox Manager."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, List, Optional, Tuple

from app.compilers import deploy_compiled_files
from app.config import ROOT_DIR, WORKSPACES_DIR, ensure_directories
from app.schemas.blueprint import CompilationResult
from app.utils.unicode import read_text_sanitized, sanitize_surrogates


HARNESS_GENERATED_EXCLUDES = [
    "CLAUDE.md",
    ".claude/",
    ".mcp.json",
    "GEMINI.md",
    ".agent/",
    ".agents/",
    "AGENTS.md",
    "opencode.json",
    ".opencode/",
    ".harness-eval/",
    "execution.log",
    "__pycache__/",
    ".pytest_cache/",
]


def _run_git(args: List[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def resolve_workspace_source(workspace_source: str) -> Path:
    candidate = Path(workspace_source)
    if candidate.is_absolute() and candidate.exists():
        return candidate
    rel = (ROOT_DIR / workspace_source).resolve()
    if rel.exists():
        return rel
    raise FileNotFoundError(f"Workspace source not found: {workspace_source}")


def is_git_repo(path: Path) -> bool:
    if not (path / ".git").exists():
        return False
    res = _run_git(["rev-parse", "--show-toplevel"], cwd=path)
    if res.returncode != 0:
        return False
    try:
        return Path(res.stdout.strip()).resolve() == path.resolve()
    except Exception:
        return False


def _long_path(path: Path) -> Path:
    resolved = path.resolve()
    if os.name == "nt":
        raw = str(resolved)
        if not raw.startswith("\\\\?\\"):
            if raw.startswith("\\\\"):
                return Path("\\\\?\\UNC\\" + raw.lstrip("\\"))
            return Path("\\\\?\\" + raw)
    return resolved


def _rmtree_force(path: Path) -> None:
    """Forcibly delete a directory tree, clearing read-only attributes (e.g. git objects on Windows)."""
    target = _long_path(path)
    if not target.exists():
        return

    def _handle_remove_error(func: Any, target_path: str, exc: Any) -> None:
        if isinstance(exc, FileNotFoundError):
            return
        try:
            os.chmod(target_path, stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass
        func(target_path)

    if sys.version_info >= (3, 12):
        shutil.rmtree(target, onexc=_handle_remove_error)
    else:
        shutil.rmtree(target, onerror=_handle_remove_error)


def _resolve_worktree_parent_repo(sandbox_dir: Path) -> Optional[Path]:
    """Resolve the parent git repository root for a git worktree directory, or None if not a worktree."""
    dot_git = sandbox_dir / ".git"
    if not dot_git.is_file():
        return None
    try:
        content = read_text_sanitized(dot_git)
    except OSError:
        return None

    gitdir_target: Optional[str] = None
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("gitdir:"):
            gitdir_target = stripped.split(":", 1)[1].strip()
            break
    if not gitdir_target:
        return None

    cand = Path(gitdir_target)
    gitdir = cand.resolve() if cand.is_absolute() else (sandbox_dir / cand).resolve()

    common_git_dir: Optional[Path] = None
    commondir_file = gitdir / "commondir"
    if commondir_file.is_file():
        try:
            commondir_text = read_text_sanitized(commondir_file).strip()
            if commondir_text:
                cm_cand = Path(commondir_text)
                common_git_dir = (
                    cm_cand.resolve() if cm_cand.is_absolute() else (gitdir / cm_cand).resolve()
                )
        except OSError:
            common_git_dir = None

    if common_git_dir is None and gitdir.parent.name == "worktrees":
        common_git_dir = gitdir.parent.parent.resolve()

    if common_git_dir is None:
        return None
    parent_repo = common_git_dir.parent
    return parent_repo if (parent_repo / ".git").exists() else None


def prune_repo_worktrees(repo_root: Path = ROOT_DIR) -> None:
    """Prune stale git worktree administrative metadata from `repo_root` when it is a git repository."""
    if is_git_repo(repo_root):
        _run_git(["worktree", "prune"], cwd=repo_root)


def remove_isolated_sandbox(sandbox_dir: Path) -> None:
    """Cleanly detach any git worktree registration (including nested sandboxes) and remove `sandbox_dir`."""
    nested_ws = sandbox_dir / ".harness-workspaces"
    if nested_ws.is_dir():
        nested_runs = sorted(
            (c for c in nested_ws.iterdir() if c.is_dir() and c.name.startswith("run-")),
            key=lambda p: (len(p.parts), len(str(p))),
            reverse=True,
        )
        for child in nested_runs:
            remove_isolated_sandbox(child)

    parent_repo = _resolve_worktree_parent_repo(sandbox_dir)
    if parent_repo is not None:
        rm_res = _run_git(["worktree", "remove", "--force", str(sandbox_dir)], cwd=parent_repo)
        if rm_res.returncode != 0:
            _run_git(["worktree", "unlock", str(sandbox_dir)], cwd=parent_repo)
            _run_git(["worktree", "remove", "--force", str(sandbox_dir)], cwd=parent_repo)

    if sandbox_dir.exists():
        _rmtree_force(sandbox_dir)

    if parent_repo is not None:
        prune_repo_worktrees(parent_repo)


def create_isolated_sandbox(
    run_id: str,
    workspace_source: str,
    compilation: CompilationResult,
    base_commit: Optional[str] = None,
) -> Path:
    """Create a fresh isolated sandbox via git worktree (if source is a git repo) or git-initialized clone."""
    ensure_directories()
    source_path = resolve_workspace_source(workspace_source)
    sandbox_dir = (WORKSPACES_DIR / run_id).resolve()

    if sandbox_dir.exists():
        remove_isolated_sandbox(sandbox_dir)

    used_worktree = False
    if is_git_repo(source_path):
        prune_repo_worktrees(source_path)
        target_ref = base_commit or "HEAD"
        wt_res = _run_git(["worktree", "add", "--detach", str(sandbox_dir), target_ref], cwd=source_path)
        if wt_res.returncode == 0 and sandbox_dir.exists():
            used_worktree = True

    if not used_worktree:
        shutil.copytree(source_path, sandbox_dir, dirs_exist_ok=True)
        _run_git(["init"], cwd=sandbox_dir)
        _run_git(["config", "user.email", "harnessforge@local.dev"], cwd=sandbox_dir)
        _run_git(["config", "user.name", "HarnessForge Sandbox"], cwd=sandbox_dir)
        _run_git(["add", "-A"], cwd=sandbox_dir)
        _run_git(["commit", "-m", "HarnessForge baseline snapshot"], cwd=sandbox_dir)

    # Configure git exclusions so compiled harness files and non-tracked memory files do not pollute task diff evaluation
    git_dir_res = _run_git(["rev-parse", "--git-dir"], cwd=sandbox_dir)
    if git_dir_res.returncode == 0:
        git_dir = Path(git_dir_res.stdout.strip())
        if not git_dir.is_absolute():
            git_dir = (sandbox_dir / git_dir).resolve()
        info_exclude = git_dir / "info" / "exclude"
        info_exclude.parent.mkdir(parents=True, exist_ok=True)
        existing = read_text_sanitized(info_exclude) if info_exclude.exists() else ""
        exclude_entries = list(dict.fromkeys([*HARNESS_GENERATED_EXCLUDES, *(compilation.memory_excludes or [])]))
        extra_lines = "\n".join(exclude_entries)
        info_exclude.write_text(existing.rstrip() + "\n" + extra_lines + "\n", encoding="utf-8")

    # Deploy compiled architecture files into the sandbox (always fresh seeds in benchmark sandboxes)
    deploy_compiled_files(compilation, sandbox_dir, preserve_existing_memory=False)
    return sandbox_dir


def _load_sandbox_memory_excludes(sandbox_dir: Path) -> List[str]:
    cfg_path = sandbox_dir / ".harness-eval" / "topology_config.json"
    if not cfg_path.exists():
        return []
    try:
        data = json.loads(read_text_sanitized(cfg_path))
        if isinstance(data, dict) and isinstance(data.get("memory_excludes"), list):
            return [
                re.sub(r"^(?:\./)+", "", str(p).strip().replace("\\", "/"))
                for p in data["memory_excludes"]
                if isinstance(p, str) and p.strip()
            ]
    except Exception:
        pass
    return []


def extract_sandbox_git_diff(sandbox_dir: Path) -> Tuple[str, List[str]]:
    """Extract unified git diff and list of changed task files (excluding injected harness configs & untracked memory)."""
    if not sandbox_dir.exists():
        return "", []

    # Stage untracked task files (exclude list filters out harness configs)
    _run_git(["add", "-N", "."], cwd=sandbox_dir)
    mem_excludes = _load_sandbox_memory_excludes(sandbox_dir)
    pathspec_args = ["--", ".", *(f":(exclude){p}" for p in mem_excludes)] if mem_excludes else []
    diff_res = _run_git(["diff", "HEAD", *pathspec_args], cwd=sandbox_dir)
    name_res = _run_git(["diff", "--name-only", "HEAD", *pathspec_args], cwd=sandbox_dir)

    excluded_prefixes = tuple(e.rstrip("/") for e in (*HARNESS_GENERATED_EXCLUDES, *mem_excludes))
    changed_files: List[str] = []
    for line in (name_res.stdout or "").splitlines():
        clean = sanitize_surrogates(line.strip().replace("\\", "/"))
        if not clean:
            continue
        if any(clean == pref or clean.startswith(pref + "/") for pref in excluded_prefixes):
            continue
        changed_files.append(clean)

    return sanitize_surrogates((diff_res.stdout or "").strip()), changed_files
