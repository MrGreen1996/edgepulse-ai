"use client";

import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { TradeDrawer } from "@/components/journal/TradeDrawer";
import { AppShell } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { StyledSelect } from "@/components/ui/StyledSelect";
import { apiClient, TradeSummary } from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { formatDateTime, formatMoney, formatPrice, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";
import { toast } from "@/stores/toastStore";

export default function JournalPage() {
  const locale = useAppStore((s) => s.locale);
  const selectedAccountId = useAppStore((s) => s.selectedAccountId);
  const lastEventAt = useAppStore((s) => s.lastEventAt);
  const user = useAppStore((s) => s.user);
  const t = dictionary[locale];

  const [symbol, setSymbol] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [directionFilter, setDirectionFilter] = useState("");
  const [rows, setRows] = useState<TradeSummary[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [selectedTradeId, setSelectedTradeId] = useState<string | null>(null);

  const fetchTrades = useCallback(
    async (cursor?: string | null, append = false) => {
      if (!user) return;
      setLoading(true);
      try {
        const res = await apiClient.listTrades({
          account_id: selectedAccountId || undefined,
          symbol: symbol.trim() || undefined,
          status: statusFilter || undefined,
          direction: directionFilter || undefined,
          cursor: cursor || undefined,
          limit: 30,
        });
        setRows((prev) => (append ? [...prev, ...res.data] : res.data));
        setHasMore(Boolean(res.meta.has_more));
        setNextCursor((res.meta.next_cursor as string | null) || null);
      } catch (error) {
        toast.error(error instanceof Error ? error.message : (locale === "fa" ? "بارگذاری ژورنال ناموفق بود" : "Unable to load journal"));
      } finally {
        setLoading(false);
      }
    },
    [user, selectedAccountId, symbol, statusFilter, directionFilter],
  );

  useEffect(() => {
    void fetchTrades(null, false);
  }, [fetchTrades, lastEventAt]);

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-slate-100">{t.journal.title}</h1>
        <Button variant="outline" size="sm" isLoading={loading} aria-label={locale === "fa" ? "بروزرسانی ژورنال" : "Refresh journal"} onClick={async () => { await fetchTrades(null, false); toast.info(locale === "fa" ? "درخواست بروزرسانی انجام شد" : "Refresh finished"); }}>
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
        </Button>
      </div>

      <Card className="p-4 overflow-visible">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <Input
            placeholder={t.journal.filtersSymbol}
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            dir="ltr"
          />
          <StyledSelect
            ariaLabel={t.journal.allStatuses}
            value={statusFilter}
            onChange={(val) => setStatusFilter(val)}
            options={[
              { value: "", label: t.journal.allStatuses },
              ...["OPEN", "CLOSED", "PENDING", "CANCELLED"].map((code) => ({
                value: code,
                label: formatEnumLabel(locale, "status", code),
              })),
            ]}
          />
          <StyledSelect
            ariaLabel={t.journal.allDirections}
            value={directionFilter}
            onChange={(val) => setDirectionFilter(val)}
            options={[
              { value: "", label: t.journal.allDirections },
              ...["BUY", "SELL"].map((code) => ({
                value: code,
                label: formatEnumLabel(locale, "direction", code),
              })),
            ]}
          />
        </div>
      </Card>

      <Card className="p-0 overflow-hidden">
        {rows.length === 0 ? (
          <div className="py-12 text-center text-sm text-slate-400">{t.journal.empty}</div>
        ) : (
          <>
            <div className="md:hidden divide-y divide-[#1E293B]">
              {rows.map((tr) => (
                <button
                  key={tr.id}
                  type="button"
                  onClick={() => setSelectedTradeId(tr.id)}
                  className="w-full text-start p-4 hover:bg-slate-800/40 transition-colors space-y-2 cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="font-semibold text-sm text-slate-100">{tr.symbol}</span>
                      <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>
                        {formatEnumLabel(locale, "direction", tr.direction)}
                      </Badge>
                      <Badge tone={tr.status === "OPEN" ? "cyan" : "neutral"}>
                        {formatEnumLabel(locale, "status", tr.status)}
                      </Badge>
                    </div>
                    <span
                      className={`font-num text-sm font-bold shrink-0 ${
                        Number(tr.net_pnl || 0) >= 0 ? "text-emerald-400" : "text-red-400"
                      }`}
                    >
                      {formatMoney(tr.net_pnl, "")}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 text-[11px] font-num text-slate-400">
                    <span>
                      R: {formatR(tr.rr_realized)} • #{tr.broker_ticket}
                    </span>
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
                  <th className="py-3 px-4 text-start">{t.journal.entryExit}</th>
                  <th className="py-3 px-4 text-start">{t.journal.rrTriple}</th>
                  <th className="py-3 px-4 text-start">{t.journal.mfeMae}</th>
                  <th className="py-3 px-4 text-start">{t.journal.pnl}</th>
                  <th className="py-3 px-4 text-start">{t.journal.syncBadge}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1E293B]">
                {rows.map((tr) => (
                  <tr
                    key={tr.id}
                    onClick={() => setSelectedTradeId(tr.id)}
                    className="hover:bg-slate-800/40 transition-colors cursor-pointer"
                  >
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-100">{tr.symbol}</div>
                      <div className="font-num text-[11px] text-slate-500">
                        #{tr.broker_ticket} • {formatDateTime(tr.open_time, locale)}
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
                      {formatPrice(tr.actual_entry_price)} → {formatPrice(tr.exit_price)}
                    </td>
                    <td className="py-3 px-4 font-num text-slate-300">
                      {formatR(tr.rr_planned)} / {formatR(tr.rr_realized)} /{" "}
                      {formatR(tr.rr_max_potential)}
                    </td>
                    <td className="py-3 px-4 font-num text-slate-300">
                      +{tr.mfe_pips || "0"} / -{tr.mae_pips || "0"}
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
          </>
        )}
      </Card>

      {hasMore && nextCursor && (
        <div className="flex justify-center">
          <Button
            variant="outline"
            isLoading={loading}
            onClick={() => fetchTrades(nextCursor, true)}
          >
            {locale === "fa" ? "بارگذاری معاملات بیشتر" : "Load More"}
          </Button>
        </div>
      )}

      <TradeDrawer
        tradeId={selectedTradeId}
        onClose={() => setSelectedTradeId(null)}
        onSaved={() => void fetchTrades(null, false)}
      />
    </AppShell>
  );
}
