"""Canonical & Legacy Agentic Architecture Pattern Registry and Scaffolding Engine."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Literal, Optional

from pydantic import Field

from app.schemas.blueprint import (
    AgentArchitecture,
    AgentPermissions,
    BlueprintMetadata,
    CANONICAL_TOPOLOGY_PATTERNS,
    ExecutionBudgets,
    HarnessType,
    HookSpec,
    NodePosition,
    OrchestratorSpec,
    PatternConfig,
    RoleSpec,
    SubagentSpec,
    TopologyEdge,
    TopologyPattern,
    TopologySpec,
    VisualLayout,
    validate_safe_slug_id,
)
from app.utils.unicode import SanitizedBaseModel


class PatternDefinition(SanitizedBaseModel):
    """Metadata, trade-off profile, diagram, and default configuration for an agentic pattern."""

    id: TopologyPattern
    name: str
    category: Literal["canonical", "legacy"]
    tagline: str
    summary: str
    control_topology: str
    communication_mechanism: str
    core_strength: str
    key_tradeoff: str
    mermaid_diagram: str
    capability_pills: List[str] = Field(default_factory=list)
    default_pattern_config: PatternConfig = Field(default_factory=PatternConfig)


_PATTERN_DEFINITIONS: List[PatternDefinition] = [
    PatternDefinition(
        id="orchestrator-workers",
        name="Orchestrator–Workers (Hierarchical)",
        category="canonical",
        tagline="Centralised top-down dispatch and task-ledger aggregation across parallel workers.",
        summary=(
            "A Lead Orchestrator partitions the incoming objective into independent sub-tasks, "
            "dispatches them in parallel to specialized workers, and synthesizes results via a shared task ledger."
        ),
        control_topology="Centralised Top-Down",
        communication_mechanism="Vertical dispatch & aggregation (task ledger / MCP / A2A)",
        core_strength="Central state and deterministic milestone tracking",
        key_tradeoff="Orchestrator represents a single point of failure and bottleneck",
        mermaid_diagram=(
            "flowchart TD\n"
            "    Orch[Lead Orchestrator] -->|Sub-task 1| W1[Worker A]\n"
            "    Orch -->|Sub-task 2| W2[Worker B]\n"
            "    Orch -->|Sub-task 3| W3[Worker C]\n"
            "    W1 -.->|Result| Orch\n"
            "    W2 -.->|Result| Orch\n"
            "    W3 -.->|Result| Orch"
        ),
        capability_pills=["Parallel Fan-Out", "Task Ledger", "Synthesized Merge"],
        default_pattern_config=PatternConfig(
            parallel_dispatch=True,
            aggregation_strategy="synthesized_merge",
            return_channel="task_ledger",
        ),
    ),
    PatternDefinition(
        id="gated-verification",
        name="Gated / Continuous Verification",
        category="canonical",
        tagline="Conditional validation loop with objective threshold gating and hard iteration cap.",
        summary=(
            "A Generator produces a draft artifact evaluated at a Decision Gate combining deterministic "
            "checks and analysis. Passing artifacts advance; failures loop back up to the iteration cap "
            "before escalating to human review."
        ),
        control_topology="Conditional Loop",
        communication_mechanism="Objective scoring formulas (rule + LLM + trend)",
        core_strength="Halts code degradation and blocks regressions",
        key_tradeoff="Latency overhead; requires careful metric calibration",
        mermaid_diagram=(
            "flowchart LR\n"
            "    Gen[Generator Agent] --> Code[Draft Artifact]\n"
            "    Code --> Gate{Decision Gate<br/>Score >= 0.70?}\n"
            "    Gate -->|Pass| Next[Deploy / Next Phase]\n"
            "    Gate -->|\"Remediate (Iter <= 5)\"| Gen\n"
            "    Gate -->|\"Fail / Escalate\"| Human[Human Review]"
        ),
        capability_pills=["Score >= 0.70 Gate", "Max 5 Loops", "Human Escalation"],
        default_pattern_config=PatternConfig(
            score_threshold=0.70,
            max_iterations=5,
            escalation_target="human_review",
            deterministic_checks=["lint", "sast", "unit_tests"],
            verification_commands=[],
            run_deterministic_gate=False,
        ),
    ),
    PatternDefinition(
        id="planner-worker",
        name="Planner–Worker (Context-Bounded)",
        category="canonical",
        tagline="Two-phase hierarchical decomposition into isolated AND/OR/LEAF search subtrees.",
        summary=(
            "A read-only Planner partitions high-level root objectives across context-isolated workers. "
            "Each worker explores a bounded AND/OR/LEAF tree before a Tree Synthesizer merges findings."
        ),
        control_topology="Two-phase Hierarchy",
        communication_mechanism="Partitioned root objectives to parallel isolated workers",
        core_strength="Deep search without context saturation",
        key_tradeoff="Additional coordination cost for simple tasks",
        mermaid_diagram=(
            "flowchart TD\n"
            "    Planner[Planner Agent] -->|Root Goal 1| W1[Worker A: Auth Paths]\n"
            "    Planner -->|Root Goal 2| W2[Worker B: Data Exfil]\n"
            "    W1 --> T1[Hierarchical Tree 1<br/>AND / OR / LEAF]\n"
            "    W2 --> T2[Hierarchical Tree 2<br/>AND / OR / LEAF]"
        ),
        capability_pills=["AND / OR / LEAF Trees", "Context Isolation", "Depth Cap"],
        default_pattern_config=PatternConfig(
            context_bounded_trees=True,
            tree_node_types=["AND", "OR", "LEAF"],
            max_tree_depth=3,
            isolated_worker_context=True,
        ),
    ),
    PatternDefinition(
        id="artifact-only-pipeline",
        name="Artifact-Only Staged Pipeline",
        category="canonical",
        tagline="Role-bounded sequential stages exchanging strict compact schemas with zero shared chat history.",
        summary=(
            "Stages (Planner -> Security Advisor -> Code Generator -> Reviewer) exchange only explicit "
            "structured schemas without propagating dialogue history, cutting token bloat and eliminating role drift."
        ),
        control_topology="Staged Sequential",
        communication_mechanism="Structured schemas (WHAT/WHY/HOW) — no shared chat history",
        core_strength="~84% token savings; preserves role boundaries",
        key_tradeoff="Inflexible schemas; less room for open-ended conversation",
        mermaid_diagram=(
            "flowchart LR\n"
            "    P[Planner] -->|Functional Plan Schema| SA[Security Advisor]\n"
            "    SA -->|Actionable Guidelines| CG[Code Generator]\n"
            "    CG -->|Candidate Code Diff| R[Reviewer]\n"
            "    R -->|Audit Report| Done([Final Output])"
        ),
        capability_pills=["Strict Schemas", "No Shared History", "~84% Token Savings"],
        default_pattern_config=PatternConfig(
            strict_schema_handoff=True,
            no_shared_history=True,
            artifact_schemas={
                "planner": "WHAT/WHY/HOW Functional Plan Schema",
                "security_advisor": "Actionable Security Guidelines",
                "code_generator": "Candidate Code Diff",
                "reviewer": "Structured Audit Report",
            },
        ),
    ),
    PatternDefinition(
        id="swarm-p2p",
        name="Swarm / Decentralized (Peer-to-Peer)",
        category="canonical",
        tagline="Decentralized peer handoffs and shared pub/sub blackboard without a master bottleneck.",
        summary=(
            "Autonomous peers coordinate dynamically through bidirectional direct handoffs and a shared "
            "workspace blackboard, protected by a runtime deadlock and handoff cap guard."
        ),
        control_topology="Decentralised",
        communication_mechanism="Direct control handoffs & pub/sub blackboard",
        core_strength="Adapts dynamically to open-ended, fluid tasks",
        key_tradeoff="Susceptible to runaway loops, deadlocks, and drifting",
        mermaid_diagram=(
            "flowchart LR\n"
            "    A1[Peer Agent 1] <-->|Direct Handoff| A2[Peer Agent 2]\n"
            "    A2 <-->|Direct Handoff| A3[Peer Agent 3]\n"
            "    A3 <-->|Shared Blackboard| A1"
        ),
        capability_pills=["Decentralized P2P", "Shared Blackboard", "Deadlock Guard"],
        default_pattern_config=PatternConfig(
            decentralized_entry=True,
            blackboard_enabled=True,
            blackboard_path=".harness-eval/blackboard.md",
            max_peer_handoffs=8,
            deadlock_guard=True,
        ),
    ),
    PatternDefinition(
        id="debate-consensus",
        name="Debate / Multi-Agent Consensus",
        category="canonical",
        tagline="Adversarial proposer/critic deliberation adjudicated by a Consensus Judge.",
        summary=(
            "A Red Team Proposer and Blue Team Critic challenge hypotheses across structured debate rounds "
            "before submitting transcripts to a Consensus Judge, filtering false alarms and subtle edge cases."
        ),
        control_topology="Competitive / Deliberative",
        communication_mechanism="Multi-turn debate rounds and consensus scoring",
        core_strength="Drastically filters false alarms and hallucinations",
        key_tradeoff="Multiplies inference cost and execution latency per task",
        mermaid_diagram=(
            "flowchart TD\n"
            "    Gen[Generator / Red Team] -->|Proposes Exploit/Hypothesis| Arena((Debate Arena))\n"
            "    Crit[Critic / Blue Team] -->|Challenges & Flags Flaws| Arena\n"
            "    Arena --> Judge{Consensus Judge}\n"
            "    Judge -->|Agreed Verdict| Result([Final Classification])\n"
            "    Judge -.->|Unresolved Disagreement| Arena"
        ),
        capability_pills=["Adversarial Challenge", "Consensus Judge", "Max 3 Rounds"],
        default_pattern_config=PatternConfig(
            max_debate_rounds=3,
            consensus_rule="judge_verdict",
            require_adversarial_challenge=True,
        ),
    ),
    PatternDefinition(
        id="neuro-symbolic",
        name="Hybrid Neuro-Symbolic (LLM + Harness)",
        category="canonical",
        tagline="Tightly coupled LLM synthesis and deterministic compiler/test/SAST repair loop.",
        summary=(
            "An LLM Brain synthesizes code or policies and executes them against a Deterministic Harness "
            "(compiler, pytest, SAST, OPA), feeding exit codes, stderr, and AST diffs back until passing."
        ),
        control_topology="Tool-Execution Loop",
        communication_mechanism="Standard I/O, exit codes, AST diffs, and stack traces",
        core_strength="Guarantees syntax validity and grounded correctness",
        key_tradeoff="Completely dependent on external tool harnesses and compilers",
        mermaid_diagram=(
            "flowchart LR\n"
            "    LLM[LLM Brain<br/>Planner & Reasoner] -->|Synthesizes Code / Policy| Tool[Deterministic Harness<br/>Compiler / SAST / OPA]\n"
            "    Tool -->|Execution Logs / AST / Diffs| LLM\n"
            "    Tool -->|Verified Passing Run| Out([Verified Artifact])"
        ),
        capability_pills=["Deterministic Gate", "Exit/Stderr Signals", "Repair Cycles"],
        default_pattern_config=PatternConfig(
            max_repair_cycles=5,
            signal_types=["exit_code", "stderr", "ast_diff", "sast_report"],
            verification_commands=["pytest -q"],
            run_deterministic_gate=True,
        ),
    ),
    # Legacy patterns metadata
    PatternDefinition(
        id="solo",
        name="Solo Generalist (Baseline)",
        category="legacy",
        tagline="Single-agent baseline performing planning, coding, and testing in one context.",
        summary="A single agent handles the entire workflow without subagent delegation.",
        control_topology="Single Context",
        communication_mechanism="Direct tool invocations inside one session",
        core_strength="Zero orchestration overhead for trivial tasks",
        key_tradeoff="No independent verifier; context saturation on larger changes",
        mermaid_diagram="flowchart LR\n    Solo[Solo Agent] --> Out([Task Output])",
        capability_pills=["Single Agent", "Baseline"],
    ),
    PatternDefinition(
        id="sequential-pipeline",
        name="Sequential Pipeline (Classic)",
        category="legacy",
        tagline="Linear multi-stage handoff chain without cyclic retry edges.",
        summary="Agents execute strictly one after another from orchestrator through final stage.",
        control_topology="Linear Sequential",
        communication_mechanism="Ordered subagent handoffs",
        core_strength="Simple deterministic stage ordering",
        key_tradeoff="No built-in remediation loopback on validation failure",
        mermaid_diagram="flowchart LR\n    Orch[Orchestrator] --> S1[Stage 1] --> S2[Stage 2]",
        capability_pills=["Linear Stages", "Sequential"],
    ),
    PatternDefinition(
        id="generator-verifier-loop",
        name="Generator–Verifier Loop (Actor-Critic)",
        category="legacy",
        tagline="Classic planner -> coder -> verifier actor-critic feedback loop.",
        summary="Separates planning, implementation, and verification with bounded critic retries.",
        control_topology="Actor-Critic Loop",
        communication_mechanism="Ordered delegation + critic loopback",
        core_strength="Balanced quality and simplicity for coding workflows",
        key_tradeoff="Coarse threshold gating compared to Gated Verification",
        mermaid_diagram="flowchart LR\n    Orch[Orchestrator] --> Plan[Planner] --> Code[Coder] --> Ver[Verifier]\n    Ver -.-> Code",
        capability_pills=["Actor-Critic", "Bounded Retry"],
    ),
    PatternDefinition(
        id="parallel-swarm",
        name="Parallel Swarm (Classic)",
        category="legacy",
        tagline="Fan-out from orchestrator to parallel specialist subagents.",
        summary="Orchestrator fans out tasks to parallel domain specialists.",
        control_topology="Centralised Fan-Out",
        communication_mechanism="Parallel subagent invocations",
        core_strength="High concurrency across independent workstreams",
        key_tradeoff="Requires orchestrator synthesis",
        mermaid_diagram="flowchart TD\n    Orch[Orchestrator] --> A[Specialist A]\n    Orch --> B[Specialist B]",
        capability_pills=["Parallel Fan-Out"],
    ),
    PatternDefinition(
        id="router-dispatcher",
        name="Router Dispatcher (Classic)",
        category="legacy",
        tagline="Conditional intent router selecting specialized downstream handlers.",
        summary="Routes incoming requests to the matching specialist agent.",
        control_topology="Hub-and-Spoke Router",
        communication_mechanism="Conditional dispatch edges",
        core_strength="Clean separation across heterogeneous domains",
        key_tradeoff="Router misclassifications misdirect downstream work",
        mermaid_diagram="flowchart TD\n    R[Router] -->|Route A| A[Handler A]\n    R -->|Route B| B[Handler B]",
        capability_pills=["Intent Routing"],
    ),
    PatternDefinition(
        id="hierarchical-custom",
        name="Hierarchical Custom (Classic)",
        category="legacy",
        tagline="Custom multi-tier delegation topology.",
        summary="Flexible hierarchical topology tailored manually on the canvas.",
        control_topology="Custom Hierarchy",
        communication_mechanism="Custom directed handoff graph",
        core_strength="Full manual topology control",
        key_tradeoff="Requires explicit edge and hook configuration",
        mermaid_diagram="flowchart TD\n    Root[Root] --> Tier1[Tier 1] --> Tier2[Tier 2]",
        capability_pills=["Custom Graph"],
    ),
]

_PATTERN_BY_ID: Dict[str, PatternDefinition] = {p.id: p for p in _PATTERN_DEFINITIONS}


def get_pattern_definition(pattern_id: str) -> PatternDefinition:
    """Return PatternDefinition for `pattern_id`, raising ValueError if unknown."""
    key = (pattern_id or "").strip()
    if key not in _PATTERN_BY_ID:
        raise ValueError(f"Unknown topology pattern {pattern_id!r}.")
    return _PATTERN_BY_ID[key]


def list_pattern_definitions(include_legacy: bool = False) -> List[PatternDefinition]:
    """Return canonical pattern definitions (plus legacy patterns when `include_legacy=True`)."""
    if include_legacy:
        return [p.model_copy(deep=True) for p in _PATTERN_DEFINITIONS]
    return [p.model_copy(deep=True) for p in _PATTERN_DEFINITIONS if p.category == "canonical"]


def _merge_pattern_config(
    base_cfg: PatternConfig,
    overrides: Optional[Dict[str, Any]],
) -> PatternConfig:
    if not overrides:
        return base_cfg.model_copy(deep=True)
    merged = {**base_cfg.model_dump(mode="python"), **overrides}
    return PatternConfig.model_validate(merged)


def _delegation_guard_hook(orch_id: str) -> HookSpec:
    return HookSpec(
        id="enforce_orchestrator_delegation",
        event="PreToolUse",
        matcher="Write|Edit|MultiEdit",
        target_agent=orch_id,
        action="block",
        message=f"Topology violation: `{orch_id}` must delegate file modifications to authorized subagents.",
    )


def build_blueprint_from_pattern(
    pattern_id: str,
    blueprint_id: Optional[str] = None,
    name: Optional[str] = None,
    description: Optional[str] = None,
    target_harness: HarnessType = "antigravity",
    pattern_config_overrides: Optional[Dict[str, Any]] = None,
    version: str = "1.0.0",
) -> AgentArchitecture:
    """Scaffold a complete, ready-to-compile AgentArchitecture for any canonical or legacy pattern."""
    pdef = get_pattern_definition(pattern_id)
    raw_id = blueprint_id.strip() if isinstance(blueprint_id, str) and blueprint_id.strip() else f"{pdef.id}-system"
    clean_id = validate_safe_slug_id(raw_id, kind="blueprint")
    display_name = (name or "").strip() or pdef.name
    display_desc = (description or "").strip() or pdef.summary
    cfg = _merge_pattern_config(pdef.default_pattern_config, pattern_config_overrides)

    roles: List[RoleSpec] = []
    subagents: List[SubagentSpec] = []
    hooks: List[HookSpec] = []
    edges: List[TopologyEdge] = []
    layout_nodes: Dict[str, NodePosition] = {}

    if pdef.id == "orchestrator-workers":
        orchestrator = OrchestratorSpec(
            id="lead_orchestrator",
            name="Lead Orchestrator",
            role="Centralised top-down dispatcher and task-ledger aggregator",
            model="default",
            system_prompt=(
                "You are the Lead Orchestrator in an Orchestrator-Workers architecture.\n"
                "Decompose the task into parallel sub-tasks, dispatch them across `worker_a`, `worker_b`, "
                "and `worker_c`, collect their structured returns in the task ledger, and synthesize the final output."
            ),
            tools=["read", "grep", "glob", "subagent"],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
            budgets=ExecutionBudgets(max_turns=45, max_cost_usd=3.0, timeout_seconds=600),
        )
        subagents = [
            SubagentSpec(
                id="worker_a",
                name="Worker A",
                role_id="worker_specialist",
                role="Executes Sub-task 1 (discovery, contracts, and API surfaces) and reports back to Lead Orchestrator",
                model="coding",
                system_prompt="Execute Sub-task 1 independently and report structured results back to the task ledger.",
                tools=["read", "write", "edit", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="worker_b",
                name="Worker B",
                role_id="worker_specialist",
                role="Executes Sub-task 2 (core module implementation and data flow) and reports back to Lead Orchestrator",
                model="coding",
                system_prompt="Execute Sub-task 2 independently and report structured results back to the task ledger.",
                tools=["read", "write", "edit", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="worker_c",
                name="Worker C",
                role_id="verification_worker",
                role="Executes Sub-task 3 (integration tests and verification checks) and reports back to Lead Orchestrator",
                model="fast",
                system_prompt="Execute Sub-task 3, run verification commands, and report pass/fail evidence to the task ledger.",
                tools=["read", "write", "edit", "grep", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=15,
            ),
        ]
        roles = [
            RoleSpec(
                id="worker_specialist",
                name="Parallel Worker Specialist",
                description="Executes partitioned sub-tasks and reports structured results to the task ledger.",
                instructions="Work strictly on your assigned sub-task and return concise ledger findings.",
            ),
            RoleSpec(
                id="verification_worker",
                name="Verification Worker",
                description="Runs tests and validation checks for parallel worker outputs.",
                instructions="Validate outputs with deterministic tests and report exact status.",
            ),
        ]
        hooks = [_delegation_guard_hook("lead_orchestrator")]
        edges = [
            TopologyEdge(id="e_orch_w1", source="lead_orchestrator", target="worker_a", condition="Sub-task 1 (Parallel Dispatch)", order=1, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_orch_w2", source="lead_orchestrator", target="worker_b", condition="Sub-task 2 (Parallel Dispatch)", order=2, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_orch_w3", source="lead_orchestrator", target="worker_c", condition="Sub-task 3 (Parallel Dispatch)", order=3, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_w1_orch", source="worker_a", target="lead_orchestrator", condition="Result -> Task Ledger", order=4, required=False, max_loops=1, edge_type="return"),
            TopologyEdge(id="e_w2_orch", source="worker_b", target="lead_orchestrator", condition="Result -> Task Ledger", order=5, required=False, max_loops=1, edge_type="return"),
            TopologyEdge(id="e_w3_orch", source="worker_c", target="lead_orchestrator", condition="Result -> Task Ledger", order=6, required=False, max_loops=1, edge_type="return"),
        ]
        layout_nodes = {
            "lead_orchestrator": NodePosition(x=360, y=40),
            "worker_a": NodePosition(x=60, y=270),
            "worker_b": NodePosition(x=360, y=270),
            "worker_c": NodePosition(x=660, y=270),
            "enforce_orchestrator_delegation": NodePosition(x=740, y=40),
        }

    elif pdef.id == "gated-verification":
        orchestrator = OrchestratorSpec(
            id="gate_coordinator",
            name="Gate Coordinator",
            role="Coordinates draft generation, objective gate evaluation, bounded remediation, and escalation",
            model="default",
            system_prompt=(
                "You coordinate a Gated / Continuous Verification loop.\n"
                "Invoke `generator_agent` to produce a draft artifact, pass it to `decision_gate`, "
                "advance to `deployment_phase` when score >= threshold, remediate up to max_iterations, "
                "or escalate if the cap is reached."
            ),
            tools=["read", "grep", "glob", "subagent"],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
            budgets=ExecutionBudgets(max_turns=50, max_cost_usd=3.0, timeout_seconds=600),
        )
        subagents = [
            SubagentSpec(
                id="generator_agent",
                name="Generator Agent",
                role="Authors candidate code/artifact drafts and applies targeted remediations on gate feedback",
                model="coding",
                system_prompt="Produce clean draft artifacts and remediate any failed deterministic or rubric criteria.",
                tools=["read", "write", "edit", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=True, allow_network=False),
                max_turns=25,
            ),
            SubagentSpec(
                id="decision_gate",
                name="Decision Gate",
                role="Evaluates draft artifacts against objective thresholds, tests, and regression checks",
                model="fast",
                system_prompt=(
                    "Evaluate the draft artifact objectively against deterministic checks and quality threshold. "
                    "Emit PASS when threshold is satisfied, REMEDIATE when iterations remain, or ESCALATE."
                ),
                tools=["read", "grep", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=False, allow_network=False),
                max_turns=15,
            ),
            SubagentSpec(
                id="deployment_phase",
                name="Deployment / Next Phase",
                role="Finalizes verified artifacts for release or downstream handoff once Decision Gate passes",
                model="default",
                system_prompt="Finalize and package the gate-approved artifact after all checks pass.",
                tools=["read", "write", "edit", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=12,
            ),
        ]
        hooks = [_delegation_guard_hook("gate_coordinator")]
        edges = [
            TopologyEdge(id="e_coord_gen", source="gate_coordinator", target="generator_agent", condition="Dispatch Generation Task", order=1, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_gen_gate", source="generator_agent", target="decision_gate", condition="Submit Draft Artifact", order=2, required=True, max_loops=cfg.max_iterations, edge_type="artifact", artifact_schema="Draft Artifact"),
            TopologyEdge(id="e_gate_pass", source="decision_gate", target="deployment_phase", condition=f"Pass (Score >= {cfg.score_threshold:.2f})", order=3, required=True, max_loops=1, edge_type="gate_pass"),
            TopologyEdge(id="e_gate_remediate", source="decision_gate", target="generator_agent", condition=f"Remediate (Iter <= {cfg.max_iterations})", order=4, required=False, max_loops=cfg.max_iterations, edge_type="loopback"),
            TopologyEdge(id="e_gate_escalate", source="decision_gate", target="gate_coordinator", condition=f"Fail / Escalate -> {cfg.escalation_target}", order=5, required=False, max_loops=1, edge_type="gate_escalate"),
        ]
        layout_nodes = {
            "gate_coordinator": NodePosition(x=360, y=40),
            "generator_agent": NodePosition(x=60, y=270),
            "decision_gate": NodePosition(x=380, y=270),
            "deployment_phase": NodePosition(x=700, y=270),
            "enforce_orchestrator_delegation": NodePosition(x=740, y=40),
        }

    elif pdef.id == "planner-worker":
        orchestrator = OrchestratorSpec(
            id="planner_agent",
            name="Planner Agent",
            role="Two-phase hierarchical planner partitioning root goals into isolated AND/OR/LEAF worker trees",
            model="reasoning",
            system_prompt=(
                "You are the read-only Planner Agent.\n"
                "Decompose the top-level problem into non-overlapping root objectives, dispatch them to "
                "`worker_branch_a` and `worker_branch_b` with isolated contexts, and aggregate via `tree_synthesizer`."
            ),
            tools=["read", "grep", "glob", "subagent"],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
            budgets=ExecutionBudgets(max_turns=45, max_cost_usd=3.0, timeout_seconds=600),
        )
        subagents = [
            SubagentSpec(
                id="worker_branch_a",
                name="Worker A (Branch 1)",
                role="Explores and solves Root Goal 1 via a context-bounded AND/OR/LEAF tree",
                model="coding",
                system_prompt="Expand Root Goal 1 as a bounded AND/OR/LEAF search tree in isolated context.",
                tools=["read", "write", "edit", "grep", "glob", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="worker_branch_b",
                name="Worker B (Branch 2)",
                role="Explores and solves Root Goal 2 via a context-bounded AND/OR/LEAF tree",
                model="coding",
                system_prompt="Expand Root Goal 2 as a bounded AND/OR/LEAF search tree in isolated context.",
                tools=["read", "write", "edit", "grep", "glob", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="tree_synthesizer",
                name="Tree Synthesizer",
                role="Merges branch AND/OR/LEAF tree results and validates final integration",
                model="reasoning",
                system_prompt="Synthesize both worker subtrees into a unified, verified deliverable.",
                tools=["read", "write", "edit", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=15,
            ),
        ]
        hooks = [_delegation_guard_hook("planner_agent")]
        edges = [
            TopologyEdge(id="e_plan_wa", source="planner_agent", target="worker_branch_a", condition="Root Goal 1 (Bounded Subtree)", order=1, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_plan_wb", source="planner_agent", target="worker_branch_b", condition="Root Goal 2 (Bounded Subtree)", order=2, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_wa_synth", source="worker_branch_a", target="tree_synthesizer", condition="Hierarchical Tree 1 (AND / OR / LEAF)", order=3, required=True, max_loops=1, edge_type="return"),
            TopologyEdge(id="e_wb_synth", source="worker_branch_b", target="tree_synthesizer", condition="Hierarchical Tree 2 (AND / OR / LEAF)", order=4, required=True, max_loops=1, edge_type="return"),
        ]
        layout_nodes = {
            "planner_agent": NodePosition(x=360, y=40),
            "worker_branch_a": NodePosition(x=160, y=240),
            "worker_branch_b": NodePosition(x=560, y=240),
            "tree_synthesizer": NodePosition(x=360, y=450),
            "enforce_orchestrator_delegation": NodePosition(x=740, y=40),
        }

    elif pdef.id == "artifact-only-pipeline":
        orchestrator = OrchestratorSpec(
            id="pipeline_controller",
            name="Pipeline Controller",
            role="Enforces strict schema-only handoffs across role-bounded stages with zero shared chat history",
            model="default",
            system_prompt=(
                "You are the Pipeline Controller for an Artifact-Only Staged Pipeline.\n"
                "Pass only compact, schema-conforming artifacts between stages — never forward raw chat history."
            ),
            tools=["read", "grep", "glob", "subagent"],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
            budgets=ExecutionBudgets(max_turns=40, max_cost_usd=2.5, timeout_seconds=600),
        )
        subagents = [
            SubagentSpec(
                id="planner",
                name="Planner",
                role="Produces compact WHAT/WHY/HOW Functional Plan Schema without reading downstream history",
                model="reasoning",
                system_prompt="Produce a compact WHAT/WHY/HOW Functional Plan Schema.",
                tools=["read", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
                max_turns=12,
            ),
            SubagentSpec(
                id="security_advisor",
                name="Security Advisor",
                role="Translates Functional Plan Schema into Actionable Security Guidelines",
                model="reasoning",
                system_prompt="Consume the Functional Plan Schema and output Actionable Security Guidelines.",
                tools=["read", "grep"],
                permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
                max_turns=12,
            ),
            SubagentSpec(
                id="code_generator",
                name="Code Generator",
                role="Produces Candidate Code Diff from Functional Plan and Security Guidelines",
                model="coding",
                system_prompt="Consume Actionable Security Guidelines and generate a minimal Candidate Code Diff.",
                tools=["read", "write", "edit", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="reviewer",
                name="Reviewer",
                role="Audits Candidate Code Diff and emits Structured Audit Report",
                model="fast",
                system_prompt="Verify the Candidate Code Diff via tests and emit a Structured Audit Report.",
                tools=["read", "grep", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=False, allow_network=False),
                max_turns=12,
            ),
        ]
        hooks = [_delegation_guard_hook("pipeline_controller")]
        edges = [
            TopologyEdge(id="e_ctrl_plan", source="pipeline_controller", target="planner", condition="Stage 1: Functional Plan", order=1, required=True, max_loops=1, edge_type="artifact", artifact_schema="WHAT/WHY/HOW Functional Plan Schema"),
            TopologyEdge(id="e_plan_sec", source="planner", target="security_advisor", condition="Stage 2: Security Guidelines", order=2, required=True, max_loops=1, edge_type="artifact", artifact_schema="Actionable Security Guidelines"),
            TopologyEdge(id="e_sec_gen", source="security_advisor", target="code_generator", condition="Stage 3: Candidate Diff", order=3, required=True, max_loops=1, edge_type="artifact", artifact_schema="Candidate Code Diff"),
            TopologyEdge(id="e_gen_rev", source="code_generator", target="reviewer", condition="Stage 4: Audit Report", order=4, required=True, max_loops=1, edge_type="artifact", artifact_schema="Structured Audit Report"),
        ]
        layout_nodes = {
            "pipeline_controller": NodePosition(x=380, y=40),
            "planner": NodePosition(x=40, y=260),
            "security_advisor": NodePosition(x=280, y=260),
            "code_generator": NodePosition(x=520, y=260),
            "reviewer": NodePosition(x=760, y=260),
            "enforce_orchestrator_delegation": NodePosition(x=760, y=40),
        }

    elif pdef.id == "swarm-p2p":
        orchestrator = OrchestratorSpec(
            id="peer_1",
            name="Peer Agent 1 (Entry Peer)",
            role="Decentralized entry peer collaborating via direct peer handoffs and shared blackboard",
            model="default",
            system_prompt=(
                "You are Peer Agent 1 (Entry Peer) in a decentralized P2P Swarm.\n"
                "Coordinate dynamically with `peer_2` and `peer_3` via direct handoffs and record shared state "
                f"in `{cfg.blackboard_path}`. Avoid redundant ping-pong loops."
            ),
            tools=["read", "write", "edit", "grep", "glob", "bash", "subagent"],
            permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
            budgets=ExecutionBudgets(max_turns=45, max_cost_usd=3.0, timeout_seconds=600),
        )
        subagents = [
            SubagentSpec(
                id="peer_2",
                name="Peer Agent 2",
                role="Autonomous peer handling implementation, exploration, and blackboard updates",
                model="coding",
                system_prompt="Collaborate directly with peer_1 and peer_3 and update the shared blackboard.",
                tools=["read", "write", "edit", "grep", "glob", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="peer_3",
                name="Peer Agent 3",
                role="Autonomous peer handling verification, synthesis, and blackboard publication",
                model="fast",
                system_prompt="Verify peer contributions, publish findings to the shared blackboard, and finalize checks.",
                tools=["read", "write", "edit", "grep", "glob", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=20,
            ),
        ]
        edges = [
            TopologyEdge(id="e_p1_p2", source="peer_1", target="peer_2", condition="Direct Peer Handoff", order=1, required=True, max_loops=min(100, cfg.max_peer_handoffs), edge_type="peer"),
            TopologyEdge(id="e_p2_p1", source="peer_2", target="peer_1", condition="Direct Peer Return", order=2, required=False, max_loops=min(100, cfg.max_peer_handoffs), edge_type="peer"),
            TopologyEdge(id="e_p2_p3", source="peer_2", target="peer_3", condition="Direct Peer Handoff", order=3, required=True, max_loops=min(100, cfg.max_peer_handoffs), edge_type="peer"),
            TopologyEdge(id="e_p3_p1", source="peer_3", target="peer_1", condition="Shared Blackboard Sync", order=4, required=False, max_loops=min(100, cfg.max_peer_handoffs), edge_type="peer"),
        ]
        layout_nodes = {
            "peer_1": NodePosition(x=360, y=50),
            "peer_2": NodePosition(x=150, y=290),
            "peer_3": NodePosition(x=570, y=290),
        }

    elif pdef.id == "debate-consensus":
        orchestrator = OrchestratorSpec(
            id="debate_moderator",
            name="Debate Moderator",
            role="Facilitates adversarial Red/Blue team debate rounds and consensus adjudication",
            model="default",
            system_prompt=(
                "You are the Debate Moderator.\n"
                "Run structured challenge rounds between `red_team_proposer` and `blue_team_critic`, "
                "and route the transcript to `consensus_judge` for final verdict."
            ),
            tools=["read", "grep", "glob", "subagent"],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
            budgets=ExecutionBudgets(max_turns=45, max_cost_usd=3.5, timeout_seconds=600),
        )
        subagents = [
            SubagentSpec(
                id="red_team_proposer",
                name="Generator / Red Team",
                role="Proposes candidate solution, exploit hypothesis, or patch for adversarial review",
                model="coding",
                system_prompt="Propose a concrete hypothesis or implementation and defend or refine it under critique.",
                tools=["read", "write", "edit", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="blue_team_critic",
                name="Critic / Blue Team",
                role="Adversarially challenges proposals, identifies edge cases, and flags flaws",
                model="reasoning",
                system_prompt="Challenge the proposer's assumptions, test edge cases, and surface hidden defects.",
                tools=["read", "grep", "glob", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=False, allow_network=False),
                max_turns=15,
            ),
            SubagentSpec(
                id="consensus_judge",
                name="Consensus Judge",
                role="Adjudicates debate rounds according to the consensus rubric and emits final verdict",
                model="reasoning",
                system_prompt="Evaluate both Red and Blue arguments objectively and emit the agreed final verdict.",
                tools=["read", "grep", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=False, allow_network=False),
                max_turns=12,
            ),
        ]
        hooks = [_delegation_guard_hook("debate_moderator")]
        edges = [
            TopologyEdge(id="e_mod_red", source="debate_moderator", target="red_team_proposer", condition="Propose Hypothesis / Implementation", order=1, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_red_blue", source="red_team_proposer", target="blue_team_critic", condition="Adversarial Challenge & Critique", order=2, required=True, max_loops=cfg.max_debate_rounds, edge_type="peer"),
            TopologyEdge(id="e_blue_judge", source="blue_team_critic", target="consensus_judge", condition="Submit Debate Arguments to Judge", order=3, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_judge_loop", source="consensus_judge", target="red_team_proposer", condition=f"Unresolved Disagreement (Rounds <= {cfg.max_debate_rounds})", order=4, required=False, max_loops=cfg.max_debate_rounds, edge_type="loopback"),
        ]
        layout_nodes = {
            "debate_moderator": NodePosition(x=360, y=40),
            "red_team_proposer": NodePosition(x=80, y=260),
            "blue_team_critic": NodePosition(x=380, y=260),
            "consensus_judge": NodePosition(x=680, y=260),
            "enforce_orchestrator_delegation": NodePosition(x=740, y=40),
        }

    elif pdef.id == "neuro-symbolic":
        orchestrator = OrchestratorSpec(
            id="neuro_symbolic_loop",
            name="Neuro-Symbolic Coordinator",
            role="Couples probabilistic LLM synthesis with deterministic compiler/pytest/SAST harness signals",
            model="default",
            system_prompt=(
                "You coordinate a Hybrid Neuro-Symbolic repair loop.\n"
                "Delegate synthesis to `llm_reasoner`, validate through `deterministic_harness`, "
                "and feed exact tool signals (`exit_code`, `stderr`, `ast_diff`, `sast_report`) back until passing."
            ),
            tools=["read", "grep", "glob", "subagent"],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
            budgets=ExecutionBudgets(max_turns=50, max_cost_usd=3.0, timeout_seconds=600),
        )
        subagents = [
            SubagentSpec(
                id="llm_reasoner",
                name="LLM Brain (Planner & Reasoner)",
                role="Synthesizes code or policies and repairs defects from deterministic harness signals",
                model="coding",
                system_prompt="Synthesize grounded code/policies and fix issues reported by deterministic tool signals.",
                tools=["read", "write", "edit", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=True, allow_network=False),
                max_turns=25,
            ),
            SubagentSpec(
                id="deterministic_harness",
                name="Deterministic Harness",
                role="Executes compiler, pytest, SAST, or OPA checks and emits structured execution signals",
                model="fast",
                system_prompt="Execute deterministic verification commands and emit exit_code, stderr, and diff signals.",
                tools=["read", "grep", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=False, allow_network=False),
                max_turns=15,
            ),
        ]
        hooks = [_delegation_guard_hook("neuro_symbolic_loop")]
        edges = [
            TopologyEdge(id="e_ns_reason", source="neuro_symbolic_loop", target="llm_reasoner", condition="Synthesize Code / Policy", order=1, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_reason_harness", source="llm_reasoner", target="deterministic_harness", condition="Run Deterministic Compiler / Pytest / SAST", order=2, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_harness_signal", source="deterministic_harness", target="llm_reasoner", condition=f"Tool Signals ({', '.join(cfg.signal_types)}) -> Repair", order=3, required=False, max_loops=cfg.max_repair_cycles, edge_type="tool_signal"),
        ]
        layout_nodes = {
            "neuro_symbolic_loop": NodePosition(x=360, y=40),
            "llm_reasoner": NodePosition(x=160, y=260),
            "deterministic_harness": NodePosition(x=560, y=260),
            "enforce_orchestrator_delegation": NodePosition(x=740, y=40),
        }

    elif pdef.id == "solo":
        orchestrator = OrchestratorSpec(
            id="solo_agent",
            name="Solo Generalist",
            role="Single-agent baseline executing planning, implementation, and tests directly",
            model="coding",
            system_prompt="Execute the task directly in one context window and verify outputs with tests.",
            tools=["read", "write", "edit", "grep", "glob", "bash"],
            permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
            budgets=ExecutionBudgets(max_turns=30, max_cost_usd=2.0, timeout_seconds=600),
        )
        layout_nodes = {"solo_agent": NodePosition(x=360, y=140)}

    else:
        # Classic multi-agent fallback scaffold for remaining legacy patterns
        orchestrator = OrchestratorSpec(
            id="root_orchestrator",
            name="Lead Orchestrator",
            role="Root coordinator and workflow router",
            model="default",
            system_prompt=f"Coordinate subagents following the `{pdef.id}` topology.",
            tools=["read", "grep", "glob", "subagent"],
            permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
        )
        subagents = [
            SubagentSpec(
                id="planner",
                name="Planner",
                role="Analyzes requirements and plans changes",
                model="reasoning",
                system_prompt="Analyze the codebase and author a concrete implementation plan.",
                tools=["read", "grep", "glob"],
                permissions=AgentPermissions(allow_shell=False, allow_write=False, allow_network=False),
                max_turns=12,
            ),
            SubagentSpec(
                id="coder",
                name="Coder",
                role="Implements changes and updates tests",
                model="coding",
                system_prompt="Implement the approved plan cleanly and update unit tests.",
                tools=["read", "write", "edit", "grep", "glob", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=True, allow_network=False),
                max_turns=20,
            ),
            SubagentSpec(
                id="verifier",
                name="Verifier",
                role="Executes tests and verifies quality",
                model="fast",
                system_prompt="Execute pytest and audit git diff.",
                tools=["read", "grep", "bash"],
                permissions=AgentPermissions(allow_shell=True, allow_write=False, allow_network=False),
                max_turns=12,
            ),
        ]
        hooks = [_delegation_guard_hook("root_orchestrator")]
        edges = [
            TopologyEdge(id="e_orch_plan", source="root_orchestrator", target="planner", condition="Step 1: Plan", order=1, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_plan_code", source="planner", target="coder", condition="Step 2: Implement", order=2, required=True, max_loops=1, edge_type="handoff"),
            TopologyEdge(id="e_code_ver", source="coder", target="verifier", condition="Step 3: Verify", order=3, required=True, max_loops=3, edge_type="handoff"),
        ]
        if pdef.id == "generator-verifier-loop":
            edges.append(
                TopologyEdge(id="e_ver_loop", source="verifier", target="coder", condition="If FAIL -> Remediate", order=4, required=False, max_loops=3, edge_type="loopback")
            )
        layout_nodes = {
            "root_orchestrator": NodePosition(x=360, y=40),
            "planner": NodePosition(x=80, y=260),
            "coder": NodePosition(x=360, y=260),
            "verifier": NodePosition(x=640, y=260),
            "enforce_orchestrator_delegation": NodePosition(x=740, y=40),
        }

    bp = AgentArchitecture(
        metadata=BlueprintMetadata(
            id=clean_id,
            name=display_name,
            version=version or "1.0.0",
            description=display_desc,
            tags=[target_harness, pdef.id, pdef.category],
        ),
        orchestrator=orchestrator,
        subagents=subagents,
        roles=roles,
        skills=[],
        commands=[],
        hooks=hooks,
        mcp_servers=[],
        topology=TopologySpec(
            pattern=pdef.id,
            enforcement_mode="dual",
            entry_node=orchestrator.id,
            edges=edges,
            pattern_config=cfg,
        ),
        visual_layout=VisualLayout(nodes=layout_nodes),
    )
    bp.normalize_topology_edges()
    return bp


def _rewire_existing_agents_for_pattern(
    bp: AgentArchitecture,
    pdef: PatternDefinition,
    cfg: PatternConfig,
) -> tuple[List[TopologyEdge], List[HookSpec]]:
    """Rewire workflow edges & pattern guard hooks across existing orchestrator and subagents."""
    orch_id = bp.orchestrator.id
    sa_list = bp.subagents
    skill_edges = bp.skill_binding_edges()
    workflow_edges: List[TopologyEdge] = []
    order = 1

    if sa_list:
        if pdef.id in ("orchestrator-workers", "parallel-swarm"):
            for sa in sa_list:
                workflow_edges.append(
                    TopologyEdge(
                        id=f"e_{orch_id}_to_{sa.id}",
                        source=orch_id,
                        target=sa.id,
                        condition=f"Parallel Dispatch -> {sa.name}",
                        order=order,
                        required=True,
                        max_loops=1,
                        edge_type="handoff",
                    )
                )
                order += 1
            if pdef.id == "orchestrator-workers":
                for sa in sa_list:
                    workflow_edges.append(
                        TopologyEdge(
                            id=f"e_{sa.id}_return_{orch_id}",
                            source=sa.id,
                            target=orch_id,
                            condition=f"Return Result -> {cfg.return_channel}",
                            order=order,
                            required=False,
                            max_loops=1,
                            edge_type="return",
                        )
                    )
                    order += 1

        elif pdef.id == "gated-verification":
            if len(sa_list) >= 3:
                gen_id, gate_id, next_id = sa_list[0].id, sa_list[-2].id, sa_list[-1].id
                workflow_edges.append(
                    TopologyEdge(id=f"e_{orch_id}_{gen_id}", source=orch_id, target=gen_id, condition="Initiate Draft Generation", order=order, required=True, max_loops=1, edge_type="handoff")
                )
                order += 1
                prev = gen_id
                for mid in sa_list[1:-2]:
                    workflow_edges.append(
                        TopologyEdge(id=f"e_{prev}_{mid.id}", source=prev, target=mid.id, condition="Stage Artifact", order=order, required=True, max_loops=1, edge_type="artifact", artifact_schema="Intermediate Artifact")
                    )
                    order += 1
                    prev = mid.id
                workflow_edges.append(
                    TopologyEdge(id=f"e_{prev}_{gate_id}", source=prev, target=gate_id, condition="Submit Draft Artifact", order=order, required=True, max_loops=cfg.max_iterations, edge_type="artifact", artifact_schema="Draft Artifact")
                )
                order += 1
                workflow_edges.append(
                    TopologyEdge(id=f"e_{gate_id}_pass_{next_id}", source=gate_id, target=next_id, condition=f"Pass (Score >= {cfg.score_threshold:.2f})", order=order, required=True, max_loops=1, edge_type="gate_pass")
                )
                order += 1
                workflow_edges.append(
                    TopologyEdge(id=f"e_{gate_id}_remediate_{gen_id}", source=gate_id, target=gen_id, condition=f"Remediate (Iter <= {cfg.max_iterations})", order=order, required=False, max_loops=cfg.max_iterations, edge_type="loopback")
                )
                order += 1
                workflow_edges.append(
                    TopologyEdge(id=f"e_{gate_id}_escalate_{orch_id}", source=gate_id, target=orch_id, condition=f"Fail / Escalate -> {cfg.escalation_target}", order=order, required=False, max_loops=1, edge_type="gate_escalate")
                )
            elif len(sa_list) == 2:
                gen_id, gate_id = sa_list[0].id, sa_list[1].id
                workflow_edges = [
                    TopologyEdge(id=f"e_{orch_id}_{gen_id}", source=orch_id, target=gen_id, condition="Initiate Draft", order=1, required=True, max_loops=1, edge_type="handoff"),
                    TopologyEdge(id=f"e_{gen_id}_{gate_id}", source=gen_id, target=gate_id, condition="Submit Draft Artifact", order=2, required=True, max_loops=cfg.max_iterations, edge_type="artifact", artifact_schema="Draft Artifact"),
                    TopologyEdge(id=f"e_{gate_id}_remediate_{gen_id}", source=gate_id, target=gen_id, condition=f"Remediate (Iter <= {cfg.max_iterations})", order=3, required=False, max_loops=cfg.max_iterations, edge_type="loopback"),
                    TopologyEdge(id=f"e_{gate_id}_escalate_{orch_id}", source=gate_id, target=orch_id, condition=f"Fail / Escalate -> {cfg.escalation_target}", order=4, required=False, max_loops=1, edge_type="gate_escalate"),
                ]
            else:
                sa_id = sa_list[0].id
                workflow_edges = [
                    TopologyEdge(id=f"e_{orch_id}_{sa_id}", source=orch_id, target=sa_id, condition="Generate & Gate", order=1, required=True, max_loops=cfg.max_iterations, edge_type="handoff"),
                    TopologyEdge(id=f"e_{sa_id}_escalate_{orch_id}", source=sa_id, target=orch_id, condition=f"Escalate -> {cfg.escalation_target}", order=2, required=False, max_loops=1, edge_type="gate_escalate"),
                ]

        elif pdef.id == "planner-worker":
            if len(sa_list) >= 2:
                workers = sa_list[:-1]
                synth = sa_list[-1]
                for idx, w in enumerate(workers, start=1):
                    workflow_edges.append(
                        TopologyEdge(id=f"e_{orch_id}_{w.id}", source=orch_id, target=w.id, condition=f"Root Goal {idx} (Isolated Subtree)", order=order, required=True, max_loops=1, edge_type="handoff")
                    )
                    order += 1
                for idx, w in enumerate(workers, start=1):
                    workflow_edges.append(
                        TopologyEdge(id=f"e_{w.id}_{synth.id}", source=w.id, target=synth.id, condition=f"Hierarchical Tree {idx} ({' / '.join(cfg.tree_node_types)})", order=order, required=True, max_loops=1, edge_type="return")
                    )
                    order += 1
            else:
                workflow_edges.append(
                    TopologyEdge(id=f"e_{orch_id}_{sa_list[0].id}", source=orch_id, target=sa_list[0].id, condition="Root Goal (Bounded Subtree)", order=1, required=True, max_loops=1, edge_type="handoff")
                )

        elif pdef.id == "artifact-only-pipeline":
            prev = orch_id
            for sa in sa_list:
                schema_name = cfg.artifact_schemas.get(sa.id) or f"{sa.name} Schema"
                workflow_edges.append(
                    TopologyEdge(
                        id=f"e_{prev}_{sa.id}",
                        source=prev,
                        target=sa.id,
                        condition=f"Stage {order}: Strict Schema Handoff",
                        order=order,
                        required=True,
                        max_loops=1,
                        edge_type="artifact",
                        artifact_schema=schema_name,
                    )
                )
                order += 1
                prev = sa.id

        elif pdef.id == "swarm-p2p":
            ring = [orch_id, *[s.id for s in sa_list]]
            max_p = min(100, cfg.max_peer_handoffs)
            for idx in range(len(ring) - 1):
                a, b = ring[idx], ring[idx + 1]
                workflow_edges.append(
                    TopologyEdge(id=f"e_{a}_peer_{b}", source=a, target=b, condition="Direct Peer Handoff", order=order, required=True, max_loops=max_p, edge_type="peer")
                )
                order += 1
                workflow_edges.append(
                    TopologyEdge(id=f"e_{b}_peer_{a}", source=b, target=a, condition="Direct Peer Return", order=order, required=False, max_loops=max_p, edge_type="peer")
                )
                order += 1
            if len(ring) >= 3:
                workflow_edges.append(
                    TopologyEdge(id=f"e_{ring[-1]}_bb_{ring[0]}", source=ring[-1], target=ring[0], condition="Shared Blackboard Sync", order=order, required=False, max_loops=max_p, edge_type="peer")
                )

        elif pdef.id == "debate-consensus":
            if len(sa_list) >= 3:
                prop_id, crit_id, judge_id = sa_list[0].id, sa_list[1].id, sa_list[-1].id
                workflow_edges.append(
                    TopologyEdge(id=f"e_{orch_id}_{prop_id}", source=orch_id, target=prop_id, condition="Propose Hypothesis", order=order, required=True, max_loops=1, edge_type="handoff")
                )
                order += 1
                workflow_edges.append(
                    TopologyEdge(id=f"e_{prop_id}_vs_{crit_id}", source=prop_id, target=crit_id, condition="Adversarial Challenge", order=order, required=True, max_loops=cfg.max_debate_rounds, edge_type="peer")
                )
                order += 1
                prev = crit_id
                for mid in sa_list[2:-1]:
                    workflow_edges.append(
                        TopologyEdge(id=f"e_{prev}_{mid.id}", source=prev, target=mid.id, condition="Debate Round Exchange", order=order, required=True, max_loops=cfg.max_debate_rounds, edge_type="peer")
                    )
                    order += 1
                    prev = mid.id
                workflow_edges.append(
                    TopologyEdge(id=f"e_{prev}_{judge_id}", source=prev, target=judge_id, condition="Submit Debate to Consensus Judge", order=order, required=True, max_loops=1, edge_type="handoff")
                )
                order += 1
                workflow_edges.append(
                    TopologyEdge(id=f"e_{judge_id}_loop_{prop_id}", source=judge_id, target=prop_id, condition=f"Unresolved Disagreement (Rounds <= {cfg.max_debate_rounds})", order=order, required=False, max_loops=cfg.max_debate_rounds, edge_type="loopback")
                )
            else:
                prev = orch_id
                for sa in sa_list:
                    workflow_edges.append(
                        TopologyEdge(id=f"e_{prev}_{sa.id}", source=prev, target=sa.id, condition="Debate Handoff", order=order, required=True, max_loops=cfg.max_debate_rounds, edge_type="peer" if prev != orch_id else "handoff")
                    )
                    order += 1
                    prev = sa.id
                if len(sa_list) >= 2:
                    workflow_edges.append(
                        TopologyEdge(id=f"e_{sa_list[-1].id}_loop_{sa_list[0].id}", source=sa_list[-1].id, target=sa_list[0].id, condition="Unresolved Disagreement", order=order, required=False, max_loops=cfg.max_debate_rounds, edge_type="loopback")
                    )

        elif pdef.id == "neuro-symbolic":
            prev = orch_id
            for sa in sa_list:
                workflow_edges.append(
                    TopologyEdge(id=f"e_{prev}_{sa.id}", source=prev, target=sa.id, condition=f"Step {order}: Execute Stage", order=order, required=True, max_loops=1, edge_type="handoff")
                )
                order += 1
                prev = sa.id
            if len(sa_list) >= 2:
                workflow_edges.append(
                    TopologyEdge(
                        id=f"e_{sa_list[-1].id}_signal_{sa_list[-2].id}",
                        source=sa_list[-1].id,
                        target=sa_list[-2].id,
                        condition=f"Tool Signals ({', '.join(cfg.signal_types)}) -> Repair",
                        order=order,
                        required=False,
                        max_loops=cfg.max_repair_cycles,
                        edge_type="tool_signal",
                    )
                )

        else:
            prev = orch_id
            for sa in sa_list:
                workflow_edges.append(
                    TopologyEdge(id=f"e_{prev}_{sa.id}", source=prev, target=sa.id, condition=f"Step {order}: Delegate to {sa.name}", order=order, required=True, max_loops=1, edge_type="handoff")
                )
                order += 1
                prev = sa.id
            if pdef.id == "generator-verifier-loop" and len(sa_list) >= 2:
                workflow_edges.append(
                    TopologyEdge(id=f"e_{sa_list[-1].id}_loop_{sa_list[-2].id}", source=sa_list[-1].id, target=sa_list[-2].id, condition="If FAIL -> Remediate", order=order, required=False, max_loops=3, edge_type="loopback")
                )

    next_hooks = list(bp.hooks)
    if pdef.id == "swarm-p2p":
        next_hooks = [h for h in next_hooks if h.id != "enforce_orchestrator_delegation"]
    elif not bp.orchestrator.permissions.allow_write and not any(
        h.id == "enforce_orchestrator_delegation" for h in next_hooks
    ):
        next_hooks.append(_delegation_guard_hook(orch_id))

    base_order = len(workflow_edges)
    renumbered_skills = [
        sk_edge.model_copy(update={"order": base_order + idx})
        for idx, sk_edge in enumerate(skill_edges, start=1)
    ]
    return [*workflow_edges, *renumbered_skills], next_hooks


def apply_pattern_to_blueprint(
    blueprint: AgentArchitecture,
    pattern_id: str,
    mode: Literal["config_only", "rewire_topology", "full_scaffold"] = "config_only",
    pattern_config_overrides: Optional[Dict[str, Any]] = None,
) -> AgentArchitecture:
    """Apply a canonical or legacy pattern to an existing blueprint using config_only, rewire_topology, or full_scaffold."""
    pdef = get_pattern_definition(pattern_id)
    bp = blueprint.model_copy(deep=True)
    base_cfg = (
        bp.topology.pattern_config
        if bp.topology.pattern == pdef.id
        else pdef.default_pattern_config
    )
    merged_cfg = _merge_pattern_config(base_cfg, pattern_config_overrides)

    if mode == "config_only":
        bp.topology.pattern = pdef.id
        bp.topology.pattern_config = merged_cfg
        bp.normalize_topology_edges()
        return bp

    if mode == "rewire_topology":
        new_edges, new_hooks = _rewire_existing_agents_for_pattern(bp, pdef, merged_cfg)
        bp.topology.pattern = pdef.id
        bp.topology.pattern_config = merged_cfg
        bp.topology.edges = new_edges
        bp.hooks = new_hooks
        bp.normalize_topology_edges()
        return bp

    if mode == "full_scaffold":
        scaffolded = build_blueprint_from_pattern(
            pattern_id=pdef.id,
            blueprint_id=bp.metadata.id,
            name=bp.metadata.name,
            description=bp.metadata.description,
            version=bp.metadata.version,
            pattern_config_overrides=merged_cfg.model_dump(mode="python"),
        )
        preserved_meta = bp.metadata.model_copy(deep=True)
        preserved_skills = copy.deepcopy(bp.skills)
        preserved_mcps = copy.deepcopy(bp.mcp_servers)
        merged_layout = dict(scaffolded.visual_layout.nodes)
        for sk in preserved_skills:
            if f"skill:{sk.id}" in bp.visual_layout.nodes:
                merged_layout[f"skill:{sk.id}"] = bp.visual_layout.nodes[f"skill:{sk.id}"].model_copy()
            elif sk.id in bp.visual_layout.nodes:
                merged_layout[sk.id] = bp.visual_layout.nodes[sk.id].model_copy()
        for srv in preserved_mcps:
            if f"mcp:{srv.id}" in bp.visual_layout.nodes:
                merged_layout[f"mcp:{srv.id}"] = bp.visual_layout.nodes[f"mcp:{srv.id}"].model_copy()
            elif srv.id in bp.visual_layout.nodes:
                merged_layout[srv.id] = bp.visual_layout.nodes[srv.id].model_copy()

        scaffolded.metadata = preserved_meta
        scaffolded.skills = preserved_skills
        scaffolded.mcp_servers = preserved_mcps
        scaffolded.visual_layout = VisualLayout(nodes=merged_layout)
        scaffolded.normalize_topology_edges()
        return scaffolded

    raise ValueError(f"Unsupported pattern application mode: {mode!r}")
