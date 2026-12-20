import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  Check,
  FolderInput,
  GripVertical,
  Pencil,
  Pin,
  PinOff,
  Plus,
  Search,
  SlidersHorizontal,
  Tags,
  Trash2,
  X,
} from "lucide-react";
import type { AgentArchitecture, BlueprintOrganizationResponse } from "../types";
import {
  FILTER_ALL,
  FILTER_PINNED,
  FILTER_UNCATEGORIZED,
  buildSidebarGroups,
  computeReorderedIds,
  computeStepMoveIds,
  filterBlueprints,
  resolveCanonicalCategory,
} from "../utils/blueprintOrganization";

const COLLAPSED_STORAGE_KEY = "hf_collapsed_blueprint_categories";
const BP_DRAG_MIME = "text/x-hf-blueprint";
const CAT_DRAG_MIME = "text/x-hf-category";

export interface BlueprintSidebarProps {
  blueprints: AgentArchitecture[];
  selectedBlueprintId: string | null;
  organization: BlueprintOrganizationResponse | null;
  isExpanded: boolean;
  onToggleExpanded: () => void;
  onSelectBlueprint: (id: string) => void;
  onOpenImportModal: () => void;
  onOpenNewModal: () => void;
  onOpenMetadataModal: (id: string) => void;
  onTogglePin: (id: string, nextPinned: boolean) => Promise<void> | void;
  onDeleteBlueprint: (bp: AgentArchitecture) => Promise<void> | void;
  onReorderBlueprints: (orderedIds: string[]) => Promise<void> | void;
  onMoveBlueprintToCategory: (id: string, category: string | null) => Promise<void> | void;
  onCreateCategory: (name: string) => Promise<void>;
  onRenameCategory: (oldName: string, newName: string) => Promise<void>;
  onDeleteCategory: (name: string) => Promise<void>;
  onReorderCategories: (categories: string[]) => Promise<void>;
}

function readInitialCollapsedKeys(): Set<string> {
  try {
    const raw = localStorage.getItem(COLLAPSED_STORAGE_KEY);
    if (!raw) return new Set();
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return new Set(parsed.filter((v): v is string => typeof v === "string"));
    }
  } catch {
    // ignore storage errors
  }
  return new Set();
}

