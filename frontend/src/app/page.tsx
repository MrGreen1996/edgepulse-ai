"use client";

import { ArrowUpRight } from "lucide-react";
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
import { dictionary } from "@/lib/i18n";
import { formatDateTime, formatMoney, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export default function CommandCenterPage() {
  const locale = useAppStore((s) => s.locale);
  const summary = useAppStore((s) => s.summary);
  const trades = useAppStore((s) => s.trades);
  const loadingData = useAppStore((s) => s.loadingData);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);

  const t = dictionary[locale];
  const [selectedTradeId, setSelectedTradeId] = useState<string | null>(null);

  return (
    <AppShell>
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-slate-100">{t.nav.commandCenter}</h1>
        <Link href="/journal">
          <Button variant="outline" size="sm">
            <span>{t.nav.journal}</span>
            <ArrowUpRight className="w-4 h-4" />
          </Button>
        </Link>
      </div>

      <TraderHud summary={summary} loading={loadingData} />
      <KpiGrid summary={summary} loading={loadingData} />

      {summary && summary.total_trades === 0 ? (
        <SetupWizard />
      ) : (
        <Card className="p-0 overflow-hidden">
          <div className="px-5 py-4 border-b border-[#1E293B] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">{t.journal.title}</h2>
            <span className="font-num text-xs text-slate-400">{trades.length}</span>
          </div>

          <div className="md:hidden divide-y divide-[#1E293B]">
            {trades.map((tr) => (
              <button
                key={tr.id}
                type="button"
                onClick={() => setSelectedTradeId(tr.id)}
                className="w-full text-start p-4 hover:bg-slate-800/40 transition-colors space-y-1.5 cursor-pointer"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-semibold text-sm text-slate-100">{tr.symbol}</span>
                    <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>{tr.direction}</Badge>
                    <Badge tone={tr.status === "OPEN" ? "cyan" : "neutral"}>{tr.status}</Badge>
                  </div>
                  <span
                    className={`font-num text-sm font-bold shrink-0 ${
                      Number(tr.net_pnl || 0) >= 0 ? "text-emerald-400" : "text-red-400"
                    }`}
                  >
                    {formatMoney(tr.net_pnl, "")}
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] font-num text-slate-400">
                  <span>{formatR(tr.rr_realized)}</span>
                  <Badge tone={tr.journal_completed ? "emerald" : "amber"}>
                    {tr.journal_completed ? t.journal.synced : t.journal.pendingJournal}
                  </Badge>
                </div>
              </button>
            ))}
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
                      <div className="font-semibold text-slate-100">{tr.symbol}</div>
                      <div className="font-num text-[11px] text-slate-500">
                        {formatDateTime(tr.open_time, locale)}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>
                        {tr.direction}
                      </Badge>
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={tr.status === "OPEN" ? "cyan" : "neutral"}>{tr.status}</Badge>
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
