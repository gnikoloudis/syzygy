import React, { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";

const DEFAULT_PRESETS = [1, 2, 3, 5, 8, 10];

interface MaxLoopsComboInputProps {
  value: number;
  min?: number;
  max?: number;
  presets?: number[];
  onChange: (value: number) => void;
}

export function MaxLoopsComboInput({
  value,
  min = 1,
  max = 100,
  presets = DEFAULT_PRESETS,
  onChange,
}: MaxLoopsComboInputProps) {
  const [draft, setDraft] = useState<string>(String(value));
  const [isEditing, setIsEditing] = useState<boolean>(false);
  const [open, setOpen] = useState<boolean>(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isEditing) {
      setDraft(String(value));
    }
  }, [value, isEditing]);

  useEffect(() => {
    if (!open) return;
    const handleMouseDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleMouseDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleMouseDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const clampValue = (num: number): number => Math.min(max, Math.max(min, num));

  const commitDraft = (raw: string) => {
    const trimmed = raw.trim();
    if (!trimmed || !/^-?\d+$/.test(trimmed)) {
      setDraft(String(value));
      return;
    }
    const clamped = clampValue(Number.parseInt(trimmed, 10));
    setDraft(String(clamped));
    if (clamped !== value) {
      onChange(clamped);
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const next = e.target.value;
    setDraft(next);
    const trimmed = next.trim();
    if (/^\d+$/.test(trimmed)) {
      const parsed = Number.parseInt(trimmed, 10);
      if (parsed >= min && parsed <= max && parsed !== value) {
        onChange(parsed);
      }
    }
  };

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commitDraft(draft);
      setIsEditing(false);
      e.currentTarget.blur();
      return;
    }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      const trimmed = draft.trim();
      const base = /^-?\d+$/.test(trimmed) ? Number.parseInt(trimmed, 10) : value;
      const next = clampValue(base + (e.key === "ArrowUp" ? 1 : -1));
      setDraft(String(next));
      if (next !== value) {
        onChange(next);
      }
      return;
    }
    if (e.key === "Escape" && open) {
      e.preventDefault();
      setOpen(false);
    }
  };

  const handleSelectPreset = (preset: number) => {
    const clamped = clampValue(preset);
    setDraft(String(clamped));
    setIsEditing(false);
    setOpen(false);
    if (clamped !== value) {
      onChange(clamped);
    }
  };

  return (
    <div ref={containerRef} className="relative inline-flex items-stretch">
      <div
        className="inline-flex items-center bg-slate-900 border border-slate-800 rounded text-[10px] text-slate-300 focus-within:border-cyan-500/70"
        title={`Max retry loops along this edge (${min}-${max})`}
      >
        <span className="pl-1.5 pr-0.5 text-slate-400 select-none">≤</span>
        <input
          type="text"
          inputMode="numeric"
          aria-label="Max retry loops"
          value={draft}
          onFocus={() => setIsEditing(true)}
          onBlur={() => {
            setIsEditing(false);
            commitDraft(draft);
          }}
          onChange={handleInputChange}
          onKeyDown={handleInputKeyDown}
          className="w-7 bg-transparent py-0.5 text-center font-mono text-[10px] text-slate-200 focus:outline-none"
        />
        <span className="pr-1 text-slate-400 select-none">x</span>
        <button
          type="button"
          aria-label="Preset max retry loops"
          aria-haspopup="listbox"
          aria-expanded={open}
          onClick={() => setOpen((prev) => !prev)}
          className="px-1 py-0.5 border-l border-slate-800 text-slate-400 hover:text-slate-200 hover:bg-slate-800/70 rounded-r cursor-pointer flex items-center"
        >
          <ChevronDown className="w-3 h-3" />
        </button>
      </div>

      {open && (
        <ul
          role="listbox"
          aria-label="Max retry loop presets"
          className="absolute right-0 top-full mt-1 z-50 min-w-[64px] bg-slate-950 border border-slate-700 rounded-md shadow-xl py-1"
        >
          {presets.map((preset) => {
            const isSelected = value === preset;
            return (
              <li key={preset} role="option" aria-selected={isSelected}>
                <button
                  type="button"
                  onClick={() => handleSelectPreset(preset)}
                  className={`w-full text-left px-2 py-1 text-[10px] font-mono cursor-pointer transition-colors ${
                    isSelected
                      ? "bg-cyan-950/80 text-cyan-200 font-semibold"
                      : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  ≤{preset}x
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
