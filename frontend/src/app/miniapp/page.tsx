"use client";

import {
  Activity,
  Bell,
  Bot,
  CheckCircle2,
  Globe,
  LayoutDashboard,
  Loader2,
  NotebookPen,
  Send,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { TraderHud } from "@/components/dashboard/TraderHud";
import { TradeDrawer } from "@/components/journal/TradeDrawer";
import { NotificationInboxDrawer } from "@/components/notifications/NotificationInboxDrawer";
import { MandatoryOnboardingModal } from "@/components/onboarding/MandatoryOnboardingModal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { AmbientBackdrop } from "@/components/ui/MotionPrimitives";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import {
  apiClient,
  DailyReadinessSnapshot,
  EdgeChatResponse,
  FlightCheckResponse,
  getAccessToken,
} from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { cn, formatMoney, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

type MiniTab = "today" | "journal" | "check" | "coach";

export default function MiniAppPage() {
  const locale = useAppStore((s) => s.locale);
  const setLocale = useAppStore((s) => s.setLocale);
  const user = useAppStore((s) => s.user);
  const summary = useAppStore((s) => s.summary);
  const trades = useAppStore((s) => s.trades);
  const loadingData = useAppStore((s) => s.loadingData);
  const unreadNotifications = useAppStore((s) => s.unreadNotifications);
  const setSession = useAppStore((s) => s.setSession);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);
  const refreshInbox = useAppStore((s) => s.refreshInbox);
  const wsStatus = useAppStore((s) => s.wsStatus);
  const lastEventAt = useAppStore((s) => s.lastEventAt);

  const t = dictionary[locale];
  const isFa = locale === "fa";

  const [tab, setTab] = useState<MiniTab>("today");
  const [inboxOpen, setInboxOpen] = useState(false);
  const [authState, setAuthState] = useState<"loading" | "ready" | "error">("loading");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [taggingId, setTaggingId] = useState<string | null>(null);
  const [selectedTradeId, setSelectedTradeId] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    void apiClient.getTodayReadiness().then(({ data }) => { if (!cancelled) setReadiness(data); }).catch(() => {});
    return () => { cancelled = true; };
  }, [user?.id, lastEventAt]);

  // Readiness Check-In
  const [readiness, setReadiness] = useState<DailyReadinessSnapshot | null>(null);
  const [sleep, setSleep] = useState(8);
  const [stress, setStress] = useState(3);
  const [focus, setFocus] = useState(8);
  const [savingReadiness, setSavingReadiness] = useState(false);

  // Pre-trade Flight Check
  const [fcSym, setFcSym] = useState("XAUUSD");
  const [fcDir, setFcDir] = useState<"BUY" | "SELL">("BUY");
  const [fcRisk, setFcRisk] = useState("1.0");
  const [fcIdea, setFcIdea] = useState("");
  const [fcRunning, setFcRunning] = useState(false);
  const [fcResult, setFcResult] = useState<FlightCheckResponse | null>(null);

  // Quick Coach
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [chatResp, setChatResp] = useState<EdgeChatResponse | null>(null);

  useEffect(() => {
    let active = true;
    async function initMiniApp() {
      try {
        const sdkModule = await import("@twa-dev/sdk");
        const WebApp = sdkModule.default;
        WebApp.ready();
        WebApp.expand();
        const initData = WebApp.initData;

        if (initData) {
          const resp = await apiClient.telegramMiniAppAuth(initData);
          if (!active) return;
          setSession(resp.data.access_token, resp.data.refresh_token, resp.data.user);
          await Promise.all([refreshDashboard(), refreshInbox()]);
          const rd = await apiClient.getTodayReadiness().catch(() => null);
          if (rd && active) setReadiness(rd.data);
          setAuthState("ready");
          return;
        }
      } catch (err) {
        if (!active) return;
        setErrMsg(err instanceof Error ? err.message : t.miniapp.fallbackNotice);
      }

      if (!active) return;
      if (getAccessToken()) {
        await Promise.all([refreshDashboard(), refreshInbox()]);
        const rd = await apiClient.getTodayReadiness().catch(() => null);
        if (rd && active) setReadiness(rd.data);
        setAuthState("ready");
      } else {
        setAuthState("error");
      }
    }

    void initMiniApp();
    return () => {
      active = false;
    };
  }, [setSession, refreshDashboard, refreshInbox, t.miniapp.fallbackNotice]);

  const handleQuickTag = async (
    tradeId: string,
    payload: { htf_bias?: "BULLISH" | "BEARISH"; emotion_before?: string[] },
  ) => {
    setTaggingId(tradeId);
    try {
      await apiClient.patchTradeJournal(tradeId, {
        ...payload,
        completed_via: "TELEGRAM",
      });
      await refreshDashboard();
    } finally {
      setTaggingId(null);
    }
  };

  const handleSaveReadiness = async () => {
    setSavingReadiness(true);
    try {
      const resp = await apiClient.submitDailyReadiness({
        sleep_score: sleep,
        stress_score: stress,
        focus_score: focus,
        checked_in_via: "MINIAPP",
      });
      setReadiness(resp.data);
    } finally {
      setSavingReadiness(false);
    }
  };

  const handleRunFlightCheck = async () => {
    setFcRunning(true);
    try {
      const resp = await apiClient.runFlightCheck({
        symbol: fcSym.trim().toUpperCase() || "EURUSD",
        direction: fcDir,
        risk_pct: parseFloat(fcRisk) || 1.0,
        idea_text: fcIdea || null,
      });
      setFcResult(resp.data);
    } finally {
      setFcRunning(false);
    }
  };

  const handleAskCoach = async () => {
    if (!question.trim()) return;
    setAsking(true);
    try {
      const resp = await apiClient.askEdgeChat(question.trim());
      setChatResp(resp.data);
    } finally {
      setAsking(false);
    }
  };

  if (authState === "loading") {
    return (
      <div className="min-h-screen bg-[#070B14] flex flex-col items-center justify-center p-4 gap-3">
        <Loader2 className="w-7 h-7 text-cyan-400 animate-spin" />
        <p className="text-xs text-slate-300">{t.miniapp.authenticating}</p>
      </div>
    );
  }

  if (authState === "error" && !user) {
    return (
      <div className="min-h-screen bg-[#070B14] flex items-center justify-center p-4">
        <Card className="w-full max-w-sm text-center space-y-4">
          <ShieldAlert className="w-8 h-8 text-amber-400 mx-auto" />
          <p className="text-sm text-slate-200">{errMsg || t.miniapp.fallbackNotice}</p>
          <Link href="/login">
            <Button className="w-full">{t.auth.backToLogin}</Button>
          </Link>
        </Card>
      </div>
    );
  }

  return (
    <div className="relative min-h-screen bg-[#070B14] text-slate-100 p-3 pb-24 space-y-4 max-w-lg mx-auto">
      <AmbientBackdrop />
      <TradeDrawer tradeId={selectedTradeId} onClose={() => setSelectedTradeId(null)} onSaved={() => { void refreshDashboard(); }} />

      <header className="relative z-10 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h1 className="text-base font-bold text-slate-100 truncate">{t.miniapp.title}</h1>
          <p className="text-[11px] text-slate-400 truncate">{user?.username}</p>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setInboxOpen(true)}
            className="relative p-2 rounded-xl border border-[#1E293B] bg-[#111827] text-slate-300 cursor-pointer"
          >
            <Bell className="w-4 h-4" />
            {unreadNotifications > 0 && (
              <span className="absolute -top-1 -end-1 min-w-[16px] h-[16px] px-1 rounded-full bg-emerald-500 text-[#041016] text-[10px] font-bold flex items-center justify-center">
                {unreadNotifications}
              </span>
            )}
          </button>

          <Button
            variant="outline"
            size="sm"
            onClick={() => setLocale(locale === "fa" ? "en" : "fa")}
            className="px-2.5 font-num"
          >
            <Globe className="w-3.5 h-3.5 text-cyan-400" />
            <span>{locale === "fa" ? "EN" : "FA"}</span>
          </Button>

          <Badge tone={wsStatus === "connected" ? "emerald" : "amber"}>
            <Activity className="w-3 h-3" />
          </Badge>
        </div>
      </header>

      <div className="relative z-10 space-y-4">
        {tab === "today" && (
          <>
            <TraderHud summary={summary} loading={loadingData} />

            <div className="grid grid-cols-2 gap-2.5">
              <Card className="p-3.5 space-y-1">
                <div className="text-[11px] text-slate-400">{t.kpi.winRate}</div>
                <div className="text-lg font-bold font-num text-emerald-400">
                  {summary ? `${summary.win_rate_pct.toFixed(1)}%` : "0.0%"}
                </div>
              </Card>
              <Card className="p-3.5 space-y-1">
                <div className="text-[11px] text-slate-400">{t.kpi.netPnl}</div>
                <div
                  className={cn(
                    "text-lg font-bold font-num",
                    (summary?.total_net_pnl || 0) >= 0 ? "text-emerald-400" : "text-red-400",
                  )}
                >
                  {summary ? formatMoney(summary.total_net_pnl, "") : "0.00"}
                </div>
              </Card>
            </div>

            <Card title={t.copilot.readinessTitle} className="space-y-3">
              {readiness?.checked_in && (
                <div className="rounded-xl bg-emerald-500/15 border border-emerald-500/30 p-3 text-xs text-emerald-200 space-y-1">
                  <div className="font-bold font-num">
                    {isFa ? `شاخص آمادگی امروز: ${readiness.readiness_index}/100` : `Today Readiness: ${readiness.readiness_index}/100`}
                  </div>
                  <div className="text-[11px] text-slate-300">
                    {isFa
                      ? readiness.daily_focus_rule_fa || readiness.daily_focus_rule
                      : readiness.daily_focus_rule_en || readiness.daily_focus_rule}
                  </div>
                </div>
              )}
              <div className="grid grid-cols-3 gap-2 text-xs">
                <div>
                  <label className="text-[11px] text-slate-400 block mb-1">{t.copilot.sleep}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={sleep}
                    onChange={(e) => setSleep(Math.max(1, Math.min(10, Number(e.target.value) || 1)))}
                  />
                </div>
                <div>
                  <label className="text-[11px] text-slate-400 block mb-1">{t.copilot.stress}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={stress}
                    onChange={(e) => setStress(Math.max(1, Math.min(10, Number(e.target.value) || 1)))}
                  />
                </div>
                <div>
                  <label className="text-[11px] text-slate-400 block mb-1">{t.copilot.focus}</label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={focus}
                    onChange={(e) => setFocus(Math.max(1, Math.min(10, Number(e.target.value) || 1)))}
                  />
                </div>
              </div>
              <Button
                size="sm"
                className="w-full"
                isLoading={savingReadiness}
                onClick={() => handleSaveReadiness()}
              >
                {t.copilot.saveReadiness}
              </Button>
            </Card>
          </>
        )}

        {tab === "journal" && (
          <div className="space-y-3">
            {trades.length === 0 ? (
              <Card className="text-center text-xs text-slate-400 py-8">{t.journal.empty}</Card>
            ) : (
              trades.map((tr) => (
                <Card key={tr.id} className="p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-1.5">
                      <span className="font-bold text-sm text-slate-100">{tr.symbol}</span>
                      <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>
                        {formatEnumLabel(locale, "direction", tr.direction)}
                      </Badge>
                      <Badge tone="neutral">{formatEnumLabel(locale, "status", tr.status)}</Badge>
                    </div>
                    <span
                      className={`font-num text-sm font-bold ${
                        Number(tr.net_pnl || 0) >= 0 ? "text-emerald-400" : "text-red-400"
                      }`}
                    >
                      {tr.status === "CLOSED" ? formatMoney(tr.net_pnl, "") : formatR(tr.rr_planned)}
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    <Button type="button" variant="secondary" size="sm" onClick={() => setSelectedTradeId(tr.id)}>{isFa ? "ژورنال و دلیل خروج" : "Journal & exit reason"}</Button>
                    <Button
                      size="sm"
                      variant="outline"
                      isLoading={taggingId === tr.id}
                      onClick={() => handleQuickTag(tr.id, { htf_bias: "BULLISH" })}
                    >
                      {isFa ? "روند صعودی" : "Bullish Bias"}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      isLoading={taggingId === tr.id}
                      onClick={() => handleQuickTag(tr.id, { htf_bias: "BEARISH" })}
                    >
                      {isFa ? "روند نزولی" : "Bearish Bias"}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      isLoading={taggingId === tr.id}
                      onClick={() => handleQuickTag(tr.id, { emotion_before: ["CALM"] })}
                    >
                      {formatEnumLabel(locale, "emotion", "CALM")}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      isLoading={taggingId === tr.id}
                      onClick={() => handleQuickTag(tr.id, { emotion_before: ["FOMO"] })}
                    >
                      {formatEnumLabel(locale, "emotion", "FOMO")}
                    </Button>
                    {tr.journal_completed && (
                      <Badge tone="emerald">
                        <CheckCircle2 className="w-3 h-3" />
                        <span>{t.journal.synced}</span>
                      </Badge>
                    )}
                  </div>
                </Card>
              ))
            )}
          </div>
        )}

        {tab === "check" && (
          <Card title={t.copilot.tabs.flightCheck} className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              <Input
                value={fcSym}
                onChange={(e) => setFcSym(e.target.value)}
                placeholder={t.copilot.symbol}
                dir="ltr"
              />
              <SegmentedControl
                layoutId="mini-fc-dir"
                columns={2}
                value={fcDir}
                onChange={(val) => setFcDir(val as "BUY" | "SELL")}
                options={[
                  { value: "BUY", label: formatEnumLabel(locale, "direction", "BUY"), tone: "emerald" },
                  { value: "SELL", label: formatEnumLabel(locale, "direction", "SELL"), tone: "crimson" },
                ]}
              />
            </div>
            <Input
              type="number"
              step="0.1"
              value={fcRisk}
              onChange={(e) => setFcRisk(e.target.value)}
              placeholder={t.copilot.plannedRisk}
            />
            <Input
              value={fcIdea}
              onChange={(e) => setFcIdea(e.target.value)}
              placeholder={t.copilot.ideaLabel}
            />
            <Button
              className="w-full"
              isLoading={fcRunning}
              onClick={() => handleRunFlightCheck()}
            >
              <ShieldCheck className="w-4 h-4" />
              <span>{fcRunning ? t.copilot.checking : t.copilot.runFlightCheck}</span>
            </Button>

            {fcResult && (
              <div className="rounded-xl bg-slate-900/90 border border-[#1E293B] p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <Badge
                    tone={
                      fcResult.verdict === "GREEN"
                        ? "emerald"
                        : fcResult.verdict === "YELLOW"
                          ? "amber"
                          : "crimson"
                    }
                  >
                    {formatEnumLabel(locale, "verdict", fcResult.verdict)}
                  </Badge>
                  <span className="font-num font-bold text-slate-200">
                    {fcResult.readiness_score}/100
                  </span>
                </div>
                <p className="text-slate-300 leading-relaxed">
                  {isFa ? fcResult.summary_fa : fcResult.summary_en}
                </p>
              </div>
            )}
          </Card>
        )}

        {tab === "coach" && (
          <Card title={t.copilot.tabs.chat} className="space-y-3">
            <Input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={t.copilot.askPlaceholder}
            />
            <Button
              className="w-full"
              isLoading={asking}
              disabled={!question.trim()}
              onClick={() => handleAskCoach()}
            >
              <Send className="w-4 h-4" />
              <span>{asking ? t.copilot.asking : t.copilot.askBtn}</span>
            </Button>
            {chatResp && (
              <div className="rounded-xl bg-slate-900/80 border border-[#1E293B] p-3 text-xs text-slate-200 whitespace-pre-wrap leading-relaxed">
                {chatResp.answer_markdown}
              </div>
            )}
          </Card>
        )}
      </div>

      {/* Mobile Bottom Tab Bar */}
      <nav className="fixed bottom-0 inset-x-0 z-40 glass-card border-t border-[#1E293B] bg-[#0B101C]/95 backdrop-blur-md px-2 py-1.5 grid grid-cols-4 gap-1 max-w-lg mx-auto">
        {(
          [
            { id: "today", label: t.miniapp.todayTab, icon: LayoutDashboard },
            { id: "journal", label: t.miniapp.journalTab, icon: NotebookPen },
            { id: "check", label: t.miniapp.checkTab, icon: ShieldCheck },
            { id: "coach", label: t.miniapp.coachTab, icon: Bot },
          ] as const
        ).map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={cn(
                "flex flex-col items-center justify-center gap-1 py-1.5 rounded-xl text-[10px] cursor-pointer transition-colors",
                active ? "bg-emerald-500/15 text-emerald-300 font-semibold" : "text-slate-400",
              )}
            >
              <Icon className="w-4 h-4" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <MandatoryOnboardingModal />
      <NotificationInboxDrawer open={inboxOpen} onClose={() => setInboxOpen(false)} />
    </div>
  );
}
