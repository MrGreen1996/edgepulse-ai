"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Check, ChevronDown, Search } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export interface StyledSelectOption {
  value: string;
  label: string;
  sublabel?: string;
  badge?: string;
}

export interface StyledSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: StyledSelectOption[];
  placeholder?: string;
  ariaLabel?: string;
  icon?: React.ReactNode;
  searchable?: boolean;
  searchPlaceholder?: string;
  disabled?: boolean;
  size?: "sm" | "md";
  className?: string;
  menuClassName?: string;
  dataTour?: string;
}

export function StyledSelect({
  value,
  onChange,
  options,
  placeholder,
  ariaLabel,
  icon,
  searchable,
  searchPlaceholder,
  disabled = false,
  size = "md",
  className,
  menuClassName,
  dataTour,
}: StyledSelectProps) {
  const locale = useAppStore((s) => s.locale);
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const rootRef = React.useRef<HTMLDivElement | null>(null);
  const searchInputRef = React.useRef<HTMLInputElement | null>(null);

  const selected = React.useMemo(
    () => options.find((opt) => opt.value === value),
    [options, value],
  );

  const showSearch = searchable ?? options.length > 8;

  const filteredOptions = React.useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter(
      (opt) =>
        opt.label.toLowerCase().includes(q) ||
        (opt.sublabel && opt.sublabel.toLowerCase().includes(q)) ||
        (opt.badge && opt.badge.toLowerCase().includes(q)) ||
        opt.value.toLowerCase().includes(q),
    );
  }, [options, query]);

  React.useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent | TouchEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("touchstart", onPointerDown, { passive: true });
    window.addEventListener("keydown", onKeyDown);
    if (showSearch) {
      window.setTimeout(() => searchInputRef.current?.focus(), 40);
    }
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("touchstart", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, showSearch]);

  React.useEffect(() => {
    if (!open && query) setQuery("");
  }, [open, query]);

  return (
    <div ref={rootRef} className={cn("relative", className)}>
      <button
        type="button"
        data-tour={dataTour}
        disabled={disabled}
        aria-label={ariaLabel || placeholder || "Select option"}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => !disabled && setOpen((prev) => !prev)}
        className={cn(
          "w-full flex items-center justify-between gap-2 rounded-xl border bg-[#0E1525]/95 text-start transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed",
          size === "sm" ? "h-9 px-2.5 text-xs" : "h-10 px-3 text-xs sm:text-sm",
          open
            ? "border-cyan-500/60 ring-2 ring-cyan-500/20 text-slate-100 shadow-lg shadow-cyan-500/10"
            : "border-[#1E293B] hover:border-slate-600/80 text-slate-200",
        )}
      >
        <span className="flex items-center gap-2 min-w-0 flex-1">
          {icon && <span className="shrink-0 text-cyan-400">{icon}</span>}
          <span className={cn("truncate", !selected && "text-slate-400")}>
            {selected ? selected.label : placeholder || (locale === "fa" ? "انتخاب کنید..." : "Select...")}
          </span>
        </span>
        <ChevronDown
          className={cn(
            "w-4 h-4 shrink-0 text-slate-400 transition-transform duration-200",
            open && "rotate-180 text-cyan-400",
          )}
        />
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -4, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ duration: 0.14, ease: "easeOut" }}
            role="listbox"
            className={cn(
              "absolute z-50 mt-1.5 min-w-full w-max max-w-[min(92vw,340px)] start-0 rounded-xl bg-[#0D1424]/98 backdrop-blur-xl border border-slate-700/80 shadow-2xl shadow-black/70 overflow-hidden",
              menuClassName,
            )}
          >
            {showSearch && (
              <div className="p-2 border-b border-slate-800">
                <div className="relative flex items-center">
                  <Search className="w-3.5 h-3.5 text-slate-500 absolute start-2.5 pointer-events-none" />
                  <input
                    ref={searchInputRef}
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder={
                      searchPlaceholder || (locale === "fa" ? "جستجو..." : "Search...")
                    }
                    className="w-full h-8 rounded-lg bg-[#070B14] border border-slate-800 ps-8 pe-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-cyan-500/60"
                  />
                </div>
              </div>
            )}

            <div className="max-h-60 overflow-y-auto p-1 space-y-0.5">
              {filteredOptions.length === 0 ? (
                <div className="px-3 py-2.5 text-xs text-slate-500 text-center">
                  {locale === "fa" ? "موردی یافت نشد." : "No matching options."}
                </div>
              ) : (
                filteredOptions.map((opt) => {
                  const isActive = opt.value === value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      role="option"
                      aria-selected={isActive}
                      onClick={() => {
                        onChange(opt.value);
                        setOpen(false);
                      }}
                      className={cn(
                        "w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-start text-xs transition-colors cursor-pointer",
                        isActive
                          ? "bg-emerald-500/15 text-emerald-200 border border-emerald-500/30"
                          : "text-slate-200 hover:bg-slate-800/80 border border-transparent",
                      )}
                    >
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium">{opt.label}</div>
                        {opt.sublabel && (
                          <div className="truncate text-[11px] text-slate-400 mt-0.5">
                            {opt.sublabel}
                          </div>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {opt.badge && (
                          <span className="text-[10px] font-num px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                            {opt.badge}
                          </span>
                        )}
                        {isActive && <Check className="w-3.5 h-3.5 text-emerald-400" />}
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
