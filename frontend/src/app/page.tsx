"use client";

import { ArrowUpRight, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { KpiGrid } from "@/components/dashboard/KpiGrid";
import { SetupWizard } from "@/components/dashboard/SetupWizard";
import { TraderHud } from "@/components/dashboard/TraderHud";
import { TradeDrawer } from "@/components/journal/TradeDrawer";
import { AppShell } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { SourceScope } from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { cn, formatDateTime, formatMoney, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";
import { toast } from "@/stores/toastStore";

const SOURCE_OPTIONS: SourceScope[] = ["WEIGHTED", "LIVE_ONLY", "HISTORY_ONLY", "ALL_UNWEIGHTED"];

export default function CommandCenterPage() {
  const locale = useAppStore((s) => s.locale);
  const summary = useAppStore((s) => s.summary);
  const trades = useAppStore((s) => s.trades);
  const loadingData = useAppStore((s) => s.loadingData);
  const sourceScope = useAppStore((s) => s.sourceScope);
  const setSourceScope = useAppStore((s) => s.setSourceScope);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);

  const t = dictionary[locale];
  const [selectedTradeId, setSelectedTradeId] = useState<string | null>(null);

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-xl font-bold text-slate-100">{t.nav.commandCenter}</h1>
          {summary && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
              <Badge tone="emerald" className="font-num">
                {t.sourceScope.liveBadge}: {summary.live_trades_count ?? 0}
              </Badge>
              <Badge tone="cyan" className="font-num">
                {t.sourceScope.historyEnrichedBadge}: {summary.history_trades_count ?? 0}
              </Badge>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" size="sm" isLoading={loadingData} onClick={async () => { await refreshDashboard(); toast.info(locale === "fa" ? "درخواست بروزرسانی انجام شد" : "Refresh finished"); }} aria-label={locale === "fa" ? "بروزرسانی داشبورد" : "Refresh dashboard"}><RefreshCw className="h-4 w-4" /></Button>
          <div
            data-tour="source-scope"
            className="flex flex-wrap items-center gap-1 rounded-xl bg-slate-900/90 border border-[#1E293B] p-1"
          >
            {SOURCE_OPTIONS.map((sc) => (
              <button
                key={sc}
                type="button"
                onClick={() => setSourceScope(sc)}
                className={cn(
                  "px-2.5 py-1 rounded-lg text-[11px] transition-colors cursor-pointer",
                  sourceScope === sc
                    ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/35 font-medium"
                    : "text-slate-400 hover:text-slate-200 border border-transparent",
                )}
              >
                {t.sourceScope[sc]}
              </button>
            ))}
          </div>

          <Link href="/journal">
            <Button variant="outline" size="sm">
              <span>{t.nav.journal}</span>
              <ArrowUpRight className="w-4 h-4" />
            </Button>
          </Link>
        </div>
      </div>

      <div data-tour="hud-card">
        <TraderHud summary={summary} loading={loadingData} />
      </div>
      <div data-tour="kpi-grid">
        <KpiGrid summary={summary} loading={loadingData} />
      </div>

      {summary && summary.total_trades === 0 ? (
        <SetupWizard />
      ) : (
        <Card className="p-0 overflow-hidden">
          <div className="px-5 py-4 border-b border-[#1E293B] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">{t.journal.title}</h2>
            <span className="font-num text-xs text-slate-400">{trades.length}</span>
          </div>

          {/* Vibrant Mobile Cards */}
          <div className="md:hidden p-3 space-y-2.5">
            {trades.map((tr) => {
              const pnlNum = Number(tr.net_pnl || 0);
              return (
                <button
                  key={tr.id}
                  type="button"
                  onClick={() => setSelectedTradeId(tr.id)}
                  className={cn(
                    "w-full text-start rounded-2xl p-3.5 border transition-all cursor-pointer space-y-2",
                    "bg-slate-900/75 hover:bg-slate-800/60",
                    pnlNum > 0
                      ? "border-emerald-500/25"
                      : pnlNum < 0
                        ? "border-red-500/25"
                        : "border-[#1E293B]",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                      <span className="font-bold text-sm text-slate-100">{tr.symbol}</span>
                      <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>
                        {formatEnumLabel(locale, "direction", tr.direction)}
                      </Badge>
                      <Badge tone={tr.status === "OPEN" ? "cyan" : "neutral"}>
                        {formatEnumLabel(locale, "status", tr.status)}
                      </Badge>
                    </div>
                    <span
                      className={`font-num text-sm font-bold shrink-0 ${
                        pnlNum >= 0 ? "text-emerald-400" : "text-red-400"
                      }`}
                    >
                      {formatMoney(tr.net_pnl, "")}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[11px] font-num text-slate-400">
                    <div className="flex items-center gap-2">
                      <span>{formatR(tr.rr_realized)}</span>
                      {tr.data_source && (
                        <Badge tone={tr.data_source === "LIVE_EA" ? "emerald" : "neutral"}>
                          {formatEnumLabel(locale, "data_source", tr.data_source)}
                        </Badge>
                      )}
                    </div>
                    <Badge tone={tr.journal_completed ? "emerald" : "amber"}>
                      {tr.journal_completed ? t.journal.synced : t.journal.pendingJournal}
                    </Badge>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-start text-xs">
              <thead className="bg-[#090D16]/70 text-slate-400 border-b border-[#1E293B]">
                <tr>
                  <th className="py-3 px-4 text-start">{t.journal.symbol}</th>
                  <th className="py-3 px-4 text-start">{t.journal.direction}</th>
                  <th className="py-3 px-4 text-start">{t.journal.status}</th>
                  <th className="py-3 px-4 text-start">{t.journal.rrTriple}</th>
                  <th className="py-3 px-4 text-start">{t.journal.pnl}</th>
                  <th className="py-3 px-4 text-start">{t.journal.syncBadge}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1E293B]">
                {trades.map((tr) => (
                  <tr
                    key={tr.id}
                    onClick={() => setSelectedTradeId(tr.id)}
                    className="hover:bg-slate-800/40 transition-colors cursor-pointer"
                  >
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-100">{tr.symbol}</span>
                        {tr.data_source && tr.data_source !== "LIVE_EA" && (
                          <Badge tone="neutral" className="text-[10px]">
                            {formatEnumLabel(locale, "data_source", tr.data_source)}
                          </Badge>
                        )}
                      </div>
                      <div className="font-num text-[11px] text-slate-500">
                        {formatDateTime(tr.open_time, locale)}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>
                        {formatEnumLabel(locale, "direction", tr.direction)}
                      </Badge>
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={tr.status === "OPEN" ? "cyan" : "neutral"}>
                        {formatEnumLabel(locale, "status", tr.status)}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 font-num text-slate-300">
                      {formatR(tr.rr_planned)} / {formatR(tr.rr_realized)} /{" "}
                      {formatR(tr.rr_max_potential)}
                    </td>
                    <td
                      className={`py-3 px-4 font-num font-semibold ${
                        Number(tr.net_pnl || 0) >= 0 ? "text-emerald-400" : "text-red-400"
                      }`}
                    >
                      {formatMoney(tr.net_pnl, "")}
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={tr.journal_completed ? "emerald" : "amber"}>
                        {tr.journal_completed ? t.journal.synced : t.journal.pendingJournal}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <TradeDrawer
        tradeId={selectedTradeId}
        onClose={() => setSelectedTradeId(null)}
        onSaved={() => void refreshDashboard()}
      />
    </AppShell>
  );
}
