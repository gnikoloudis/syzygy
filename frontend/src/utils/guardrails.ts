import type { AgentArchitecture } from "../types";

function hookCanvasKey(id: string): string {
  return `hook:${id}`;
}

export function toGuardrailKebabId(raw: string): string {
  return (raw || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    // Split camelCase and acronym boundaries before lowercasing (e.g. HTTPSProxyGuard -> https-proxy-guard).
    .replace(/([a-z0-9])([A-Z])/g, "$1-$2")
    .replace(/([A-Z]+)([A-Z][a-z])/g, "$1-$2")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export function humanizeGuardrailId(id: string): string {
  return (id || "")
    .replace(/[_-]+/g, " ")
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => (/^\d+$/.test(part) ? part : part.charAt(0).toUpperCase() + part.slice(1)))
    .join(" ");
}

function collectTakenGuardrailIds(
  bp: AgentArchitecture,
  excludeHookId?: string
): Set<string> {
  const taken = new Set<string>();
  if (bp.orchestrator?.id) {
    taken.add(bp.orchestrator.id);
  }
  for (const sa of bp.subagents || []) {
    if (sa.id) taken.add(sa.id);
  }
  for (const sk of bp.skills || []) {
    if (sk.id) taken.add(sk.id);
  }
  for (const hk of bp.hooks || []) {
    if (hk.id && hk.id !== excludeHookId) {
      taken.add(hk.id);
    }
  }
  return taken;
}

function isBareIdSharedWithOtherNode(
  bp: AgentArchitecture,
  nodeId: string
): boolean {
  if (bp.orchestrator?.id === nodeId) return true;
  if ((bp.subagents || []).some((sa) => sa.id === nodeId)) return true;
  if ((bp.skills || []).some((sk) => sk.id === nodeId)) return true;
  if ((bp.mcp_servers || []).some((srv) => srv.id === nodeId)) return true;
  if ((bp.memory_stores || []).some((mem) => mem.id === nodeId)) return true;
  return false;
}

export function getUniqueGuardrailId(
  bp: AgentArchitecture,
  baseSlug: string,
  excludeHookId?: string
): string {
  const taken = collectTakenGuardrailIds(bp, excludeHookId);
  if (!taken.has(baseSlug)) {
    return baseSlug;
  }
  let suffix = 2;
  while (taken.has(`${baseSlug}-${suffix}`)) {
    suffix += 1;
  }
  return `${baseSlug}-${suffix}`;
}

export function getNextDefaultGuardrail(bp: AgentArchitecture): {
  name: string;
  id: string;
} {
  const taken = collectTakenGuardrailIds(bp);
  let n = (bp.hooks || []).length + 1;
  while (taken.has(`guardrail-hook-${n}`)) {
    n += 1;
  }
  return {
    name: `Guardrail Hook ${n}`,
    id: `guardrail-hook-${n}`,
  };
}

export function renameGuardrailInBlueprint(
  bp: AgentArchitecture,
  oldId: string,
  nextName: string
): {
  blueprint: AgentArchitecture;
  nextId: string;
  emptySlug: boolean;
  collided: boolean;
} {
  const derivedBase = toGuardrailKebabId(nextName);
  if (!derivedBase) {
    return {
      blueprint: {
        ...bp,
        hooks: bp.hooks.map((h) =>
          h.id === oldId ? { ...h, name: nextName, id: oldId } : h
        ),
      },
      nextId: oldId,
      emptySlug: true,
      collided: false,
    };
  }

  const nextId = getUniqueGuardrailId(bp, derivedBase, oldId);
  const collided = nextId !== derivedBase;

  const nextHooks = bp.hooks.map((h) =>
    h.id === oldId ? { ...h, name: nextName, id: nextId } : h
  );

  let nextLayoutNodes = bp.visual_layout.nodes;
  if (nextId !== oldId) {
    nextLayoutNodes = { ...bp.visual_layout.nodes };
    const oldPrefixed = hookCanvasKey(oldId);
    const newPrefixed = hookCanvasKey(nextId);
    const existingPos = nextLayoutNodes[oldPrefixed] ?? nextLayoutNodes[oldId];
    delete nextLayoutNodes[oldPrefixed];
    // Preserve unprefixed key if another node kind shares the same raw ID.
    if (!isBareIdSharedWithOtherNode(bp, oldId)) {
      delete nextLayoutNodes[oldId];
    }
    if (existingPos) {
      nextLayoutNodes[newPrefixed] = existingPos;
    }
  }

  return {
    blueprint: {
      ...bp,
      hooks: nextHooks,
      visual_layout: { nodes: nextLayoutNodes },
    },
    nextId,
    emptySlug: false,
    collided,
  };
}
