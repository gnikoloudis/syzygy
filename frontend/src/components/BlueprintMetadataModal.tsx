import React, { useEffect, useState } from "react";
import { Copy, Pin, Plus, SlidersHorizontal, X } from "lucide-react";
import type {
  AgentArchitecture,
  CloneBlueprintRequest,
  PatchBlueprintMetadataRequest,
} from "../types";
import {
  resolveCanonicalCategory,
  slugifyBlueprintId,
} from "../utils/blueprintOrganization";

export interface BlueprintMetadataModalProps {
  isOpen: boolean;
  blueprint: AgentArchitecture | null;
  categories: string[];
  isPinned: boolean;
  existingBlueprintIds: string[];
  onClose: () => void;
  onSave: (id: string, patch: PatchBlueprintMetadataRequest) => Promise<void>;
  onClone: (id: string, payload: CloneBlueprintRequest) => Promise<void>;
  onCreateCategory: (name: string) => Promise<void>;
}

function dedupeTagsCaseInsensitive(items: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of items) {
    const cleaned = raw.trim();
    if (!cleaned) continue;
    const lowered = cleaned.toLowerCase();
    if (seen.has(lowered)) continue;
    seen.add(lowered);
    out.push(cleaned);
  }
  return out;
}

function tagsEqual(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((val, idx) => val === b[idx]);
}

function computeNextCloneSlug(sourceId: string, existingIds: string[]): string {
  const existingSet = new Set(existingIds);
  const base = slugifyBlueprintId(sourceId.replace(/-copy(?:-\d+)?$/i, "") || sourceId);
  const first = `${base}-copy`;
  if (!existingSet.has(first)) return first;
  let idx = 2;
  while (existingSet.has(`${base}-copy-${idx}`)) {
    idx += 1;
  }
  return `${base}-copy-${idx}`;
}

