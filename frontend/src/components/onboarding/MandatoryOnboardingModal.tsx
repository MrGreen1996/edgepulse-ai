"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Brain,
  CheckCircle2,
  Database,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

const MARKET_OPTIONS = ["EURUSD", "XAUUSD", "GBPUSD", "USDJPY", "US30", "NAS100", "BTCUSD"];
const TF_OPTIONS = ["M1", "M5", "M15", "H1", "H4", "D1"];
const SESSION_OPTIONS = ["ASIA", "LONDON", "OVERLAP", "NY"];

interface ScenarioQuestion {
  id: string;
  title_fa: string;
  title_en: string;
  options: Array<{ score: number; label_fa: string; label_en: string }>;
}

export const SCENARIO_QUESTIONS: ScenarioQuestion[] = [
  {
    id: "patience",
    title_fa: "۱. معامله در سود است (+1R) اما هنوز به هدف نهایی نرسیده و یک کندل برگشتی می‌بینید؛ معمولاً چه کار می‌کنید؟",
    title_en: "1. Price reaches +1R and prints a sharp pullback candle before your target. What do you usually do?",
    options: [
      { score: 5, label_fa: "طبق برنامه منتظر حد سود می‌مانم و دستکاری نمی‌کنم", label_en: "Stick to my plan and let the target play out" },
      { score: 4, label_fa: "فقط حد ضرر را به نقطه ورود می‌آورم", label_en: "Move stop-loss strictly to breakeven only" },
      { score: 2, label_fa: "نیمی از حجم را می‌بندم تا استرس کم شود", label_en: "Close half early just to relieve anxiety" },
      { score: 1, label_fa: "بلافاصله کل معامله را می‌بندم از ترس برگشت سود", label_en: "Close the entire trade immediately out of fear" },
    ],
  },
  {
    id: "stop_discipline",
    title_fa: "۲. قیمت به سرعت به سمت حد ضرر شما حرکت می‌کند و فاصله کمی تا استاپ باقی مانده؛ واکنش شما چیست؟",
    title_en: "2. Price accelerates toward your stop-loss and is a few pips away. How do you react?",
    options: [
      { score: 5, label_fa: "حد ضرر را لمس نمی‌کنم؛ اشتباه بوده و باید بسته شود", label_en: "Leave the stop untouched; the invalidation is valid" },
      { score: 4, label_fa: "اجازه می‌دهم بخورد و بعد شرایط را دوباره بررسی می‌کنم", label_en: "Let it stop out, then wait calmly for a new setup" },
      { score: 2, label_fa: "گاهی حد ضرر را کمی عقب‌تر می‌برم تا جای تنفس داشته باشد", label_en: "Occasionally widen my stop a bit to avoid being wicked" },
      { score: 1, label_fa: "حد ضرر را حذف می‌کنم یا جابه‌جا می‌کنم تا در سود ببندم", label_en: "Remove or push the stop back hoping it returns" },
    ],
  },
  {
    id: "revenge_control",
    title_fa: "۳. دو معامله پشت‌سرهم با ضرر بسته شده‌اند؛ در ۱۵ دقیقه بعدی چه تصمیمی می‌گیرید؟",
    title_en: "3. Two trades in a row just stopped out cleanly. What happens in the next 15 minutes?",
    options: [
      { score: 5, label_fa: "چارت را می‌بندم، یادداشت می‌نویسم و استراحت می‌کنم", label_en: "Step away, journal both trades, and reset my mind" },
      { score: 4, label_fa: "فقط اگر ستاپ درجه یک تاییدشده دیدم با نصف حجم ورود می‌کنم", label_en: "Only take an A+ setup if valid, with half size" },
      { score: 2, label_fa: "به دنبال فرصت سریع روی همان نماد می‌گردم", label_en: "Actively hunt the same symbol for a quick rebound" },
      { score: 1, label_fa: "با حجم بیشتر وارد می‌شوم تا ضررها سریع جبران شوند", label_en: "Increase lot size right away to recover losses fast" },
    ],
  },
  {
    id: "plan_adherence",
    title_fa: "۴. یک حرکت ناگهانی در زمان انتشار خبر یا خارج از ساعت همیشگی می‌بینید بدون تایید چک‌لیست؛ چه می‌کنید؟",
    title_en: "4. Price spikes outside your session or during news without your setup checklist. What do you do?",
    options: [
      { score: 5, label_fa: "تماشا می‌کنم و اصلاً وارد نمی‌شوم؛ بیرون از برنامه است", label_en: "Watch it pass cleanly — no setup means no trade" },
      { score: 4, label_fa: "تنها به عنوان فرصت ازدست‌رفته ثبتش می‌کنم تا بعداً بررسی کنم", label_en: "Log it as an observation without entering live" },
      { score: 2, label_fa: "با حجم کوچک شانس خود را امتحان می‌کنم تا جا نمانم", label_en: "Take a small entry so I don't miss the move" },
      { score: 1, label_fa: "با عجله و با تمام ریسک مجاز وارد می‌شوم", label_en: "Jump in immediately at market before it runs" },
    ],
  },
];

