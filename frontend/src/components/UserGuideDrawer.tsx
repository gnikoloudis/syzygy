import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronRight,
  Compass,
  Copy,
  Layers,
  Maximize2,
  Minimize2,
  Search,
  Sparkles,
  Terminal,
  X,
} from "lucide-react";
import {
  type AudienceMode,
  CANONICAL_PATTERN_GUIDE_LIST,
  EDGE_TYPE_GUIDE_LIST,
  GLOSSARY_ENTRIES,
  type GlossaryCategory,
  type GuideCodeSnippet,
  type GuideTabId,
  PATTERN_DECISION_OPTIONS,
  QUICKSTART_PIPELINE_STEPS,
  TAB_TO_GUIDE_CHAPTER,
  USER_GUIDE_CHAPTERS,
  type UserGuideChapterId,
  searchUserGuide,
} from "../data/userGuideContent";
import type { TopologyPattern } from "../types";
import { PATTERN_META } from "../utils/patterns";

export interface UserGuideDrawerProps {
  isOpen: boolean;
  initialChapter: UserGuideChapterId | null;
  activeTab: GuideTabId;
  onClose: () => void;
  onNavigateTab: (tab: GuideTabId) => void;
  onOpenPatternGallery: (patternId: TopologyPattern) => void;
}

const AUDIENCE_STORAGE_KEY = "hf_guide_audience_mode";

const TAB_DISPLAY_LABELS: Record<GuideTabId, string> = {
  studio: "1. Architecture Studio",
  tasks: "2. Benchmark Tasks",
  runner: "3. Execute & Trace",
  evaluation: "4. Evaluation Scorecard",
  compare: "5. A/B Matrix",
  advisor: "6. AI Advisor",
};

const GLOSSARY_CATEGORIES: Array<"All" | GlossaryCategory> = [
  "All",
  "Core",
  "Topology",
  "Evaluation",
  "MCP & Harness",
];

function readInitialAudienceMode(): AudienceMode {
  try {
    const saved = localStorage.getItem(AUDIENCE_STORAGE_KEY);
    if (saved === "practical" || saved === "technical") {
      return saved;
    }
  } catch {
    // ignore storage errors
  }
  return "practical";
}

function fallbackCopyText(text: string): boolean {
  try {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    textarea.style.pointerEvents = "none";
    document.body.appendChild(textarea);
    textarea.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(textarea);
    return ok;
  } catch {
    return false;
  }
}