export function BlueprintMetadataModal({
  isOpen,
  blueprint,
  categories,
  isPinned,
  existingBlueprintIds,
  onClose,
  onSave,
  onClone,
  onCreateCategory,
}: BlueprintMetadataModalProps) {
  const [name, setName] = useState<string>("");
  const [version, setVersion] = useState<string>("1.0.0");
  const [category, setCategory] = useState<string>("");
  const [description, setDescription] = useState<string>("");
  const [tags, setTags] = useState<string[]>([]);
  const [tagInput, setTagInput] = useState<string>("");
  const [pinned, setPinned] = useState<boolean>(false);

  const [showNewCategory, setShowNewCategory] = useState<boolean>(false);
  const [newCategoryDraft, setNewCategoryDraft] = useState<string>("");
  const [isCreatingCategory, setIsCreatingCategory] = useState<boolean>(false);

  const [showCloneBar, setShowCloneBar] = useState<boolean>(false);
  const [cloneName, setCloneName] = useState<string>("");
  const [cloneId, setCloneId] = useState<string>("");
  const [cloneIdTouched, setCloneIdTouched] = useState<boolean>(false);

  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  useEffect(() => {
    if (!isOpen || !blueprint) return;
    setName(blueprint.metadata.name);
    setVersion(blueprint.metadata.version || "1.0.0");
    setCategory(resolveCanonicalCategory(blueprint.metadata.category, categories) ?? "");
    setDescription(blueprint.metadata.description || "");
    setTags(dedupeTagsCaseInsensitive(blueprint.metadata.tags || []));
    setTagInput("");
    setPinned(isPinned);
    setShowNewCategory(false);
    setNewCategoryDraft("");
    setShowCloneBar(false);
    setCloneName(`${blueprint.metadata.name} (Copy)`);
    setCloneId(computeNextCloneSlug(blueprint.metadata.id, existingBlueprintIds));
    setCloneIdTouched(false);
    setError(null);
    setIsSubmitting(false);
  }, [isOpen, blueprint?.metadata.id]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [isOpen, onClose]);

  if (!isOpen || !blueprint) return null;

  const commitPendingTags = (currentTags: string[], rawDraft: string): string[] => {
    const pieces = rawDraft
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (pieces.length === 0) return currentTags;
    return dedupeTagsCaseInsensitive([...currentTags, ...pieces]);
  };

  const handleTagInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      if (tagInput.trim()) {
        setTags((prev) => commitPendingTags(prev, tagInput));
        setTagInput("");
      }
    } else if (e.key === "Backspace" && !tagInput && tags.length > 0) {
      setTags((prev) => prev.slice(0, -1));
    }
  };

  const handleQuickCreateCategory = async () => {
    const cleaned = newCategoryDraft.trim();
    if (!cleaned) {
      setError("Category name cannot be empty.");
      return;
    }
    setError(null);
    setIsCreatingCategory(true);
    try {
      await onCreateCategory(cleaned);
      setCategory(cleaned);
      setNewCategoryDraft("");
      setShowNewCategory(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create category");
    } finally {
      setIsCreatingCategory(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanName = name.trim();
    if (!cleanName) {
      setError("Blueprint name is required.");
      return;
    }
    const cleanVersion = version.trim() || "1.0.0";
    const cleanDescription = description.trim();
    const finalTags = commitPendingTags(tags, tagInput);
    const initialTags = dedupeTagsCaseInsensitive(blueprint.metadata.tags || []);
    const initialCat = resolveCanonicalCategory(blueprint.metadata.category, categories) ?? "";
    const nextCat = category.trim();

    const patch: PatchBlueprintMetadataRequest = {};
    if (cleanName !== blueprint.metadata.name) patch.name = cleanName;
    if (cleanVersion !== (blueprint.metadata.version || "1.0.0")) {
      patch.version = cleanVersion;
    }
    if (cleanDescription !== (blueprint.metadata.description || "").trim()) {
      patch.description = cleanDescription;
    }
    if (nextCat !== initialCat) {
      patch.category = nextCat ? nextCat : null;
    }
    if (!tagsEqual(finalTags, initialTags)) {
      patch.tags = finalTags;
    }
    if (pinned !== isPinned) {
      patch.pinned = pinned;
    }

    if (Object.keys(patch).length === 0) {
      onClose();
      return;
    }

    setError(null);
    setIsSubmitting(true);
    try {
      await onSave(blueprint.metadata.id, patch);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update blueprint metadata");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleConfirmClone = async () => {
    const cleanCloneName = cloneName.trim() || `${blueprint.metadata.name} (Copy)`;
    const cleanCloneId = slugifyBlueprintId(cloneId || cleanCloneName);
    if (existingBlueprintIds.includes(cleanCloneId)) {
      setError(`Blueprint ID '${cleanCloneId}' already exists. Pick a unique ID.`);
      return;
    }
    const finalTags = commitPendingTags(tags, tagInput);
    const cleanCat = category.trim();
    setError(null);
    setIsSubmitting(true);
    try {
      await onClone(blueprint.metadata.id, {
        id: cleanCloneId,
        name: cleanCloneName,
        version: version.trim() || blueprint.metadata.version || "1.0.0",
        description: description.trim(),
        category: cleanCat ? cleanCat : null,
        tags: finalTags,
        pinned,
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to clone blueprint");
    } finally {
      setIsSubmitting(false);
    }
  };

  const availableCategories =
    category && !categories.some((c) => c.toLowerCase() === category.toLowerCase())
      ? [...categories, category]
      : categories;

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="blueprint-metadata-modal-title"
        className="w-full max-w-lg rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden text-xs text-slate-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between gap-3 bg-slate-900/90">
          <div className="flex items-center gap-2 min-w-0">
            <SlidersHorizontal className="w-4 h-4 text-indigo-400 shrink-0" />
            <h2
              id="blueprint-metadata-modal-title"
              className="text-sm font-bold text-white truncate"
            >
              Blueprint Details
            </h2>
            <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-indigo-300 truncate max-w-[160px]">
              {blueprint.metadata.id}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSave} className="p-5 space-y-4">
          {/* Name + Version */}
          <div className="grid grid-cols-3 gap-3">
            <label className="col-span-2 space-y-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Name *
              </span>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 focus:border-indigo-500 rounded-lg px-2.5 py-1.5 text-xs text-white focus:outline-none"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Version
              </span>
              <input
                type="text"
                value={version}
                onChange={(e) => setVersion(e.target.value)}
                placeholder="1.0.0"
                className="w-full bg-slate-950 border border-slate-800 focus:border-indigo-500 rounded-lg px-2.5 py-1.5 text-xs font-mono text-white focus:outline-none"
              />
            </label>
          </div>

          {/* Category + Quick Create */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label
                htmlFor="bp-meta-category"
                className="text-[10px] font-bold uppercase tracking-wider text-slate-400"
              >
                Category
              </label>
              <button
                type="button"
                onClick={() => setShowNewCategory((prev) => !prev)}
                className="flex items-center gap-0.5 text-[10px] font-semibold text-indigo-400 hover:text-indigo-300 cursor-pointer"
              >
                <Plus className="w-3 h-3" /> New Category
              </button>
            </div>
            <select
              id="bp-meta-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 focus:border-indigo-500 rounded-lg px-2.5 py-1.5 text-xs text-white focus:outline-none"
            >
              <option value="">Uncategorized</option>
              {availableCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>

            {showNewCategory && (
              <div className="flex items-center gap-1.5 pt-1">
                <input
                  autoFocus
                  type="text"
                  value={newCategoryDraft}
                  onChange={(e) => setNewCategoryDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      void handleQuickCreateCategory();
                    }
                  }}
                  placeholder="Enter new category name…"
                  aria-label="Quick create category name"
                  className="flex-1 bg-slate-950 border border-indigo-500/70 rounded-lg px-2.5 py-1 text-xs text-white focus:outline-none"
                />
                <button
                  type="button"
                  disabled={isCreatingCategory}
                  onClick={() => void handleQuickCreateCategory()}
                  className="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-[11px] font-semibold cursor-pointer"
                >
                  Create
                </button>
              </div>
            )}
          </div>

          {/* Tags Pill Editor */}
          <div className="space-y-1.5">
            <label
              htmlFor="bp-meta-tag-input"
              className="text-[10px] font-bold uppercase tracking-wider text-slate-400"
            >
              Tags
            </label>
            <div className="flex flex-wrap items-center gap-1.5 p-2 rounded-lg bg-slate-950 border border-slate-800 focus-within:border-indigo-500 min-h-[40px]">
              {tags.map((tag) => (
                <span
                  key={tag}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-950/90 border border-indigo-700/60 text-indigo-200 text-[10px]"
                >
                  #{tag}
                  <button
                    type="button"
                    onClick={() => setTags((prev) => prev.filter((t) => t !== tag))}
                    aria-label={`Remove tag ${tag}`}
                    className="text-indigo-400 hover:text-white cursor-pointer"
                  >
                    <X className="w-2.5 h-2.5" />
                  </button>
                </span>
              ))}
              <input
                id="bp-meta-tag-input"
                type="text"
                value={tagInput}
                onChange={(e) => {
                  const val = e.target.value;
                  if (val.includes(",")) {
                    setTags((prev) => commitPendingTags(prev, val));
                    setTagInput("");
                  } else {
                    setTagInput(val);
                  }
                }}
                onKeyDown={handleTagInputKeyDown}
                placeholder="Type tag & press Enter…"
                className="flex-1 min-w-[120px] bg-transparent text-xs text-white placeholder:text-slate-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Description */}
          <label className="block space-y-1">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Description
            </span>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Summarize this architecture's purpose and workflow…"
              className="w-full bg-slate-950 border border-slate-800 focus:border-indigo-500 rounded-lg px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:outline-none resize-y"
            />
          </label>

          {/* Pin Toggle */}
          <label className="flex items-center gap-2 p-2.5 rounded-lg bg-slate-950 border border-slate-800 cursor-pointer">
            <input
              type="checkbox"
              checked={pinned}
              onChange={(e) => setPinned(e.target.checked)}
              className="accent-amber-500"
            />
            <Pin className="w-3.5 h-3.5 text-amber-400 shrink-0" />
            <span className="text-xs text-slate-200">
              Pin to top of Blueprints sidebar
            </span>
          </label>

          {/* Inline Clone Drawer */}
          {showCloneBar && (
            <div className="p-3 rounded-xl bg-slate-950/90 border border-cyan-700/60 space-y-2.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-cyan-300">
                Clone Blueprint
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="space-y-1">
                  <span className="text-[10px] text-slate-400">Clone Name</span>
                  <input
                    type="text"
                    value={cloneName}
                    onChange={(e) => {
                      const val = e.target.value;
                      setCloneName(val);
                      if (!cloneIdTouched) {
                        setCloneId(slugifyBlueprintId(val));
                      }
                    }}
                    className="w-full bg-slate-900 border border-slate-700 focus:border-cyan-500 rounded px-2 py-1 text-xs text-white focus:outline-none"
                  />
                </label>
                <label className="space-y-1">
                  <span className="text-[10px] text-slate-400">Clone ID</span>
                  <input
                    type="text"
                    value={cloneId}
                    onChange={(e) => {
                      setCloneIdTouched(true);
                      setCloneId(e.target.value);
                    }}
                    className="w-full bg-slate-900 border border-slate-700 focus:border-cyan-500 rounded px-2 py-1 text-xs font-mono text-white focus:outline-none"
                  />
                </label>
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCloneBar(false)}
                  className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px] cursor-pointer"
                >
                  Cancel Clone
                </button>
                <button
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => void handleConfirmClone()}
                  className="px-3 py-1 rounded bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-[11px] font-semibold cursor-pointer"
                >
                  Confirm Clone
                </button>
              </div>
            </div>
          )}

          {error && (
            <div className="p-2.5 rounded-lg bg-rose-950/75 border border-rose-700/70 text-rose-200 text-[11px]">
              {error}
            </div>
          )}

          {/* Footer */}
          <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-800">
            <button
              type="button"
              onClick={() => {
                setError(null);
                setShowCloneBar((prev) => !prev);
              }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-cyan-300 font-semibold cursor-pointer"
            >
              <Copy className="w-3.5 h-3.5" /> Clone Blueprint
            </button>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-semibold cursor-pointer"
              >
                {isSubmitting ? "Saving…" : "Save Changes"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
