"use client";

import { motion } from "framer-motion";
import * as React from "react";

import { cn } from "@/lib/utils";

export interface SegmentedOption {
  value: string;
  label: string;
  icon?: React.ReactNode;
  tone?: "emerald" | "cyan" | "amber" | "crimson" | "violet";
}

const ACTIVE_PILL_STYLES: Record<string, string> = {
  emerald: "bg-emerald-500/20 border-emerald-500/50 text-emerald-200 shadow-emerald-500/15",
  cyan: "bg-cyan-500/20 border-cyan-500/50 text-cyan-200 shadow-cyan-500/15",
  amber: "bg-amber-500/20 border-amber-500/50 text-amber-200 shadow-amber-500/15",
  crimson: "bg-red-500/20 border-red-500/50 text-red-200 shadow-red-500/15",
  violet: "bg-violet-500/20 border-violet-500/50 text-violet-200 shadow-violet-500/15",
};

export function SegmentedControl({
  value,
  onChange,
  options,
  layoutId,
  size = "sm",
  columns,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  options: SegmentedOption[];
  layoutId?: string;
  size?: "sm" | "md";
  columns?: 2 | 3 | 4;
  className?: string;
}) {
  const autoId = React.useId();
  const pillId = layoutId || `seg-${autoId}`;

  const gridCols =
    columns === 2
      ? "grid grid-cols-2"
      : columns === 3
        ? "grid grid-cols-3"
        : columns === 4
          ? "grid grid-cols-2 sm:grid-cols-4"
          : "flex flex-wrap";

  return (
    <div
      role="radiogroup"
      className={cn(
        "gap-1 rounded-xl bg-[#090E1A]/90 border border-[#1E293B] p-1",
        gridCols,
        className,
      )}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        const tone = opt.tone || "cyan";
        return (
          <button
            key={opt.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              "relative rounded-lg font-medium transition-colors cursor-pointer flex items-center justify-center gap-1.5 min-w-0",
              size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3 py-2 text-xs sm:text-sm",
              !columns && "flex-1",
              active ? "text-slate-100" : "text-slate-400 hover:text-slate-200",
            )}
          >
            {active && (
              <motion.span
                layoutId={pillId}
                transition={{ type: "spring", stiffness: 450, damping: 32 }}
                className={cn(
                  "absolute inset-0 rounded-lg border shadow-sm",
                  ACTIVE_PILL_STYLES[tone] || ACTIVE_PILL_STYLES.cyan,
                )}
              />
            )}
            <span className="relative z-10 flex items-center justify-center gap-1.5 truncate">
              {opt.icon && <span className="shrink-0">{opt.icon}</span>}
              <span className="truncate">{opt.label}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
