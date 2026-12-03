"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Compass, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

interface TourStep {
  id: string;
  route: string;
  targets: string[];
  title_fa: string;
  title_en: string;
  body_fa: string;
  body_en: string;
}

const TOUR_STEPS: TourStep[] = [
  {
    id: "hud",
    route: "/",
    targets: ["[data-tour='hud-card']", "[data-tour='account-switcher']"],
    title_fa: "کارت وضعیت لحظه‌ای و محافظ سرمایه",
    title_en: "Live Account Telemetry & Protection",
    body_fa:
      "اینجا جان ریسک روزانه، امتیاز انضباط و میزان فشار روانی خود را به شکل زنده می‌بینید و حساب متاتریدر را فیلتر می‌کنید.",
    body_en:
      "Track live Daily Risk HP, discipline rank, and emotional tilt signals in real time, and switch between accounts.",
  },
  {
    id: "kpi-scope",
    route: "/",
    targets: ["[data-tour='kpi-grid']", "[data-tour='source-scope']"],
    title_fa: "آمار عملکرد و تفکیک زنده از سوابق",
    title_en: "KPI Metrics & Live/History Filter",
    body_fa:
      "معاملات زنده با وزن ۱۰۰٪ و سوابق گذشته با وزن ۳۵٪ محاسبه می‌شوند و با دکمه‌های بالای صفحه می‌توانید آن‌ها را جداگانه ببینید.",
    body_en:
      "Review key returns, win rate, and expectancy with instant toggles between Weighted Blend, Live Only, and History Only.",
  },
  {
    id: "journal",
    route: "/journal",
    targets: ["[data-tour='nav-journal']", "[data-tour='mobile-nav-journal']"],
    title_fa: "ژورنال هوشمند و بازپخش کندل‌به‌کندل",
    title_en: "Journal & Interactive Candle Replay",
    body_fa:
      "روی هر معامله (حتی سوابق گذشته) کلیک کنید تا یادداشت صوتی ثبت کنید، اسکرین‌شات نمودار متاتریدر بگیرید و کندل‌ها را بازپخش کنید.",
    body_en:
      "Open any live or imported trade for voice journaling, TradingView-style MetaTrader screenshots, and step-by-step replay.",
  },
  {
    id: "quant",
    route: "/quant",
    targets: ["[data-tour='nav-quant']", "[data-tour='mobile-nav-quant']"],
    title_fa: "آزمایشگاه آمار و شبیه‌ساز اگر-آنگاه",
    title_en: "Quant Lab & What-If Simulator",
    body_fa:
      "نقطه بهینه حد ضرر و حد سود را پیدا کنید، شکار استاپ را بشناسید و اثر تغییر نکردن استاپ‌لاس روی سودتان را شبیه‌سازی کنید.",
    body_en:
      "Discover optimal SL/TP percentiles, analyze stop-hunt exits, and simulate counterfactual Set-and-Forget performance.",
  },
  {
    id: "copilot",
    route: "/copilot",
    targets: ["[data-tour='nav-copilot']", "[data-tour='mobile-nav-copilot']"],
    title_fa: "دستیار هوشمند، چک پیش از ورود و آینه واقعیت",
    title_en: "AI Co-Pilot & Pre-Trade Flight Check",
    body_fa:
      "پیش از باز کردن معامله چک سلامت ۵ ثانیه‌ای بگیرید، با آمار واقعی خود گفتگو کنید و تناقض‌های رفتاری را ببینید.",
    body_en:
      "Ask data-backed questions about your edge, run a 5-second Pre-Trade Check, and audit reality vs self-assessment.",
  },
  {
    id: "prop-guard",
    route: "/prop-guard",
    targets: ["[data-tour='nav-prop-guard']", "[data-tour='mobile-nav-more']"],
    title_fa: "محافظ حساب پراپ و قفل خودکار متاتریدر",
    title_en: "Prop Capital Guard & Hard Lock",
    body_fa:
      "قوانین افت روزانه، محدودیت ساعت معامله و زمان خبر را تنظیم کنید تا متاتریدر پیش از نقض قانون به شکل خودکار قفل شود.",
    body_en:
      "Configure daily drawdown ceilings, news blackout windows, and automated MetaTrader cooldown locks to protect funded accounts.",
  },
  {
    id: "arena",
    route: "/arena",
    targets: ["[data-tour='nav-arena']", "[data-tour='mobile-nav-more']"],
    title_fa: "رقابت سالم انضباط و لینک امن مربی",
    title_en: "Discipline Arena & Mentor Portal",
    body_fa:
      "نشان‌های مهارت بگیرید و بدون افشای موجودی حساب، لینک امن برای بررسی مربی خود بسازید.",
    body_en:
      "Earn discipline badges, track process streaks, and share read-only R-normalized links with your mentor.",
  },
  {
    id: "settings-inbox",
    route: "/settings",
    targets: ["[data-tour='inbox-bell']", "[data-tour='nav-settings']", "[data-tour='mobile-nav-more']"],
    title_fa: "صندوق اعلان‌ها و تنظیمات اتصال متاتریدر",
    title_en: "System Inbox & MetaTrader Setup",
    body_fa:
      "هشدارهای ۵ تا ۳۵ دقیقه قبل از اخبار مهم، پیام‌های مربی، و کلید اتصال اکسپرت متاتریدر ۴ و ۵ را اینجا مدیریت کنید.",
    body_en:
      "Receive proactive pre-news alerts, system inbox messages, and configure your MT4/MT5 Bridge EA keys.",
  },
];