export function MandatoryOnboardingModal() {
  const locale = useAppStore((s) => s.locale);
  const user = useAppStore((s) => s.user);
  const accounts = useAppStore((s) => s.accounts);
  const updateUser = useAppStore((s) => s.updateUser);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);

  const t = dictionary[locale];
  const isFa = locale === "fa";

  const [step, setStep] = useState(1);
  const [tradingStyle, setTradingStyle] = useState<"SCALPING" | "DAY_TRADING" | "SWING">("DAY_TRADING");
  const [markets, setMarkets] = useState<string[]>(["EURUSD", "XAUUSD"]);
  const [timeframes, setTimeframes] = useState<string[]>(["M15", "H1"]);
  const [sessions, setSessions] = useState<string[]>(["LONDON", "OVERLAP"]);
  const [accountType, setAccountType] = useState<"personal" | "prop_challenge" | "prop_funded" | "demo">("personal");
  const [maxRiskPct, setMaxRiskPct] = useState<number>(1.0);
  const [tone, setTone] = useState<"strict" | "balanced" | "supportive">("balanced");
  const [scenarioScores, setScenarioScores] = useState<Record<string, number>>({
    patience: 4,
    stop_discipline: 5,
    revenge_control: 4,
    plan_adherence: 4,
  });
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [adminDismissed, setAdminDismissed] = useState(false);

  if (!user || user.onboarding_completed || adminDismissed) {
    return null;
  }

  const toggleItem = (list: string[], val: string, setter: (v: string[]) => void) => {
    if (list.includes(val)) {
      if (list.length > 1) setter(list.filter((x) => x !== val));
    } else {
      setter([...list, val]);
    }
  };

  const handleFinish = async (consent: "ACCEPTED" | "DECLINED") => {
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const pScore = scenarioScores.patience || 4;
      const sScore = scenarioScores.stop_discipline || 4;
      const rScore = scenarioScores.revenge_control || 4;
      const aScore = scenarioScores.plan_adherence || 4;

      await apiClient.submitOnboardingQuiz({
        trading_style: tradingStyle,
        timeframes,
        markets,
        declared_max_risk_pct: maxRiskPct,
        preferred_sessions: sessions,
        account_type: accountType,
        tone_preference: tone,
        q1: pScore,
        q2: pScore,
        q3: aScore,
        q4: sScore,
        q5: sScore,
        q6: aScore,
        q7: rScore,
        q8: rScore,
        complete_onboarding: true,
      });

      await apiClient.submitOnboardingHistoryConsent(
        consent,
        accounts[0]?.id || null,
      );

      updateUser({
        onboarding_completed: true,
        history_import_consent: consent,
      });
      await refreshDashboard();
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : isFa
            ? "خطا در ذخیره تنظیمات اولیه. لطفاً دوباره تلاش کنید."
            : "Failed saving onboarding settings. Please retry.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t.onboarding.badge}
      className="fixed inset-0 z-[70] bg-black/85 backdrop-blur-md flex items-center justify-center p-3 sm:p-6 overflow-y-auto"
    >
      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 16 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
        className="w-full max-w-2xl glass-card rounded-3xl border border-emerald-500/30 p-5 sm:p-7 shadow-2xl shadow-emerald-950/40 my-auto"
      >
        {/* Header & Progress Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <Badge tone="emerald">
            <Sparkles className="w-3.5 h-3.5" />
            <span>{t.onboarding.badge}</span>
          </Badge>
          <div className="flex items-center gap-2">
            {user.role === "admin" && (
              <button
                type="button"
                onClick={() => {
                  setAdminDismissed(true);
                  updateUser({ onboarding_completed: true });
                }}
                className="text-[11px] px-2.5 py-1 rounded-lg border border-slate-700 bg-slate-800/70 text-slate-300 hover:text-emerald-300 cursor-pointer"
              >
                {isFa ? "رد کردن موقت (مدیر)" : "Bypass (Admin)"}
              </button>
            )}
            <span className="text-xs font-num text-slate-400">
              {t.onboarding.stepLabel} {step} {t.onboarding.of} 5
            </span>
          </div>
        </div>

        <div className="h-2 rounded-full bg-slate-900 border border-[#1E293B] overflow-hidden mb-6">
          <motion.div
            className="h-full rounded-full bg-gradient-to-r from-emerald-500 via-cyan-400 to-violet-400"
            animate={{ width: `${(step / 5) * 100}%` }}
            transition={{ type: "spring", stiffness: 160, damping: 22 }}
          />
        </div>

        <AnimatePresence mode="wait">
          {step === 1 && (
            <motion.div
              key="step1"
              initial={{ opacity: 0, x: isFa ? -16 : 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: isFa ? 16 : -16 }}
              transition={{ duration: 0.2 }}
              className="space-y-5"
            >
              <div>
                <h2 className="text-lg font-bold text-slate-100">{t.onboarding.step1Title}</h2>
                <p className="text-xs text-slate-400 mt-1">{t.onboarding.step1Sub}</p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                {(["SCALPING", "DAY_TRADING", "SWING"] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setTradingStyle(st)}
                    className={cn(
                      "rounded-2xl p-3.5 text-start border transition-all cursor-pointer",
                      tradingStyle === st
                        ? "bg-emerald-500/15 border-emerald-400 text-emerald-200 shadow-lg shadow-emerald-950/30"
                        : "bg-slate-900/70 border-[#1E293B] text-slate-300 hover:border-slate-600",
                    )}
                  >
                    <div className="text-xs font-semibold">{formatEnumLabel(locale, "trading_style", st)}</div>
                  </button>
                ))}
              </div>

              <div>
                <div className="text-xs text-slate-400 mb-2">
                  {isFa ? "بازارها و نمادهای اصلی:" : "Primary Markets & Pairs:"}
                </div>
                <div className="flex flex-wrap gap-2">
                  {MARKET_OPTIONS.map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => toggleItem(markets, m, setMarkets)}
                      className={cn(
                        "px-3 py-1.5 rounded-xl text-xs font-num border cursor-pointer transition-colors",
                        markets.includes(m)
                          ? "bg-cyan-500/20 border-cyan-400 text-cyan-200"
                          : "bg-slate-900 border-[#1E293B] text-slate-400",
                      )}
                    >
                      {m}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-xs text-slate-400 mb-2">
                  {isFa ? "تایم‌فریم‌های مورد استفاده:" : "Chart Timeframes:"}
                </div>
                <div className="flex flex-wrap gap-2">
                  {TF_OPTIONS.map((tf) => (
                    <button
                      key={tf}
                      type="button"
                      onClick={() => toggleItem(timeframes, tf, setTimeframes)}
                      className={cn(
                        "px-3 py-1.5 rounded-xl text-xs font-num border cursor-pointer transition-colors",
                        timeframes.includes(tf)
                          ? "bg-emerald-500/20 border-emerald-400 text-emerald-200"
                          : "bg-slate-900 border-[#1E293B] text-slate-400",
                      )}
                    >
                      {tf}
                    </button>
                  ))}
                </div>
              </div>
            </motion.div>
          )}

          {step === 2 && (
            <motion.div
              key="step2"
              initial={{ opacity: 0, x: isFa ? -16 : 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: isFa ? 16 : -16 }}
              transition={{ duration: 0.2 }}
              className="space-y-5"
            >
              <div>
                <h2 className="text-lg font-bold text-slate-100">{t.onboarding.step2Title}</h2>
                <p className="text-xs text-slate-400 mt-1">{t.onboarding.step2Sub}</p>
              </div>

              <div>
                <div className="text-xs text-slate-400 mb-2">
                  {isFa ? "نشست‌های زمانی معاملاتی:" : "Preferred Trading Sessions:"}
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  {SESSION_OPTIONS.map((sess) => (
                    <button
                      key={sess}
                      type="button"
                      onClick={() => toggleItem(sessions, sess, setSessions)}
                      className={cn(
                        "rounded-xl px-3.5 py-2.5 text-xs text-start border cursor-pointer transition-colors",
                        sessions.includes(sess)
                          ? "bg-cyan-500/15 border-cyan-400 text-cyan-200"
                          : "bg-slate-900 border-[#1E293B] text-slate-300",
                      )}
                    >
                      {formatEnumLabel(locale, "session", sess)}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-xs text-slate-400 mb-2">
                  {isFa ? "نوع حساب اصلی شما:" : "Primary Account Structure:"}
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  {(["personal", "prop_challenge", "prop_funded", "demo"] as const).map((ac) => (
                    <button
                      key={ac}
                      type="button"
                      onClick={() => setAccountType(ac)}
                      className={cn(
                        "rounded-xl px-3.5 py-3 text-xs text-start border cursor-pointer transition-colors",
                        accountType === ac
                          ? "bg-emerald-500/15 border-emerald-400 text-emerald-200"
                          : "bg-slate-900 border-[#1E293B] text-slate-300",
                      )}
                    >
                      {formatEnumLabel(locale, "account_type", ac)}
                    </button>
                  ))}
                </div>
              </div>
            </motion.div>
          )}

          {step === 3 && (
            <motion.div
              key="step3"
              initial={{ opacity: 0, x: isFa ? -16 : 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: isFa ? 16 : -16 }}
              transition={{ duration: 0.2 }}
              className="space-y-5"
            >
              <div>
                <h2 className="text-lg font-bold text-slate-100">{t.onboarding.step3Title}</h2>
                <p className="text-xs text-slate-400 mt-1">{t.onboarding.step3Sub}</p>
              </div>

              <div>
                <div className="text-xs text-slate-400 mb-2">
                  {isFa ? "حداکثر ریسک مجاز در هر معامله (درصد):" : "Maximum Risk per Trade (%):"}
                </div>
                <div className="grid grid-cols-4 gap-2.5">
                  {[0.25, 0.5, 1.0, 2.0].map((r) => (
                    <button
                      key={r}
                      type="button"
                      onClick={() => setMaxRiskPct(r)}
                      className={cn(
                        "rounded-xl py-3 font-num text-sm font-semibold border cursor-pointer transition-colors",
                        maxRiskPct === r
                          ? "bg-emerald-500/15 border-emerald-400 text-emerald-200"
                          : "bg-slate-900 border-[#1E293B] text-slate-300",
                      )}
                    >
                      {r}%
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-xs text-slate-400 mb-2">
                  {isFa ? "لحن بازخوردهای دستیار هوشمند:" : "Preferred Coaching Tone:"}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  {(["strict", "balanced", "supportive"] as const).map((tn) => (
                    <button
                      key={tn}
                      type="button"
                      onClick={() => setTone(tn)}
                      className={cn(
                        "rounded-xl p-3 text-xs text-start border cursor-pointer transition-colors",
                        tone === tn
                          ? "bg-violet-500/15 border-violet-400 text-violet-200"
                          : "bg-slate-900 border-[#1E293B] text-slate-300",
                      )}
                    >
                      {formatEnumLabel(locale, "tone", tn)}
                    </button>
                  ))}
                </div>
              </div>
            </motion.div>
          )}

          {step === 4 && (
            <motion.div
              key="step4"
              initial={{ opacity: 0, x: isFa ? -16 : 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: isFa ? 16 : -16 }}
              transition={{ duration: 0.2 }}
              className="space-y-4 max-h-[58vh] overflow-y-auto pe-1"
            >
              <div>
                <h2 className="text-lg font-bold text-slate-100">{t.onboarding.step4Title}</h2>
                <p className="text-xs text-slate-400 mt-1">{t.onboarding.step4Sub}</p>
              </div>

              <div className="space-y-4">
                {SCENARIO_QUESTIONS.map((q) => (
                  <div key={q.id} className="rounded-2xl bg-slate-900/75 border border-[#1E293B] p-3.5 space-y-2.5">
                    <div className="text-xs font-medium text-slate-200">
                      {isFa ? q.title_fa : q.title_en}
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {q.options.map((opt) => (
                        <button
                          key={opt.score}
                          type="button"
                          onClick={() =>
                            setScenarioScores((prev) => ({ ...prev, [q.id]: opt.score }))
                          }
                          className={cn(
                            "rounded-xl p-2.5 text-[11px] text-start border cursor-pointer transition-colors",
                            scenarioScores[q.id] === opt.score
                              ? "bg-emerald-500/15 border-emerald-400 text-emerald-200"
                              : "bg-slate-950/60 border-[#1E293B] text-slate-400 hover:text-slate-200",
                          )}
                        >
                          {isFa ? opt.label_fa : opt.label_en}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </motion.div>
          )}

          {step === 5 && (
            <motion.div
              key="step5"
              initial={{ opacity: 0, x: isFa ? -16 : 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: isFa ? 16 : -16 }}
              transition={{ duration: 0.2 }}
              className="space-y-4"
            >
              <div className="flex items-start gap-3">
                <div className="w-11 h-11 rounded-2xl bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center shrink-0">
                  <Database className="w-5 h-5 text-cyan-300" />
                </div>
                <div>
                  <h2 className="text-lg font-bold text-slate-100">{t.onboarding.step5Title}</h2>
                  <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">{t.onboarding.step5Sub}</p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
                <div className="rounded-xl bg-slate-900/80 border border-[#1E293B] p-3 space-y-1">
                  <Activity className="w-4 h-4 text-emerald-400" />
                  <div className="font-semibold text-slate-200">
                    {isFa ? "سود و افت لحظه‌ای" : "OHLC Excursion Scan"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {isFa ? "محاسبه بیشترین سود و ضرر طی معامله روی کندل‌ها" : "Measures intra-trade peaks and drawdowns from M15/H1 bars"}
                  </div>
                </div>
                <div className="rounded-xl bg-slate-900/80 border border-[#1E293B] p-3 space-y-1">
                  <Brain className="w-4 h-4 text-cyan-400" />
                  <div className="font-semibold text-slate-200">
                    {isFa ? "نوسان و حرکت پس از خروج" : "ATR & Post-Exit Sweep"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {isFa ? "بررسی ۵۰ کندل قبل و ۲۰ کندل بعد از خروج" : "50 pre-entry volatility bars + 20 post-exit continuation bars"}
                  </div>
                </div>
                <div className="rounded-xl bg-slate-900/80 border border-[#1E293B] p-3 space-y-1">
                  <ShieldCheck className="w-4 h-4 text-violet-400" />
                  <div className="font-semibold text-slate-200">
                    {isFa ? "تفکیک وزن آمار" : "35% vs 100% Weighting"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {isFa ? "امکان فیلتر و جداسازی کامل معاملات زنده از سوابق" : "Toggle Weighted, Live Only, or History Only anytime"}
                  </div>
                </div>
              </div>

              {errorMsg && (
                <div className="rounded-xl bg-red-500/15 border border-red-500/30 p-3 text-xs text-red-300">
                  {errorMsg}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
                <Button
                  variant="outline"
                  disabled={submitting}
                  onClick={() => void handleFinish("DECLINED")}
                  className="w-full"
                >
                  {t.onboarding.skipSync}
                </Button>
                <Button
                  disabled={submitting}
                  onClick={() => void handleFinish("ACCEPTED")}
                  className="w-full"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  <span>{t.onboarding.acceptSync}</span>
                </Button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Footer Controls for Steps 1-4 */}
        {step < 5 && (
          <div className="mt-6 pt-4 border-t border-[#1E293B] flex items-center justify-between">
            <Button
              variant="ghost"
              size="sm"
              disabled={step === 1}
              onClick={() => setStep((s) => Math.max(1, s - 1))}
            >
              {isFa ? <ArrowRight className="w-4 h-4" /> : <ArrowLeft className="w-4 h-4" />}
              <span>{t.onboarding.prev}</span>
            </Button>

            <Button
              size="sm"
              onClick={() => setStep((s) => Math.min(5, s + 1))}
            >
              <span>{t.onboarding.next}</span>
              {isFa ? <ArrowLeft className="w-4 h-4" /> : <ArrowRight className="w-4 h-4" />}
            </Button>
          </div>
        )}
      </motion.div>
    </div>
  );
}
