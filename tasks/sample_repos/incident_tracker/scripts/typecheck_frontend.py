"""Offline TypeScript strict type-checker reusing host frontend/node_modules."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional


def _find_node_modules_root(start_dir: Path) -> Optional[Path]:
    """Locate a node_modules directory containing typescript/bin/tsc without network access."""
    env_dir = os.environ.get("SYZYGY_FRONTEND_NODE_MODULES", "").strip()
    if env_dir:
        candidate = Path(env_dir).expanduser().resolve()
        if (candidate / "typescript" / "bin" / "tsc").is_file():
            return candidate

    search_roots = [start_dir.resolve(), Path(__file__).resolve().parent]
    seen: set[Path] = set()
    for root in search_roots:
        for ancestor in (root, *root.parents):
            if ancestor in seen:
                continue
            seen.add(ancestor)
            for rel in (Path("frontend") / "node_modules", Path("node_modules")):
                nm = ancestor / rel
                if (nm / "typescript" / "bin" / "tsc").is_file():
                    return nm.resolve()
    return None


def _posix(path: Path) -> str:
    return path.resolve().as_posix()


def run_typecheck(repo_root: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    """Run strict tsc --noEmit against frontend/src using a temp tsconfig outside the repo."""
    target_root = (repo_root or Path(__file__).resolve().parent.parent).resolve()
    node_modules = _find_node_modules_root(target_root)
    if node_modules is None:
        return subprocess.CompletedProcess(
            args=["tsc"],
            returncode=1,
            stdout="",
            stderr=(
                "Could not locate node_modules/typescript/bin/tsc. "
                "Set SYZYGY_FRONTEND_NODE_MODULES or run from inside the workspace."
            ),
        )

    node_bin = shutil.which("node")
    if not node_bin:
        return subprocess.CompletedProcess(
            args=["node"],
            returncode=1,
            stdout="",
            stderr="Could not locate 'node' executable on PATH.",
        )

    tsc_bin = node_modules / "typescript" / "bin" / "tsc"
    types_dir = node_modules / "@types"
    src_dir = target_root / "frontend" / "src"

    tsconfig = {
        "compilerOptions": {
            "target": "ES2020",
            "module": "ESNext",
            "strict": True,
            "noEmit": True,
            "jsx": "react-jsx",
            "skipLibCheck": True,
            "lib": ["ES2020", "DOM", "DOM.Iterable"],
            "baseUrl": ".",
            "moduleResolution": "bundler",
            "typeRoots": [_posix(types_dir)],
            "paths": {
                "react": [_posix(types_dir / "react" / "index.d.ts")],
                "react/jsx-runtime": [_posix(types_dir / "react" / "jsx-runtime.d.ts")],
                "react/jsx-dev-runtime": [_posix(types_dir / "react" / "jsx-dev-runtime.d.ts")],
                "react-dom": [_posix(types_dir / "react-dom" / "index.d.ts")],
                "react-dom/client": [_posix(types_dir / "react-dom" / "client.d.ts")],
            },
        },
        "include": [
            f"{_posix(src_dir)}/**/*.ts",
            f"{_posix(src_dir)}/**/*.tsx",
        ],
    }

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    with tempfile.TemporaryDirectory(prefix="incident-tracker-tsc-") as tmp_dir:
        tmp_tsconfig = Path(tmp_dir) / "tsconfig.check.json"
        tmp_tsconfig.write_text(json.dumps(tsconfig, indent=2), encoding="utf-8")
        return subprocess.run(
            [node_bin, str(tsc_bin), "--project", str(tmp_tsconfig)],
            cwd=str(target_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )


def main() -> int:
    proc = run_typecheck()
    if proc.returncode != 0:
        if proc.stdout:
            sys.stdout.write(proc.stdout)
        if proc.stderr:
            sys.stderr.write(proc.stderr)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