function isElementVisible(el: HTMLElement | null): el is HTMLElement {
  if (!el || typeof window === "undefined") return false;
  const style = window.getComputedStyle(el);
  if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") {
    return false;
  }
  if (el.offsetParent === null && style.position !== "fixed") {
    return false;
  }
  const rect = el.getBoundingClientRect();
  return rect.width > 4 && rect.height > 4;
}

function findFirstVisibleTarget(targets: string[]): HTMLElement | null {
  if (typeof document === "undefined") return null;
  for (const selector of targets) {
    const el = document.querySelector(selector) as HTMLElement | null;
    if (isElementVisible(el)) {
      return el;
    }
  }
  return null;
}

export function SpotlightTour() {
  const router = useRouter();
  const pathname = usePathname();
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
  const prevActiveRef = useRef(false);

  const currentStep = TOUR_STEPS[Math.max(0, Math.min(TOUR_STEPS.length - 1, stepIdx))];

  const updateRectOnly = useCallback(() => {
    if (!active || !currentStep) return;
    const el = findFirstVisibleTarget(currentStep.targets);
    if (el) {
      setRect(el.getBoundingClientRect());
    }
  }, [active, currentStep]);

  // Reset stepIdx ONLY when transitioning inactive -> active (never on route change)
  useEffect(() => {
    if (active && !prevActiveRef.current) {
      setStepIdx(0);
    }
    prevActiveRef.current = active;
  }, [active]);

  // Navigate to step.route if needed, poll for visible target, smooth-center scroll, and lock cutout
  useEffect(() => {
    if (!active || !currentStep) return;

    let cancelled = false;
    let pollTimer: number | null = null;
    let settleTimer: number | null = null;

    if (pathname !== currentStep.route) {
      setRect(null);
      router.push(currentStep.route);
    }

    const startedAt = Date.now();
    const attemptResolve = () => {
      if (cancelled) return;
      const el = findFirstVisibleTarget(currentStep.targets);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" });
        setRect(el.getBoundingClientRect());
        settleTimer = window.setTimeout(() => {
          if (!cancelled) {
            setRect(el.getBoundingClientRect());
          }
        }, 230);
        return;
      }
      if (Date.now() - startedAt < 1500) {
        pollTimer = window.setTimeout(attemptResolve, 90);
      } else {
        setRect(null);
      }
    };

    pollTimer = window.setTimeout(attemptResolve, pathname === currentStep.route ? 40 : 120);

    return () => {
      cancelled = true;
      if (pollTimer !== null) window.clearTimeout(pollTimer);
      if (settleTimer !== null) window.clearTimeout(settleTimer);
    };
  }, [active, stepIdx, currentStep, pathname, router]);

  useEffect(() => {
    if (!active) return;
    const onViewportChange = () => updateRectOnly();
    window.addEventListener("resize", onViewportChange);
    window.addEventListener("scroll", onViewportChange, true);
    return () => {
      window.removeEventListener("resize", onViewportChange);
      window.removeEventListener("scroll", onViewportChange, true);
    };
  }, [active, updateRectOnly]);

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

  if (!active || !currentStep) return null;

  const isLast = stepIdx >= TOUR_STEPS.length - 1;
  const padding = 8;
  const vw = typeof window !== "undefined" ? window.innerWidth : 1024;
  const vh = typeof window !== "undefined" ? window.innerHeight : 768;
  const popWidth = Math.min(320, Math.max(240, vw - 24));
  const estPopHeight = 205;

  let popTop = Math.max(12, vh / 2 - estPopHeight / 2);
  if (rect) {
    const spaceBelow = vh - (rect.bottom + 14);
    const spaceAbove = rect.top - 14;
    if (spaceBelow >= estPopHeight) {
      popTop = rect.bottom + 14;
    } else if (spaceAbove >= estPopHeight) {
      popTop = Math.max(12, rect.top - estPopHeight - 14);
    } else {
      popTop = Math.max(12, Math.min(vh - estPopHeight - 12, rect.bottom + 10));
    }
  }

  const rawLeft = rect
    ? isFa
      ? rect.right - popWidth
      : rect.left
    : vw / 2 - popWidth / 2;
  const popLeft = Math.max(12, Math.min(vw - popWidth - 12, rawLeft));

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-[65] pointer-events-auto">
        {rect ? (
          <motion.div
            layout
            transition={{ type: "spring", stiffness: 260, damping: 28 }}
            style={{
              position: "fixed",
              top: Math.max(4, rect.top - padding),
              left: Math.max(4, rect.left - padding),
              width: Math.max(16, rect.width + padding * 2),
              height: Math.max(16, rect.height + padding * 2),
              boxShadow: "0 0 0 9999px rgba(3, 7, 18, 0.78)",
            }}
            className="rounded-2xl border-2 border-cyan-400 pointer-events-none"
          />
        ) : (
          <div className="fixed inset-0 bg-black/75 pointer-events-none" />
        )}

        <div className="fixed inset-0" onClick={() => void handleClose()} />

        <motion.div
          key={currentStep.id}
          initial={{ opacity: 0, y: 10, scale: 0.96 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.2 }}
          style={{ top: popTop, left: popLeft, width: popWidth }}
          className="fixed z-10 glass-card rounded-2xl border border-cyan-400/45 bg-[#0B1120]/98 backdrop-blur-xl p-4 shadow-2xl space-y-3"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-cyan-300 text-xs font-semibold">
              <Compass className="w-4 h-4" />
              <span className="font-num">
                {stepIdx + 1} / {TOUR_STEPS.length}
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
                    setStepIdx((i) => Math.min(TOUR_STEPS.length - 1, i + 1));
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
