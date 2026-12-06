"use client";

import {
  Activity,
  AlertTriangle,
  CalendarDays,
  Clock,
  Flame,
  Loader2,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Unlock,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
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
  EconomicEventItem,
  RiskAccountStatus,
  RiskPropProfile,
} from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { formatDateTime } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export default function PropGuardPage() {
  const user = useAppStore((s) => s.user);
  const locale = useAppStore((s) => s.locale);
  const accounts = useAppStore((s) => s.accounts);
  const selectedAccountId = useAppStore((s) => s.selectedAccountId);
  const setSelectedAccountId = useAppStore((s) => s.setSelectedAccountId);
  const lastEventAt = useAppStore((s) => s.lastEventAt);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);
  const t = dictionary[locale];

  const activeAccountId = selectedAccountId || accounts[0]?.id || "";

  const [statusData, setStatusData] = useState<RiskAccountStatus | null>(null);
  const [profile, setProfile] = useState<RiskPropProfile | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [locking, setLocking] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [dailyLossLimit, setDailyLossLimit] = useState("5");
  const [maxTotalDd, setMaxTotalDd] = useState("10");
  const [maxRiskPerTrade, setMaxRiskPerTrade] = useState("1");
  const [propFirmName, setPropFirmName] = useState("");
  const [ddBasis, setDdBasis] = useState<"balance" | "equity" | "higher_of_both" | "trailing_eod">("higher_of_both");
  const [phaseTarget, setPhaseTarget] = useState("");
  const [consistencyRule, setConsistencyRule] = useState("");
  const [newsMins, setNewsMins] = useState("2");
  const [enforcementMode, setEnforcementMode] = useState<"SOFT_ALERT" | "HARD_LOCK">("SOFT_ALERT");
  const [cooldownDefault, setCooldownDefault] = useState("30");
  const [resetTz, setResetTz] = useState("UTC");
  const [allowedStartHour, setAllowedStartHour] = useState("");
  const [allowedEndHour, setAllowedEndHour] = useState("");
  const [calendarEvents, setCalendarEvents] = useState<EconomicEventItem[]>([]);

  const loadRisk = useCallback(async () => {
    if (!user || !activeAccountId) return;
    setLoading(true);
    try {
      const [stRes, profRes, calRes] = await Promise.all([
        apiClient.getRiskStatus(activeAccountId),
        apiClient.getRiskProfile(activeAccountId),
        apiClient.listCalendarEvents({}).catch(() => ({ data: { items: [] } })),
      ]);
      setStatusData(stRes.data);
      setCalendarEvents(calRes.data.items.slice(0, 8));
      const p = profRes.data;
      setProfile(p);
      setDailyLossLimit(String(p.daily_loss_limit_pct));
      setMaxTotalDd(String(p.max_total_dd_pct));
      setMaxRiskPerTrade(String(p.max_risk_per_trade_pct));
      setPropFirmName(p.prop_firm_name || "");
      setDdBasis(p.dd_calculation_basis);
      setPhaseTarget(p.phase_target_pct !== null ? String(p.phase_target_pct) : "");
      setConsistencyRule(p.consistency_rule_pct !== null ? String(p.consistency_rule_pct) : "");
      setNewsMins(String(p.news_restriction_mins));
      setEnforcementMode(p.enforcement_mode);
      setCooldownDefault(String(p.cooldown_minutes_default));
      setResetTz(p.reset_timezone || "UTC");
      const ah = p.allowed_trading_hours as Record<string, unknown> | null;
      setAllowedStartHour(ah && ah.start_hour !== undefined ? String(ah.start_hour) : "");
      setAllowedEndHour(ah && ah.end_hour !== undefined ? String(ah.end_hour) : "");
    } catch {
      // handled gracefully
    } finally {
      setLoading(false);
    }
  }, [user, activeAccountId]);

  useEffect(() => {
    if (!user) return;
    void loadRisk();
  }, [user, loadRisk, lastEventAt]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeAccountId) return;
    setSaving(true);
    setFeedback(null);
    try {
      const allowedHours =
        allowedStartHour !== "" && allowedEndHour !== ""
          ? { start_hour: Number(allowedStartHour), end_hour: Number(allowedEndHour) }
          : null;
      const res = await apiClient.putRiskProfile(activeAccountId, {
        daily_loss_limit_pct: Number(dailyLossLimit) || 5,
        daily_profit_target_pct: profile?.daily_profit_target_pct ?? null,
        weekly_loss_limit_pct: profile?.weekly_loss_limit_pct ?? null,
        monthly_loss_limit_pct: profile?.monthly_loss_limit_pct ?? null,
        max_total_dd_pct: Number(maxTotalDd) || 10,
        max_risk_per_trade_pct: Number(maxRiskPerTrade) || 1,
        prop_firm_name: propFirmName.trim() || null,
        dd_calculation_basis: ddBasis,
        reset_timezone: resetTz.trim() || "UTC",
        phase_target_pct: phaseTarget ? Number(phaseTarget) : null,
        consistency_rule_pct: consistencyRule ? Number(consistencyRule) : null,
        news_restriction_mins: Number(newsMins) || 0,
        enforcement_mode: enforcementMode,
        cooldown_minutes_default: Number(cooldownDefault) || 30,
        allowed_trading_hours: allowedHours,
      });
      setProfile(res.data);
      await loadRisk();
      setFeedback(locale === "fa" ? "تنظیمات مدیریت ریسک ذخیره شد." : "Risk & Capital Guard rules saved.");
    } catch (err) {
      setFeedback(
        err instanceof Error
          ? err.message
          : locale === "fa"
            ? "خطا در ذخیره قوانین مدیریت ریسک"
            : "Failed to save profile",
      );
    } finally {
      setSaving(false);
    }
  };

  const handleCooldown = async (mins: number) => {
    if (!activeAccountId) return;
    setLocking(true);
    setFeedback(null);
    try {
      await apiClient.activateCooldown(activeAccountId, mins, "MANUAL_WEB_COOLDOWN");
      await Promise.all([loadRisk(), refreshDashboard()]);
    } catch (err) {
      setFeedback(
        err instanceof Error
          ? err.message
          : locale === "fa"
            ? "خطا در فعال‌سازی قفل حساب"
            : "Failed to activate lock",
      );
    } finally {
      setLocking(false);
    }
  };

  const handleUnlock = async () => {
    if (!activeAccountId) return;
    setLocking(true);
    setFeedback(null);
    try {
      await apiClient.unlockAccount(activeAccountId);
      await Promise.all([loadRisk(), refreshDashboard()]);
    } catch (err) {
      setFeedback(
        err instanceof Error
          ? err.message
          : locale === "fa"
            ? "خطا در باز کردن قفل حساب"
            : "Failed to disable lock",
      );
    } finally {
      setLocking(false);
    }
  };

  const dailyRatio = statusData
    ? Math.min(100, (statusData.daily_dd_pct / Math.max(0.1, statusData.daily_loss_limit_pct)) * 100)
    : 0;
  const totalRatio = statusData
    ? Math.min(100, (statusData.total_dd_pct / Math.max(0.1, statusData.max_total_dd_pct)) * 100)
    : 0;
  const tilt = statusData?.tilt_meter_score ?? 0;

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-lg font-bold text-slate-100">{t.propGuard.title}</h1>
          <p className="text-xs text-slate-400 mt-0.5">{t.propGuard.subtitle}</p>
        </div>

        {accounts.length > 0 && (
          <StyledSelect
            ariaLabel={locale === "fa" ? "انتخاب حساب معاملاتی" : "Account selector"}
            size="sm"
            className="w-full sm:w-64"
            value={activeAccountId}
            onChange={(val) => setSelectedAccountId(val)}
            options={accounts.map((acc) => ({
              value: acc.id,
              label: `${acc.broker_name} #${acc.account_number}`,
              badge: acc.platform,
            }))}
          />
        )}
      </div>

      {!activeAccountId ? (
        <Card className="py-10 text-center text-sm text-slate-400">
          {locale === "fa"
            ? "ابتدا یک حساب معاملاتی در بخش تنظیمات ایجاد کنید."
            : "Create or connect a trading account in Settings first."}
        </Card>
      ) : loading && !statusData ? (
        <div className="py-12 flex justify-center">
          <Loader2 className="w-6 h-6 text-cyan-400 animate-spin" />
        </div>
      ) : (
        <div className="space-y-6">
          {/* Status & Emergency Lock Strip */}
          {statusData && (
            <Card className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={statusData.is_hard_locked ? "crimson" : "emerald"}>
                    {statusData.is_hard_locked ? <Lock className="w-3 h-3" /> : <ShieldCheck className="w-3 h-3" />}
                    <span>
                      {statusData.is_hard_locked ? t.hud.hardLockActive : t.hud.hardLockArmed}
                    </span>
                  </Badge>
                  <Badge tone="cyan">
                    {formatEnumLabel(locale, "dd_basis", statusData.dd_calculation_basis)}
                  </Badge>
                  <Badge tone={statusData.enforcement_mode === "HARD_LOCK" ? "amber" : "neutral"}>
                    {formatEnumLabel(locale, "enforcement_mode", statusData.enforcement_mode)}
                  </Badge>
                  {statusData.in_news_blackout && (
                    <Badge tone="crimson">
                      <AlertTriangle className="w-3 h-3" />
                      <span>
                        {statusData.next_high_news_title ||
                          (locale === "fa" ? "محدودیت خبر مهم فعال" : "High News Blackout Active")}
                      </span>
                    </Badge>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    isLoading={locking}
                    onClick={() => handleCooldown(30)}
                  >
                    <Lock className="w-3.5 h-3.5 text-amber-400" />
                    <span>{t.propGuard.cooldown30}</span>
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    isLoading={locking}
                    onClick={() => handleCooldown(60)}
                  >
                    <ShieldAlert className="w-3.5 h-3.5 text-red-400" />
                    <span>{t.propGuard.cooldown60}</span>
                  </Button>
                  {statusData.is_hard_locked && (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      isLoading={locking}
                      onClick={() => handleUnlock()}
                    >
                      <Unlock className="w-3.5 h-3.5 text-emerald-400" />
                      <span>{t.propGuard.unlockBtn}</span>
                    </Button>
                  )}
                </div>
              </div>

              {statusData.is_hard_locked && statusData.hard_lock_until && (
                <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-200 flex flex-wrap items-center justify-between gap-2">
                  <span>
                    {statusData.hard_lock_reason === "PROP_GUARD_90_PCT_DD_BREACH"
                      ? locale === "fa"
                        ? "قفل خودکار به دلیل رسیدن به ۹۰٪ سقف افت مجاز"
                        : "Auto hard-lock triggered at 90% DD limit"
                      : statusData.hard_lock_reason === "MANUAL_WEB_COOLDOWN"
                        ? locale === "fa"
                          ? "قفل استراحت دستی فعال شده از پنل"
                          : "Manual web cooldown active"
                        : statusData.hard_lock_reason ||
                          (locale === "fa" ? "قفل حفاظتی حساب فعال است" : "Account Hard-Lock Active")}
                  </span>
                  <span className="font-num">{formatDateTime(statusData.hard_lock_until, locale)}</span>
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">{t.propGuard.dailyDd}</span>
                    <span className="font-num text-slate-200">
                      {statusData.daily_dd_pct}% / {statusData.daily_loss_limit_pct}%
                    </span>
                  </div>
                  <div className="h-2.5 rounded-full bg-slate-900 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        dailyRatio >= 85 ? "bg-red-500" : dailyRatio >= 55 ? "bg-amber-500" : "bg-emerald-500"
                      }`}
                      style={{ width: `${dailyRatio}%` }}
                    />
                  </div>
                  <div className="text-[11px] font-num text-slate-400">
                    {locale === "fa" ? "جان ریسک روزانه" : "Daily Risk HP"}: {statusData.daily_hp_remaining_pct.toFixed(1)}%
                  </div>
                </div>

                <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">{t.propGuard.totalDd}</span>
                    <span className="font-num text-slate-200">
                      {statusData.total_dd_pct}% / {statusData.max_total_dd_pct}%
                    </span>
                  </div>
                  <div className="h-2.5 rounded-full bg-slate-900 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        totalRatio >= 85 ? "bg-red-500" : totalRatio >= 55 ? "bg-amber-500" : "bg-cyan-500"
                      }`}
                      style={{ width: `${totalRatio}%` }}
                    />
                  </div>
                  <div className="text-[11px] font-num text-slate-400">
                    {t.propGuard.phaseTarget}: {statusData.phase_progress_pct !== null ? `${statusData.phase_progress_pct}%` : "—"}
                  </div>
                </div>

                <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400 flex items-center gap-1">
                      <Flame className="w-3.5 h-3.5 text-amber-400" />
                      {t.propGuard.tiltScore}
                    </span>
                    <span className="font-num text-slate-200">{tilt}/100</span>
                  </div>
                  <div className="h-2.5 rounded-full bg-slate-900 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        tilt >= 65 ? "bg-red-500" : tilt >= 35 ? "bg-amber-500" : "bg-cyan-400"
                      }`}
                      style={{ width: `${tilt}%` }}
                    />
                  </div>
                  <div className="text-[11px] font-num text-slate-400">
                    {t.propGuard.consistency}:{" "}
                    {statusData.consistency_max_day_share_pct !== null
                      ? `${statusData.consistency_max_day_share_pct}%`
                      : "—"}
                    {!statusData.consistency_ok ? ` (${locale === "fa" ? "هشدار" : "Warn"})` : ""}
                  </div>
                </div>
              </div>

              {statusData.tilt_signals.length > 0 && (
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                    <Activity className="w-3.5 h-3.5 text-amber-400" />
                    <span>
                      {locale === "fa" ? "سیگنال‌های شناسایی‌شده فشار روانی (تیلت)" : "Detected Emotional Tilt Signals"}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {statusData.tilt_signals.map((sig, idx) => {
                      const codeTitleMap: Record<string, string> =
                        locale === "fa"
                          ? {
                              FAST_REENTRY_AFTER_LOSS: "ورود عجولانه پس از ضرر",
                              VOLUME_SPIKE_MARTINGALE: "افزایش ناگهانی حجم (مارتینگل)",
                              OUTSIDE_ALLOWED_HOURS: "معامله خارج از ساعت مجاز",
                              SL_WIDENED_TODAY: "عریض کردن حد ضرر امروز",
                              CONSECUTIVE_LOSSES: "ضررهای پیاپی",
                            }
                          : {
                              FAST_REENTRY_AFTER_LOSS: "Fast Re-Entry After Loss",
                              VOLUME_SPIKE_MARTINGALE: "Volume Spike / Martingale",
                              OUTSIDE_ALLOWED_HOURS: "Outside Allowed Hours",
                              SL_WIDENED_TODAY: "Widened Stop-Loss Today",
                              CONSECUTIVE_LOSSES: "Consecutive Losses",
                            };
                      const detailText =
                        locale === "fa"
                          ? sig.detail_fa || sig.detail
                          : sig.detail_en || sig.detail;
                      return (
                        <div
                          key={idx}
                          className="rounded-xl border border-amber-500/30 bg-amber-500/5 px-3 py-2 text-xs flex items-center justify-between gap-2"
                        >
                          <div className="min-w-0">
                            <div className="font-semibold text-amber-200">
                              {codeTitleMap[sig.code] || sig.code}
                            </div>
                            <div className="text-slate-400 text-[11px] truncate">{detailText}</div>
                          </div>
                          <Badge tone={sig.severity === "HIGH" ? "crimson" : "amber"} className="font-num shrink-0">
                            +{sig.points}
                          </Badge>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </Card>
          )}

          {/* Prop Guard Rule Editor */}
          <Card title={t.propGuard.profileTitle} className="overflow-visible">
            <ActionForm onSubmit={handleSaveProfile} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "نام شرکت پراپ / نوع حساب" : "Prop Firm / Account Name"}
                  </label>
                  <Input
                    value={propFirmName}
                    onChange={(e) => setPropFirmName(e.target.value)}
                    placeholder={locale === "fa" ? "مثلاً FTMO / حساب شخصی" : "FTMO / FundingPips / Personal"}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "مبنای محاسبه افت سرمایه" : "DD Calculation Basis"}
                  </label>
                  <StyledSelect
                    ariaLabel={locale === "fa" ? "مبنای محاسبه افت سرمایه" : "DD Calculation Basis"}
                    value={ddBasis}
                    onChange={(val) =>
                      setDdBasis(val as "balance" | "equity" | "higher_of_both" | "trailing_eod")
                    }
                    options={["higher_of_both", "balance", "equity", "trailing_eod"].map((code) => ({
                      value: code,
                      label: formatEnumLabel(locale, "dd_basis", code),
                    }))}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "حالت واکنش حفاظتی" : "Enforcement Mode"}
                  </label>
                  <SegmentedControl
                    layoutId="prop-enforcement"
                    columns={2}
                    value={enforcementMode}
                    onChange={(val) => setEnforcementMode(val as "SOFT_ALERT" | "HARD_LOCK")}
                    options={[
                      {
                        value: "SOFT_ALERT",
                        label: formatEnumLabel(locale, "enforcement_mode", "SOFT_ALERT"),
                        tone: "cyan",
                      },
                      {
                        value: "HARD_LOCK",
                        label: formatEnumLabel(locale, "enforcement_mode", "HARD_LOCK"),
                        tone: "crimson",
                      },
                    ]}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "مدت قفل استراحت پیش‌فرض (دقیقه)" : "Default Cooldown (mins)"}
                  </label>
                  <Input
                    type="number"
                    min={5}
                    max={1440}
                    value={cooldownDefault}
                    onChange={(e) => setCooldownDefault(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "سقف افت روزانه (٪)" : "Daily DD (%)"}
                  </label>
                  <Input
                    type="number"
                    step="0.1"
                    value={dailyLossLimit}
                    onChange={(e) => setDailyLossLimit(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "سقف کل افت مجاز (٪)" : "Max Total DD (%)"}
                  </label>
                  <Input
                    type="number"
                    step="0.1"
                    value={maxTotalDd}
                    onChange={(e) => setMaxTotalDd(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "حداکثر ریسک هر معامله (٪)" : "Max Risk / Trade (%)"}
                  </label>
                  <Input
                    type="number"
                    step="0.1"
                    value={maxRiskPerTrade}
                    onChange={(e) => setMaxRiskPerTrade(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "هدف مرحله چالش (٪)" : "Phase Target (%)"}
                  </label>
                  <Input
                    type="number"
                    step="0.1"
                    value={phaseTarget}
                    onChange={(e) => setPhaseTarget(e.target.value)}
                    placeholder="8.0"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "قانون یکنواختی سود (٪)" : "Consistency (%)"}
                  </label>
                  <Input
                    type="number"
                    step="1"
                    value={consistencyRule}
                    onChange={(e) => setConsistencyRule(e.target.value)}
                    placeholder="40"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "پنجره ممنوعیت خبر (دقیقه)" : "News Blackout (m)"}
                  </label>
                  <Input
                    type="number"
                    min={0}
                    max={120}
                    value={newsMins}
                    onChange={(e) => setNewsMins(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "منطقه زمانی ریست روزانه" : "Reset Timezone"}
                  </label>
                  <Input
                    value={resetTz}
                    onChange={(e) => setResetTz(e.target.value)}
                    placeholder="UTC / Europe/Prague"
                    dir="ltr"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "ساعت شروع مجاز معامله (UTC)" : "Allowed Start Hour (UTC)"}
                  </label>
                  <Input
                    type="number"
                    min={0}
                    max={23}
                    value={allowedStartHour}
                    onChange={(e) => setAllowedStartHour(e.target.value)}
                    placeholder="7"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">
                    {locale === "fa" ? "ساعت پایان مجاز معامله (UTC)" : "Allowed End Hour (UTC)"}
                  </label>
                  <Input
                    type="number"
                    min={0}
                    max={23}
                    value={allowedEndHour}
                    onChange={(e) => setAllowedEndHour(e.target.value)}
                    placeholder="20"
                  />
                </div>
              </div>

              {feedback && (
                <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-xs text-cyan-200">
                  {feedback}
                </div>
              )}

              <Button type="button" variant="outline" onClick={async () => { await loadRisk(); cancelledFeedback(); }}>{locale === "fa" ? "لغو تغییرات" : "Cancel changes"}</Button>
              <Button type="submit" isLoading={saving} className="w-full sm:w-auto">
                {saving ? (locale === "fa" ? "در حال ذخیره..." : "Saving...") : t.propGuard.saveProfile}
              </Button>
            </ActionForm>
          </Card>

          {/* News Blackout Timer & Economic Calendar */}
          {statusData && (
            <Card title={t.propGuard.newsWindow} className="space-y-4">
              <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3.5 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 min-w-0">
                  <Clock className={`w-4 h-4 shrink-0 ${statusData.in_news_blackout ? "text-red-400" : "text-cyan-400"}`} />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-100 truncate">
                      {statusData.next_high_news_title || (locale === "fa" ? "خبر مهم پیش‌رو ثبت نشده" : "No upcoming HIGH news in 6h")}
                    </div>
                    <div className="text-[11px] font-num text-slate-400">
                      {statusData.next_high_news_mins !== null
                        ? locale === "fa"
                          ? `زمان باقی‌مانده: ${statusData.next_high_news_mins} دقیقه (±${newsMins} دقیقه محدودیت)`
                          : `Countdown: ${statusData.next_high_news_mins} min (±${newsMins}m restriction)`
                        : locale === "fa"
                          ? `بازه احتیاط خبر: ±${newsMins} دقیقه`
                          : `Blackout window: ±${newsMins}m`}
                    </div>
                  </div>
                </div>
                <Badge tone={statusData.in_news_blackout ? "crimson" : "emerald"}>
                  {statusData.in_news_blackout
                    ? locale === "fa"
                      ? "محدودیت خبر فعال"
                      : "Blackout Active"
                    : locale === "fa"
                      ? "وضعیت آزاد و ایمن"
                      : "Clear"}
                </Badge>
              </div>

              {calendarEvents.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  {calendarEvents.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-xl border border-[#1E293B] bg-[#090D16]/60 px-3 py-2 flex items-center justify-between gap-2 text-xs"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <CalendarDays className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        <Badge tone={ev.impact === "HIGH" ? "crimson" : "amber"}>{ev.currency}</Badge>
                        <span className="truncate text-slate-200">{ev.title}</span>
                      </div>
                      <span className="font-num text-[11px] text-slate-400 shrink-0">
                        {formatDateTime(ev.event_time, locale)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}
        </div>
      )}
    </AppShell>
  );
}
