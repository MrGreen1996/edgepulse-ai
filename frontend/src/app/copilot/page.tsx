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
import { EChartsBox } from "@/components/quant/EChartsBox";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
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
import { dictionary } from "@/lib/i18n";
import { formatDateTime } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

type CopilotTab = "chat" | "flightCheck" | "dna" | "debrief";

export default function CoPilotPage() {
  const user = useAppStore((s) => s.user);
  const locale = useAppStore((s) => s.locale);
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
  const [quizAnswers, setQuizAnswers] = useState<number[]>([4, 4, 4, 4, 4, 4, 4, 4]);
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
  }, [user, loadBaseData]);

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
      const res = await apiClient.submitOnboardingQuiz({
        trading_style: quizStyle,
        timeframes: tfs.length ? tfs : ["M15", "H1"],
        markets: ["EURUSD", "XAUUSD"],
        declared_max_risk_pct: Number(quizRisk) || 1.0,
        preferred_sessions: sess.length ? sess : ["LONDON", "NY"],
        account_type: quizAccountType,
        tone_preference: quizTone,
        q1: quizAnswers[0] ?? 4,
        q2: quizAnswers[1] ?? 4,
        q3: quizAnswers[2] ?? 4,
        q4: quizAnswers[3] ?? 4,
        q5: quizAnswers[4] ?? 4,
        q6: quizAnswers[5] ?? 4,
        q7: quizAnswers[6] ?? 4,
        q8: quizAnswers[7] ?? 4,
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

  const tabs: Array<{ id: CopilotTab; label: string; icon: typeof Bot }> = [
    { id: "chat", label: t.copilot.tabs.chat, icon: Bot },
    { id: "flightCheck", label: t.copilot.tabs.flightCheck, icon: PlaneTakeoff },
    { id: "dna", label: t.copilot.tabs.dna, icon: Brain },
    { id: "debrief", label: t.copilot.tabs.debrief, icon: Sun },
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

      {/* Horizontally Scrollable Tab Strip (Zero Wrap/Overflow on 360px Mobile) */}
      <div className="flex flex-nowrap overflow-x-auto no-scrollbar gap-2 border-b border-[#1E293B] pb-3">
        {tabs.map((tb) => {
          const Icon = tb.icon;
          const active = tab === tb.id;
          return (
            <button
              key={tb.id}
              type="button"
              onClick={() => setTab(tb.id)}
              className={`shrink-0 whitespace-nowrap px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-2 border cursor-pointer transition-colors ${
                active
                  ? "bg-emerald-500/20 text-emerald-200 border-emerald-500/40"
                  : "bg-[#0B101C] text-slate-400 border-[#1E293B] hover:text-slate-200"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{tb.label}</span>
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

            <form onSubmit={handleAskEdge} className="flex flex-col sm:flex-row gap-2">
              <Input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={t.copilot.askPlaceholder}
                className="flex-1"
              />
              <Button type="submit" disabled={chatLoading} className="gap-1.5 shrink-0">
                {chatLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                <span>{chatLoading ? t.copilot.asking : t.copilot.askBtn}</span>
              </Button>
            </form>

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
          <Card title={t.copilot.tabs.flightCheck}>
            <form onSubmit={handleFlightCheck} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.copilot.symbol}</label>
                  <Input value={fcSymbol} onChange={(e) => setFcSymbol(e.target.value)} required />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.copilot.direction}</label>
                  <select
                    value={fcDir}
                    onChange={(e) => setFcDir(e.target.value as "BUY" | "SELL")}
                    className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                  >
                    <option value="BUY">BUY</option>
                    <option value="SELL">SELL</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.copilot.plannedRisk}</label>
                  <Input type="number" step="0.1" value={fcRisk} onChange={(e) => setFcRisk(e.target.value)} />
                </div>
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1">{t.journal.playbookSelect}</label>
                <select
                  value={fcSetupId}
                  onChange={(e) => setFcSetupId(e.target.value)}
                  className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                >
                  <option value="">{t.journal.noPlaybook}</option>
                  {playbooks.map((pb) => (
                    <option key={pb.id} value={pb.id}>
                      {pb.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <Input
                  type="number"
                  step="any"
                  placeholder="Entry"
                  value={fcEntry}
                  onChange={(e) => setFcEntry(e.target.value)}
                />
                <Input
                  type="number"
                  step="any"
                  placeholder="SL"
                  value={fcSl}
                  onChange={(e) => setFcSl(e.target.value)}
                />
                <Input
                  type="number"
                  step="any"
                  placeholder="TP"
                  value={fcTp}
                  onChange={(e) => setFcTp(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1">{t.copilot.ideaLabel}</label>
                <textarea
                  rows={2}
                  value={fcIdea}
                  onChange={(e) => setFcIdea(e.target.value)}
                  className="w-full rounded-xl border border-[#1E293B] bg-[#090D16]/80 p-3 text-sm text-slate-100 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1">{t.copilot.chartUpload}</label>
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

              <Button type="submit" disabled={fcLoading} className="w-full gap-2">
                {fcLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <PlaneTakeoff className="w-4 h-4" />}
                <span>{fcLoading ? t.copilot.checking : t.copilot.runFlightCheck}</span>
              </Button>
            </form>
          </Card>

          <Card title="Traffic-Light Verdict">
            {!fcResult ? (
              <p className="text-xs text-slate-500 py-8 text-center">
                {locale === "fa"
                  ? "فرم چک پرواز را اجرا کنید تا چراغ سبز/زرد/قرمز پیش از ورود صادر شود."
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
                    <div className="text-xs text-slate-400">Verdict</div>
                    <div className="text-2xl font-bold font-num">{fcResult.verdict}</div>
                  </div>
                  <div className="text-end">
                    <div className="text-xs text-slate-400">Readiness</div>
                    <div className="text-xl font-bold font-num">{fcResult.readiness_score}/100</div>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <Badge tone={fcResult.risk_check_ok ? "emerald" : "crimson"}>
                    Risk Check: {fcResult.risk_check_ok ? "PASS" : "FAIL"}
                  </Badge>
                  <Badge tone={fcResult.news_check_ok ? "emerald" : "crimson"}>
                    News Check: {fcResult.news_check_ok ? "PASS" : "BLOCK"}
                  </Badge>
                  <Badge tone={fcResult.playbook_check_ok ? "emerald" : "amber"}>
                    Playbook: {fcResult.playbook_check_ok ? "ALIGNED" : "CHECK"}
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
                    Stage {dna?.calibration_stage ?? 0} ({dna?.calibration_progress_pct ?? 0}%)
                  </span>
                </Badge>
                <Badge tone="emerald">{dna?.friction_mode || "ONBOARDING"}</Badge>
                {dna?.archetype_label && <Badge tone="amber">{dna.archetype_label}</Badge>}
              </div>
              <Button type="button" size="sm" variant="outline" disabled={dnaBusy} onClick={() => void handleComputeGap()}>
                <Activity className="w-3.5 h-3.5 text-cyan-400" />
                <span>{t.copilot.runRealityGap}</span>
              </Button>
            </div>

            {/* 4-Phase Cold-Start Stepper */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
              {[
                { stage: 0, title: locale === "fa" ? "فاز ۰: DNA اولیه" : "Phase 0: Onboarding", range: "0 trades" },
                { stage: 1, title: locale === "fa" ? "فاز ۱: کالیبراسیون" : "Phase 1: High-Touch", range: "1–30 trades" },
                { stage: 2, title: locale === "fa" ? "فاز ۲: آینه حقیقت" : "Phase 2: Reality Check", range: "30–100 trades" },
                { stage: 3, title: locale === "fa" ? "فاز ۳: هم‌خلبان" : "Phase 3: Co-Pilot", range: "100+ trades" },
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
            <Card title={t.copilot.dnaQuizTitle}>
              <form onSubmit={handleSubmitQuiz} className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Trading Style</label>
                    <select
                      value={quizStyle}
                      onChange={(e) => setQuizStyle(e.target.value as "SCALPING" | "DAY_TRADING" | "SWING")}
                      className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                    >
                      <option value="SCALPING">SCALPING</option>
                      <option value="DAY_TRADING">DAY_TRADING</option>
                      <option value="SWING">SWING</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Declared Max Risk (%)</label>
                    <Input type="number" step="0.1" value={quizRisk} onChange={(e) => setQuizRisk(e.target.value)} />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Account Mode</label>
                    <select
                      value={quizAccountType}
                      onChange={(e) =>
                        setQuizAccountType(
                          e.target.value as "personal" | "prop_challenge" | "prop_funded" | "demo",
                        )
                      }
                      className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                    >
                      <option value="personal">personal</option>
                      <option value="prop_challenge">prop_challenge</option>
                      <option value="prop_funded">prop_funded</option>
                      <option value="demo">demo</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">AI Tone</label>
                    <select
                      value={quizTone}
                      onChange={(e) => setQuizTone(e.target.value as "strict" | "balanced" | "supportive")}
                      className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                    >
                      <option value="strict">strict</option>
                      <option value="balanced">balanced</option>
                      <option value="supportive">supportive</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Timeframes</label>
                    <Input value={quizTimeframes} onChange={(e) => setQuizTimeframes(e.target.value)} dir="ltr" />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Preferred Sessions</label>
                    <Input value={quizSessions} onChange={(e) => setQuizSessions(e.target.value)} dir="ltr" />
                  </div>
                </div>

                {/* 8 Psychology Scenarios q1..q8 */}
                <div className="space-y-2 pt-1">
                  <div className="text-xs font-medium text-slate-300">
                    {locale === "fa" ? "۸ سناریوی روانشناسی معامله‌گری (۱=ضعیف تا ۵=عالی)" : "8 Trading Psychology Scenarios (1–5)"}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {[
                      locale === "fa" ? "Q1. صبر تا تایید کامل ستاپ" : "Q1. Wait for A+ confirmation",
                      locale === "fa" ? "Q2. نگه داشتن سود تا TP" : "Q2. Hold winners to TP",
                      locale === "fa" ? "Q3. عدم ترس هنگام پولبک" : "Q3. Calm on normal pullback",
                      locale === "fa" ? "Q4. پایبندی مطلق به SL اولیه" : "Q4. Never widen Stop-Loss",
                      locale === "fa" ? "Q5. قبول استاپ سیستمی" : "Q5. Accept clean stop-out",
                      locale === "fa" ? "Q6. رعایت حجم مجاز" : "Q6. Fixed position sizing",
                      locale === "fa" ? "Q7. مکث بعد از ضرر" : "Q7. Pause after a loss",
                      locale === "fa" ? "Q8. دوری از معامله انتقامی" : "Q8. Zero revenge trading",
                    ].map((label, idx) => (
                      <div key={idx} className="rounded-xl border border-[#1E293B] bg-[#090D16]/60 px-3 py-2 flex items-center justify-between gap-2">
                        <span className="text-[11px] text-slate-300 truncate">{label}</span>
                        <select
                          aria-label={label}
                          value={quizAnswers[idx]}
                          onChange={(e) => {
                            const v = Number(e.target.value);
                            setQuizAnswers((prev) => prev.map((x, i) => (i === idx ? v : x)));
                          }}
                          className="h-7 rounded-lg border border-[#1E293B] bg-[#111827] px-2 text-xs font-num text-slate-100 shrink-0"
                        >
                          {[1, 2, 3, 4, 5].map((n) => (
                            <option key={n} value={n}>
                              {n}
                            </option>
                          ))}
                        </select>
                      </div>
                    ))}
                  </div>
                </div>

                <Button type="submit" disabled={dnaBusy} className="w-full">
                  {dnaBusy ? "..." : t.copilot.saveQuiz}
                </Button>
              </form>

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
                        <Badge tone={g.severity === "HIGH" ? "crimson" : "amber"}>{g.severity}</Badge>
                      </div>
                      <div className="font-num text-[11px] text-slate-400">
                        Declared: {g.declared_value} → Observed: {g.observed_value}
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
            <form onSubmit={handleSaveReadiness} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.copilot.sleep}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={sleepScore}
                    onChange={(e) => setSleepScore(Number(e.target.value))}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.copilot.stress}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={stressScore}
                    onChange={(e) => setStressScore(Number(e.target.value))}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.copilot.focus}</label>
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
                placeholder="Notes..."
                value={readinessNotes}
                onChange={(e) => setReadinessNotes(e.target.value)}
              />
              <Button type="submit" disabled={debriefBusy} className="w-full gap-1.5">
                <CheckCircle2 className="w-4 h-4" />
                <span>{t.copilot.saveReadiness}</span>
              </Button>
            </form>

            {readiness && readiness.checked_in && (
              <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-3 space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-cyan-200 font-semibold">Readiness Index</span>
                  <Badge tone="cyan" className="font-num">{readiness.readiness_index}/100</Badge>
                </div>
                <p className="text-slate-200">{readiness.daily_focus_rule}</p>
              </div>
            )}
          </Card>

          <Card title="Executive AI Debriefs" className="space-y-4">
            {debriefError && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {debriefError}
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                disabled={debriefBusy}
                onClick={() => void handleGenerateDebrief(1)}
              >
                <ClipboardCheck className="w-3.5 h-3.5" />
                <span>{t.copilot.generateDailyDebrief}</span>
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={debriefBusy}
                onClick={() => void handleGenerateDebrief(7)}
              >
                <ClipboardCheck className="w-3.5 h-3.5" />
                <span>{t.copilot.generateWeeklyDebrief}</span>
              </Button>
            </div>

            {latestDebrief && (
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <Badge tone="emerald">{latestDebrief.period_type}</Badge>
                  <span className="font-num text-amber-300">
                    Leak: {latestDebrief.biggest_leak_title} ({latestDebrief.biggest_leak_r}R)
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
                    <Badge tone="cyan">{d.interaction_type}</Badge>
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
