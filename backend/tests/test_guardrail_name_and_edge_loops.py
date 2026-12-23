"""Tests for Guardrail Hook name/kebab-case ID derivation and TopologyEdge max_loops 1-100."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

import app.config as app_config
import app.db.storage as app_storage

from app.compilers import compile_architecture, deploy_compiled_files
from app.compilers.claude_code import ClaudeCodeAdapter
from app.db.storage import blueprint_to_yaml, yaml_to_blueprint
from app.importers import import_architecture_from_directory
from app.importers.directory_importer import _parse_routing_contract_markdown
from app.patterns.registry import apply_pattern_to_blueprint, build_blueprint_from_pattern
from app.schemas.blueprint import (
    AgentArchitecture,
    BlueprintMetadata,
    HookSpec,
    OrchestratorSpec,
    SubagentSpec,
    TopologyEdge,
    TopologySpec,
    slugify_guardrail_id,
)


def _make_minimal_bp(
    *,
    hooks: list[HookSpec] | None = None,
    edges: list[TopologyEdge] | None = None,
) -> AgentArchitecture:
    return AgentArchitecture(
        metadata=BlueprintMetadata(
            id="guardrail-loops-test",
            name="Guardrail & Edge Loops Test",
            version="1.0.0",
        ),
        orchestrator=OrchestratorSpec(id="root_orchestrator", name="Lead"),
        subagents=[
            SubagentSpec(
                id="coder",
                name="Coder",
                role="Implements changes",
                system_prompt="Write code.",
            ),
            SubagentSpec(
                id="verifier",
                name="Verifier",
                role="Verifies changes",
                system_prompt="Run tests.",
            ),
        ],
        hooks=hooks or [],
        topology=TopologySpec(
            pattern="generator-verifier-loop",
            enforcement_mode="dual",
            entry_node="root_orchestrator",
            edges=edges or [],
        ),
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Block Direct Writes", "block-direct-writes"),
        ("enforce_orchestrator_delegation", "enforce-orchestrator-delegation"),
        ("Require QA: Pass! (v2)", "require-qa-pass-v2"),
        ("HTTPSProxyGuard", "https-proxy-guard"),
        ("v2APIErrorHandler", "v2-api-error-handler"),
        ("Café Guard Naïve", "cafe-guard-naive"),
        ("  ---Multiple   Hyphens---  ", "multiple-hyphens"),
        ("foo___bar...baz", "foo-bar-baz"),
        ("", ""),
        ("   ", ""),
        ("!!! --- ***", ""),
    ],
)
def test_slugify_guardrail_id(raw: str, expected: str):
    assert slugify_guardrail_id(raw) == expected


def test_hook_spec_name_auto_derivation_and_legacy_preservation():
    # Name-only auto-derives kebab-case id
    named = HookSpec(name="Block Direct Writes!")
    assert named.name == "Block Direct Writes!"
    assert named.id == "block-direct-writes"

    # Legacy snake_case id preserved verbatim without rewriting
    legacy = HookSpec(id="enforce_orchestrator_delegation")
    assert legacy.id == "enforce_orchestrator_delegation"
    assert legacy.name == ""

    legacy_none_name = HookSpec(id="  hook_guard_2  ", name=None)  # type: ignore[arg-type]
    assert legacy_none_name.id == "hook_guard_2"
    assert legacy_none_name.name == ""

    # Explicit id + name both preserved verbatim
    explicit = HookSpec(id="custom_legacy_id", name="Human Friendly Label")
    assert explicit.id == "custom_legacy_id"
    assert explicit.name == "Human Friendly Label"

    # Both empty rejected
    with pytest.raises(ValidationError):
        HookSpec()

    with pytest.raises(ValidationError):
        HookSpec(id="   ", name="   ")

    # Empty id + symbol-only name rejected
    with pytest.raises(ValidationError):
        HookSpec(name="*** !!! ---")


def test_architecture_rejects_duplicate_hook_ids():
    with pytest.raises(ValidationError, match="Duplicate hook id 'same-guard'"):
        _make_minimal_bp(
            hooks=[
                HookSpec(name="Same Guard"),
                HookSpec(id="same-guard", name="Other Label"),
            ]
        )


def test_blueprint_to_yaml_compacts_blank_hook_name():
    bp = _make_minimal_bp(
        hooks=[
            HookSpec(id="enforce_orchestrator_delegation"),
            HookSpec(id="blank_name_hook", name="   "),
            HookSpec(name="Require Verifier Pass"),
        ]
    )
    raw_yaml = blueprint_to_yaml(bp)
    assert "enforce_orchestrator_delegation" in raw_yaml
    assert "require-verifier-pass" in raw_yaml
    assert "name: Require Verifier Pass" in raw_yaml
    # Blank/missing names omitted so legacy hooks emit zero spurious diffs
    raw_hooks = yaml.safe_load(raw_yaml)["hooks"]
    assert "name" not in raw_hooks[0]
    assert "name" not in raw_hooks[1]
    assert raw_hooks[2]["name"] == "Require Verifier Pass"

    reloaded = yaml_to_blueprint(raw_yaml)
    assert [(h.id, h.name) for h in reloaded.hooks] == [
        ("enforce_orchestrator_delegation", ""),
        ("blank_name_hook", ""),
        ("require-verifier-pass", "Require Verifier Pass"),
    ]


def test_section_6_rendering_named_legacy_and_multiline():
    bp = _make_minimal_bp(
        hooks=[
            HookSpec(
                id="block-direct-writes",
                name="Block Direct\nWrites",
                event="PreToolUse",
                matcher="Write|Edit",
                target_agent="root_orchestrator",
                action="block",
                message="Delegate to coder.",
            ),
            HookSpec(
                id="legacy_guard_1",
                event="Stop",
                matcher=".*",
                target_agent="root_orchestrator",
                action="block",
                message="Require verifier.",
            ),
            HookSpec(
                id="same-as-name",
                name="same-as-name",
                event="PostToolUse",
                matcher="Bash",
                target_agent="*",
                action="warn",
                message="Watch stdout.",
            ),
        ]
    )
    adapter = ClaudeCodeAdapter()
    md = adapter.render_routing_contract_markdown(bp)
    assert "## 6. Active Runtime Guardrail Hooks" in md
    assert (
        "- **Block Direct Writes** (`block-direct-writes`) (`PreToolUse` matching `Write|Edit` on `root_orchestrator` -> `block`): Delegate to coder."
        in md
    )
    assert (
        "- **`legacy_guard_1`** (`Stop` matching `.*` on `root_orchestrator` -> `block`): Require verifier."
        in md
    )
    assert (
        "- **`same-as-name`** (`PostToolUse` matching `Bash` on `*` -> `warn`): Watch stdout."
        in md
    )


def test_section_6_parser_handles_legacy_named_and_special_characters():
    md = "\n".join(
        [
            "# Architecture Blueprint: Parser Test",
            "",
            "## 6. Active Runtime Guardrail Hooks",
            "- **`enforce_orchestrator_delegation`** (`PreToolUse` matching `Write|Edit` on `root_orchestrator` -> `block`): Legacy msg.",
            "- **Block Direct Writes** (`block-direct-writes`) (`PreToolUse` matching `Write` on `root_orchestrator` -> `block`): Named msg.",
            "- **Check `foo` *bar* ** (baz)** (`check-foo-bar-baz`) (`PostToolUse` matching `Bash|Read` on `*` -> `warn`): Special chars.",
            "- **`my-id`** (`my-id`) (`Stop` matching `.*` on `coder` -> `block`): Backtick name equals id.",
            "- **Unknown Event** (`unknown-event`) (`WeirdEvent` matching `.*` on `*` -> `WeirdAction`): Fallback test.",
            "",
        ]
    )
    parsed = _parse_routing_contract_markdown(md, "claude_code")
    hooks: list[HookSpec] = parsed["hooks"]
    assert [(h.id, h.name, h.event, h.action, h.message) for h in hooks] == [
        ("enforce_orchestrator_delegation", "", "PreToolUse", "block", "Legacy msg."),
        ("block-direct-writes", "Block Direct Writes", "PreToolUse", "block", "Named msg."),
        ("check-foo-bar-baz", "Check `foo` *bar* ** (baz)", "PostToolUse", "warn", "Special chars."),
        ("my-id", "`my-id`", "Stop", "block", "Backtick name equals id."),
        ("unknown-event", "Unknown Event", "PreToolUse", "block", "Fallback test."),
    ]


def test_topology_edge_max_loops_range_and_parser():
    for valid_val in (1, 4, 20, 25, 100):
        edge = TopologyEdge(id=f"e_{valid_val}", source="coder", target="verifier", max_loops=valid_val)
        assert edge.max_loops == valid_val

    for invalid_val in (0, -1, 101):
        with pytest.raises(ValidationError):
            TopologyEdge(id="bad", source="coder", target="verifier", max_loops=invalid_val)

    md = "\n".join(
        [
            "# Architecture Blueprint: Edge Loop Parser",
            "",
            "## 4. Mandatory Workflow Topology (`generator-verifier-loop` — Enforcement: `dual`)",
            "1. **`coder` -> `verifier`** [REQUIRED] — *Trigger*: Exact 42 (Max loops: `42`)",
            "2. **`verifier` -> `coder`** [CONDITIONAL] [loopback] — *Trigger*: Clamped high (Max loops: `150`)",
            "3. **`root_orchestrator` -> `coder`** [REQUIRED] — *Trigger*: Clamped low (Max loops: `0`)",
            "",
        ]
    )
    parsed = _parse_routing_contract_markdown(md, "claude_code")
    assert [e.max_loops for e in parsed["edges"]] == [42, 100, 1]


def test_topology_config_fast_path_roundtrip_preserves_hook_name_and_max_loops_100(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    bp_dir = tmp_path / "isolated_blueprints"
    bp_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(app_config, "BLUEPRINTS_DIR", bp_dir)
    monkeypatch.setattr(app_storage, "BLUEPRINTS_DIR", bp_dir)

    bp = _make_minimal_bp(
        hooks=[
            HookSpec(
                id="enforce_orchestrator_delegation",
                event="PreToolUse",
                matcher="Write|Edit",
                target_agent="root_orchestrator",
                action="block",
                message="Legacy hook.",
            ),
            HookSpec(
                name="Require QA Approval",
                event="Stop",
                matcher=".*",
                target_agent="root_orchestrator",
                action="block",
                message="Named hook.",
            ),
        ],
        edges=[
            TopologyEdge(
                id="e1",
                source="root_orchestrator",
                target="coder",
                condition="Start",
                order=1,
                required=True,
                max_loops=1,
            ),
            TopologyEdge(
                id="e2",
                source="verifier",
                target="coder",
                condition="Retry loop",
                order=2,
                required=False,
                edge_type="loopback",
                max_loops=100,
            ),
        ],
    )

    compiled = compile_architecture(bp, "claude_code")
    out_dir = tmp_path / "compiled_ws"
    deploy_compiled_files(compiled, out_dir)

    tc_path = out_dir / ".harness-eval" / "topology_config.json"
    tc = json.loads(tc_path.read_text(encoding="utf-8"))
    assert tc["hooks"][1]["name"] == "Require QA Approval"
    assert tc["hooks"][1]["id"] == "require-qa-approval"

    imported = import_architecture_from_directory(str(out_dir), save=False)
    assert imported.blueprint is not None
    hook_map = {h.id: h for h in imported.blueprint.hooks}
    assert hook_map["enforce_orchestrator_delegation"].name == ""
    assert hook_map["require-qa-approval"].name == "Require QA Approval"

    loop_edges = [e for e in imported.blueprint.topology.edges if e.source == "verifier" and e.target == "coder"]
    assert len(loop_edges) == 1
    assert loop_edges[0].max_loops == 100


@pytest.mark.parametrize("handoffs", [50, 100])
def test_swarm_p2p_build_preserves_max_peer_handoffs_up_to_100(handoffs: int):
    bp = build_blueprint_from_pattern(
        "swarm-p2p",
        pattern_config_overrides={"max_peer_handoffs": handoffs},
    )
    workflow_edges = bp.workflow_handoff_edges()
    assert len(workflow_edges) == 4
    assert all(edge.max_loops == handoffs for edge in workflow_edges)


def test_swarm_p2p_rewire_preserves_max_peer_handoffs_up_to_100():
    base_bp = _make_minimal_bp()
    rewired = apply_pattern_to_blueprint(
        base_bp,
        "swarm-p2p",
        mode="rewire_topology",
        pattern_config_overrides={"max_peer_handoffs": 75},
    )
    workflow_edges = rewired.workflow_handoff_edges()
    # Includes forward peer, return peer, and shared blackboard sync edges.
    assert len(workflow_edges) >= 3
    assert any(edge.condition == "Shared Blackboard Sync" for edge in workflow_edges)
    assert all(edge.max_loops == 75 for edge in workflow_edges)

