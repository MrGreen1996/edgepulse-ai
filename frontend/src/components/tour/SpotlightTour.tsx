"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Compass, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

interface TourStep {
  target: string;
  title_fa: string;
  title_en: string;
  body_fa: string;
  body_en: string;
}

const TOUR_STEPS: TourStep[] = [
  {
    target: "[data-tour='account-switcher']",
    title_fa: "انتخاب حساب معاملاتی",
    title_en: "Account Filter Switcher",
    body_fa: "اینجا می‌توانید همه حساب‌ها را یکجا ببینید یا آمار یک حساب متاتریدر خاص را جداگانه بررسی کنید.",
    body_en: "Filter metrics across all linked accounts or isolate a single MT4/MT5 account here.",
  },
  {
    target: "[data-tour='source-scope']",
    title_fa: "تفکیک معاملات زنده و سوابق گذشته",
    title_en: "Live vs History Data Scope",
    body_fa: "سوابق ایمپورت‌شده با وزن ۳۵٪ و معاملات زنده با وزن ۱۰۰٪ محاسبه می‌شوند؛ در هر لحظه می‌توانید این دو را از هم جدا کنید.",
    body_en: "Switch between Weighted Blend (100% live vs 35% history), Live Only, or Imported History Only.",
  },
  {
    target: "[data-tour='nav-journal']",
    title_fa: "ژورنال معاملات و تحلیل کندل‌به‌کندل",
    title_en: "Live Journal & Replay",
    body_fa: "جزئیات هر معامله، یادداشت صوتی هوشمند، بررسی تصویر نمودار و بازپخش کندل‌ها در این بخش قرار دارد.",
    body_en: "Review execution timelines, AI voice notes, chart audits, and candle-by-candle trade replay.",
  },
  {
    target: "[data-tour='nav-quant']",
    title_fa: "تحلیل پیشرفته، شبیه‌ساز و فرصت‌های ازدست‌رفته",
    title_en: "Quant Stats & What-If Simulator",
    body_fa: "بهینه‌سازی حد ضرر و سود، شبیه‌سازی سناریوی بدون خطا و محاسبه هزینه معاملات نگرفته را اینجا ببینید.",
    body_en: "Optimize stops & targets, simulate alternative execution, and measure missed opportunities.",
  },
  {
    target: "[data-tour='nav-copilot']",
    title_fa: "دستیار هوشمند و آینه واقعیت",
    title_en: "AI Assistant & Reality Mirror",
    body_fa: "از آمار واقعی خود سوال بپرسید، پیش از ورود معامله چک سلامت بگیرید و رفتار خود را بسنجید.",
    body_en: "Ask data-backed questions across your history and run a 5-second safety check before entering.",
  },
  {
    target: "[data-tour='inbox-bell']",
    title_fa: "صندوق اعلان‌ها و پیام‌های مدیریت",
    title_en: "Notifications & Broadcast Inbox",
    body_fa: "اعلان‌های تغییر اشتراک، هشدارهای سیستم و پیام‌های چندرسانه‌ای مدیریت فوراً اینجا ظاهر می‌شوند.",
    body_en: "View platform updates, plan changes, and rich media announcements right in your inbox.",
  },
];