export function BlueprintSidebar({
  blueprints,
  selectedBlueprintId,
  organization,
  isExpanded,
  onToggleExpanded,
  onSelectBlueprint,
  onOpenImportModal,
  onOpenNewModal,
  onOpenMetadataModal,
  onTogglePin,
  onDeleteBlueprint,
  onReorderBlueprints,
  onMoveBlueprintToCategory,
  onCreateCategory,
  onRenameCategory,
  onDeleteCategory,
  onReorderCategories,
}: BlueprintSidebarProps) {
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [categoryFilter, setCategoryFilter] = useState<string>(FILTER_ALL);
  const [showCategoryManager, setShowCategoryManager] = useState<boolean>(false);
  const [newCategoryName, setNewCategoryName] = useState<string>("");
  const [categoryError, setCategoryError] = useState<string | null>(null);
  const [renamingCategory, setRenamingCategory] = useState<string | null>(null);
  const [renameCategoryDraft, setRenameCategoryDraft] = useState<string>("");
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(readInitialCollapsedKeys);

  // Separate DnD states so blueprint dragging and category dragging never collide.
  const [draggingBlueprintId, setDraggingBlueprintId] = useState<string | null>(null);
  const [dropTarget, setDropTarget] = useState<{
    id: string;
    position: "before" | "after";
  } | null>(null);
  const [dragOverGroupKey, setDragOverGroupKey] = useState<string | null>(null);
  const [draggingCategory, setDraggingCategory] = useState<string | null>(null);
  const [dragOverCategory, setDragOverCategory] = useState<string | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem(
        COLLAPSED_STORAGE_KEY,
        JSON.stringify(Array.from(collapsedGroups))
      );
    } catch {
      // ignore storage errors
    }
  }, [collapsedGroups]);

  const categories = useMemo<string[]>(() => {
    if (organization?.categories) return organization.categories;
    const seen = new Set<string>();
    const discovered: string[] = [];
    for (const bp of blueprints) {
      const cat = (bp.metadata.category ?? "").trim();
      if (!cat || cat.toLowerCase() === "uncategorized") continue;
      const lowered = cat.toLowerCase();
      if (seen.has(lowered)) continue;
      seen.add(lowered);
      discovered.push(cat);
    }
    return discovered.sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase()));
  }, [organization, blueprints]);

  const pinnedIds = useMemo<string[]>(() => {
    const existing = new Set(blueprints.map((bp) => bp.metadata.id));
    return (organization?.pinned ?? []).filter((id) => existing.has(id));
  }, [organization, blueprints]);

  const pinnedSet = useMemo(() => new Set(pinnedIds), [pinnedIds]);

  const fullOrder = useMemo<string[]>(() => {
    const existingIds = blueprints.map((bp) => bp.metadata.id);
    const existingSet = new Set(existingIds);
    const merged: string[] = [];
    const seen = new Set<string>();
    for (const id of organization?.order ?? []) {
      if (existingSet.has(id) && !seen.has(id)) {
        seen.add(id);
        merged.push(id);
      }
    }
    for (const id of existingIds) {
      if (!seen.has(id)) {
        seen.add(id);
        merged.push(id);
      }
    }
    return merged;
  }, [organization, blueprints]);

  const { categoryCounts, uncategorizedCount } = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const cat of categories) counts[cat] = 0;
    const canonicalByLower = new Map(categories.map((c) => [c.toLowerCase(), c]));
    let uncat = 0;
    for (const bp of blueprints) {
      const raw = (bp.metadata.category ?? "").trim();
      if (!raw || raw.toLowerCase() === "uncategorized") {
        uncat += 1;
        continue;
      }
      const canonical = canonicalByLower.get(raw.toLowerCase());
      if (canonical) {
        counts[canonical] = (counts[canonical] ?? 0) + 1;
      } else {
        uncat += 1;
      }
    }
    return { categoryCounts: counts, uncategorizedCount: uncat };
  }, [blueprints, categories]);

  useEffect(() => {
    if (
      categoryFilter === FILTER_ALL ||
      categoryFilter === FILTER_PINNED ||
      categoryFilter === FILTER_UNCATEGORIZED
    ) {
      if (categoryFilter === FILTER_PINNED && pinnedIds.length === 0) {
        setCategoryFilter(FILTER_ALL);
      }
      return;
    }
    const stillExists = categories.some(
      (cat) => cat.toLowerCase() === categoryFilter.toLowerCase()
    );
    if (!stillExists) {
      setCategoryFilter(FILTER_ALL);
    }
  }, [categoryFilter, categories, pinnedIds.length]);

  const isFiltered = searchQuery.trim().length > 0 || categoryFilter !== FILTER_ALL;

  const filteredBlueprints = useMemo(
    () => filterBlueprints(blueprints, searchQuery, categoryFilter, pinnedIds),
    [blueprints, searchQuery, categoryFilter, pinnedIds]
  );

  const groups = useMemo(
    () =>
      buildSidebarGroups(filteredBlueprints, categories, pinnedIds, {
        isFiltered,
        isDragging: draggingBlueprintId !== null,
      }),
    [filteredBlueprints, categories, pinnedIds, isFiltered, draggingBlueprintId]
  );

  const toggleGroupCollapsed = (key: string) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const resetBlueprintDragState = () => {
    setDraggingBlueprintId(null);
    setDropTarget(null);
    setDragOverGroupKey(null);
  };

  const resetCategoryDragState = () => {
    setDraggingCategory(null);
    setDragOverCategory(null);
  };

  const handleAddCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = newCategoryName.trim();
    if (!cleaned) {
      setCategoryError("Category name cannot be empty.");
      return;
    }
    setCategoryError(null);
    try {
      await onCreateCategory(cleaned);
      setNewCategoryName("");
    } catch (err: unknown) {
      setCategoryError(err instanceof Error ? err.message : "Failed to create category");
    }
  };

  const handleConfirmRenameCategory = async (oldName: string) => {
    const cleaned = renameCategoryDraft.trim();
    if (!cleaned) {
      setCategoryError("Category name cannot be empty.");
      return;
    }
    setCategoryError(null);
    try {
      await onRenameCategory(oldName, cleaned);
      if (categoryFilter.toLowerCase() === oldName.toLowerCase()) {
        setCategoryFilter(cleaned);
      }
      setRenamingCategory(null);
      setRenameCategoryDraft("");
    } catch (err: unknown) {
      setCategoryError(err instanceof Error ? err.message : "Failed to rename category");
    }
  };

  const handleDeleteCategoryClick = async (name: string) => {
    setCategoryError(null);
    try {
      await onDeleteCategory(name);
      if (categoryFilter.toLowerCase() === name.toLowerCase()) {
        setCategoryFilter(FILTER_ALL);
      }
    } catch (err: unknown) {
      setCategoryError(err instanceof Error ? err.message : "Failed to delete category");
    }
  };

  const handleCategoryStepMove = async (cat: string, delta: -1 | 1) => {
    const idx = categories.indexOf(cat);
    const neighbor = idx + delta;
    if (idx < 0 || neighbor < 0 || neighbor >= categories.length) return;
    const next = [...categories];
    const [moved] = next.splice(idx, 1);
    next.splice(neighbor, 0, moved);
    setCategoryError(null);
    try {
      await onReorderCategories(next);
    } catch (err: unknown) {
      setCategoryError(err instanceof Error ? err.message : "Failed to reorder categories");
    }
  };

  const handleCategoryDrop = async (targetCat: string) => {
    const sourceCat = draggingCategory;
    resetCategoryDragState();
    if (!sourceCat || sourceCat === targetCat) return;
    const withoutSource = categories.filter((c) => c !== sourceCat);
    const targetIdx = withoutSource.indexOf(targetCat);
    if (targetIdx < 0) return;
    withoutSource.splice(targetIdx, 0, sourceCat);
    setCategoryError(null);
    try {
      await onReorderCategories(withoutSource);
    } catch (err: unknown) {
      setCategoryError(err instanceof Error ? err.message : "Failed to reorder categories");
    }
  };

  const isBlueprintDragEvent = (e: React.DragEvent): boolean =>
    draggingBlueprintId !== null || e.dataTransfer.types.includes(BP_DRAG_MIME);

  const handleDropOnGroupHeader = async (
    e: React.DragEvent,
    groupKind: "pinned" | "category" | "uncategorized" | "filtered",
    groupCategoryName: string | null
  ) => {
    if (!isBlueprintDragEvent(e)) return;
    e.preventDefault();
    e.stopPropagation();
    const movingId =
      draggingBlueprintId || e.dataTransfer.getData(BP_DRAG_MIME) || "";
    resetBlueprintDragState();
    if (!movingId) return;

    const movingBp = blueprints.find((b) => b.metadata.id === movingId);
    if (!movingBp) return;

    if (groupKind === "pinned") {
      if (!pinnedSet.has(movingId)) {
        await onTogglePin(movingId, true);
      }
      return;
    }
    if (groupKind === "category" || groupKind === "uncategorized") {
      const targetCat = groupKind === "category" ? groupCategoryName : null;
      const currentCat = resolveCanonicalCategory(movingBp.metadata.category, categories);
      if ((currentCat ?? "").toLowerCase() !== (targetCat ?? "").toLowerCase()) {
        await onMoveBlueprintToCategory(movingId, targetCat);
      }
    }
  };

  const handleDropOnBlueprintCard = async (
    e: React.DragEvent,
    targetBp: AgentArchitecture,
    groupKind: "pinned" | "category" | "uncategorized" | "filtered",
    position: "before" | "after"
  ) => {
    if (!isBlueprintDragEvent(e)) return;
    e.preventDefault();
    e.stopPropagation();
    const movingId =
      draggingBlueprintId || e.dataTransfer.getData(BP_DRAG_MIME) || "";
    resetBlueprintDragState();
    if (!movingId || movingId === targetBp.metadata.id) return;

    const movingBp = blueprints.find((b) => b.metadata.id === movingId);
    const nextOrder = computeReorderedIds(fullOrder, movingId, targetBp.metadata.id, position);
    await onReorderBlueprints(nextOrder);

    if (groupKind !== "pinned" && movingBp) {
      const sourceCat = resolveCanonicalCategory(movingBp.metadata.category, categories);
      const targetCat = resolveCanonicalCategory(targetBp.metadata.category, categories);
      if ((sourceCat ?? "").toLowerCase() !== (targetCat ?? "").toLowerCase()) {
        await onMoveBlueprintToCategory(movingId, targetCat);
      }
    }
  };

  return (
    <div className="border-b border-slate-800">
      {/* Header Bar */}
      <div className="px-3 py-2.5 flex items-center justify-between gap-1.5 bg-slate-900/80">
        <button
          type="button"
          onClick={onToggleExpanded}
          className="flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-slate-300 hover:text-white cursor-pointer truncate min-w-0"
        >
          <span className="text-slate-500 text-[10px]">
            {isExpanded ? "▾" : "▸"}
          </span>
          <span className="truncate">Blueprints ({blueprints.length})</span>
        </button>
        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={onOpenImportModal}
            aria-label="Import Folder"
            className="flex items-center gap-1 px-1.5 py-1 rounded-md bg-emerald-950/80 hover:bg-emerald-900 border border-emerald-700/60 text-emerald-300 text-[10px] font-semibold whitespace-nowrap shrink-0 cursor-pointer"
            title="Reverse-compile an existing Antigravity, Claude Code, OpenCode, or generic directory into a blueprint"
          >
            <FolderInput className="w-3 h-3" /> Import Folder
          </button>
          <button
            type="button"
            onClick={onOpenNewModal}
            aria-label="New Architecture"
            className="flex items-center gap-1 px-1.5 py-1 rounded-md bg-indigo-950/80 hover:bg-indigo-900 border border-indigo-700/60 text-indigo-300 text-[10px] font-semibold whitespace-nowrap shrink-0 cursor-pointer"
            title="Create a new architecture from canonical patterns or clone current"
          >
            <Plus className="w-3 h-3" /> New
          </button>
        </div>
      </div>

      {isExpanded && (
        <div className="px-3 pb-3 pt-1.5 space-y-2">
          {/* Search & Category Manager Toggle */}
          <div className="space-y-1.5">
            <div className="flex items-center gap-1.5">
              <div className="relative flex-1 min-w-0">
                <Search className="w-3 h-3 text-slate-500 absolute left-2 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search name, tag, category…"
                  aria-label="Search blueprints"
                  className="w-full bg-slate-950 border border-slate-800 focus:border-indigo-500 rounded-md pl-7 pr-6 py-1 text-[11px] text-slate-100 placeholder:text-slate-500 focus:outline-none"
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery("")}
                    aria-label="Clear search"
                    className="p-0.5 text-slate-500 hover:text-slate-200 absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => {
                  setShowCategoryManager((prev) => !prev);
                  setCategoryError(null);
                }}
                aria-expanded={showCategoryManager}
                title="Manage blueprint categories"
                className={`flex items-center gap-1 px-2 py-1 rounded-md border text-[10px] font-semibold whitespace-nowrap shrink-0 cursor-pointer transition-colors ${
                  showCategoryManager
                    ? "bg-indigo-600/30 border-indigo-400 text-indigo-100"
                    : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700"
                }`}
              >
                <Tags className="w-3 h-3" /> Categories
              </button>
            </div>

            {isFiltered && (
              <div className="flex items-center justify-between text-[10px] text-slate-400 px-0.5">
                <span>
                  Showing <strong className="text-indigo-300">{filteredBlueprints.length}</strong> of{" "}
                  {blueprints.length}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setSearchQuery("");
                    setCategoryFilter(FILTER_ALL);
                  }}
                  className="text-indigo-400 hover:text-indigo-300 cursor-pointer"
                >
                  Reset filters
                </button>
              </div>
            )}

            {/* Filter Chips */}
            <div className="flex items-center gap-1 overflow-x-auto pb-0.5">
              <button
                type="button"
                onClick={() => setCategoryFilter(FILTER_ALL)}
                className={`px-2 py-0.5 rounded-full text-[10px] font-medium border whitespace-nowrap shrink-0 cursor-pointer transition-colors ${
                  categoryFilter === FILTER_ALL
                    ? "bg-indigo-600/30 border-indigo-500 text-indigo-200"
                    : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700"
                }`}
              >
                All ({blueprints.length})
              </button>
              {pinnedIds.length > 0 && (
                <button
                  type="button"
                  onClick={() => setCategoryFilter(FILTER_PINNED)}
                  className={`flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border whitespace-nowrap shrink-0 cursor-pointer transition-colors ${
                    categoryFilter === FILTER_PINNED
                      ? "bg-amber-600/25 border-amber-500 text-amber-200"
                      : "bg-slate-950 border-slate-800 text-slate-400 hover:text-amber-200 hover:border-slate-700"
                  }`}
                >
                  <Pin className="w-2.5 h-2.5" /> Pinned ({pinnedIds.length})
                </button>
              )}
              {categories.map((cat) => {
                const isActive = categoryFilter.toLowerCase() === cat.toLowerCase();
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setCategoryFilter(cat)}
                    className={`px-2 py-0.5 rounded-full text-[10px] font-medium border whitespace-nowrap shrink-0 cursor-pointer transition-colors ${
                      isActive
                        ? "bg-indigo-600/30 border-indigo-500 text-indigo-200"
                        : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700"
                    }`}
                  >
                    {cat} ({categoryCounts[cat] ?? 0})
                  </button>
                );
              })}
              {uncategorizedCount > 0 && (
                <button
                  type="button"
                  onClick={() => setCategoryFilter(FILTER_UNCATEGORIZED)}
                  className={`px-2 py-0.5 rounded-full text-[10px] font-medium border whitespace-nowrap shrink-0 cursor-pointer transition-colors ${
                    categoryFilter === FILTER_UNCATEGORIZED
                      ? "bg-slate-700/70 border-slate-500 text-slate-100"
                      : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700"
                  }`}
                >
                  Uncategorized ({uncategorizedCount})
                </button>
              )}
            </div>
          </div>

          {/* Inline Category Manager */}
          {showCategoryManager && (
            <div className="p-2 rounded-lg bg-slate-950/90 border border-slate-800 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-300">
                  Manage Categories
                </span>
                <button
                  type="button"
                  onClick={() => setShowCategoryManager(false)}
                  aria-label="Close category manager"
                  className="text-slate-500 hover:text-slate-200 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>

              <form onSubmit={handleAddCategory} className="flex items-center gap-1">
                <input
                  type="text"
                  value={newCategoryName}
                  onChange={(e) => {
                    setNewCategoryName(e.target.value);
                    if (categoryError) setCategoryError(null);
                  }}
                  placeholder="New category name…"
                  aria-label="New category name"
                  className="flex-1 min-w-0 bg-slate-900 border border-slate-800 focus:border-indigo-500 rounded px-2 py-1 text-[11px] text-white placeholder:text-slate-500 focus:outline-none"
                />
                <button
                  type="submit"
                  className="flex items-center gap-0.5 px-2 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-[10px] font-semibold shrink-0 cursor-pointer"
                >
                  <Plus className="w-3 h-3" /> Add
                </button>
              </form>

              {categoryError && (
                <div className="px-2 py-1 rounded bg-rose-950/70 border border-rose-700/60 text-rose-200 text-[10px]">
                  {categoryError}
                </div>
              )}

              {categories.length === 0 ? (
                <div className="text-[10px] text-slate-500 italic px-1 py-1">
                  No categories yet. Add one above to organize your blueprints.
                </div>
              ) : (
                <div className="space-y-1 max-h-44 overflow-y-auto pr-0.5">
                  {categories.map((cat, idx) => {
                    const isRenaming = renamingCategory === cat;
                    const isCatDropTarget =
                      dragOverCategory === cat && draggingCategory !== cat;
                    return (
                      <div
                        key={cat}
                        draggable={!isRenaming}
                        onDragStart={(e) => {
                          e.stopPropagation();
                          setDraggingCategory(cat);
                          e.dataTransfer.setData(CAT_DRAG_MIME, cat);
                          e.dataTransfer.effectAllowed = "move";
                        }}
                        onDragOver={(e) => {
                          if (
                            !draggingCategory &&
                            !e.dataTransfer.types.includes(CAT_DRAG_MIME)
                          ) {
                            return;
                          }
                          e.preventDefault();
                          e.stopPropagation();
                          if (dragOverCategory !== cat) setDragOverCategory(cat);
                        }}
                        onDragLeave={(e) => {
                          if (
                            dragOverCategory === cat &&
                            !e.currentTarget.contains(e.relatedTarget as Node | null)
                          ) {
                            setDragOverCategory(null);
                          }
                        }}
                        onDrop={(e) => {
                          if (
                            !draggingCategory &&
                            !e.dataTransfer.types.includes(CAT_DRAG_MIME)
                          ) {
                            return;
                          }
                          e.preventDefault();
                          e.stopPropagation();
                          void handleCategoryDrop(cat);
                        }}
                        onDragEnd={resetCategoryDragState}
                        className={`flex items-center gap-1 px-1.5 py-1 rounded border text-[11px] transition-colors ${
                          draggingCategory === cat
                            ? "opacity-45 bg-slate-900 border-slate-700"
                            : isCatDropTarget
                              ? "bg-indigo-950/60 border-indigo-400"
                              : "bg-slate-900/80 border-slate-800"
                        }`}
                      >
                        <GripVertical className="w-3 h-3 text-slate-600 shrink-0 cursor-grab active:cursor-grabbing" />
                        {isRenaming ? (
                          <div className="flex items-center gap-1 flex-1 min-w-0">
                            <input
                              autoFocus
                              type="text"
                              value={renameCategoryDraft}
                              onChange={(e) => setRenameCategoryDraft(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  void handleConfirmRenameCategory(cat);
                                } else if (e.key === "Escape") {
                                  setRenamingCategory(null);
                                  setRenameCategoryDraft("");
                                }
                              }}
                              aria-label={`Rename category ${cat}`}
                              className="flex-1 min-w-0 bg-slate-950 border border-indigo-500 rounded px-1.5 py-0.5 text-[10px] text-white focus:outline-none"
                            />
                            <button
                              type="button"
                              onClick={() => void handleConfirmRenameCategory(cat)}
                              aria-label="Save category name"
                              className="p-0.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white cursor-pointer"
                            >
                              <Check className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setRenamingCategory(null);
                                setRenameCategoryDraft("");
                              }}
                              aria-label="Cancel rename"
                              className="p-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 cursor-pointer"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </div>
                        ) : (
                          <>
                            <span className="flex-1 min-w-0 truncate text-slate-200">
                              {cat}
                            </span>
                            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 shrink-0">
                              {categoryCounts[cat] ?? 0}
                            </span>
                            <button
                              type="button"
                              onClick={() => void handleCategoryStepMove(cat, -1)}
                              disabled={idx === 0}
                              aria-label={`Move category ${cat} up`}
                              title="Move category up"
                              className="p-0.5 rounded text-slate-500 hover:text-slate-200 hover:bg-slate-800 disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer"
                            >
                              <ArrowUp className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleCategoryStepMove(cat, 1)}
                              disabled={idx === categories.length - 1}
                              aria-label={`Move category ${cat} down`}
                              title="Move category down"
                              className="p-0.5 rounded text-slate-500 hover:text-slate-200 hover:bg-slate-800 disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer"
                            >
                              <ArrowDown className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setRenamingCategory(cat);
                                setRenameCategoryDraft(cat);
                                setCategoryError(null);
                              }}
                              aria-label={`Rename category ${cat}`}
                              title="Rename category"
                              className="p-0.5 rounded text-slate-500 hover:text-cyan-300 hover:bg-slate-800 cursor-pointer"
                            >
                              <Pencil className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDeleteCategoryClick(cat)}
                              aria-label={`Delete category ${cat}`}
                              title="Delete category (moves assigned blueprints to Uncategorized)"
                              className="p-0.5 rounded text-slate-500 hover:text-rose-400 hover:bg-rose-950/80 cursor-pointer"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* Grouped Blueprint List */}
          <div className="space-y-2">
            {filteredBlueprints.length === 0 && isFiltered ? (
              <div className="px-3 py-4 rounded-lg border border-dashed border-slate-800 bg-slate-950/40 text-center text-[11px] text-slate-400">
                No blueprints match your current filter.
              </div>
            ) : (
              groups.map((group) => {
                const isCollapsed = !isFiltered && collapsedGroups.has(group.key);
                const isGroupDropHighlight =
                  draggingBlueprintId !== null &&
                  dragOverGroupKey === group.key &&
                  group.kind !== "filtered";
                const groupIds = group.items.map((bp) => bp.metadata.id);
                const showHeader = group.kind !== "filtered";

                return (
                  <div key={group.key} className="space-y-1">
                    {showHeader && (
                      <div
                        onDragOver={(e) => {
                          if (!isBlueprintDragEvent(e)) return;
                          e.preventDefault();
                          e.stopPropagation();
                          if (dragOverGroupKey !== group.key) {
                            setDragOverGroupKey(group.key);
                          }
                        }}
                        onDragLeave={(e) => {
                          if (
                            dragOverGroupKey === group.key &&
                            !e.currentTarget.contains(e.relatedTarget as Node | null)
                          ) {
                            setDragOverGroupKey(null);
                          }
                        }}
                        onDrop={(e) =>
                          void handleDropOnGroupHeader(e, group.kind, group.categoryName)
                        }
                        className={`flex items-center justify-between px-1.5 py-1 rounded-md transition-all ${
                          isGroupDropHighlight
                            ? "bg-indigo-950/70 ring-1 ring-indigo-400 text-indigo-100"
                            : "text-slate-400 hover:bg-slate-800/40"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => toggleGroupCollapsed(group.key)}
                          className="flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider cursor-pointer min-w-0 flex-1 text-left"
                        >
                          <span className="text-slate-500 text-[9px]">
                            {isCollapsed ? "▸" : "▾"}
                          </span>
                          {group.kind === "pinned" && (
                            <Pin className="w-2.5 h-2.5 text-amber-400 shrink-0" />
                          )}
                          <span
                            className={`truncate ${
                              group.kind === "pinned" ? "text-amber-300" : ""
                            }`}
                          >
                            {group.label}
                          </span>
                          <span className="text-[9px] font-mono text-slate-500 shrink-0">
                            ({group.totalCount})
                          </span>
                        </button>
                      </div>
                    )}

                    {!isCollapsed && (
                      <div className="space-y-1.5">
                        {group.items.length === 0 &&
                        (group.kind === "category" || group.kind === "uncategorized") ? (
                          <div
                            onDragOver={(e) => {
                              if (!isBlueprintDragEvent(e)) return;
                              e.preventDefault();
                              e.stopPropagation();
                              if (dragOverGroupKey !== group.key) {
                                setDragOverGroupKey(group.key);
                              }
                            }}
                            onDragLeave={(e) => {
                              if (
                                dragOverGroupKey === group.key &&
                                !e.currentTarget.contains(e.relatedTarget as Node | null)
                              ) {
                                setDragOverGroupKey(null);
                              }
                            }}
                            onDrop={(e) =>
                              void handleDropOnGroupHeader(e, group.kind, group.categoryName)
                            }
                            className={`px-2.5 py-2 rounded-lg border border-dashed text-[10px] text-center transition-colors ${
                              isGroupDropHighlight
                                ? "border-indigo-400 bg-indigo-950/40 text-indigo-200"
                                : "border-slate-800 bg-slate-950/30 text-slate-500"
                            }`}
                          >
                            Drop blueprint here
                          </div>
                        ) : (
                          group.items.map((bp, idx) => {
                            const isSel = bp.metadata.id === selectedBlueprintId;
                            const isPinned = pinnedSet.has(bp.metadata.id);
                            const isDragging = draggingBlueprintId === bp.metadata.id;
                            const isDropBefore =
                              dropTarget?.id === bp.metadata.id &&
                              dropTarget.position === "before";
                            const isDropAfter =
                              dropTarget?.id === bp.metadata.id &&
                              dropTarget.position === "after";
                            const canonicalCat = resolveCanonicalCategory(
                              bp.metadata.category,
                              categories
                            );
                            const showCategoryPill =
                              (group.kind === "pinned" || group.kind === "filtered") &&
                              canonicalCat !== null;
                            const tags = bp.metadata.tags || [];
                            const visibleTags = tags.slice(0, 2);
                            const extraTagCount = tags.length - visibleTags.length;

                            return (
                              <div
                                key={`${group.key}:${bp.metadata.id}`}
                                draggable
                                onDragStart={(e) => {
                                  e.stopPropagation();
                                  setDraggingBlueprintId(bp.metadata.id);
                                  e.dataTransfer.setData(BP_DRAG_MIME, bp.metadata.id);
                                  e.dataTransfer.effectAllowed = "move";
                                }}
                                onDragOver={(e) => {
                                  if (!isBlueprintDragEvent(e)) return;
                                  e.preventDefault();
                                  e.stopPropagation();
                                  if (draggingBlueprintId === bp.metadata.id) return;
                                  const rect = e.currentTarget.getBoundingClientRect();
                                  const position: "before" | "after" =
                                    e.clientY < rect.top + rect.height / 2
                                      ? "before"
                                      : "after";
                                  setDropTarget((prev) =>
                                    prev?.id === bp.metadata.id &&
                                    prev.position === position
                                      ? prev
                                      : { id: bp.metadata.id, position }
                                  );
                                }}
                                onDragLeave={(e) => {
                                  if (
                                    !e.currentTarget.contains(
                                      e.relatedTarget as Node | null
                                    )
                                  ) {
                                    setDropTarget((prev) =>
                                      prev?.id === bp.metadata.id ? null : prev
                                    );
                                  }
                                }}
                                onDrop={(e) => {
                                  const rect = e.currentTarget.getBoundingClientRect();
                                  const position: "before" | "after" =
                                    e.clientY < rect.top + rect.height / 2
                                      ? "before"
                                      : "after";
                                  void handleDropOnBlueprintCard(
                                    e,
                                    bp,
                                    group.kind,
                                    position
                                  );
                                }}
                                onDragEnd={resetBlueprintDragState}
                                onClick={() => onSelectBlueprint(bp.metadata.id)}
                                className={`relative w-full text-left px-2 py-2 rounded-lg border transition-all cursor-pointer group ${
                                  isDragging
                                    ? "opacity-40 bg-slate-900 border-slate-700"
                                    : isSel
                                      ? "bg-indigo-950/75 border-indigo-500/80 text-white shadow-sm"
                                      : "bg-slate-950/60 border-slate-800/90 text-slate-300 hover:border-slate-700 hover:bg-slate-900/80"
                                } ${isDropBefore ? "border-t-2 border-t-indigo-400" : ""} ${
                                  isDropAfter ? "border-b-2 border-b-indigo-400" : ""
                                }`}
                              >
                                {/* Top Row */}
                                <div className="flex items-center justify-between gap-1.5">
                                  <div className="flex items-center gap-1 min-w-0 flex-1">
                                    <GripVertical className="w-3 h-3 text-slate-600 group-hover:text-slate-400 shrink-0 cursor-grab active:cursor-grabbing" />
                                    {isPinned && (
                                      <Pin
                                        className="w-3 h-3 text-amber-400 shrink-0"
                                        aria-label="Pinned"
                                      />
                                    )}
                                    <span className="font-semibold text-xs truncate">
                                      {bp.metadata.name}
                                    </span>
                                  </div>
                                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800/90 text-indigo-300 shrink-0">
                                    v{bp.metadata.version}
                                  </span>
                                </div>

                                {/* Optional Category & Tags Row */}
                                {(showCategoryPill || visibleTags.length > 0) && (
                                  <div
                                    className="mt-1 flex flex-wrap items-center gap-1 pl-4"
                                    title={tags.length > 0 ? tags.join(", ") : undefined}
                                  >
                                    {showCategoryPill && (
                                      <span className="px-1.5 py-0.2 rounded bg-indigo-950/90 border border-indigo-700/50 text-indigo-200 text-[9px] font-medium truncate max-w-[120px]">
                                        {canonicalCat}
                                      </span>
                                    )}
                                    {visibleTags.map((tag) => (
                                      <span
                                        key={tag}
                                        className="px-1.5 py-0.2 rounded bg-slate-800/80 text-slate-400 text-[9px] truncate max-w-[80px]"
                                      >
                                        #{tag}
                                      </span>
                                    ))}
                                    {extraTagCount > 0 && (
                                      <span className="px-1 py-0.2 rounded bg-slate-800/60 text-slate-500 text-[9px]">
                                        +{extraTagCount}
                                      </span>
                                    )}
                                  </div>
                                )}

                                {/* Bottom Row */}
                                <div className="mt-1.5 flex items-center justify-between gap-1 pl-4">
                                  <span className="text-[10px] text-slate-400 truncate min-w-0">
                                    {bp.topology.pattern} · {bp.subagents.length} agent
                                    {bp.subagents.length === 1 ? "" : "s"} · {bp.hooks.length}{" "}
                                    hook{bp.hooks.length === 1 ? "" : "s"}
                                  </span>
                                  <div className="flex items-center gap-0.5 shrink-0">
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        void onTogglePin(bp.metadata.id, !isPinned);
                                      }}
                                      aria-label={
                                        isPinned
                                          ? `Unpin ${bp.metadata.name}`
                                          : `Pin ${bp.metadata.name}`
                                      }
                                      title={isPinned ? "Unpin blueprint" : "Pin to top"}
                                      className={`p-0.5 rounded transition-colors cursor-pointer ${
                                        isPinned
                                          ? "text-amber-400 hover:bg-amber-950/70 hover:text-amber-200"
                                          : "text-slate-500 hover:bg-slate-800 hover:text-amber-300"
                                      }`}
                                    >
                                      {isPinned ? (
                                        <PinOff className="w-3 h-3" />
                                      ) : (
                                        <Pin className="w-3 h-3" />
                                      )}
                                    </button>
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        const nextOrder = computeStepMoveIds(
                                          fullOrder,
                                          groupIds,
                                          bp.metadata.id,
                                          -1
                                        );
                                        if (nextOrder) void onReorderBlueprints(nextOrder);
                                      }}
                                      disabled={idx === 0}
                                      aria-label={`Move ${bp.metadata.name} up`}
                                      title="Move up"
                                      className="p-0.5 rounded text-slate-500 hover:bg-slate-800 hover:text-slate-200 disabled:opacity-25 disabled:cursor-not-allowed cursor-pointer"
                                    >
                                      <ArrowUp className="w-3 h-3" />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        const nextOrder = computeStepMoveIds(
                                          fullOrder,
                                          groupIds,
                                          bp.metadata.id,
                                          1
                                        );
                                        if (nextOrder) void onReorderBlueprints(nextOrder);
                                      }}
                                      disabled={idx === group.items.length - 1}
                                      aria-label={`Move ${bp.metadata.name} down`}
                                      title="Move down"
                                      className="p-0.5 rounded text-slate-500 hover:bg-slate-800 hover:text-slate-200 disabled:opacity-25 disabled:cursor-not-allowed cursor-pointer"
                                    >
                                      <ArrowDown className="w-3 h-3" />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        onOpenMetadataModal(bp.metadata.id);
                                      }}
                                      aria-label={`Edit details for ${bp.metadata.name}`}
                                      title="Edit details, category, tags, or clone"
                                      className="p-0.5 rounded text-slate-500 hover:bg-slate-800 hover:text-cyan-300 transition-colors cursor-pointer"
                                    >
                                      <SlidersHorizontal className="w-3 h-3" />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        void onDeleteBlueprint(bp);
                                      }}
                                      aria-label={`Delete ${bp.metadata.name}`}
                                      title={`Delete '${bp.metadata.name}'`}
                                      className="p-0.5 rounded text-slate-500 hover:bg-rose-950 hover:text-rose-400 transition-colors cursor-pointer"
                                    >
                                      <Trash2 className="w-3 h-3" />
                                    </button>
                                  </div>
                                </div>
                              </div>
                            );
                          })
                        )}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
