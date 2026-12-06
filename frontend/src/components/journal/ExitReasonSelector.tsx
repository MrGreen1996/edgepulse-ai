"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useId, useRef } from "react";
import { exitReasonLabels, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function ExitReasonSelector({ value, custom, onChange, onCustomChange, locale, disabled = false }: {
  value: string; custom: string; onChange: (value: string) => void; onCustomChange: (value: string) => void; locale: Locale; disabled?: boolean;
}) {
  const input = useRef<HTMLTextAreaElement>(null);
  const inputId = useId();
  const hintId = `${inputId}-hint`;
  const previous = useRef(value);
  useEffect(() => {
    if (value === "CUSTOM" && previous.current !== "CUSTOM") input.current?.focus();
    previous.current = value;
  }, [value]);
  const isFa = locale === "fa";
  const invalid = value === "CUSTOM" && !custom.trim();
  return <fieldset disabled={disabled} className="min-w-0 space-y-3" dir={isFa ? "rtl" : "ltr"}>
    <legend className="mb-2 text-xs font-medium text-slate-300">{isFa ? "دلیل خروج" : "Exit reason"}</legend>
    <div className="grid min-w-0 grid-cols-2 gap-2">
      {Object.entries(exitReasonLabels).map(([code, labels]) => <button key={code} type="button" aria-pressed={value === code}
        onClick={() => { onChange(value === code ? "" : code); if (code !== "CUSTOM" || value === code) onCustomChange(""); }}
        className={cn("min-h-11 min-w-0 rounded-xl border px-3 py-2 text-start text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 disabled:opacity-50", value === code ? "border-cyan-500 bg-cyan-500/15 text-cyan-100" : "border-[#1E293B] bg-[#090D16] text-slate-300 hover:border-slate-500")}>
        {labels[locale]}
      </button>)}
    </div>
    <AnimatePresence initial={false}>
      {value === "CUSTOM" && <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="space-y-1.5">
        <label htmlFor={inputId} className="block text-xs text-slate-300">{isFa ? "دلیل شخصی (تایپی)" : "Custom reason"}</label>
        <textarea ref={input} id={inputId} rows={2} maxLength={280} required value={custom} onChange={(event) => onCustomChange(event.target.value)}
          aria-invalid={invalid} aria-describedby={hintId} className="w-full min-w-0 resize-y rounded-xl border border-[#1E293B] bg-[#090D16] p-3 text-sm text-slate-100 focus:border-cyan-400 focus:outline-none" />
        <div id={hintId} className="flex flex-wrap justify-between gap-2 text-xs">
          <span className={invalid ? "text-amber-300" : "text-slate-400"}>{invalid ? (isFa ? "لطفاً دلیل خروج را وارد کنید" : "Please enter an exit reason") : (isFa ? "حداکثر ۲۸۰ نویسه" : "Up to 280 characters")}</span>
          <span dir="ltr" className="tabular-nums text-slate-400">{Array.from(custom).length} / 280</span>
        </div>
      </motion.div>}
    </AnimatePresence>
  </fieldset>;
}
