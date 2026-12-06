"use client";

import {
  Activity,
  Bot,
  Brain,
  CheckCircle2,
  ClipboardCheck,
  Compass,
  Loader2,
  PlaneTakeoff,
  Send,
  ShieldAlert,
  Sparkles,
  Sun,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { SCENARIO_QUESTIONS } from "@/components/onboarding/MandatoryOnboardingModal";
import { EChartsBox } from "@/components/quant/EChartsBox";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { cancelledFeedback } from "@/stores/toastStore";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { StyledSelect } from "@/components/ui/StyledSelect";
import {
  apiClient,
  DailyReadinessSnapshot,
  DebriefHistoryItem,
  DebriefResult,
  EdgeChatResponse,
  FlightCheckResponse,
  OnboardingQuizResponse,
  PlaybookItem,
  RealityGapReport,
  TraderDnaSnapshot,
} from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { formatDateTime } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

type CopilotTab = "chat" | "flightCheck" | "dna" | "debrief";

export default function CoPilotPage() {
  const user = useAppStore((s) => s.user);
  const locale = useAppStore((s) => s.locale);
  const lastEventAt = useAppStore((s) => s.lastEventAt);
  const t = dictionary[locale];

  const [tab, setTab] = useState<CopilotTab>("chat");

  // Chat state
  const [question, setQuestion] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatHistory, setChatHistory] = useState<EdgeChatResponse[]>([]);
  const [chatError, setChatError] = useState<string | null>(null);

  // Flight Check state
  const [playbooks, setPlaybooks] = useState<PlaybookItem[]>([]);
  const [fcSymbol, setFcSymbol] = useState("EURUSD");
  const [fcDir, setFcDir] = useState<"BUY" | "SELL">("BUY");
  const [fcSetupId, setFcSetupId] = useState("");
  const [fcRisk, setFcRisk] = useState("1.0");
  const [fcEntry, setFcEntry] = useState("");
  const [fcSl, setFcSl] = useState("");
  const [fcTp, setFcTp] = useState("");
  const [fcIdea, setFcIdea] = useState("");
  const [fcFile, setFcFile] = useState<File | null>(null);
  const [fcLoading, setFcLoading] = useState(false);
  const [fcResult, setFcResult] = useState<FlightCheckResponse | null>(null);
  const [fcError, setFcError] = useState<string | null>(null);

  // DNA & Reality Gap state
  const [dna, setDna] = useState<TraderDnaSnapshot | null>(null);
  const [quizRes, setQuizRes] = useState<OnboardingQuizResponse | null>(null);
  const [realityGap, setRealityGap] = useState<RealityGapReport | null>(null);
  const [quizStyle, setQuizStyle] = useState<"SCALPING" | "DAY_TRADING" | "SWING">("DAY_TRADING");
  const [quizRisk, setQuizRisk] = useState("1.0");
  const [quizAccountType, setQuizAccountType] = useState<"personal" | "prop_challenge" | "prop_funded" | "demo">("personal");
  const [quizTone, setQuizTone] = useState<"strict" | "balanced" | "supportive">("balanced");
  const [quizTimeframes, setQuizTimeframes] = useState("M15, H1");
  const [quizSessions, setQuizSessions] = useState("LONDON, NY");
  const [scenarioScores, setScenarioScores] = useState<Record<string, number>>({
    patience: 4,
    stop_discipline: 5,
    revenge_control: 4,
    plan_adherence: 4,
  });
  const [dnaBusy, setDnaBusy] = useState(false);
  const [dnaError, setDnaError] = useState<string | null>(null);

  // Readiness & Debrief state
  const [readiness, setReadiness] = useState<DailyReadinessSnapshot | null>(null);
  const [sleepScore, setSleepScore] = useState(8);
  const [stressScore, setStressScore] = useState(3);
  const [focusScore, setFocusScore] = useState(8);
  const [readinessNotes, setReadinessNotes] = useState("");
  const [debriefs, setDebriefs] = useState<DebriefHistoryItem[]>([]);
  const [latestDebrief, setLatestDebrief] = useState<DebriefResult | null>(null);
  const [debriefBusy, setDebriefBusy] = useState(false);
  const [debriefError, setDebriefError] = useState<string | null>(null);

  const loadBaseData = useCallback(async () => {
    if (!user) return;
    const [pbRes, dnaRes, rdRes, dbRes] = await Promise.allSettled([
      apiClient.listPlaybooks(true),
      apiClient.getTraderDna(),
      apiClient.getTodayReadiness(),
      apiClient.listDebriefs(),
    ]);
    if (pbRes.status === "fulfilled") setPlaybooks(pbRes.value.data.items);
    if (dnaRes.status === "fulfilled") {
      setDna(dnaRes.value.data);
      if (dnaRes.value.data.reality_gap_report) {
        setRealityGap(dnaRes.value.data.reality_gap_report);
      }
    }
    if (rdRes.status === "fulfilled") {
      setReadiness(rdRes.value.data);
      if (rdRes.value.data.sleep_score) setSleepScore(rdRes.value.data.sleep_score);
      if (rdRes.value.data.stress_score) setStressScore(rdRes.value.data.stress_score);
      if (rdRes.value.data.focus_score) setFocusScore(rdRes.value.data.focus_score);
    }
    if (dbRes.status === "fulfilled") setDebriefs(dbRes.value.data.items);
  }, [user]);

  useEffect(() => {
    if (!user) return;
    void loadBaseData();
  }, [user, loadBaseData, lastEventAt]);

  const handleAskEdge = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setChatLoading(true);
    setChatError(null);
    try {
      const res = await apiClient.askEdgeChat(question.trim());
      setChatHistory((prev) => [res.data, ...prev]);
      setQuestion("");
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "AI Chat unavailable");
    } finally {
      setChatLoading(false);
    }
  };

  const handleFlightCheck = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fcSymbol.trim()) return;
    setFcLoading(true);
    setFcError(null);
    try {
      const res = await apiClient.runFlightCheck({
        symbol: fcSymbol.trim().toUpperCase(),
        direction: fcDir,
        setup_id: fcSetupId || null,
        entry_price: fcEntry ? Number(fcEntry) : null,
        sl_price: fcSl ? Number(fcSl) : null,
        tp_price: fcTp ? Number(fcTp) : null,
        risk_pct: fcRisk ? Number(fcRisk) : null,
        idea_text: fcIdea || null,
        file: fcFile,
      });
      setFcResult(res.data);
    } catch (err) {
      setFcError(err instanceof Error ? err.message : "Flight Check failed");
    } finally {
      setFcLoading(false);
    }
  };

  const handleSubmitQuiz = async (e: React.FormEvent) => {
    e.preventDefault();
    setDnaBusy(true);
    setDnaError(null);
    try {
      const tfs = quizTimeframes.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
      const sess = quizSessions.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
      const pScore = scenarioScores.patience || 4;
      const sScore = scenarioScores.stop_discipline || 4;
      const rScore = scenarioScores.revenge_control || 4;
      const aScore = scenarioScores.plan_adherence || 4;
      const res = await apiClient.submitOnboardingQuiz({
        trading_style: quizStyle,
        timeframes: tfs.length ? tfs : ["M15", "H1"],
        markets: ["EURUSD", "XAUUSD"],
        declared_max_risk_pct: Number(quizRisk) || 1.0,
        preferred_sessions: sess.length ? sess : ["LONDON", "NY"],
        account_type: quizAccountType,
        tone_preference: quizTone,
        q1: pScore,
        q2: pScore,
        q3: aScore,
        q4: sScore,
        q5: sScore,
        q6: aScore,
        q7: rScore,
        q8: rScore,
      });
      setQuizRes(res.data);
      const refreshed = await apiClient.getTraderDna();
      setDna(refreshed.data);
    } catch (err) {
      setDnaError(err instanceof Error ? err.message : "Quiz submission failed");
    } finally {
      setDnaBusy(false);
    }
  };

  const handleComputeGap = async () => {
    setDnaBusy(true);
    setDnaError(null);
    try {
      const res = await apiClient.computeRealityGap();
      setRealityGap(res.data);
      const refreshed = await apiClient.getTraderDna();
      setDna(refreshed.data);
    } catch (err) {
      setDnaError(err instanceof Error ? err.message : "Reality gap failed");
    } finally {
      setDnaBusy(false);
    }
  };

  const handleSaveReadiness = async (e: React.FormEvent) => {
    e.preventDefault();
    setDebriefBusy(true);
    setDebriefError(null);
    try {
      const res = await apiClient.submitDailyReadiness({
        sleep_score: sleepScore,
        stress_score: stressScore,
        focus_score: focusScore,
        notes: readinessNotes || null,
        checked_in_via: "WEB",
      });
      setReadiness(res.data);
    } catch (err) {
      setDebriefError(err instanceof Error ? err.message : "Failed saving readiness");
    } finally {
      setDebriefBusy(false);
    }
  };

  const handleGenerateDebrief = async (days: number) => {
    setDebriefBusy(true);
    setDebriefError(null);
    try {
      const res = await apiClient.generateDebrief(days);
      setLatestDebrief(res.data);
      const list = await apiClient.listDebriefs();
      setDebriefs(list.data.items);
    } catch (err) {
      setDebriefError(err instanceof Error ? err.message : "Debrief generation unavailable");
    } finally {
      setDebriefBusy(false);
    }
  };

  const tabs: Array<{
    id: CopilotTab;
    label: string;
    icon: typeof Bot;
    tone: string;
    iconBg: string;
  }> = [
    {
      id: "chat",
      label: t.copilot.tabs.chat,
      icon: Bot,
      tone: "border-emerald-500/50 bg-gradient-to-br from-emerald-500/20 via-emerald-500/10 to-slate-900/90 text-emerald-100 shadow-lg shadow-emerald-500/15",
      iconBg: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
    },
    {
      id: "flightCheck",
      label: t.copilot.tabs.flightCheck,
      icon: PlaneTakeoff,
      tone: "border-cyan-500/50 bg-gradient-to-br from-cyan-500/20 via-cyan-500/10 to-slate-900/90 text-cyan-100 shadow-lg shadow-cyan-500/15",
      iconBg: "bg-cyan-500/20 text-cyan-300 border-cyan-500/40",
    },
    {
      id: "dna",
      label: t.copilot.tabs.dna,
      icon: Brain,
      tone: "border-violet-500/50 bg-gradient-to-br from-violet-500/20 via-violet-500/10 to-slate-900/90 text-violet-100 shadow-lg shadow-violet-500/15",
      iconBg: "bg-violet-500/20 text-violet-300 border-violet-500/40",
    },
    {
      id: "debrief",
      label: t.copilot.tabs.debrief,
      icon: Sun,
      tone: "border-amber-500/50 bg-gradient-to-br from-amber-500/20 via-amber-500/10 to-slate-900/90 text-amber-100 shadow-lg shadow-amber-500/15",
      iconBg: "bg-amber-500/20 text-amber-300 border-amber-500/40",
    },
  ];

  const presets = [
    locale === "fa" ? "بهترین و ضعیف‌ترین زمان معاملاتی من کدام است؟" : "Which session has my highest expectancy?",
    locale === "fa" ? "عملکرد من پس از معاملات زیان‌ده چطور تغییر می‌کند؟" : "Compare my performance after a win vs after a loss.",
    locale === "fa" ? "اگر حد ضرر و سود را دستکاری نمی‌کردم نتیجه چقدر فرق می‌کرد؟" : "How much return did I miss compared to leaving initial SL and TP untouched?",
  ];

  return (
    <AppShell>
      <div>
        <h1 className="text-lg font-bold text-slate-100">{t.copilot.title}</h1>
        <p className="text-xs text-slate-400 mt-0.5">{t.copilot.subtitle}</p>
      </div>

      {/* Responsive 2x2 Visual Icon Card Grid (Zero Horizontal Scroll on Mobile) */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
        {tabs.map((tb) => {
          const Icon = tb.icon;
          const active = tab === tb.id;
          return (
            <button
              key={tb.id}
              type="button"
              onClick={() => setTab(tb.id)}
              className={`rounded-2xl p-3 text-start border transition-all duration-200 cursor-pointer flex items-center gap-2.5 min-w-0 hover:scale-[1.01] active:scale-[0.98] ${
                active
                  ? tb.tone
                  : "border-[#1E293B] bg-[#0B101C]/85 text-slate-400 hover:text-slate-200 hover:border-slate-700"
              }`}
            >
              <span
                className={`w-9 h-9 rounded-xl border flex items-center justify-center shrink-0 ${
                  active ? tb.iconBg : "bg-slate-900/80 border-slate-800 text-slate-400"
                }`}
              >
                <Icon className="w-4 h-4" />
              </span>
              <span className="text-xs sm:text-sm font-semibold leading-snug line-clamp-2">
                {tb.label}
              </span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: CHAT WITH YOUR EDGE */}
      {tab === "chat" && (
        <div className="space-y-4">
          <Card className="space-y-3">
            <div className="flex flex-wrap gap-2">
              {presets.map((p, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setQuestion(p)}
                  className="text-start text-[11px] rounded-xl border border-[#1E293B] bg-[#090D16] hover:border-cyan-500/50 px-3 py-1.5 text-slate-300 cursor-pointer"
                >
                  <Sparkles className="w-3 h-3 text-cyan-400 inline me-1.5" />
                  {p}
                </button>
              ))}
            </div>

            <ActionForm onSubmit={handleAskEdge} className="flex flex-col sm:flex-row gap-2">
              <Input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={t.copilot.askPlaceholder}
                className="flex-1"
              />
              <Button type="submit" isLoading={chatLoading} className="gap-1.5 shrink-0">
                {chatLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                <span>{chatLoading ? t.copilot.asking : t.copilot.askBtn}</span>
              </Button>
            </ActionForm>

            {chatError && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {chatError}
              </div>
            )}
          </Card>

          <div className="space-y-4">
            {chatHistory.map((item, idx) => {
              const chartOption =
                item.chart_spec && item.chart_spec.labels?.length > 0
                  ? {
                      backgroundColor: "transparent",
                      tooltip: { trigger: "axis" },
                      grid: { left: 42, right: 16, top: 36, bottom: 28 },
                      title: {
                        text: item.chart_spec.title,
                        textStyle: { color: "#94A3B8", fontSize: 12 },
                      },
                      xAxis: {
                        type: "category",
                        data: item.chart_spec.labels,
                        axisLabel: { color: "#94A3B8", fontSize: 11 },
                      },
                      yAxis: {
                        type: "value",
                        splitLine: { lineStyle: { color: "#1E293B" } },
                        axisLabel: { color: "#94A3B8", fontSize: 11 },
                      },
                      series: [
                        {
                          type: item.chart_spec.type === "line" ? "line" : "bar",
                          data: item.chart_spec.values,
                          smooth: true,
                          itemStyle: { color: "#10B981", borderRadius: [4, 4, 0, 0] },
                        },
                      ],
                    }
                  : null;

              return (
                <Card key={idx} className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs font-semibold text-cyan-300">{item.question}</div>
                    <div className="flex flex-wrap gap-1.5">
                      {item.tool_data_used.map((td, tIdx) => (
                        <Badge key={tIdx} tone="neutral" className="font-num text-[10px]">
                          {td.tool}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <div className="text-sm text-slate-200 whitespace-pre-wrap leading-relaxed">
                    {item.answer_markdown}
                  </div>
                  {chartOption && (
                    <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-2" dir="ltr">
                      <EChartsBox option={chartOption} height={240} />
                    </div>
                  )}
                </Card>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 2: PRE-TRADE 5s FLIGHT CHECK */}
      {tab === "flightCheck" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card title={t.copilot.tabs.flightCheck} className="overflow-visible">
            <ActionForm onSubmit={handleFlightCheck} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.symbol}</label>
                  <Input value={fcSymbol} onChange={(e) => setFcSymbol(e.target.value)} required dir="ltr" />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.direction}</label>
                  <SegmentedControl
                    layoutId="copilot-fc-dir"
                    columns={2}
                    value={fcDir}
                    onChange={(val) => setFcDir(val as "BUY" | "SELL")}
                    options={[
                      { value: "BUY", label: formatEnumLabel(locale, "direction", "BUY"), tone: "emerald" },
                      { value: "SELL", label: formatEnumLabel(locale, "direction", "SELL"), tone: "crimson" },
                    ]}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.plannedRisk}</label>
                  <Input type="number" step="0.1" value={fcRisk} onChange={(e) => setFcRisk(e.target.value)} />
                </div>
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1.5">{t.journal.playbookSelect}</label>
                <StyledSelect
                  ariaLabel={t.journal.playbookSelect}
                  value={fcSetupId}
                  onChange={(val) => setFcSetupId(val)}
                  options={[
                    { value: "", label: t.journal.noPlaybook },
                    ...playbooks.map((pb) => ({
                      value: pb.id,
                      label: pb.name,
                      badge: pb.style_category || undefined,
                    })),
                  ]}
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <Input
                  type="number"
                  step="any"
                  placeholder={locale === "fa" ? "نقطه ورود" : "Entry Price"}
                  value={fcEntry}
                  onChange={(e) => setFcEntry(e.target.value)}
                />
                <Input
                  type="number"
                  step="any"
                  placeholder={locale === "fa" ? "حد ضرر (SL)" : "Stop-Loss (SL)"}
                  value={fcSl}
                  onChange={(e) => setFcSl(e.target.value)}
                />
                <Input
                  type="number"
                  step="any"
                  placeholder={locale === "fa" ? "حد سود (TP)" : "Take-Profit (TP)"}
                  value={fcTp}
                  onChange={(e) => setFcTp(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.ideaLabel}</label>
                <textarea
                  rows={2}
                  value={fcIdea}
                  onChange={(e) => setFcIdea(e.target.value)}
                  className="w-full rounded-xl border border-[#1E293B] bg-[#090D16]/80 p-3 text-sm text-slate-100 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.chartUpload}</label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => setFcFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-400 file:me-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-slate-800 file:text-slate-200"
                />
              </div>

              {fcError && (
                <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                  {fcError}
                </div>
              )}

              <Button type="submit" isLoading={fcLoading} className="w-full gap-2">
                {fcLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <PlaneTakeoff className="w-4 h-4" />}
                <span>{fcLoading ? t.copilot.checking : t.copilot.runFlightCheck}</span>
              </Button>
            </ActionForm>
          </Card>

          <Card title={locale === "fa" ? "ارزیابی چراغ راهنما پیش از ورود" : "Traffic-Light Verdict"}>
            {!fcResult ? (
              <p className="text-xs text-slate-500 py-8 text-center">
                {locale === "fa"
                  ? "فرم بررسی پیش از معامله را اجرا کنید تا وضعیت مجاز/احتیاط/توقف صادر شود."
                  : "Submit parameters to receive deterministic guardrails + Gemini AI verdict."}
              </p>
            ) : (
              <div className="space-y-4">
                <div
                  className={`rounded-2xl border p-4 flex items-center justify-between ${
                    fcResult.verdict === "GREEN"
                      ? "border-emerald-500/50 bg-emerald-500/10"
                      : fcResult.verdict === "YELLOW"
                        ? "border-amber-500/50 bg-amber-500/10"
                        : "border-red-500/50 bg-red-500/10"
                  }`}
                >
                  <div>
                    <div className="text-xs text-slate-400">
                      {locale === "fa" ? "نتیجه بررسی" : "Verdict"}
                    </div>
                    <div className="text-lg sm:text-xl font-bold mt-0.5">
                      {formatEnumLabel(locale, "verdict", fcResult.verdict)}
                    </div>
                  </div>
                  <div className="text-end">
                    <div className="text-xs text-slate-400">
                      {locale === "fa" ? "امتیاز آمادگی" : "Readiness"}
                    </div>
                    <div className="text-xl font-bold font-num">{fcResult.readiness_score}/100</div>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <Badge tone={fcResult.risk_check_ok ? "emerald" : "crimson"}>
                    {locale === "fa" ? "بررسی ریسک:" : "Risk Check:"}{" "}
                    {fcResult.risk_check_ok
                      ? locale === "fa"
                        ? "تایید"
                        : "PASS"
                      : locale === "fa"
                        ? "رد"
                        : "FAIL"}
                  </Badge>
                  <Badge tone={fcResult.news_check_ok ? "emerald" : "crimson"}>
                    {locale === "fa" ? "تقویم خبر:" : "News Check:"}{" "}
                    {fcResult.news_check_ok
                      ? locale === "fa"
                        ? "ایمن"
                        : "PASS"
                      : locale === "fa"
                        ? "ممنوعیت خبر"
                        : "BLOCK"}
                  </Badge>
                  <Badge tone={fcResult.playbook_check_ok ? "emerald" : "amber"}>
                    {locale === "fa" ? "استراتژی:" : "Playbook:"}{" "}
                    {fcResult.playbook_check_ok
                      ? locale === "fa"
                        ? "هم‌راستا"
                        : "ALIGNED"
                      : locale === "fa"
                        ? "نیاز به بازبینی"
                        : "CHECK"}
                  </Badge>
                </div>

                <p className="text-xs text-slate-200 leading-relaxed">
                  {locale === "fa" ? (fcResult.summary_fa || fcResult.summary_en) : (fcResult.summary_en || fcResult.summary_fa)}
                </p>

                {fcResult.warnings.length > 0 && (
                  <div className="space-y-1.5">
                    {fcResult.warnings.map((w, i) => (
                      <div
                        key={i}
                        className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200 flex items-center gap-2"
                      >
                        <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 3: TRADER DNA QUIZ & REALITY GAP */}
      {tab === "dna" && (
        <div className="space-y-6">
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="cyan">
                  <Compass className="w-3.5 h-3.5" />
                  <span>
                    {locale === "fa" ? `مرحله ${dna?.calibration_stage ?? 0}` : `Stage ${dna?.calibration_stage ?? 0}`} (
                    {dna?.calibration_progress_pct ?? 0}%)
                  </span>
                </Badge>
                <Badge tone="emerald">
                  {dna?.friction_mode === "HIGH_TOUCH"
                    ? locale === "fa"
                      ? "راهنمای کامل مرحله اول"
                      : "High-Touch Calibration"
                    : dna?.friction_mode === "LOW_FRICTION"
                      ? locale === "fa"
                        ? "همگام‌سازی خودکار سبک"
                        : "Low Friction Co-Pilot"
                      : locale === "fa"
                        ? "مرحله آشنایی اولیه"
                        : "Onboarding Calibration"}
                </Badge>
                {dna?.archetype_label && <Badge tone="amber">{dna.archetype_label}</Badge>}
              </div>
              <Button type="button" size="sm" variant="outline" isLoading={dnaBusy} onClick={() => handleComputeGap()}>
                <Activity className="w-3.5 h-3.5 text-cyan-400" />
                <span>{t.copilot.runRealityGap}</span>
              </Button>
            </div>

            {/* 4-Phase Cold-Start Stepper */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
              {[
                { stage: 0, title: locale === "fa" ? "فاز ۰: شناخت اولیه" : "Phase 0: Onboarding", range: locale === "fa" ? "۰ معامله" : "0 trades" },
                { stage: 1, title: locale === "fa" ? "فاز ۱: کالیبراسیون" : "Phase 1: High-Touch", range: locale === "fa" ? "۱ تا ۳۰ معامله" : "1–30 trades" },
                { stage: 2, title: locale === "fa" ? "فاز ۲: آینه واقعیت" : "Phase 2: Reality Check", range: locale === "fa" ? "۳۰ تا ۱۰۰ معامله" : "30–100 trades" },
                { stage: 3, title: locale === "fa" ? "فاز ۳: هم‌خلبان حرفه‌ای" : "Phase 3: Co-Pilot", range: locale === "fa" ? "بیش از ۱۰۰ معامله" : "100+ trades" },
              ].map((step) => {
                const curStage = dna?.calibration_stage ?? 0;
                const active = curStage === step.stage;
                const completed = curStage > step.stage;
                return (
                  <div
                    key={step.stage}
                    className={`rounded-xl border p-2.5 text-xs transition-colors ${
                      active
                        ? "border-cyan-500/50 bg-cyan-500/10 text-cyan-200"
                        : completed
                          ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                          : "border-[#1E293B] bg-[#090D16]/70 text-slate-400"
                    }`}
                  >
                    <div className="font-semibold truncate">{step.title}</div>
                    <div className="font-num text-[11px] opacity-80 mt-0.5">{step.range}</div>
                  </div>
                );
              })}
            </div>
            {dnaError && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {dnaError}
              </div>
            )}
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card title={t.copilot.dnaQuizTitle} className="overflow-visible">
              <ActionForm onSubmit={handleSubmitQuiz} className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "سبک معامله‌گری" : "Trading Style"}
                    </label>
                    <StyledSelect
                      ariaLabel={locale === "fa" ? "سبک معامله‌گری" : "Trading Style"}
                      value={quizStyle}
                      onChange={(val) => setQuizStyle(val as "SCALPING" | "DAY_TRADING" | "SWING")}
                      options={["SCALPING", "DAY_TRADING", "SWING"].map((code) => ({
                        value: code,
                        label: formatEnumLabel(locale, "trading_style", code),
                      }))}
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "حداکثر ریسک اعلامی (٪)" : "Declared Max Risk (%)"}
                    </label>
                    <Input type="number" step="0.1" value={quizRisk} onChange={(e) => setQuizRisk(e.target.value)} />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "نوع حساب" : "Account Mode"}
                    </label>
                    <StyledSelect
                      ariaLabel={locale === "fa" ? "نوع حساب" : "Account Mode"}
                      value={quizAccountType}
                      onChange={(val) =>
                        setQuizAccountType(
                          val as "personal" | "prop_challenge" | "prop_funded" | "demo",
                        )
                      }
                      options={["personal", "prop_challenge", "prop_funded", "demo"].map((code) => ({
                        value: code,
                        label: formatEnumLabel(locale, "account_type", code),
                      }))}
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "لحن مربی هوشمند" : "AI Tone"}
                    </label>
                    <StyledSelect
                      ariaLabel={locale === "fa" ? "لحن مربی هوشمند" : "AI Tone"}
                      value={quizTone}
                      onChange={(val) => setQuizTone(val as "strict" | "balanced" | "supportive")}
                      options={["strict", "balanced", "supportive"].map((code) => ({
                        value: code,
                        label: formatEnumLabel(locale, "tone", code),
                      }))}
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "تایم‌فریم‌های اصلی" : "Timeframes"}
                    </label>
                    <Input value={quizTimeframes} onChange={(e) => setQuizTimeframes(e.target.value)} dir="ltr" />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "سشن‌های معاملاتی منتخب" : "Preferred Sessions"}
                    </label>
                    <Input value={quizSessions} onChange={(e) => setQuizSessions(e.target.value)} dir="ltr" />
                  </div>
                </div>

                {/* 4 Interactive Real-Scenario Cards */}
                <div className="space-y-3 pt-1">
                  <div className="text-xs font-medium text-slate-300">
                    {locale === "fa"
                      ? "سناریوهای واقعی رفتار معامله‌گری (گزینه نزدیک‌تر به واکنش همیشگی خود را انتخاب کنید)"
                      : "Real-World Execution Scenarios (Select how you typically react)"}
                  </div>
                  <div className="space-y-3">
                    {SCENARIO_QUESTIONS.map((q) => (
                      <div
                        key={q.id}
                        className="rounded-2xl border border-[#1E293B] bg-[#090D16]/75 p-3 space-y-2"
                      >
                        <div className="text-xs font-medium text-slate-200 leading-relaxed">
                          {locale === "fa" ? q.title_fa : q.title_en}
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                          {q.options.map((opt) => {
                            const selected = (scenarioScores[q.id] ?? 4) === opt.score;
                            return (
                              <button
                                key={opt.score}
                                type="button"
                                onClick={() =>
                                  setScenarioScores((prev) => ({
                                    ...prev,
                                    [q.id]: opt.score,
                                  }))
                                }
                                className={`rounded-xl border px-2.5 py-2 text-start text-[11px] leading-snug transition-all cursor-pointer ${
                                  selected
                                    ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-200 shadow-sm shadow-emerald-500/10"
                                    : "border-[#1E293B] bg-[#0B101C]/80 text-slate-400 hover:text-slate-200 hover:border-slate-700"
                                }`}
                              >
                                {locale === "fa" ? opt.label_fa : opt.label_en}
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <Button type="button" variant="outline" onClick={async () => {
                  await loadBaseData();
                  setQuizStyle("DAY_TRADING"); setQuizRisk("1.0"); setQuizAccountType("personal");
                  setQuizTone("balanced"); setQuizTimeframes("M15, H1"); setQuizSessions("LONDON, NY");
                  setScenarioScores({ patience: 4, stop_discipline: 5, revenge_control: 4, plan_adherence: 4 });
                  cancelledFeedback();
                }}>{locale === "fa" ? "لغو تغییرات" : "Cancel changes"}</Button>
                <Button type="submit" isLoading={dnaBusy} className="w-full">
                  {dnaBusy ? "..." : t.copilot.saveQuiz}
                </Button>
              </ActionForm>

              {quizRes && (
                <div className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs space-y-1">
                  <div className="font-semibold text-emerald-300">{quizRes.archetype_label}</div>
                  <div className="text-slate-300">
                    {locale === "fa" ? "استراتژی‌های پیشنهادی شروع: " : "Recommended Starter Strategies: "}
                    {quizRes.starter_playbooks.map((sp) => sp.name).join(" • ")}
                  </div>
                </div>
              )}
            </Card>

            <Card title={locale === "fa" ? "گزارش آینه واقعیت (مقایسه گفتار و رفتار)" : "Reality Mirror Report"}>
              {!realityGap ? (
                <p className="text-xs text-slate-500 py-6 text-center">
                  {locale === "fa"
                    ? "برای مقایسه رفتار واقعی با پاسخ‌های اولیه خود، دکمه محاسبه آینه واقعیت را بزنید."
                    : "Click Compare Reality Mirror to compare self-reported habits against live execution data."}
                </p>
              ) : (
                <div className="space-y-3">
                  <p className="text-xs text-slate-200">
                    {locale === "fa" ? realityGap.summary_fa : realityGap.summary_en}
                  </p>
                  {realityGap.gaps.map((g, i) => (
                    <div
                      key={i}
                      className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 space-y-1 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-amber-200">{g.metric}</span>
                        <Badge tone={g.severity === "HIGH" ? "crimson" : "amber"}>
                          {g.severity === "HIGH"
                            ? locale === "fa"
                              ? "مهم"
                              : "High"
                            : locale === "fa"
                              ? "متوسط"
                              : "Medium"}
                        </Badge>
                      </div>
                      <div className="font-num text-[11px] text-slate-400">
                        {locale === "fa"
                          ? `اظهار اولیه: ${g.declared_value} ← عملکرد واقعی: ${g.observed_value}`
                          : `Declared: ${g.declared_value} -> Observed: ${g.observed_value}`}
                      </div>
                      <p className="text-slate-200">{locale === "fa" ? g.message_fa : g.message_en}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}

      {/* TAB 4: DAILY READINESS & DEBRIEFS */}
      {tab === "debrief" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card title={t.copilot.readinessTitle} className="space-y-4">
            <ActionForm onSubmit={handleSaveReadiness} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.sleep}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={sleepScore}
                    onChange={(e) => setSleepScore(Number(e.target.value))}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.stress}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={stressScore}
                    onChange={(e) => setStressScore(Number(e.target.value))}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">{t.copilot.focus}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={focusScore}
                    onChange={(e) => setFocusScore(Number(e.target.value))}
                  />
                </div>
              </div>
              <Input
                placeholder={locale === "fa" ? "یادداشت یا وضعیت ذهنی امروز..." : "Optional mental notes..."}
                value={readinessNotes}
                onChange={(e) => setReadinessNotes(e.target.value)}
              />
              <Button type="submit" isLoading={debriefBusy} className="w-full gap-1.5">
                <CheckCircle2 className="w-4 h-4" />
                <span>{t.copilot.saveReadiness}</span>
              </Button>
            </ActionForm>

            {readiness && readiness.checked_in && (
              <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-3 space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-cyan-200 font-semibold">
                    {locale === "fa" ? "شاخص آمادگی امروز" : "Readiness Index"}
                  </span>
                  <Badge tone="cyan" className="font-num">{readiness.readiness_index}/100</Badge>
                </div>
                <p className="text-slate-200">
                  {locale === "fa"
                    ? readiness.daily_focus_rule_fa || readiness.daily_focus_rule
                    : readiness.daily_focus_rule_en || readiness.daily_focus_rule}
                </p>
              </div>
            )}
          </Card>

          <Card title={locale === "fa" ? "گزارش‌های تحلیلی و جمع‌بندی هوشمند" : "Executive AI Debriefs"} className="space-y-4">
            {debriefError && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {debriefError}
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                isLoading={debriefBusy}
                onClick={() => handleGenerateDebrief(1)}
              >
                <ClipboardCheck className="w-3.5 h-3.5" />
                <span>{t.copilot.generateDailyDebrief}</span>
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                isLoading={debriefBusy}
                onClick={() => handleGenerateDebrief(7)}
              >
                <ClipboardCheck className="w-3.5 h-3.5" />
                <span>{t.copilot.generateWeeklyDebrief}</span>
              </Button>
            </div>

            {latestDebrief && (
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge tone="emerald">
                    {latestDebrief.period_type === "DAILY"
                      ? locale === "fa"
                        ? "گزارش روزانه"
                        : "Daily"
                      : locale === "fa"
                        ? "گزارش هفتگی"
                        : "Weekly"}
                  </Badge>
                  <span className="font-num text-amber-300">
                    {locale === "fa" ? "اصلی‌ترین نشت سود:" : "Top Leak:"} {latestDebrief.biggest_leak_title} (
                    {latestDebrief.biggest_leak_r}R)
                  </span>
                </div>
                <p className="text-slate-200">
                  {locale === "fa" ? latestDebrief.biggest_strength_fa : latestDebrief.biggest_strength_en}
                </p>
                <ul className="list-disc list-inside text-cyan-200 space-y-0.5">
                  {latestDebrief.prescription_rules.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="space-y-2 max-h-72 overflow-y-auto">
              {debriefs.map((d) => (
                <div
                  key={d.id}
                  className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 space-y-1 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <Badge tone="cyan">
                      {d.interaction_type === "DAILY_DEBRIEF"
                        ? locale === "fa"
                          ? "جمع‌بندی روزانه"
                          : "Daily Debrief"
                        : locale === "fa"
                          ? "جمع‌بندی هفتگی"
                          : "Weekly Debrief"}
                    </Badge>
                    {d.created_at && (
                      <span className="font-num text-[11px] text-slate-500">
                        {formatDateTime(d.created_at, locale)}
                      </span>
                    )}
                  </div>
                  <p className="text-slate-300">
                    {locale === "fa"
                      ? d.structured_response.biggest_strength_fa
                      : d.structured_response.biggest_strength_en}
                  </p>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
