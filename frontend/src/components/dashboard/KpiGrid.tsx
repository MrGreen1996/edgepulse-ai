"use client";

import { motion } from "framer-motion";
import {
  Activity,
  Award,
  BarChart3,
  Cable,
  DollarSign,
  Percent,
  Target,
  TrendingUp,
} from "lucide-react";

import { Card } from "@/components/ui/card";
import { AnimatedNumber } from "@/components/ui/MotionPrimitives";
import { Skeleton } from "@/components/ui/skeleton";
import type { DashboardSummary } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { formatMoney, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export function KpiGrid({
  summary,
  loading,
}: {
  summary: DashboardSummary | null;
  loading: boolean;
}) {
  const locale = useAppStore((s) => s.locale);
  const t = dictionary[locale];

  if (loading && !summary) {
    return (
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from({ length: 8 }).map((_, idx) => (
          <Skeleton key={idx} className="h-24 w-full rounded-2xl" />
        ))}
      </div>
    );
  }

  const s = summary;
  const items = [
    {
      label: t.kpi.totalTrades,
      value: s ? String(s.total_trades) : "0",
      icon: BarChart3,
      tone: "text-slate-100",
    },
    {
      label: t.kpi.openTrades,
      value: s ? String(s.open_trades) : "0",
      icon: Activity,
      tone: "text-cyan-400",
    },
    {
      label: t.kpi.winRate,
      value: s ? `${s.win_rate_pct.toFixed(1)}%` : "0.0%",
      icon: Percent,
      tone: s && s.win_rate_pct >= 50 ? "text-emerald-400" : "text-slate-200",
    },
    {
      label: t.kpi.netPnl,
      value: s ? formatMoney(s.total_net_pnl, "") : "0.00",
      icon: DollarSign,
      tone:
        s && s.total_net_pnl > 0
          ? "text-emerald-400"
          : s && s.total_net_pnl < 0
            ? "text-red-400"
            : "text-slate-200",
    },
    {
      label: t.kpi.profitFactor,
      value: s?.profit_factor !== null && s?.profit_factor !== undefined ? s.profit_factor.toFixed(2) : "—",
      icon: TrendingUp,
      tone: "text-slate-100",
    },
    {
      label: t.kpi.expectancy,
      value: s?.expectancy_r !== null && s?.expectancy_r !== undefined ? formatR(s.expectancy_r) : "—",
      icon: Target,
      tone:
        s?.expectancy_r && s.expectancy_r > 0
          ? "text-emerald-400"
          : s?.expectancy_r && s.expectancy_r < 0
            ? "text-red-400"
            : "text-slate-200",
    },
    {
      label: t.kpi.discipline,
      value:
        s?.avg_discipline_score !== null && s?.avg_discipline_score !== undefined
          ? `${s.avg_discipline_score.toFixed(0)}/100`
          : "—",
      icon: Award,
      tone: "text-cyan-400",
    },
    {
      label: t.kpi.connectedEa,
      value: s ? `${s.connected_accounts_count} / ${s.accounts_count}` : "0 / 0",
      icon: Cable,
      tone: s && s.connected_accounts_count > 0 ? "text-emerald-400" : "text-amber-400",
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
      {items.map((item, idx) => {
        const Icon = item.icon;
        return (
          <motion.div
            key={item.label}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, delay: idx * 0.03 }}
          >
            <Card className="vibrant-card h-full flex flex-col justify-between gap-2 p-3 sm:p-4">
              <div className="flex items-center justify-between text-[11px] sm:text-xs text-slate-400 gap-1">
                <span className="truncate">{item.label}</span>
                <Icon className="w-4 h-4 text-slate-500 shrink-0" />
              </div>
              <div className={`text-lg sm:text-xl font-bold font-num ${item.tone}`}>
                {item.label === t.kpi.winRate && s ? (
                  <AnimatedNumber value={s.win_rate_pct} decimals={1} suffix="%" />
                ) : item.label === t.kpi.totalTrades && s ? (
                  <AnimatedNumber value={s.total_trades} decimals={0} />
                ) : item.label === t.kpi.openTrades && s ? (
                  <AnimatedNumber value={s.open_trades} decimals={0} />
                ) : (
                  item.value
                )}
              </div>
            </Card>
          </motion.div>
        );
      })}
    </div>
  );
}
