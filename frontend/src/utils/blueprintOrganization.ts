import type { AgentArchitecture } from "../types";

export const FILTER_ALL = "__all__";
export const FILTER_PINNED = "__pinned__";
export const FILTER_UNCATEGORIZED = "__uncategorized__";
export const GROUP_PINNED_KEY = "__pinned__";
export const GROUP_UNCATEGORIZED_KEY = "__uncategorized__";

export type SidebarGroupKind = "pinned" | "category" | "uncategorized" | "filtered";

export interface SidebarBlueprintGroup {
  key: string;
  label: string;
  kind: SidebarGroupKind;
  categoryName: string | null;
  items: AgentArchitecture[];
  totalCount: number;
}

function dedupeStrings(items: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const item of items) {
    if (!seen.has(item)) {
      seen.add(item);
      out.push(item);
    }
  }
  return out;
}

export function resolveCanonicalCategory(
  raw: string | null | undefined,
  categories: string[]
): string | null {
  if (!raw) return null;
  const cleaned = raw.trim();
  if (!cleaned || cleaned.toLowerCase() === "uncategorized") return null;
  const lowered = cleaned.toLowerCase();
  const match = categories.find((cat) => cat.trim().toLowerCase() === lowered);
  return match ?? cleaned;
}

export function filterBlueprints(
  blueprints: AgentArchitecture[],
  query: string,
  categoryFilter: string,
  pinnedIds: string[]
): AgentArchitecture[] {
  const q = query.trim().toLowerCase();
  const pinnedSet = new Set(pinnedIds);
  const filterLower = categoryFilter.trim().toLowerCase();

  return blueprints.filter((bp) => {
    const rawCat = (bp.metadata.category ?? "").trim();
    const effectiveCat =
      rawCat && rawCat.toLowerCase() !== "uncategorized" ? rawCat : "";

    if (categoryFilter === FILTER_PINNED) {
      if (!pinnedSet.has(bp.metadata.id)) return false;
    } else if (categoryFilter === FILTER_UNCATEGORIZED) {
      if (effectiveCat) return false;
    } else if (categoryFilter !== FILTER_ALL) {
      if (effectiveCat.toLowerCase() !== filterLower) return false;
    }

    if (!q) return true;
    const haystack = [
      bp.metadata.name,
      bp.metadata.id,
      bp.metadata.description || "",
      effectiveCat,
      (bp.metadata.tags || []).join(" "),
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(q);
  });
}

export function buildSidebarGroups(
  blueprints: AgentArchitecture[],
  categories: string[],
  pinnedIds: string[],
  options: { isFiltered: boolean; isDragging: boolean }
): SidebarBlueprintGroup[] {
  if (options.isFiltered) {
    return [
      {
        key: "__filtered__",
        label: "Matching Blueprints",
        kind: "filtered",
        categoryName: null,
        items: blueprints,
        totalCount: blueprints.length,
      },
    ];
  }

  const pinnedSet = new Set(pinnedIds);
  const groups: SidebarBlueprintGroup[] = [];

  const pinnedItems = blueprints.filter((bp) => pinnedSet.has(bp.metadata.id));
  if (pinnedItems.length > 0) {
    groups.push({
      key: GROUP_PINNED_KEY,
      label: "Pinned",
      kind: "pinned",
      categoryName: null,
      items: pinnedItems,
      totalCount: pinnedItems.length,
    });
  }

  const knownCategoriesLower = new Set<string>();
  const dedupedCategories: string[] = [];
  for (const cat of categories) {
    const cleaned = cat.trim();
    if (!cleaned || cleaned.toLowerCase() === "uncategorized") continue;
    const lowered = cleaned.toLowerCase();
    if (knownCategoriesLower.has(lowered)) continue;
    knownCategoriesLower.add(lowered);
    dedupedCategories.push(cleaned);
  }

  for (const cat of dedupedCategories) {
    const catLower = cat.toLowerCase();
    const allInCategory = blueprints.filter((bp) => {
      const bpCat = (bp.metadata.category ?? "").trim().toLowerCase();
      return bpCat === catLower;
    });
    const nonPinnedInCategory = allInCategory.filter(
      (bp) => !pinnedSet.has(bp.metadata.id)
    );
    groups.push({
      key: `cat:${catLower}`,
      label: cat,
      kind: "category",
      categoryName: cat,
      items: nonPinnedInCategory,
      totalCount: allInCategory.length,
    });
  }

  const allUncat = blueprints.filter((bp) => {
    const bpCat = (bp.metadata.category ?? "").trim().toLowerCase();
    return !bpCat || bpCat === "uncategorized" || !knownCategoriesLower.has(bpCat);
  });
  const nonPinnedUncat = allUncat.filter((bp) => !pinnedSet.has(bp.metadata.id));
  if (nonPinnedUncat.length > 0 || options.isDragging) {
    groups.push({
      key: GROUP_UNCATEGORIZED_KEY,
      label: "Uncategorized",
      kind: "uncategorized",
      categoryName: null,
      items: nonPinnedUncat,
      totalCount: allUncat.length,
    });
  }

  return groups;
}

export function computeReorderedIds(
  fullOrder: string[],
  movingId: string,
  targetId: string,
  position: "before" | "after"
): string[] {
  const order = dedupeStrings(fullOrder);
  if (!order.includes(movingId)) order.push(movingId);
  if (!order.includes(targetId)) order.push(targetId);
  if (movingId === targetId) return order;

  const withoutMoving = order.filter((id) => id !== movingId);
  const targetIdx = withoutMoving.indexOf(targetId);
  if (targetIdx < 0) return [...withoutMoving, movingId];
  const insertAt = position === "before" ? targetIdx : targetIdx + 1;
  withoutMoving.splice(insertAt, 0, movingId);
  return withoutMoving;
}

export function computeStepMoveIds(
  fullOrder: string[],
  groupIds: string[],
  movingId: string,
  delta: -1 | 1
): string[] | null {
  const groupIdx = groupIds.indexOf(movingId);
  if (groupIdx < 0) return null;
  const neighborIdx = groupIdx + delta;
  if (neighborIdx < 0 || neighborIdx >= groupIds.length) return null;
  const neighborId = groupIds[neighborIdx];
  if (neighborId === movingId) return null;

  const order = dedupeStrings(fullOrder);
  if (!order.includes(movingId)) order.push(movingId);
  if (!order.includes(neighborId)) order.push(neighborId);

  const posA = order.indexOf(movingId);
  const posB = order.indexOf(neighborId);
  if (posA < 0 || posB < 0) return null;

  const next = [...order];
  next[posA] = neighborId;
  next[posB] = movingId;
  return next;
}

export function slugifyBlueprintId(raw: string): string {
  return (
    raw
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "") || "custom-blueprint"
  );
}
