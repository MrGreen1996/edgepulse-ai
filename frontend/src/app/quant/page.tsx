"use client";

import {
  Activity,
  CalendarDays,
  Crosshair,
  FlaskConical,
  Ghost,
  Loader2,
  RefreshCw,
  SlidersHorizontal,
  Target,
  Trash2,
  TrendingUp,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
import {
  EquityCurveChart,
  HourDayHeatmapChart,
  MfeMaeScatterChart,
  WhatIfComparisonChart,
} from "@/components/quant/QuantChartsPanel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { toast } from "@/stores/toastStore";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { StyledSelect } from "@/components/ui/StyledSelect";
import {
  apiClient,
  EconomicEventItem,
  GhostTradesResponse,
  MfeMaeResponse,
  PostExitNearMissResponse,
  QuantOverviewResponse,
  WhatIfResponse,
} from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { formatDateTime, formatMoney, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

type QuantTab = "overview" | "mfe_mae" | "what_if" | "post_exit_ghost" | "calendar";

export default function QuantLabPage() {
  const locale = useAppStore((s) => s.locale);
  const user = useAppStore((s) => s.user);
  const selectedAccountId = useAppStore((s) => s.selectedAccountId);
  const sourceScope = useAppStore((s) => s.sourceScope);
  const setSourceScope = useAppStore((s) => s.setSourceScope);
  const lastEventAt = useAppStore((s) => s.lastEventAt);
  const t = dictionary[locale];

  const [tab, setTab] = useState<QuantTab>("overview");
  const [symbolFilter, setSymbolFilter] = useState("ALL");
  const [sessionFilter, setSessionFilter] = useState("ALL");
  const [regimeFilter, setRegimeFilter] = useState("ALL");
  const [newsFilter, setNewsFilter] = useState("ALL");

  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState<QuantOverviewResponse | null>(null);
  const [mfeMae, setMfeMae] = useState<MfeMaeResponse | null>(null);
  const [postExitNm, setPostExitNm] = useState<PostExitNearMissResponse | null>(null);
  const [ghostData, setGhostData] = useState<GhostTradesResponse | null>(null);
  const [calendarEvents, setCalendarEvents] = useState<EconomicEventItem[]>([]);

  // What-If controls
  const [wiSetAndForget, setWiSetAndForget] = useState(true);
  const [wiExcludeRevenge, setWiExcludeRevenge] = useState(true);
  const [wiExcludeNews, setWiExcludeNews] = useState(false);
  const [wiExcludeSessions, setWiExcludeSessions] = useState("");
  const [wiExcludeSymbols, setWiExcludeSymbols] = useState("");
  const [wiFixedRisk, setWiFixedRisk] = useState("");
  const [wiRunning, setWiRunning] = useState(false);
  const [whatIfResult, setWhatIfResult] = useState<WhatIfResponse | null>(null);

  // Ghost Trade creation form
  const [ghostSym, setGhostSym] = useState("EURUSD");
  const [ghostDir, setGhostDir] = useState<"BUY" | "SELL">("BUY");
  const [ghostEntry, setGhostEntry] = useState("");
  const [ghostSl, setGhostSl] = useState("");
  const [ghostTp, setGhostTp] = useState("");
  const [ghostEmotion, setGhostEmotion] = useState("FEAR");
  const [ghostReason, setGhostReason] = useState("");
  const [ghostSaving, setGhostSaving] = useState(false);

  // Calendar controls
  const [calImpact, setCalImpact] = useState("ALL");
  const [calCurrency, setCalCurrency] = useState("ALL");
  const [calSyncing, setCalSyncing] = useState(false);

  const loadData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    const params: Record<string, string | boolean | undefined> = {
      account_id: selectedAccountId || undefined,
      symbol: symbolFilter,
      session: sessionFilter,
      regime: regimeFilter,
      source_scope: sourceScope,
      is_news_trade: newsFilter === "NEWS" ? true : newsFilter === "NORMAL" ? false : undefined,
    };
    try {
      const [ovRes, mmRes, peRes, ghRes, calRes] = await Promise.all([
        apiClient.getQuantOverview(params),
        apiClient.getQuantMfeMae(params),
        apiClient.getQuantPostExitNearMiss({
          account_id: selectedAccountId || undefined,
          symbol: symbolFilter,
          source_scope: sourceScope,
        }),
        apiClient.listGhostTrades("ALL"),
        apiClient.listCalendarEvents({ impact: calImpact, currency: calCurrency }),
      ]);
      setOverview(ovRes.data);
      setMfeMae(mmRes.data);
      setPostExitNm(peRes.data);
      setGhostData(ghRes.data);
      setCalendarEvents(calRes.data.items);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : (locale === "fa" ? "بارگذاری تحلیل ناموفق بود" : "Unable to load analytics"));
    } finally {
      setLoading(false);
    }
  }, [user, selectedAccountId, symbolFilter, sessionFilter, regimeFilter, newsFilter, sourceScope, calImpact, calCurrency]);

  useEffect(() => {
    loadData();
  }, [loadData, lastEventAt]);

  const handleRunWhatIf = useCallback(async () => {
    if (!user) return;
    setWiRunning(true);
    try {
      const res = await apiClient.runWhatIf({
        account_id: selectedAccountId || undefined,
        symbol: symbolFilter !== "ALL" ? symbolFilter : undefined,
        set_and_forget: wiSetAndForget,
        exclude_revenge_tilt: wiExcludeRevenge,
        exclude_news_trades: wiExcludeNews,
        exclude_sessions: wiExcludeSessions
          .split(",")
          .map((s) => s.trim().toUpperCase())
          .filter(Boolean),
        exclude_symbols: wiExcludeSymbols
          .split(",")
          .map((s) => s.trim().toUpperCase())
          .filter(Boolean),
        fixed_risk_pct: wiFixedRisk ? Number(wiFixedRisk) : null,
        source_scope: sourceScope,
      });
      setWhatIfResult(res.data);
    } catch {
      // apiRequest preserves the error feedback for manual and automatic runs.
    } finally {
      setWiRunning(false);
    }
  }, [
    user,
    selectedAccountId,
    symbolFilter,
    wiSetAndForget,
    wiExcludeRevenge,
    wiExcludeNews,
    wiExcludeSessions,
    wiExcludeSymbols,
    wiFixedRisk,
    sourceScope,
  ]);

  useEffect(() => {
    if (user && tab === "what_if") {
      void handleRunWhatIf();
    }
  }, [user, tab, selectedAccountId, sourceScope, handleRunWhatIf]);

  const handleCreateGhost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ghostEntry || !ghostSl || !ghostTp) return;
    setGhostSaving(true);
    try {
      await apiClient.createGhostTrade({
        symbol: ghostSym.trim().toUpperCase(),
        direction: ghostDir,
        planned_entry: Number(ghostEntry),
        planned_sl: Number(ghostSl),
        planned_tp: Number(ghostTp),
        emotion_tag: ghostEmotion,
        hesitation_reason: ghostReason || undefined,
      });
      setGhostEntry("");
      setGhostSl("");
      setGhostTp("");
      setGhostReason("");
      await loadData();
    } finally {
      setGhostSaving(false);
    }
  };

  const handleResolveGhost = async (id: string, status: "WON" | "LOST" | "EXPIRED") => {
    await apiClient.resolveGhostTrade(id, { status });
    await loadData();
  };

  const handleDeleteGhost = async (id: string) => {
    await apiClient.deleteGhostTrade(id);
    await loadData();
  };

  const handleSyncCalendar = async () => {
    setCalSyncing(true);
    try {
      await apiClient.syncCalendar();
      const calRes = await apiClient.listCalendarEvents({ impact: calImpact, currency: calCurrency });
      setCalendarEvents(calRes.data.items);
    } finally {
      setCalSyncing(false);
    }
  };

  const bt = overview?.backtest;

  const tabs: Array<{
    id: QuantTab;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    tone: string;
    iconBg: string;
  }> = [
    {
      id: "overview",
      label: t.quant.tabs.overview,
      icon: TrendingUp,
      tone: "border-cyan-500/50 bg-gradient-to-br from-cyan-500/20 via-cyan-500/10 to-slate-900/90 text-cyan-100 shadow-lg shadow-cyan-500/15",
      iconBg: "bg-cyan-500/20 text-cyan-300 border-cyan-500/40",
    },
    {
      id: "mfe_mae",
      label: t.quant.tabs.mfeMae,
      icon: Crosshair,
      tone: "border-emerald-500/50 bg-gradient-to-br from-emerald-500/20 via-emerald-500/10 to-slate-900/90 text-emerald-100 shadow-lg shadow-emerald-500/15",
      iconBg: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
    },
    {
      id: "what_if",
      label: t.quant.tabs.whatIf,
      icon: SlidersHorizontal,
      tone: "border-violet-500/50 bg-gradient-to-br from-violet-500/20 via-violet-500/10 to-slate-900/90 text-violet-100 shadow-lg shadow-violet-500/15",
      iconBg: "bg-violet-500/20 text-violet-300 border-violet-500/40",
    },
    {
      id: "post_exit_ghost",
      label: t.quant.tabs.postExitGhost,
      icon: Ghost,
      tone: "border-amber-500/50 bg-gradient-to-br from-amber-500/20 via-amber-500/10 to-slate-900/90 text-amber-100 shadow-lg shadow-amber-500/15",
      iconBg: "bg-amber-500/20 text-amber-300 border-amber-500/40",
    },
    {
      id: "calendar",
      label: t.quant.tabs.calendar,
      icon: CalendarDays,
      tone: "border-rose-500/50 bg-gradient-to-br from-rose-500/20 via-rose-500/10 to-slate-900/90 text-rose-100 shadow-lg shadow-rose-500/15",
      iconBg: "bg-rose-500/20 text-rose-300 border-rose-500/40",
    },
  ];

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-100 flex items-center gap-2">
              <FlaskConical className="w-5 h-5 text-cyan-400" />
              <span>{t.quant.title}</span>
            </h1>
            <p className="text-xs text-slate-400 mt-1">{t.quant.subtitle}</p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:flex lg:flex-wrap items-center gap-2">
            <StyledSelect
              ariaLabel={t.quant.filters.allSymbols}
              size="sm"
              className="w-full lg:w-36"
              value={symbolFilter}
              onChange={(val) => setSymbolFilter(val)}
              options={[
                { value: "ALL", label: t.quant.filters.allSymbols },
                ...(overview?.symbols_available ?? []).map((sym) => ({
                  value: sym,
                  label: sym,
                })),
              ]}
            />

            <StyledSelect
              ariaLabel={t.sourceScope.label}
              size="sm"
              className="w-full lg:w-44"
              value={sourceScope}
              onChange={(val) =>
                setSourceScope(val as "WEIGHTED" | "LIVE_ONLY" | "HISTORY_ONLY" | "ALL_UNWEIGHTED")
              }
              options={[
                { value: "WEIGHTED", label: t.sourceScope.WEIGHTED },
                { value: "LIVE_ONLY", label: t.sourceScope.LIVE_ONLY },
                { value: "HISTORY_ONLY", label: t.sourceScope.HISTORY_ONLY },
                { value: "ALL_UNWEIGHTED", label: t.sourceScope.ALL_UNWEIGHTED },
              ]}
            />

            <StyledSelect
              ariaLabel={t.quant.filters.allSessions}
              size="sm"
              className="w-full lg:w-40"
              value={sessionFilter}
              onChange={(val) => setSessionFilter(val)}
              options={[
                { value: "ALL", label: t.quant.filters.allSessions },
                ...["ASIA", "LONDON", "OVERLAP", "NY"].map((code) => ({
                  value: code,
                  label: formatEnumLabel(locale, "session", code),
                })),
              ]}
            />

            <StyledSelect
              ariaLabel={t.quant.filters.allRegimes}
              size="sm"
              className="w-full lg:w-40"
              value={regimeFilter}
              onChange={(val) => setRegimeFilter(val)}
              options={[
                { value: "ALL", label: t.quant.filters.allRegimes },
                ...["TRENDING_UP", "TRENDING_DOWN", "RANGING", "TRANSITION"].map((code) => ({
                  value: code,
                  label: formatEnumLabel(locale, "regime", code),
                })),
              ]}
            />

            <StyledSelect
              ariaLabel={t.quant.filters.allDays}
              size="sm"
              className="col-span-2 sm:col-span-1 w-full lg:w-40"
              value={newsFilter}
              onChange={(val) => setNewsFilter(val)}
              options={[
                { value: "ALL", label: t.quant.filters.allDays },
                { value: "NEWS", label: t.quant.filters.newsOnly },
                { value: "NORMAL", label: t.quant.filters.normalOnly },
              ]}
            />
          </div>
        </div>

        {/* Responsive Multi-Column Visual Card Tabs (Zero Horizontal Scroll on Mobile) */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
          {tabs.map((tb, idx) => {
            const Icon = tb.icon;
            const active = tab === tb.id;
            return (
              <button
                key={tb.id}
                type="button"
                onClick={() => setTab(tb.id)}
                className={`rounded-2xl p-3 text-start border transition-all duration-200 cursor-pointer flex items-center gap-2.5 min-w-0 hover:scale-[1.01] active:scale-[0.98] ${
                  idx === 4 ? "col-span-2 sm:col-span-1" : ""
                } ${
                  active
                    ? tb.tone
                    : "border-[#1E293B] bg-[#0B101C]/85 text-slate-400 hover:text-slate-200 hover:border-slate-700"
                }`}
              >
                <span
                  className={`w-8 h-8 rounded-xl border flex items-center justify-center shrink-0 ${
                    active ? tb.iconBg : "bg-slate-900/80 border-slate-800 text-slate-400"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                </span>
                <span className="text-xs font-semibold leading-snug line-clamp-2">{tb.label}</span>
              </button>
            );
          })}
        </div>

        {loading && !overview ? (
          <div className="py-16 flex justify-center">
            <Loader2 className="w-7 h-7 text-cyan-400 animate-spin" />
          </div>
        ) : (
          <>
            {/* TAB 1: OVERVIEW & HEATMAPS */}
            {tab === "overview" && bt && (
              <div className="space-y-6">
                <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-3">
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.expectancy}</div>
                    <div className="text-lg font-bold font-num text-cyan-300 mt-1">
                      {bt.expectancy_r !== null ? `${bt.expectancy_r >= 0 ? "+" : ""}${bt.expectancy_r}R` : "—"}
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.profitFactor}</div>
                    <div className="text-lg font-bold font-num text-emerald-400 mt-1">
                      {bt.profit_factor !== null ? bt.profit_factor : bt.profit_factor_infinite ? "∞" : "0.0"}
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.sharpe}</div>
                    <div className="text-lg font-bold font-num text-slate-100 mt-1">
                      {bt.sharpe_ratio ?? "—"}
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.sortino}</div>
                    <div className="text-lg font-bold font-num text-slate-100 mt-1">
                      {bt.sortino_ratio ?? "—"}
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.sqn}</div>
                    <div className="text-base font-bold font-num text-emerald-300 mt-1 flex flex-wrap items-center gap-1.5">
                      <span>{bt.sqn ?? "—"}</span>
                      <Badge tone={bt.sqn && bt.sqn >= 2 ? "emerald" : "neutral"}>
                        {formatEnumLabel(locale, "sqn_rating", bt.sqn_rating)}
                      </Badge>
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.maxDd}</div>
                    <div className="text-sm font-bold font-num text-red-400 mt-1">
                      -${bt.max_drawdown_usd} ({bt.max_drawdown_r}R)
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.winRateSplit}</div>
                    <div className="text-xs font-num text-slate-200 mt-1">
                      <div className="text-base font-bold text-slate-100">{bt.win_rate_pct}%</div>
                      <span className="text-emerald-400">
                        {locale === "fa" ? "خرید" : "B"}:{bt.buy_win_rate_pct ?? "—"}%
                      </span>{" "}
                      /{" "}
                      <span className="text-amber-300">
                        {locale === "fa" ? "فروش" : "S"}:{bt.sell_win_rate_pct ?? "—"}%
                      </span>
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[11px] text-slate-400">{t.quant.metrics.disposition}</div>
                    <div className="text-base font-bold font-num mt-1 flex flex-wrap items-center gap-1.5">
                      <span className={bt.disposition_bias_flag ? "text-red-400" : "text-slate-100"}>
                        {bt.disposition_ratio ?? "—"}x
                      </span>
                      {bt.disposition_bias_flag && (
                        <Badge tone="crimson">{locale === "fa" ? "سوگیری رفتاری" : "Bias"}</Badge>
                      )}
                    </div>
                  </Card>
                </div>

                <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
                  <Card title={t.quant.metrics.equityCurve}>
                    {bt.equity_curve.length > 0 ? (
                      <EquityCurveChart curve={bt.equity_curve} />
                    ) : (
                      <div className="h-[300px] flex items-center justify-center text-xs text-slate-500">
                        {t.journal.empty}
                      </div>
                    )}
                  </Card>

                  <Card title={t.quant.metrics.heatmap}>
                    <HourDayHeatmapChart matrix={bt.hour_day_matrix} />
                  </Card>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                  <Card title={t.quant.metrics.sessionPerf}>
                    <div className="space-y-2">
                      {bt.session_breakdown.map((s) => (
                        <div
                          key={s.session}
                          className="flex items-center justify-between rounded-xl border border-[#1E293B] bg-[#090D16]/70 px-3 py-2 text-xs"
                        >
                          <div className="font-semibold text-slate-200">
                            {formatEnumLabel(locale, "session", s.session)}
                          </div>
                          <div className="font-num flex items-center gap-3">
                            <span className="text-slate-400">
                              {s.trades} {locale === "fa" ? "معامله" : "T"}
                            </span>
                            <span className="text-emerald-300">{s.win_rate_pct}%</span>
                            <span className={s.total_r >= 0 ? "text-emerald-400" : "text-red-400"}>
                              {formatR(s.total_r)}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </Card>

                  <Card title={t.quant.metrics.regimePerf}>
                    <div className="space-y-2">
                      {(overview?.regime_breakdown ?? []).map((r) => (
                        <div
                          key={r.regime}
                          className="flex items-center justify-between rounded-xl border border-[#1E293B] bg-[#090D16]/70 px-3 py-2 text-xs"
                        >
                          <div>
                            <div className="font-semibold text-cyan-300">
                              {formatEnumLabel(locale, "regime", r.regime)}
                            </div>
                            {r.avg_adx !== null && (
                              <div className="text-[10px] font-num text-slate-500">ADX {r.avg_adx}</div>
                            )}
                          </div>
                          <div className="font-num flex items-center gap-3">
                            <span className="text-slate-400">
                              {r.trades} {locale === "fa" ? "معامله" : "T"}
                            </span>
                            <span className="text-emerald-300">{r.win_rate_pct}%</span>
                            <span className={r.total_r >= 0 ? "text-emerald-400" : "text-red-400"}>
                              {formatR(r.total_r)}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </Card>

                  <Card title={t.quant.metrics.newsImpact}>
                    {overview?.news_vs_normal && (
                      <div className="space-y-3 text-xs">
                        <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 flex flex-wrap items-center justify-between gap-1.5">
                          <span className="text-amber-300 font-semibold">
                            {locale === "fa" ? "بازه اخبار مهم (±۳۰ دقیقه)" : "News Window (±30m)"}
                          </span>
                          <span className="font-num text-slate-200">
                            {overview.news_vs_normal.news_days.total_trades}{" "}
                            {locale === "fa" ? "معامله" : "T"} | {locale === "fa" ? "نرخ برد" : "WR"}{" "}
                            {overview.news_vs_normal.news_days.win_rate_pct}% |{" "}
                            {formatR(overview.news_vs_normal.news_days.total_r)}
                          </span>
                        </div>
                        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 flex flex-wrap items-center justify-between gap-1.5">
                          <span className="text-emerald-300 font-semibold">
                            {locale === "fa" ? "شرایط عادی بازار" : "Normal Conditions"}
                          </span>
                          <span className="font-num text-slate-200">
                            {overview.news_vs_normal.normal_days.total_trades}{" "}
                            {locale === "fa" ? "معامله" : "T"} | {locale === "fa" ? "نرخ برد" : "WR"}{" "}
                            {overview.news_vs_normal.normal_days.win_rate_pct}% |{" "}
                            {formatR(overview.news_vs_normal.normal_days.total_r)}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400 font-num flex justify-between pt-1">
                          <span>
                            {locale === "fa" ? "اختلاف نرخ برد:" : "Δ Win Rate:"}{" "}
                            {overview.news_vs_normal.delta_win_rate_pct}%
                          </span>
                          <span>
                            {locale === "fa" ? "اختلاف برآیند:" : "Δ Expectancy:"}{" "}
                            {overview.news_vs_normal.delta_expectancy_r ?? "—"}R
                          </span>
                        </div>
                      </div>
                    )}
                  </Card>
                </div>
              </div>
            )}

            {/* TAB 2: MFE / MAE LAB */}
            {tab === "mfe_mae" && mfeMae && (
              <div className="space-y-6">
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                  <Card className="p-4">
                    <div className="text-xs text-slate-400">{t.quant.mfeMaeLab.optimalSl80}</div>
                    <div className="text-2xl font-bold font-num text-amber-300 mt-1">
                      {mfeMae.optimal_sl_80th_r !== null ? `${mfeMae.optimal_sl_80th_r}R` : "—"}
                    </div>
                  </Card>
                  <Card className="p-4">
                    <div className="text-xs text-slate-400">{t.quant.mfeMaeLab.optimalSl90}</div>
                    <div className="text-2xl font-bold font-num text-slate-100 mt-1">
                      {mfeMae.optimal_sl_90th_r !== null ? `${mfeMae.optimal_sl_90th_r}R` : "—"}
                    </div>
                  </Card>
                  <Card className="p-4">
                    <div className="text-xs text-slate-400">{t.quant.mfeMaeLab.optimalTp50}</div>
                    <div className="text-2xl font-bold font-num text-emerald-300 mt-1">
                      {mfeMae.optimal_tp_median_r !== null ? `${mfeMae.optimal_tp_median_r}R` : "—"}
                    </div>
                  </Card>
                  <Card className="p-4">
                    <div className="text-xs text-slate-400">{t.quant.mfeMaeLab.optimalTp75}</div>
                    <div className="text-2xl font-bold font-num text-cyan-300 mt-1">
                      {mfeMae.optimal_tp_75th_r !== null ? `${mfeMae.optimal_tp_75th_r}R` : "—"}
                    </div>
                  </Card>
                </div>

                <Card title={t.quant.mfeMaeLab.scatterTitle}>
                  <MfeMaeScatterChart data={mfeMae} />
                </Card>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <Card className="p-4 border-amber-500/30">
                    <div className="text-xs font-semibold text-amber-300 mb-1 flex items-center gap-1.5">
                      <Target className="w-4 h-4" />
                      <span>
                        {locale === "fa" ? "پیشنهاد بهینه‌سازی حد ضرر" : "SL Calibration Diagnostic"}
                      </span>
                    </div>
                    <p className="text-xs text-slate-200 leading-relaxed">
                      {locale === "fa" ? mfeMae.sl_recommendation_fa : mfeMae.sl_recommendation_en}
                    </p>
                  </Card>
                  <Card className="p-4 border-cyan-500/30">
                    <div className="text-xs font-semibold text-cyan-300 mb-1 flex items-center gap-1.5">
                      <Activity className="w-4 h-4" />
                      <span>
                        {locale === "fa" ? "پیشنهاد بهینه‌سازی حد سود" : "TP Calibration Diagnostic"}
                      </span>
                    </div>
                    <p className="text-xs text-slate-200 leading-relaxed">
                      {locale === "fa" ? mfeMae.tp_recommendation_fa : mfeMae.tp_recommendation_en}
                    </p>
                  </Card>
                </div>
              </div>
            )}

            {/* TAB 3: WHAT-IF SIMULATOR */}
            {tab === "what_if" && (
              <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
                <Card title={t.quant.whatIf.controlsTitle} className="space-y-4">
                  <label className="flex items-start gap-2.5 text-xs text-slate-200 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={wiSetAndForget}
                      onChange={(e) => setWiSetAndForget(e.target.checked)}
                      className="mt-0.5 accent-cyan-400"
                    />
                    <span>{t.quant.whatIf.setAndForget}</span>
                  </label>
                  <label className="flex items-start gap-2.5 text-xs text-slate-200 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={wiExcludeRevenge}
                      onChange={(e) => setWiExcludeRevenge(e.target.checked)}
                      className="mt-0.5 accent-cyan-400"
                    />
                    <span>{t.quant.whatIf.excludeRevenge}</span>
                  </label>
                  <label className="flex items-start gap-2.5 text-xs text-slate-200 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={wiExcludeNews}
                      onChange={(e) => setWiExcludeNews(e.target.checked)}
                      className="mt-0.5 accent-cyan-400"
                    />
                    <span>{t.quant.whatIf.excludeNews}</span>
                  </label>

                  <div>
                    <label className="block text-[11px] text-slate-400 mb-1">
                      {t.quant.whatIf.excludeSessions}
                    </label>
                    <Input
                      placeholder="ASIA, NY"
                      value={wiExcludeSessions}
                      onChange={(e) => setWiExcludeSessions(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] text-slate-400 mb-1">
                      {t.quant.whatIf.excludeSymbols}
                    </label>
                    <Input
                      placeholder="GBPUSD, US30"
                      value={wiExcludeSymbols}
                      onChange={(e) => setWiExcludeSymbols(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] text-slate-400 mb-1">
                      {t.quant.whatIf.fixedRisk}
                    </label>
                    <Input
                      type="number"
                      step="0.1"
                      placeholder="1.0"
                      value={wiFixedRisk}
                      onChange={(e) => setWiFixedRisk(e.target.value)}
                    />
                  </div>

                  <Button onClick={handleRunWhatIf} isLoading={wiRunning} className="w-full">
                    {wiRunning ? t.quant.whatIf.running : t.quant.whatIf.runBtn}
                  </Button>
                </Card>

                <div className="xl:col-span-2 space-y-4">
                  {whatIfResult && (
                    <>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                        <Card className="p-3.5">
                          <div className="text-[11px] text-slate-400">
                            {locale === "fa" ? "تفاوت سود خالص" : "Δ Net PnL"}
                          </div>
                          <div
                            className={`text-lg font-bold font-num mt-1 ${
                              (whatIfResult.delta.net_pnl_usd ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"
                            }`}
                          >
                            {(whatIfResult.delta.net_pnl_usd ?? 0) >= 0 ? "+" : ""}
                            {formatMoney(whatIfResult.delta.net_pnl_usd ?? 0)}
                          </div>
                        </Card>
                        <Card className="p-3.5">
                          <div className="text-[11px] text-slate-400">
                            {locale === "fa" ? "تفاوت برآیند (R)" : "Δ Total R"}
                          </div>
                          <div className="text-lg font-bold font-num text-cyan-300 mt-1">
                            {(whatIfResult.delta.total_r ?? 0) >= 0 ? "+" : ""}
                            {whatIfResult.delta.total_r ?? 0}R
                          </div>
                        </Card>
                        <Card className="p-3.5">
                          <div className="text-[11px] text-slate-400">
                            {locale === "fa" ? "حذف‌شده / تعدیل‌شده" : "Excluded / Modified"}
                          </div>
                          <div className="text-base font-bold font-num text-slate-100 mt-1">
                            {whatIfResult.excluded_trade_count} / {whatIfResult.modified_trade_count}
                          </div>
                        </Card>
                        <Card className="p-3.5">
                          <div className="text-[11px] text-slate-400">
                            {locale === "fa" ? "نرخ برد شبیه‌سازی" : "Sim Win Rate"}
                          </div>
                          <div className="text-lg font-bold font-num text-emerald-300 mt-1">
                            {whatIfResult.simulated_stats.win_rate_pct}%
                          </div>
                        </Card>
                      </div>

                      <Card
                        title={
                          locale === "fa"
                            ? `${t.quant.whatIf.realCurve} در برابر ${t.quant.whatIf.simCurve}`
                            : `${t.quant.whatIf.realCurve} vs ${t.quant.whatIf.simCurve}`
                        }
                      >
                        <WhatIfComparisonChart
                          data={whatIfResult}
                          realLabel={t.quant.whatIf.realCurve}
                          simLabel={t.quant.whatIf.simCurve}
                        />
                      </Card>
                    </>
                  )}
                </div>
              </div>
            )}

            {/* TAB 4: STOP-HUNT, NEAR-MISS & GHOST TRADES */}
            {tab === "post_exit_ghost" && (
              <div className="space-y-6">
                {/* Ghost Summary + Log Form */}
                <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
                  <Card title={t.quant.ghost.logBtn} className="overflow-visible">
                    <ActionForm onSubmit={handleCreateGhost} className="space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <Input
                          value={ghostSym}
                          onChange={(e) => setGhostSym(e.target.value)}
                          placeholder="EURUSD"
                          dir="ltr"
                        />
                        <SegmentedControl
                          layoutId="quant-ghost-dir"
                          columns={2}
                          value={ghostDir}
                          onChange={(val) => setGhostDir(val as "BUY" | "SELL")}
                          options={[
                            { value: "BUY", label: formatEnumLabel(locale, "direction", "BUY"), tone: "emerald" },
                            { value: "SELL", label: formatEnumLabel(locale, "direction", "SELL"), tone: "crimson" },
                          ]}
                        />
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                        <Input
                          type="number"
                          step="any"
                          placeholder={locale === "fa" ? "ورود" : "Entry"}
                          value={ghostEntry}
                          onChange={(e) => setGhostEntry(e.target.value)}
                          required
                        />
                        <Input
                          type="number"
                          step="any"
                          placeholder={locale === "fa" ? "حد ضرر" : "SL"}
                          value={ghostSl}
                          onChange={(e) => setGhostSl(e.target.value)}
                          required
                        />
                        <Input
                          type="number"
                          step="any"
                          placeholder={locale === "fa" ? "حد سود" : "TP"}
                          value={ghostTp}
                          onChange={(e) => setGhostTp(e.target.value)}
                          required
                        />
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <StyledSelect
                          ariaLabel={locale === "fa" ? "احساس معامله فانتوم" : "Emotion trigger"}
                          value={ghostEmotion}
                          onChange={(val) => setGhostEmotion(val)}
                          options={[
                            { value: "FEAR", label: formatEnumLabel(locale, "emotion", "FEAR") },
                            { value: "HESITATION", label: formatEnumLabel(locale, "emotion", "HESITATION") },
                            { value: "FOMO", label: formatEnumLabel(locale, "emotion", "FOMO") },
                            {
                              value: "DISTRACTED",
                              label: locale === "fa" ? "حواس‌پرتی / عدم تمرکز" : "Distracted",
                            },
                          ]}
                        />
                        <Input
                          placeholder={locale === "fa" ? "علت ورود نکردن..." : "Reason"}
                          value={ghostReason}
                          onChange={(e) => setGhostReason(e.target.value)}
                        />
                      </div>
                      <Button type="submit" isLoading={ghostSaving} className="w-full">
                        {ghostSaving ? "..." : t.quant.ghost.logBtn}
                      </Button>
                    </ActionForm>
                  </Card>

                  <div className="xl:col-span-2 space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <Card className="p-3.5">
                        <div className="text-[11px] text-slate-400">{t.quant.ghost.totalCost}</div>
                        <div className="text-lg font-bold font-num text-amber-300 mt-1">
                          {formatMoney(ghostData?.summary.total_cost_of_hesitation_usd ?? 0)}
                        </div>
                      </Card>
                      <Card className="p-3.5">
                        <div className="text-[11px] text-slate-400">{t.quant.ghost.totalHypR}</div>
                        <div className="text-lg font-bold font-num text-cyan-300 mt-1">
                          {formatR(ghostData?.summary.total_hypothetical_r ?? 0)}
                        </div>
                      </Card>
                      <Card className="p-3.5">
                        <div className="text-[11px] text-slate-400">{t.quant.ghost.missedWr}</div>
                        <div className="text-lg font-bold font-num text-emerald-300 mt-1">
                          {ghostData?.summary.missed_win_rate_pct ?? 0}%
                        </div>
                      </Card>
                    </div>

                    <Card title={t.quant.ghost.title}>
                      <div className="space-y-2 max-h-[260px] overflow-y-auto">
                        {(ghostData?.items ?? []).length === 0 ? (
                          <div className="text-xs text-slate-500">
                            {locale === "fa"
                              ? "هنوز معامله فانتوم (ازدست‌رفته‌ای) ثبت نشده است."
                              : "No ghost trades logged yet."}
                          </div>
                        ) : (
                          ghostData?.items.map((g) => (
                            <div
                              key={g.id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#1E293B] bg-[#090D16]/70 px-3 py-2 text-xs"
                            >
                              <div className="flex flex-wrap items-center gap-2">
                                <Badge tone={g.direction === "BUY" ? "emerald" : "crimson"}>
                                  {g.symbol} {formatEnumLabel(locale, "direction", g.direction)}
                                </Badge>
                                <Badge tone={g.status === "WON" ? "emerald" : g.status === "LOST" ? "crimson" : "amber"}>
                                  {g.status === "WON"
                                    ? locale === "fa"
                                      ? "سود فرضی"
                                      : "Won"
                                    : g.status === "LOST"
                                      ? locale === "fa"
                                        ? "ضرر فرضی"
                                        : "Lost"
                                      : locale === "fa"
                                        ? "در حال رصد"
                                        : "Tracking"}
                                </Badge>
                                <span className="font-num text-slate-300">
                                  {locale === "fa" ? "ورود" : "E"}:{g.planned_entry} /{" "}
                                  {locale === "fa" ? "ضرر" : "SL"}:{g.planned_sl} /{" "}
                                  {locale === "fa" ? "سود" : "TP"}:{g.planned_tp}
                                </span>
                              </div>
                              <div className="flex items-center gap-1.5">
                                {g.hypothetical_r !== null && (
                                  <span className="font-num text-cyan-300 me-2">
                                    {formatR(g.hypothetical_r)}
                                  </span>
                                )}
                                {g.status === "TRACKING" && (
                                  <>
                                    <Button size="sm" variant="secondary" onClick={() => handleResolveGhost(g.id, "WON")}>
                                      {locale === "fa" ? "ثبت سود" : "WON"}
                                    </Button>
                                    <Button size="sm" variant="secondary" onClick={() => handleResolveGhost(g.id, "LOST")}>
                                      {locale === "fa" ? "ثبت ضرر" : "LOST"}
                                    </Button>
                                  </>
                                )}
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  aria-label={locale === "fa" ? "حذف معامله فانتوم" : "Delete ghost trade"}
                                  onClick={() => handleDeleteGhost(g.id)}
                                >
                                  <Trash2 className="w-3.5 h-3.5 text-red-400" />
                                </Button>
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                    </Card>
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <Card title={t.quant.ghost.stopHuntsTitle}>
                    <div className="space-y-2 max-h-[280px] overflow-y-auto">
                      {(postExitNm?.stop_hunt_summary.items ?? []).length === 0 ? (
                        <div className="text-xs text-slate-500">
                          {locale === "fa"
                            ? "هنوز بسته کندل‌های پس از خروج تحلیل نشده است."
                            : "No post-exit bar packages analyzed yet."}
                        </div>
                      ) : (
                        postExitNm?.stop_hunt_summary.items.map((pe) => (
                          <div
                            key={pe.id}
                            className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 text-xs space-y-1"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <Badge tone="neutral">#{pe.broker_ticket} {pe.symbol}</Badge>
                                <Badge tone={pe.hit_tp_after_sl ? "crimson" : "cyan"}>{pe.window_type}</Badge>
                                {pe.hit_tp_after_sl && (
                                  <Badge tone="crimson">{locale === "fa" ? "شکار حد ضرر" : "Stop Hunt"}</Badge>
                                )}
                              </div>
                              <span className="font-num text-amber-300">
                                {locale === "fa" ? "سود جاگذاشته:" : "LOT:"} {pe.left_on_table_r ?? 0}R
                              </span>
                            </div>
                            {pe.ai_micro_report && <p className="text-slate-300">{pe.ai_micro_report}</p>}
                          </div>
                        ))
                      )}
                    </div>
                  </Card>

                  <Card title={t.quant.ghost.nearMissTitle}>
                    <div className="space-y-2 max-h-[280px] overflow-y-auto">
                      {(postExitNm?.near_miss_summary.items ?? []).length === 0 ? (
                        <div className="text-xs text-slate-500">
                          {locale === "fa"
                            ? "هنوز سفارش درانتظاری که با اختلاف اندک فعال نشده ثبت نشده است."
                            : "No pending near-misses detected yet."}
                        </div>
                      ) : (
                        postExitNm?.near_miss_summary.items.map((nm) => (
                          <div
                            key={nm.id}
                            className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                          >
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge tone="amber">
                                {nm.symbol} {formatEnumLabel(locale, "direction", nm.direction)}
                              </Badge>
                              {nm.tag && <Badge tone="cyan">{nm.tag}</Badge>}
                              <span className="font-num text-slate-300">
                                {locale === "fa" ? "نسبت به نوسان:" : "ΔATR:"} {nm.distance_to_atr_ratio ?? "—"} |{" "}
                                {locale === "fa" ? "اختلاف (پوینت):" : "Pts:"} {nm.distance_points ?? "—"}
                              </span>
                            </div>
                            <span className="font-num text-emerald-300">
                              {nm.hypothetical_rr !== null ? `${nm.hypothetical_rr}R` : "—"}
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                  </Card>
                </div>
              </div>
            )}

            {/* TAB 5: ECONOMIC CALENDAR */}
            {tab === "calendar" && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <StyledSelect
                      ariaLabel={locale === "fa" ? "فیلتر شدت اثر خبر" : "Impact Filter"}
                      size="sm"
                      className="w-40"
                      value={calImpact}
                      onChange={(val) => setCalImpact(val)}
                      options={[
                        { value: "ALL", label: locale === "fa" ? "اهمیت: همه" : "Impact: ALL" },
                        { value: "HIGH", label: locale === "fa" ? "بسیار مهم (قرمز)" : "HIGH (Red)" },
                        { value: "MEDIUM", label: locale === "fa" ? "اهمیت متوسط (نارنجی)" : "MEDIUM (Orange)" },
                      ]}
                    />
                    <StyledSelect
                      ariaLabel={locale === "fa" ? "فیلتر ارز" : "Currency Filter"}
                      size="sm"
                      className="w-36"
                      value={calCurrency}
                      onChange={(val) => setCalCurrency(val)}
                      options={[
                        { value: "ALL", label: locale === "fa" ? "ارز: همه" : "Currency: ALL" },
                        ...["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"].map((ccy) => ({
                          value: ccy,
                          label: ccy,
                        })),
                      ]}
                    />
                  </div>

                  <Button onClick={handleSyncCalendar} isLoading={calSyncing} className="gap-2">
                    <RefreshCw className={`w-4 h-4 ${calSyncing ? "animate-spin" : ""}`} />
                    <span>{calSyncing ? t.quant.cal.syncing : t.quant.cal.syncBtn}</span>
                  </Button>
                </div>

                <Card>
                  {calendarEvents.length === 0 ? (
                    <div className="p-8 text-center text-xs text-slate-400">{t.quant.cal.noEvents}</div>
                  ) : (
                    <>
                      <div className="md:hidden space-y-2">
                        {calendarEvents.map((ev) => (
                          <div
                            key={ev.id}
                            className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 space-y-1.5 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <div className="flex items-center gap-2">
                                <span className="font-bold text-slate-100">{ev.currency}</span>
                                <Badge tone={ev.impact === "HIGH" ? "crimson" : "amber"}>
                                  {ev.impact === "HIGH"
                                    ? locale === "fa"
                                      ? "قوی"
                                      : "HIGH"
                                    : locale === "fa"
                                      ? "متوسط"
                                      : ev.impact}
                                </Badge>
                              </div>
                              <span className="font-num text-[11px] text-slate-400">
                                {formatDateTime(ev.event_time, locale)}
                              </span>
                            </div>
                            <div className="text-slate-200">{ev.title}</div>
                            <div className="font-num text-[11px] text-slate-400 flex flex-wrap gap-3">
                              <span>{locale === "fa" ? "پیش‌بینی" : "F"}: {ev.forecast || "—"}</span>
                              <span>{locale === "fa" ? "قبلی" : "P"}: {ev.previous || "—"}</span>
                              <span className="text-cyan-300">
                                {locale === "fa" ? "واقعی" : "A"}: {ev.actual || "—"}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                      <div className="hidden md:block overflow-x-auto">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-[#1E293B] text-slate-400 text-start">
                            <th className="py-2.5 px-3 text-start">{locale === "fa" ? "زمان" : "Time"}</th>
                            <th className="py-2.5 px-3 text-start">{locale === "fa" ? "ارز" : "CCY"}</th>
                            <th className="py-2.5 px-3 text-start">{locale === "fa" ? "اهمیت" : "Impact"}</th>
                            <th className="py-2.5 px-3 text-start">{locale === "fa" ? "رویداد" : "Event"}</th>
                            <th className="py-2.5 px-3 text-start">{locale === "fa" ? "پیش‌بینی" : "Forecast"}</th>
                            <th className="py-2.5 px-3 text-start">{locale === "fa" ? "قبلی" : "Previous"}</th>
                            <th className="py-2.5 px-3 text-start">{locale === "fa" ? "واقعی" : "Actual"}</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#1E293B]/60">
                          {calendarEvents.map((ev) => (
                            <tr key={ev.id} className="hover:bg-slate-800/30">
                              <td className="py-2.5 px-3 font-num text-slate-300">
                                {formatDateTime(ev.event_time, locale)}
                              </td>
                              <td className="py-2.5 px-3 font-bold text-slate-100">{ev.currency}</td>
                              <td className="py-2.5 px-3">
                                <Badge tone={ev.impact === "HIGH" ? "crimson" : "amber"}>{ev.impact}</Badge>
                              </td>
                              <td className="py-2.5 px-3 text-slate-200">{ev.title}</td>
                              <td className="py-2.5 px-3 font-num text-slate-400">{ev.forecast || "—"}</td>
                              <td className="py-2.5 px-3 font-num text-slate-400">{ev.previous || "—"}</td>
                              <td className="py-2.5 px-3 font-num text-cyan-300">{ev.actual || "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    </>
                  )}
                </Card>
              </div>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
