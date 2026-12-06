"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CircleCheck, CircleAlert, Info, TriangleAlert, X } from "lucide-react";
import { useAppStore } from "@/stores/appStore";
import { useToastStore } from "@/stores/toastStore";

const tones = {
  success: { icon: CircleCheck, color: "border-[#10B981]/60 text-emerald-300" },
  error: { icon: CircleAlert, color: "border-[#EF4444]/60 text-red-300" },
  warning: { icon: TriangleAlert, color: "border-[#F59E0B]/60 text-amber-300" },
  info: { icon: Info, color: "border-[#06B6D4]/60 text-cyan-300" },
};

export function ToastContainer() {
  const toasts = useToastStore((state) => state.toasts);
  const dismiss = useToastStore((state) => state.dismiss);
  const locale = useAppStore((state) => state.locale);
  return (
    <div dir={locale === "fa" ? "rtl" : "ltr"} aria-label={locale === "fa" ? "پیام‌ها" : "Notifications"}
      className="pointer-events-none fixed inset-x-3 bottom-20 lg:bottom-6 z-[150] flex flex-col items-center gap-2 pb-[env(safe-area-inset-bottom)]">
      <AnimatePresence initial={false}>
        {toasts.map((item) => {
          const { icon: Icon, color } = tones[item.tone];
          return (
            <motion.div key={item.id} layout initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }}
              role={item.tone === "error" ? "alert" : "status"} aria-atomic="true"
              className={`pointer-events-auto flex w-full max-w-md min-w-0 items-center gap-3 rounded-2xl border bg-[#111827]/95 p-3 shadow-xl shadow-black/30 backdrop-blur-xl ${color}`}>
              <Icon aria-hidden="true" className="h-5 w-5 shrink-0" />
              <p className="min-w-0 flex-1 break-words text-sm text-slate-100 [overflow-wrap:anywhere]">{item.message}</p>
              <button type="button" onClick={() => dismiss(item.id)} aria-label={locale === "fa" ? "بستن پیام" : "Dismiss notification"}
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-slate-300 hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400">
                <X aria-hidden="true" className="h-4 w-4" />
              </button>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
