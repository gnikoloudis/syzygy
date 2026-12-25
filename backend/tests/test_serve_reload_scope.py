"""Tests for scoped uvicorn dev auto-reload configuration in app.cli."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app import cli
from app.config import ROOT_DIR


def test_cmd_serve_reload_true_scopes_dirs_and_excludes(monkeypatch) -> None:
    """When reload=True, uvicorn watches only backend/app and excludes runtime dirs."""
    captured: dict[str, Any] = {}
    init_called = False

    def fake_init_db() -> None:
        nonlocal init_called
        init_called = True

    def fake_uvicorn_run(app_target: str, **kwargs: Any) -> None:
        captured["app_target"] = app_target
        captured["kwargs"] = kwargs

    monkeypatch.setattr(cli, "init_db", fake_init_db)
    monkeypatch.setattr(cli.uvicorn, "run", fake_uvicorn_run)

    cli.cmd_serve(host="127.0.0.1", port=8765, reload=True)

    assert init_called is True
    assert captured["app_target"] == "app.main:app"
    kwargs = captured["kwargs"]
    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == 8765
    assert kwargs["reload"] is True

    expected_dir = str((ROOT_DIR / "backend" / "app").resolve())
    assert kwargs["reload_dirs"] == [expected_dir]
    assert str(ROOT_DIR.resolve()) not in kwargs["reload_dirs"]
    assert all(".harness-workspaces" not in d for d in kwargs["reload_dirs"])

    excludes = kwargs["reload_excludes"]
    for pattern in (".harness-workspaces", ".harness-data", ".harness-eval"):
        assert pattern in excludes
        assert f"{pattern}/*" in excludes


def test_cmd_serve_reload_false_omits_reload_scope_kwargs(monkeypatch) -> None:
    """When reload=False, reload_dirs and reload_excludes are not passed to uvicorn.run."""
    captured: dict[str, Any] = {}

    monkeypatch.setattr(cli, "init_db", lambda: None)
    monkeypatch.setattr(
        cli.uvicorn,
        "run",
        lambda app_target, **kwargs: captured.update({"app_target": app_target, "kwargs": kwargs}),
    )

    cli.cmd_serve(host="0.0.0.0", port=9000, reload=False)

    assert captured["app_target"] == "app.main:app"
    kwargs = captured["kwargs"]
    assert kwargs["host"] == "0.0.0.0"
    assert kwargs["port"] == 9000
    assert kwargs["reload"] is False
    assert "reload_dirs" not in kwargs
    assert "reload_excludes" not in kwargs


def test_build_uvicorn_serve_kwargs_returns_fresh_exclude_list() -> None:
    """Mutating one call's reload_excludes must not mutate DEV_RELOAD_EXCLUDES."""
    first = cli.build_uvicorn_serve_kwargs("127.0.0.1", 8765, reload=True)
    first["reload_excludes"].append("custom-temp")
    second = cli.build_uvicorn_serve_kwargs("127.0.0.1", 8765, reload=True)
    assert "custom-temp" not in second["reload_excludes"]
    assert first["reload_dirs"] == [str(Path(cli.__file__).resolve().parent)]