export const UserGuideDrawer: React.FC<UserGuideDrawerProps> = ({
  isOpen,
  initialChapter,
  activeTab,
  onClose,
  onNavigateTab,
  onOpenPatternGallery,
}) => {
  const [selectedChapterId, setSelectedChapterId] = useState<UserGuideChapterId>(
    () => initialChapter || TAB_TO_GUIDE_CHAPTER[activeTab]
  );
  const [audienceMode, setAudienceMode] = useState<AudienceMode>(
    readInitialAudienceMode
  );
  const [isExpanded, setIsExpanded] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [selectedDecisionId, setSelectedDecisionId] = useState<string>(
    () => PATTERN_DECISION_OPTIONS[0]?.id || "parallel-fanout"
  );
  const [glossaryCategory, setGlossaryCategory] = useState<
    "All" | GlossaryCategory
  >("All");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [pendingScrollTarget, setPendingScrollTarget] = useState<string | null>(
    null
  );

  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const readingStageRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (isOpen) {
      setSelectedChapterId(initialChapter || TAB_TO_GUIDE_CHAPTER[activeTab]);
    }
    // Sync only when opening or when initialChapter explicitly updates
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, initialChapter]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!pendingScrollTarget) return;
    const raf = requestAnimationFrame(() => {
      const el = document.getElementById(pendingScrollTarget);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      setPendingScrollTarget(null);
    });
    return () => cancelAnimationFrame(raf);
  }, [pendingScrollTarget, selectedChapterId]);

  const handleSetAudienceMode = useCallback((nextMode: AudienceMode) => {
    setAudienceMode(nextMode);
    try {
      localStorage.setItem(AUDIENCE_STORAGE_KEY, nextMode);
    } catch {
      // ignore storage errors
    }
  }, []);

  const handleCopySnippet = useCallback(async (key: string, code: string) => {
    let copied = false;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(code);
        copied = true;
      } else {
        copied = fallbackCopyText(code);
      }
    } catch {
      copied = fallbackCopyText(code);
    }
    if (!copied) return;
    setCopiedKey(key);
    if (copyTimerRef.current) {
      clearTimeout(copyTimerRef.current);
    }
    copyTimerRef.current = setTimeout(() => {
      setCopiedKey((curr) => (curr === key ? null : curr));
    }, 2000);
  }, []);

  const handleSelectChapter = useCallback((chapterId: UserGuideChapterId) => {
    setSelectedChapterId(chapterId);
    readingStageRef.current?.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const handleJumpToSection = useCallback(
    (chapterId: UserGuideChapterId, sectionId?: string) => {
      setSelectedChapterId(chapterId);
      if (sectionId) {
        setPendingScrollTarget(`guide-section-${sectionId}`);
      } else {
        readingStageRef.current?.scrollTo({ top: 0, behavior: "smooth" });
      }
    },
    []
  );

  const handleJumpToGlossary = useCallback((category?: GlossaryCategory) => {
    setSelectedChapterId("troubleshooting");
    setGlossaryCategory(category || "All");
    setPendingScrollTarget("guide-glossary-section");
  }, []);

  const activeChapter = useMemo(
    () =>
      USER_GUIDE_CHAPTERS.find((c) => c.id === selectedChapterId) ||
      USER_GUIDE_CHAPTERS[0],
    [selectedChapterId]
  );

  const trimmedQuery = searchQuery.trim();
  const searchResults = useMemo(
    () => searchUserGuide(trimmedQuery),
    [trimmedQuery]
  );

  const chapterMatchMap = useMemo(() => {
    const map = new Map<UserGuideChapterId, number>();
    for (const match of searchResults.chapterMatches) {
      const count =
        match.matchedSectionIds.length > 0 ? match.matchedSectionIds.length : 1;
      map.set(match.chapterId, count);
    }
    if (searchResults.glossaryMatches.length > 0) {
      map.set(
        "troubleshooting",
        (map.get("troubleshooting") || 0) + searchResults.glossaryMatches.length
      );
    }
    return map;
  }, [searchResults]);

  const highlightedSectionIds = useMemo(() => {
    const match = searchResults.chapterMatches.find(
      (m) => m.chapterId === activeChapter.id
    );
    return new Set(match?.matchedSectionIds || []);
  }, [searchResults, activeChapter.id]);

  const totalMatchesCount =
    searchResults.chapterMatches.length + searchResults.glossaryMatches.length;

  const selectedDecisionOption = useMemo(
    () =>
      PATTERN_DECISION_OPTIONS.find((opt) => opt.id === selectedDecisionId) ||
      PATTERN_DECISION_OPTIONS[0],
    [selectedDecisionId]
  );

  const filteredGlossary = useMemo(() => {
    const base =
      glossaryCategory === "All"
        ? GLOSSARY_ENTRIES
        : GLOSSARY_ENTRIES.filter((entry) => entry.category === glossaryCategory);
    return [...base].sort((a, b) => a.term.localeCompare(b.term));
  }, [glossaryCategory]);

  const renderCodeSnippet = (snippet: GuideCodeSnippet) => {
    const isCopied = copiedKey === snippet.id;
    return (
      <div
        key={snippet.id}
        className="rounded-xl bg-slate-950 border border-slate-800 overflow-hidden"
      >
        <div className="px-3 py-2 bg-slate-900/90 border-b border-slate-800 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <Terminal className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
            <span className="text-[11px] font-semibold text-slate-200 truncate">
              {snippet.title}
            </span>
            <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 rounded bg-slate-800 text-slate-400 border border-slate-700/70">
              {snippet.language}
            </span>
          </div>
          <button
            type="button"
            onClick={() => handleCopySnippet(snippet.id, snippet.code)}
            className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-semibold border transition-colors cursor-pointer shrink-0 ${
              isCopied
                ? "bg-emerald-950/90 border-emerald-600/70 text-emerald-300"
                : "bg-slate-900 hover:bg-slate-800 border-slate-700 text-slate-300 hover:text-white"
            }`}
          >
            {isCopied ? (
              <>
                <Check className="w-3 h-3" />
                Copied
              </>
            ) : (
              <>
                <Copy className="w-3 h-3" />
                Copy
              </>
            )}
          </button>
        </div>
        <pre className="p-3.5 font-mono text-[11px] text-cyan-200 leading-relaxed overflow-x-auto whitespace-pre">
          {snippet.code}
        </pre>
        {snippet.caption && (
          <div className="px-3 py-1.5 border-t border-slate-800/80 text-[10px] text-slate-400">
            {snippet.caption}
          </div>
        )}
      </div>
    );
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex justify-end"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Syzygy Harness User Guide"
        onClick={(e) => e.stopPropagation()}
        className={`w-full ${
          isExpanded ? "max-w-6xl" : "max-w-3xl"
        } h-full bg-slate-950 border-l border-slate-800 shadow-2xl flex flex-col transition-all duration-200`}
      >
        {/* Top Drawer Header */}
        <header className="px-4 py-3 border-b border-slate-800 bg-slate-900/95 flex items-center justify-between gap-3 flex-wrap shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-indigo-500/25 to-cyan-500/25 border border-indigo-500/40 flex items-center justify-center shrink-0">
              <BookOpen className="w-4 h-4 text-cyan-300" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-sm font-bold text-white tracking-tight">
                  Syzygy Harness User Guide
                </h2>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-950/90 text-indigo-300 border border-indigo-700/60">
                  Tab: {TAB_DISPLAY_LABELS[activeTab]}
                </span>
              </div>
              <p className="text-[11px] text-slate-400 truncate">
                Interactive reference for visual architecture design, deterministic verifiers, MCP tools &amp; evaluation
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            {/* Search Input */}
            <div className="relative flex items-center">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search guide, patterns, CLI..."
                aria-label="Search User Guide"
                className="w-56 bg-slate-950 border border-slate-700 focus:border-cyan-500 rounded-lg pl-8 pr-16 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none"
              />
              {trimmedQuery && (
                <div className="absolute right-1.5 flex items-center gap-1">
                  <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                    {totalMatchesCount}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSearchQuery("")}
                    className="p-0.5 rounded text-slate-400 hover:text-white cursor-pointer"
                    aria-label="Clear search"
                    title="Clear search"
                  >
                    <X className="w-3 h-3" />
                  </button>
                </div>
              )}
            </div>

            {/* Audience Mode Segmented Pill Toggle */}
            <div
              className="flex items-center bg-slate-950 p-0.5 rounded-lg border border-slate-800 text-[11px]"
              role="group"
              aria-label="Audience mode"
            >
              <button
                type="button"
                onClick={() => handleSetAudienceMode("practical")}
                className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                  audienceMode === "practical"
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Practical
              </button>
              <button
                type="button"
                onClick={() => handleSetAudienceMode("technical")}
                className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                  audienceMode === "technical"
                    ? "bg-cyan-600 text-white shadow-sm"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Technical
              </button>
            </div>

            {/* Width Expand / Collapse */}
            <button
              type="button"
              onClick={() => setIsExpanded((v) => !v)}
              className="p-1.5 rounded-lg bg-slate-950 border border-slate-700 hover:border-indigo-500 text-slate-300 hover:text-white transition-colors cursor-pointer"
              title={isExpanded ? "Compact drawer width" : "Expand drawer width"}
              aria-label={
                isExpanded ? "Compact drawer width" : "Expand drawer width"
              }
            >
              {isExpanded ? (
                <Minimize2 className="w-3.5 h-3.5" />
              ) : (
                <Maximize2 className="w-3.5 h-3.5" />
              )}
            </button>

            {/* Close */}
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg bg-slate-950 border border-slate-700 hover:border-rose-500/70 text-slate-300 hover:text-white transition-colors cursor-pointer"
              title="Close User Guide (Esc)"
              aria-label="Close User Guide"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        {/* Body: Left Chapter Rail + Right Reading Stage */}
        <div className="flex-1 flex overflow-hidden">
          {/* Left Chapter Rail */}
          <aside className="w-60 shrink-0 border-r border-slate-800 bg-slate-900/60 flex flex-col justify-between overflow-y-auto">
            <nav className="p-2.5 space-y-1" aria-label="Guide chapters">
              {USER_GUIDE_CHAPTERS.map((chapter) => {
                const isActive = chapter.id === activeChapter.id;
                const matchCount = chapterMatchMap.get(chapter.id) || 0;
                return (
                  <button
                    key={chapter.id}
                    type="button"
                    onClick={() => handleSelectChapter(chapter.id)}
                    className={`w-full text-left px-3 py-2.5 rounded-xl border-l-2 transition-all flex items-center justify-between gap-2 cursor-pointer ${
                      isActive
                        ? "border-indigo-400 bg-indigo-950/60 text-white shadow-sm"
                        : "border-transparent text-slate-300 hover:bg-slate-800/60 hover:text-white"
                    }`}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className={`font-mono text-[10px] px-1.5 py-0.5 rounded tabular-nums ${
                          isActive
                            ? "bg-indigo-600/40 text-cyan-300 border border-indigo-400/40"
                            : "bg-slate-950 text-slate-500 border border-slate-800"
                        }`}
                      >
                        {chapter.order}
                      </span>
                      <span className="text-xs font-medium truncate">
                        {chapter.shortTitle}
                      </span>
                    </div>
                    {trimmedQuery && matchCount > 0 && (
                      <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-cyan-950 text-cyan-300 border border-cyan-700/60 shrink-0">
                        {matchCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            <div className="p-3 border-t border-slate-800 bg-slate-950/60 space-y-1.5 text-[10px] text-slate-400">
              <div className="flex items-center justify-between">
                <span>Mode</span>
                <span
                  className={`font-semibold ${
                    audienceMode === "technical"
                      ? "text-cyan-300"
                      : "text-indigo-300"
                  }`}
                >
                  {audienceMode === "technical" ? "Technical" : "Practical"}
                </span>
              </div>
              <div className="font-mono text-slate-500">
                ? toggle · Esc close
              </div>
            </div>
          </aside>

          {/* Right Reading Stage */}
          <div
            ref={readingStageRef}
            className="flex-1 overflow-y-auto p-6 space-y-6 bg-slate-950"
          >
            {/* Live Search Results Panel */}
            {trimmedQuery && (
              <section className="p-4 rounded-2xl bg-slate-900/90 border border-cyan-700/50 space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center gap-1.5">
                    <Search className="w-3.5 h-3.5" />
                    Search Results for &ldquo;{trimmedQuery}&rdquo; (
                    {searchResults.chapterMatches.length} chapter
                    {searchResults.chapterMatches.length === 1 ? "" : "s"} ·{" "}
                    {searchResults.glossaryMatches.length} glossary term
                    {searchResults.glossaryMatches.length === 1 ? "" : "s"})
                  </div>
                  <button
                    type="button"
                    onClick={() => setSearchQuery("")}
                    className="px-2.5 py-1 rounded-lg bg-slate-950 hover:bg-slate-800 border border-slate-700 text-[11px] font-semibold text-slate-300 hover:text-white cursor-pointer"
                  >
                    Clear Search
                  </button>
                </div>

                {totalMatchesCount === 0 ? (
                  <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-2">
                    <p className="text-xs text-slate-300">
                      No chapters or glossary terms matched &ldquo;{trimmedQuery}
                      &rdquo;. Try searching for{" "}
                      <span className="font-mono text-cyan-300">
                        swarm-p2p
                      </span>
                      ,{" "}
                      <span className="font-mono text-cyan-300">
                        pytest_pass
                      </span>
                      ,{" "}
                      <span className="font-mono text-cyan-300">
                        role_id
                      </span>
                      , or{" "}
                      <span className="font-mono text-cyan-300">mcp</span>.
                    </p>
                    <button
                      type="button"
                      onClick={() => setSearchQuery("")}
                      className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold cursor-pointer"
                    >
                      Clear Search
                    </button>
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {searchResults.chapterMatches.length > 0 && (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {searchResults.chapterMatches.map((match) => (
                          <div
                            key={match.chapterId}
                            className="p-3 rounded-xl bg-slate-950 border border-slate-800 hover:border-cyan-600/60 transition-colors space-y-1.5"
                          >
                            <button
                              type="button"
                              onClick={() =>
                                handleJumpToSection(
                                  match.chapterId,
                                  match.matchedSectionIds[0]
                                )
                              }
                              className="w-full text-left flex items-center justify-between gap-2 text-xs font-semibold text-white hover:text-cyan-300 cursor-pointer"
                            >
                              <span>
                                <span className="font-mono text-cyan-400 mr-1.5">
                                  {match.chapterOrder}
                                </span>
                                {match.chapterTitle}
                              </span>
                              <ChevronRight className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                            </button>
                            {match.matchedSectionTitles.length > 0 && (
                              <div className="flex flex-wrap gap-1">
                                {match.matchedSectionIds.map((secId, idx) => (
                                  <button
                                    key={secId}
                                    type="button"
                                    onClick={() =>
                                      handleJumpToSection(match.chapterId, secId)
                                    }
                                    className="px-2 py-0.5 rounded-md bg-slate-900 hover:bg-indigo-950 border border-slate-800 hover:border-indigo-500/60 text-[10px] text-slate-300 hover:text-cyan-200 cursor-pointer"
                                  >
                                    {match.matchedSectionTitles[idx]}
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}

                    {searchResults.glossaryMatches.length > 0 && (
                      <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1.5">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-300">
                          Matching Glossary Terms (
                          {searchResults.glossaryMatches.length})
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {searchResults.glossaryMatches.map((term) => (
                            <button
                              key={term.term}
                              type="button"
                              onClick={() => handleJumpToGlossary(term.category)}
                              className="px-2 py-1 rounded-lg bg-slate-900 hover:bg-emerald-950/60 border border-slate-800 hover:border-emerald-600/60 text-[11px] text-emerald-200 cursor-pointer"
                            >
                              {term.term}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </section>
            )}

            {/* Chapter Header */}
            <div className="p-5 rounded-2xl bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-950/35 border border-slate-800 space-y-3">
              <div className="flex items-start justify-between gap-4 flex-wrap">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11px] font-bold px-2 py-0.5 rounded-md bg-indigo-950 text-cyan-300 border border-indigo-700/60">
                      Chapter {activeChapter.order}
                    </span>
                    <span className="text-[11px] text-slate-400">
                      {activeChapter.subtitle}
                    </span>
                  </div>
                  <h3 className="text-xl font-bold text-white tracking-tight">
                    {activeChapter.title}
                  </h3>
                </div>

                {activeChapter.targetTab && (
                  <button
                    type="button"
                    onClick={() => {
                      onNavigateTab(activeChapter.targetTab!);
                      onClose();
                    }}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-sm transition-colors cursor-pointer shrink-0"
                  >
                    <span>
                      {activeChapter.targetTabLabel || "Jump to Tab"}
                    </span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              <p className="text-xs text-slate-200 leading-relaxed bg-slate-950/60 border border-slate-800/80 rounded-xl p-3">
                {audienceMode === "technical"
                  ? activeChapter.technicalSummary
                  : activeChapter.practicalSummary}
              </p>
            </div>

            {/* Chapter-Specific Interactive Modules */}
            {activeChapter.id === "quickstart" && (
              <section className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center gap-1.5">
                    <Layers className="w-3.5 h-3.5" />
                    Interactive 6-Step Studio Pipeline
                  </div>
                  <span className="text-[10px] text-slate-400">
                    Click any step to jump straight to that tab
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                  {QUICKSTART_PIPELINE_STEPS.map((step) => (
                    <button
                      key={step.stepNumber}
                      type="button"
                      onClick={() => {
                        onNavigateTab(step.tabId);
                        onClose();
                      }}
                      className="text-left p-3.5 rounded-xl bg-slate-950 border border-slate-800 hover:border-indigo-500/70 hover:bg-slate-900/90 transition-all space-y-1.5 group cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded bg-indigo-950 text-indigo-300 border border-indigo-800/60">
                          Step 0{step.stepNumber}
                        </span>
                        <ArrowRight className="w-3.5 h-3.5 text-slate-500 group-hover:text-cyan-300 transition-colors" />
                      </div>
                      <div className="text-xs font-bold text-white group-hover:text-cyan-200">
                        {step.title}
                      </div>
                      <p className="text-[11px] text-slate-400 leading-relaxed">
                        {audienceMode === "technical"
                          ? step.technicalAction
                          : step.practicalAction}
                      </p>
                    </button>
                  ))}
                </div>
              </section>
            )}

            {activeChapter.id === "architecture" && (
              <>
                {/* Interactive Architecture Decision Helper */}
                <section className="p-5 rounded-2xl bg-slate-900/80 border border-indigo-700/50 space-y-4">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div>
                      <div className="text-xs font-bold uppercase tracking-wider text-indigo-300 flex items-center gap-1.5">
                        <Compass className="w-3.5 h-3.5 text-cyan-400" />
                        Which Architecture Should I Pick?
                      </div>
                      <p className="text-[11px] text-slate-400 mt-0.5">
                        Select your primary project goal to see the recommended canonical pattern and launch it directly in the Pattern Gallery.
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {PATTERN_DECISION_OPTIONS.map((opt) => {
                      const active = opt.id === selectedDecisionOption.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setSelectedDecisionId(opt.id)}
                          className={`px-3 py-1.5 rounded-lg border text-[11px] font-medium transition-colors cursor-pointer ${
                            active
                              ? "bg-indigo-600/25 border-indigo-400 text-white"
                              : "bg-slate-950 border-slate-800 text-slate-300 hover:border-slate-700 hover:text-white"
                          }`}
                        >
                          {opt.goalLabel}
                        </button>
                      );
                    })}
                  </div>

                  {selectedDecisionOption && (
                    <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
                      <div className="flex items-start justify-between gap-3 flex-wrap">
                        <div className="space-y-1">
                          <div className="text-[10px] uppercase tracking-wider text-slate-400">
                            {selectedDecisionOption.constraintHint}
                          </div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <span
                              className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${
                                PATTERN_META[
                                  selectedDecisionOption.recommendedPattern
                                ].accentBadge
                              }`}
                            >
                              {
                                PATTERN_META[
                                  selectedDecisionOption.recommendedPattern
                                ].label
                              }
                            </span>
                            <span className="font-mono text-[10px] text-cyan-300">
                              {selectedDecisionOption.recommendedPattern}
                            </span>
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={() =>
                            onOpenPatternGallery(
                              selectedDecisionOption.recommendedPattern
                            )
                          }
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-600 hover:from-indigo-500 hover:to-cyan-500 text-white text-xs font-semibold shadow-sm cursor-pointer shrink-0"
                        >
                          <Sparkles className="w-3.5 h-3.5" />
                          Create with Pattern Gallery
                        </button>
                      </div>

                      <p className="text-xs text-slate-200 leading-relaxed">
                        {audienceMode === "technical"
                          ? selectedDecisionOption.rationaleTechnical
                          : selectedDecisionOption.rationalePractical}
                      </p>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-[11px]">
                        <div className="p-2.5 rounded-lg bg-emerald-950/30 border border-emerald-800/40 text-emerald-200">
                          <span className="font-bold text-emerald-300">
                            Strength:{" "}
                          </span>
                          {selectedDecisionOption.strength}
                        </div>
                        <div className="p-2.5 rounded-lg bg-amber-950/30 border border-amber-800/40 text-amber-200">
                          <span className="font-bold text-amber-300">
                            Trade-off:{" "}
                          </span>
                          {selectedDecisionOption.tradeoff}
                        </div>
                      </div>
                    </div>
                  )}
                </section>

                {/* 7 Canonical Patterns Comparison Matrix */}
                <section className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-3">
                  <div className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                    7 Canonical Architecture Patterns
                  </div>
                  <div className="grid grid-cols-1 gap-2.5">
                    {CANONICAL_PATTERN_GUIDE_LIST.map((pat) => (
                      <div
                        key={pat.id}
                        className={`p-3.5 rounded-xl bg-slate-950 border ${pat.accentBorder} flex items-start justify-between gap-3 flex-wrap`}
                      >
                        <div className="space-y-1 flex-1 min-w-[220px]">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span
                              className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${pat.accentBadge}`}
                            >
                              {pat.label}
                            </span>
                            <span className="font-mono text-[10px] text-slate-400">
                              {pat.controlTopology}
                            </span>
                          </div>
                          <div className="font-mono text-[10px] text-cyan-300">
                            {pat.capabilitySummary}
                          </div>
                          <p className="text-[11px] text-slate-300 leading-relaxed">
                            {audienceMode === "technical"
                              ? pat.technicalSummary
                              : pat.practicalSummary}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => onOpenPatternGallery(pat.id)}
                          className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-indigo-950 border border-slate-700 hover:border-indigo-500 text-[11px] font-semibold text-indigo-300 hover:text-white cursor-pointer shrink-0"
                        >
                          Open in Gallery
                        </button>
                      </div>
                    ))}
                  </div>
                </section>

                {/* 8 Edge Types Legend */}
                <section className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-3">
                  <div className="text-xs font-bold uppercase tracking-wider text-indigo-300">
                    8 Workflow Edge Types Legend
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                    {EDGE_TYPE_GUIDE_LIST.map((edge) => (
                      <div
                        key={edge.edgeType}
                        className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <svg
                              width="38"
                              height="12"
                              viewBox="0 0 38 12"
                              aria-hidden="true"
                            >
                              <line
                                x1="2"
                                y1="6"
                                x2="36"
                                y2="6"
                                stroke={edge.stroke}
                                strokeWidth="2.5"
                                strokeDasharray={edge.strokeDasharray}
                              />
                            </svg>
                            <span className="text-xs font-bold text-white">
                              {edge.label}
                            </span>
                          </div>
                          <span
                            className="font-mono text-[9px] font-bold px-1.5 py-0.5 rounded bg-slate-900 border border-slate-700"
                            style={{ color: edge.stroke }}
                          >
                            {edge.edgeType}
                            {edge.bidirectional ? " ↔" : ""}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-400 leading-relaxed">
                          {audienceMode === "technical"
                            ? edge.technicalUsage
                            : edge.practicalUsage}
                        </p>
                      </div>
                    ))}
                  </div>
                </section>
              </>
            )}

            {/* Main Chapter Sections */}
            <div className="space-y-4">
              {activeChapter.sections.map((section) => {
                const isMatchHighlighted = highlightedSectionIds.has(section.id);
                const hasTechnicalContent = Boolean(
                  section.technicalSummary ||
                    (section.technicalBullets &&
                      section.technicalBullets.length > 0) ||
                    (section.codeSnippets && section.codeSnippets.length > 0)
                );

                return (
                  <section
                    key={section.id}
                    id={`guide-section-${section.id}`}
                    className={`p-5 rounded-2xl bg-slate-900/70 border space-y-3 ${
                      isMatchHighlighted
                        ? "border-cyan-500/70 ring-1 ring-cyan-500/30"
                        : "border-slate-800"
                    }`}
                  >
                    <h4 className="text-sm font-bold text-white">
                      {section.title}
                    </h4>

                    <p className="text-xs text-slate-200 leading-relaxed">
                      {section.practicalSummary}
                    </p>

                    <ul className="space-y-1.5 text-xs text-slate-300">
                      {section.practicalBullets.map((bullet, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-indigo-400 shrink-0" />
                          <span className="leading-relaxed">{bullet}</span>
                        </li>
                      ))}
                    </ul>

                    {hasTechnicalContent && (
                      audienceMode === "technical" ? (
                        <div className="pt-3 border-t border-slate-800/90 space-y-3">
                          {section.technicalSummary && (
                            <p className="text-xs text-cyan-200/90 leading-relaxed">
                              {section.technicalSummary}
                            </p>
                          )}
                          {section.technicalBullets &&
                            section.technicalBullets.length > 0 && (
                              <ul className="space-y-1.5 text-xs text-slate-300">
                                {section.technicalBullets.map((tb, idx) => (
                                  <li
                                    key={idx}
                                    className="flex items-start gap-2"
                                  >
                                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-cyan-400 shrink-0" />
                                    <span className="leading-relaxed font-mono text-[11px]">
                                      {tb}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            )}
                          {section.codeSnippets &&
                            section.codeSnippets.length > 0 && (
                              <div className="space-y-2.5">
                                {section.codeSnippets.map(renderCodeSnippet)}
                              </div>
                            )}
                        </div>
                      ) : (
                        <details className="pt-2 border-t border-slate-800/70 group">
                          <summary className="text-[11px] font-semibold text-cyan-300 hover:text-cyan-200 cursor-pointer select-none list-none flex items-center gap-1.5">
                            <ChevronRight className="w-3.5 h-3.5 transition-transform group-open:rotate-90" />
                            Show Technical Details (YAML / CLI / Internals)
                          </summary>
                          <div className="mt-3 space-y-3">
                            {section.technicalSummary && (
                              <p className="text-xs text-cyan-200/90 leading-relaxed">
                                {section.technicalSummary}
                              </p>
                            )}
                            {section.technicalBullets &&
                              section.technicalBullets.length > 0 && (
                                <ul className="space-y-1.5 text-xs text-slate-300">
                                  {section.technicalBullets.map((tb, idx) => (
                                    <li
                                      key={idx}
                                      className="flex items-start gap-2"
                                    >
                                      <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-cyan-400 shrink-0" />
                                      <span className="leading-relaxed font-mono text-[11px]">
                                        {tb}
                                      </span>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            {section.codeSnippets &&
                              section.codeSnippets.length > 0 && (
                                <div className="space-y-2.5">
                                  {section.codeSnippets.map(renderCodeSnippet)}
                                </div>
                              )}
                          </div>
                        </details>
                      )
                    )}
                  </section>
                );
              })}
            </div>

            {/* Interactive Filterable A-Z Glossary in Troubleshooting Chapter */}
            {activeChapter.id === "troubleshooting" && (
              <section
                id="guide-glossary-section"
                className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-4"
              >
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <div>
                    <h4 className="text-sm font-bold text-white">
                      A–Z Syzygy Harness Glossary ({filteredGlossary.length})
                    </h4>
                    <p className="text-[11px] text-slate-400">
                      Filter terminology across Core, Topology, Evaluation, and MCP &amp; Harness concepts.
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {GLOSSARY_CATEGORIES.map((cat) => {
                      const active = glossaryCategory === cat;
                      return (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => setGlossaryCategory(cat)}
                          className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors cursor-pointer ${
                            active
                              ? "bg-indigo-600 border-indigo-400 text-white"
                              : "bg-slate-950 border-slate-800 text-slate-400 hover:text-white"
                          }`}
                        >
                          {cat}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {filteredGlossary.map((entry) => (
                    <div
                      key={entry.term}
                      className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-white">
                          {entry.term}
                        </span>
                        <span className="text-[9px] font-semibold uppercase px-1.5 py-0.5 rounded bg-slate-900 text-cyan-300 border border-slate-700/70">
                          {entry.category}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-300 leading-relaxed">
                        {audienceMode === "technical"
                          ? entry.technicalDefinition
                          : entry.practicalDefinition}
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
