"use client";

import { motion } from "framer-motion";
import { Flame, Lock, ShieldCheck, Sparkles } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { DashboardSummary } from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";
import { ConnectionStatus } from "@/components/layout/ConnectionStatus";

export function TraderHud({
  summary,
  loading,
}: {
  summary: DashboardSummary | null;
  loading: boolean;
}) {
  const locale = useAppStore((s) => s.locale);
  const t = dictionary[locale];

  if (loading && !summary) {
    return <Skeleton className="h-32 w-full rounded-2xl" />;
  }

  const hud = summary?.hud || {
    daily_hp_remaining_pct: 100,
    tilt_meter_score: 0,
    total_xp: 0,
    level_rank: "Rookie",
    current_discipline_streak: 0,
    calibration_stage: 0,
    calibration_progress_pct: 0,
    is_hard_locked: false,
    hard_lock_until: null,
  };

  const hp = Math.max(0, Math.min(100, hud.daily_hp_remaining_pct));
  const tilt = Math.max(0, Math.min(100, hud.tilt_meter_score));
  const hpColor = hp >= 60 ? "bg-emerald-500" : hp >= 30 ? "bg-amber-500" : "bg-red-500";
  const tiltColor = tilt >= 70 ? "bg-red-500" : tilt >= 35 ? "bg-amber-500" : "bg-cyan-400";

  return (
    <Card className="relative overflow-hidden">
      <div className="mb-3"><ConnectionStatus /></div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2.5">
          <h2 className="text-sm font-semibold text-slate-100">{t.hud.title}</h2>
          <Badge tone="cyan">
            <Sparkles className="w-3 h-3" />
            <span>
              {t.hud.calibration} {hud.calibration_stage} ({hud.calibration_progress_pct.toFixed(0)}%)
            </span>
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="neutral" className="font-num">
            <Flame className="w-3.5 h-3.5 text-amber-400" />
            <span>
              {t.hud.streak}: {hud.current_discipline_streak}
            </span>
          </Badge>
          <Badge tone="neutral" className="font-num">
            <span>
              {formatEnumLabel(locale, "level_rank", hud.level_rank)} • {hud.total_xp} {t.hud.xp}
            </span>
          </Badge>
          <Badge tone={hud.is_hard_locked ? "crimson" : "emerald"}>
            {hud.is_hard_locked ? (
              <Lock className="w-3 h-3" />
            ) : (
              <ShieldCheck className="w-3 h-3" />
            )}
            <span>{hud.is_hard_locked ? t.hud.hardLockActive : t.hud.hardLockArmed}</span>
          </Badge>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <div className="flex justify-between text-xs mb-1.5">
            <span className="text-slate-400">{t.hud.dailyHp}</span>
            <span className="font-num text-slate-200">{hp.toFixed(1)}%</span>
          </div>
          <div className="h-2.5 rounded-full bg-slate-900 border border-[#1E293B] overflow-hidden">
            <motion.div
              className={`h-full rounded-full ${hpColor}`}
              initial={{ width: 0 }}
              animate={{ width: `${hp}%` }}
              transition={{ type: "spring", stiffness: 120, damping: 20 }}
            />
          </div>
        </div>

        <div>
          <div className="flex justify-between text-xs mb-1.5">
            <span className="text-slate-400">{t.hud.tiltMeter}</span>
            <span className="font-num text-slate-200">{tilt} / 100</span>
          </div>
          <div className="h-2.5 rounded-full bg-slate-900 border border-[#1E293B] overflow-hidden">
            <motion.div
              className={`h-full rounded-full ${tiltColor}`}
              initial={{ width: 0 }}
              animate={{ width: `${tilt}%` }}
              transition={{ type: "spring", stiffness: 120, damping: 20 }}
            />
          </div>
        </div>
      </div>
    </Card>
  );
}