export function SpotlightTour() {
  const locale = useAppStore((s) => s.locale);
  const user = useAppStore((s) => s.user);
  const tourForceOpen = useAppStore((s) => s.tourForceOpen);
  const setTourForceOpen = useAppStore((s) => s.setTourForceOpen);
  const updateUser = useAppStore((s) => s.updateUser);

  const t = dictionary[locale];
  const isFa = locale === "fa";

  const shouldAutoShow = Boolean(user && user.onboarding_completed && !user.tour_completed);
  const active = Boolean(user && user.onboarding_completed && (shouldAutoShow || tourForceOpen));

  const [stepIdx, setStepIdx] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);

  const availableSteps = TOUR_STEPS.filter((st) => {
    if (typeof document === "undefined") return false;
    return document.querySelector(st.target) !== null;
  });

  const currentStep = availableSteps[stepIdx] || availableSteps[0] || TOUR_STEPS[0];

  const measureTarget = useCallback(() => {
    if (!active || typeof document === "undefined" || !currentStep) return;
    const el = document.querySelector(currentStep.target) as HTMLElement | null;
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
      setRect(el.getBoundingClientRect());
    } else {
      setRect(null);
    }
  }, [active, currentStep]);

  useEffect(() => {
    if (!active) return;
    setStepIdx(0);
  }, [active]);

  useEffect(() => {
    if (!active) return;
    measureTarget();
    const onResize = () => measureTarget();
    window.addEventListener("resize", onResize);
    window.addEventListener("scroll", onResize, true);
    return () => {
      window.removeEventListener("resize", onResize);
      window.removeEventListener("scroll", onResize, true);
    };
  }, [active, stepIdx, measureTarget]);

  const handleClose = useCallback(async () => {
    setTourForceOpen(false);
    if (user && !user.tour_completed) {
      updateUser({ tour_completed: true });
      try {
        await apiClient.markTourCompleted();
      } catch {
        // non-blocking persistence retry on next session
      }
    }
  }, [setTourForceOpen, updateUser, user]);

  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        void handleClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, handleClose]);

  if (!active || availableSteps.length === 0) return null;

  const isLast = stepIdx >= availableSteps.length - 1;
  const padding = 8;
  const vw = typeof window !== "undefined" ? window.innerWidth : 1024;
  const vh = typeof window !== "undefined" ? window.innerHeight : 768;

  const popTop = rect
    ? rect.bottom + 14 + 210 < vh
      ? rect.bottom + 14
      : Math.max(16, rect.top - 220)
    : vh / 2 - 110;
  const popLeft = rect
    ? Math.min(Math.max(16, isFa ? rect.right - 320 : rect.left), vw - 336)
    : Math.max(16, vw / 2 - 160);

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-[65] pointer-events-auto">
        {/* Highlight ring with surrounding dark cutout */}
        {rect ? (
          <motion.div
            layout
            transition={{ type: "spring", stiffness: 260, damping: 28 }}
            style={{
              position: "fixed",
              top: Math.max(4, rect.top - padding),
              left: Math.max(4, rect.left - padding),
              width: rect.width + padding * 2,
              height: rect.height + padding * 2,
              boxShadow: "0 0 0 9999px rgba(3, 7, 18, 0.78)",
            }}
            className="rounded-2xl border-2 border-cyan-400 pointer-events-none"
          />
        ) : (
          <div className="fixed inset-0 bg-black/75" />
        )}

        {/* Click trap outside popover */}
        <div className="fixed inset-0" onClick={() => void handleClose()} />

        {/* Popover Card */}
        <motion.div
          key={currentStep.target}
          initial={{ opacity: 0, y: 10, scale: 0.96 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.2 }}
          style={{ top: popTop, left: popLeft }}
          className="fixed z-10 w-[320px] max-w-[calc(100vw-32px)] glass-card rounded-2xl border border-cyan-400/40 p-4 shadow-2xl space-y-3"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-cyan-300 text-xs font-semibold">
              <Compass className="w-4 h-4" />
              <span>
                {stepIdx + 1} / {availableSteps.length}
              </span>
            </div>
            <button
              type="button"
              onClick={() => void handleClose()}
              aria-label={t.tour.skip}
              className="text-slate-400 hover:text-slate-200 p-1 cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div>
            <h3 className="text-sm font-bold text-slate-100">
              {isFa ? currentStep.title_fa : currentStep.title_en}
            </h3>
            <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">
              {isFa ? currentStep.body_fa : currentStep.body_en}
            </p>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-[#1E293B]">
            <button
              type="button"
              onClick={() => void handleClose()}
              className="text-[11px] text-slate-400 hover:text-slate-200 cursor-pointer"
            >
              {t.tour.skip}
            </button>
            <div className="flex items-center gap-2">
              {stepIdx > 0 && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                >
                  {t.tour.prev}
                </Button>
              )}
              <Button
                size="sm"
                onClick={() => {
                  if (isLast) {
                    void handleClose();
                  } else {
                    setStepIdx((i) => i + 1);
                  }
                }}
              >
                {isLast ? t.tour.done : t.tour.next}
              </Button>
            </div>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
