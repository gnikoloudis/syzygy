"""Frontend TypeScript and React 18 contract tests for Incident Tracker."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"


def _load_typecheck_module():
    script_path = REPO_ROOT / "scripts" / "typecheck_frontend.py"
    spec = importlib.util.spec_from_file_location("typecheck_frontend", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_frontend_typescript_strict_passes() -> None:
    mod = _load_typecheck_module()
    proc = mod.run_typecheck(REPO_ROOT)
    assert proc.returncode == 0, (
        f"tsc --noEmit failed (exit {proc.returncode}):\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def test_use_incidents_hook_contract() -> None:
    content = (FRONTEND_SRC / "hooks" / "useIncidents.ts").read_text(encoding="utf-8")
    assert "/api/v1/incidents" in content
    assert "status" in content
    assert "severity" in content
    assert "AbortController" in content
    assert ".abort()" in content
    assert "useActionState" not in content


def test_incident_board_component_contract() -> None:
    content = (FRONTEND_SRC / "components" / "IncidentBoard.tsx").read_text(encoding="utf-8")
    assert "key={incident.id}" in content
    assert "htmlFor" in content or "aria-label" in content
    assert "PATCH" in content
    assert "/status" in content
    assert "useActionState" not in content


def test_no_explicit_any_annotations_in_frontend_src() -> None:
    offenders: list[str] = []
    any_re = re.compile(r":\s*any\b")
    for path in sorted(FRONTEND_SRC.rglob("*.ts*")):
        text = path.read_text(encoding="utf-8")
        if any_re.search(text):
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f"Found explicit ': any' annotations in: {offenders}"
