"use client";

import {
  Activity,
  Ban,
  CheckCircle2,
  CreditCard,
  Download,
  History,
  Layers,
  Loader2,
  Megaphone,
  Pencil,
  Plus,
  Search,
  Send,
  ShieldCheck,
  Trash2,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { EChartsBox } from "@/components/quant/EChartsBox";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { cancelledFeedback, toast } from "@/stores/toastStore";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { StyledSelect } from "@/components/ui/StyledSelect";
import {
  AdminAuditLogItem,
  AdminBroadcastItem,
  AdminOverviewResponse,
  AdminUserItem,
  apiClient,
  SubscriptionPlanItem,
} from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { cn, formatDateTime } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

type AdminTab = "overview" | "users" | "plans" | "broadcasts" | "audit";

export default function AdminPanelPage() {
  const locale = useAppStore((s) => s.locale);
  const user = useAppStore((s) => s.user);
  const t = dictionary[locale];
  const isFa = locale === "fa";

  const [tab, setTab] = useState<AdminTab>("overview");
  const [loading, setLoading] = useState(true);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  // Overview
  const [overview, setOverview] = useState<AdminOverviewResponse | null>(null);

  // Users
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [userSearch, setUserSearch] = useState("");
  const [planFilter, setPlanFilter] = useState("ALL");
  const [activeFilter, setActiveFilter] = useState("ALL");
  const [assignModalUser, setAssignModalUser] = useState<AdminUserItem | null>(null);
  const [assignPlanCode, setAssignPlanCode] = useState("PRO");
  const [assignExpiresDays, setAssignExpiresDays] = useState("30");
  const [assignResetQuota, setAssignResetQuota] = useState(true);
  const [editModalUser, setEditModalUser] = useState<AdminUserItem | null>(null);
  const [editFullName, setEditFullName] = useState("");
  const [editLocale, setEditLocale] = useState<"fa" | "en">("fa");
  const [editTimezone, setEditTimezone] = useState("UTC");
  const [editRole, setEditRole] = useState<"trader" | "admin">("trader");

  // Plans
  const [plans, setPlans] = useState<SubscriptionPlanItem[]>([]);
  const [editingPlan, setEditingPlan] = useState<SubscriptionPlanItem | null>(null);
  const [newPlanCode, setNewPlanCode] = useState("");
  const [newPlanNameFa, setNewPlanNameFa] = useState("");
  const [newPlanNameEn, setNewPlanNameEn] = useState("");
  const [newPlanAiLimit, setNewPlanAiLimit] = useState("100");
  const [newPlanAcctLimit, setNewPlanAcctLimit] = useState("3");
  const [newPlanPriceUsd, setNewPlanPriceUsd] = useState("19");

  // Broadcasts
  const [broadcasts, setBroadcasts] = useState<AdminBroadcastItem[]>([]);
  const [bcAudience, setBcAudience] = useState<"ALL" | "PLAN" | "USER" | "ACTIVE_ONLY" | "EA_CONNECTED">("ALL");
  const [bcTargetUserId, setBcTargetUserId] = useState("");
  const [bcTargetPlanCode, setBcTargetPlanCode] = useState("PRO");
  const [bcMediaType, setBcMediaType] = useState<"TEXT" | "PHOTO" | "VIDEO" | "VOICE" | "DOCUMENT">("TEXT");
  const [bcTitle, setBcTitle] = useState("");
  const [bcBody, setBcBody] = useState("");
  const [bcChannels, setBcChannels] = useState<string[]>(["IN_APP", "TELEGRAM"]);
  const [bcFile, setBcFile] = useState<File | null>(null);
  const [bcSending, setBcSending] = useState(false);

  // Audit
  const [auditLogs, setAuditLogs] = useState<AdminAuditLogItem[]>([]);

  const loadAll = useCallback(async () => {
    if (!user || user.role !== "admin") return;
    setLoading(true);
    try {
      const [ovRes, usersRes, plansRes, bcRes, auditRes] = await Promise.all([
        apiClient.getAdminOverview(),
        apiClient.listAdminUsers({
          q: userSearch || undefined,
          plan_code: planFilter !== "ALL" ? planFilter : undefined,
          is_active: activeFilter === "ACTIVE" ? "true" : activeFilter === "BLOCKED" ? "false" : undefined,
          page: 1,
          page_size: 50,
        }),
        apiClient.listAdminPlans(),
        apiClient.listAdminBroadcasts(1),
        apiClient.listAdminAuditLogs(1),
      ]);
      setOverview(ovRes.data);
      setUsers(usersRes.data.items);
      setPlans(plansRes.data.items);
      setBroadcasts(bcRes.data.items);
      setAuditLogs(auditRes.data.items);
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Failed loading admin data");
    } finally {
      setLoading(false);
    }
  }, [user, userSearch, planFilter, activeFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const aiChartOption = useMemo<Record<string, unknown>>(() => {
    const days = overview?.daily_ai_usage || [];
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 36, right: 16, top: 24, bottom: 28 },
      xAxis: {
        type: "category",
        data: days.map((d) => d.date.slice(5)),
        axisLabel: { color: "#94A3B8", fontSize: 10 },
      },
      yAxis: {
        type: "value",
        splitLine: { lineStyle: { color: "rgba(30,41,59,0.7)" } },
        axisLabel: { color: "#94A3B8", fontSize: 10 },
      },
      series: [
        {
          name: isFa ? "تعداد درخواست" : "AI Calls",
          type: "bar",
          data: days.map((d) => d.ai_calls),
          itemStyle: { color: "#10B981", borderRadius: [6, 6, 0, 0] },
        },
      ],
    };
  }, [overview, isFa]);

  if (!user) return null;

  if (user.role !== "admin") {
    return (
      <AppShell>
        <Card className="p-8 text-center space-y-4 border-red-500/30">
          <ShieldCheck className="w-10 h-10 text-red-400 mx-auto" />
          <h1 className="text-lg font-bold text-slate-100">
            {isFa ? "دسترسی محدود به مدیر کل سیستم" : "Administrator Access Required"}
          </h1>
          <p className="text-xs text-slate-400">
            {isFa
              ? "حساب شما سطح دسترسی مدیریتی ندارد."
              : "Your current account does not carry administrator privileges."}
          </p>
          <Link href="/">
            <Button variant="outline">{t.nav.commandCenter}</Button>
          </Link>
        </Card>
      </AppShell>
    );
  }

  const handleExportCsv = async (kind: "users" | "trades") => {
    const blob = await apiClient.downloadAdminExportCsv(kind);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `edgepulse_${kind}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleToggleBlock = async (u: AdminUserItem) => {
    setStatusNotice(null);
    try {
      if (u.is_active) {
        const reason =
          window.prompt(isFa ? "دلیل مسدودسازی (اختیاری):" : "Block reason (optional):") || undefined;
        await apiClient.blockAdminUser(u.id, reason);
        setStatusNotice(isFa ? `کاربر ${u.username} مسدود شد.` : `User ${u.username} blocked.`);
      } else {
        await apiClient.unblockAdminUser(u.id);
        setStatusNotice(isFa ? `مسدودی کاربر ${u.username} رفع شد.` : `User ${u.username} unblocked.`);
      }
      await loadAll();
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Action failed");
    }
  };

  const handleAssignSubscription = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignModalUser) return;
    setStatusNotice(null);
    try {
      await apiClient.assignAdminUserSubscription(assignModalUser.id, {
        plan_code: assignPlanCode,
        expires_days: assignExpiresDays ? Number(assignExpiresDays) : null,
        reset_quota: assignResetQuota,
      });
      setStatusNotice(
        isFa
          ? `بسته ${assignPlanCode} برای ${assignModalUser.username} فعال شد.`
          : `Assigned plan ${assignPlanCode} to ${assignModalUser.username}.`,
      );
      setAssignModalUser(null);
      await loadAll();
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Failed assigning plan");
    }
  };

  const handleDeleteUser = async (u: AdminUserItem) => {
    const ok = window.confirm(
      isFa ? `آیا از حذف دائمی ${u.username} مطمئن هستید؟` : `Permanently delete user ${u.username}?`,
    );
    if (!ok) return;
    try {
      await apiClient.deleteAdminUser(u.id);
      setStatusNotice(isFa ? `کاربر ${u.username} حذف شد.` : `Deleted ${u.username}.`);
      await loadAll();
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const handleCreatePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPlanCode.trim() || !newPlanNameEn.trim()) return;
    try {
      await apiClient.createAdminPlan({
        code: newPlanCode.trim().toUpperCase(),
        name_fa: newPlanNameFa.trim() || newPlanNameEn.trim(),
        name_en: newPlanNameEn.trim(),
        monthly_ai_requests: Number(newPlanAiLimit) || 30,
        max_trading_accounts: Number(newPlanAcctLimit) || 1,
        price_usd: Number(newPlanPriceUsd) || 0,
        is_active: true,
      });
      setNewPlanCode("");
      setNewPlanNameFa("");
      setNewPlanNameEn("");
      setStatusNotice(isFa ? "بسته جدید ایجاد شد." : "New subscription plan created.");
      await loadAll();
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Plan creation failed");
    }
  };

  const handleSaveUserEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editModalUser) return;
    setStatusNotice(null);
    try {
      await apiClient.patchAdminUser(editModalUser.id, {
        full_name: editFullName.trim() || null,
        locale: editLocale,
        timezone: editTimezone.trim() || "UTC",
        role: editModalUser.id === user.id ? undefined : editRole,
      });
      setStatusNotice(isFa ? `مشخصات ${editModalUser.username} به‌روزرسانی شد.` : `Updated user ${editModalUser.username}.`);
      setEditModalUser(null);
      await loadAll();
    } catch (err) {
      setStatusNotice(
        err instanceof Error ? err.message : isFa ? "خطا در ویرایش کاربر" : "Failed editing user",
      );
    }
  };

  const handleSavePlanEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingPlan) return;
    try {
      await apiClient.updateAdminPlan(editingPlan.id, {
        name_fa: editingPlan.name_fa,
        name_en: editingPlan.name_en,
        monthly_ai_requests: editingPlan.monthly_ai_requests,
        max_trading_accounts: editingPlan.max_trading_accounts,
        price_usd: editingPlan.price_usd,
        is_active: editingPlan.is_active,
      });
      setEditingPlan(null);
      setStatusNotice(isFa ? "تغییرات بسته ذخیره شد." : "Plan updated.");
      await loadAll();
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Plan update failed");
    }
  };

  const handleSendBroadcast = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bcTitle.trim() || !bcBody.trim()) return;
    setBcSending(true);
    setStatusNotice(null);
    try {
      if (bcFile || bcMediaType !== "TEXT") {
        const fd = new FormData();
        fd.append("audience_type", bcAudience);
        if (bcAudience === "USER" && bcTargetUserId) fd.append("target_user_id", bcTargetUserId);
        if (bcAudience === "PLAN" && bcTargetPlanCode) fd.append("target_plan_code", bcTargetPlanCode);
        fd.append("media_type", bcMediaType);
        fd.append("title", bcTitle.trim());
        fd.append("body_text", bcBody.trim());
        fd.append("channels", JSON.stringify(bcChannels));
        if (bcFile) fd.append("file", bcFile);
        await apiClient.sendAdminBroadcastMultipart(fd);
      } else {
        await apiClient.sendAdminBroadcastJson({
          audience_type: bcAudience,
          target_user_id: bcAudience === "USER" ? bcTargetUserId || null : null,
          target_plan_code: bcAudience === "PLAN" ? bcTargetPlanCode || null : null,
          media_type: "TEXT",
          title: bcTitle.trim(),
          body_text: bcBody.trim(),
          channels: bcChannels,
        });
      }
      setBcTitle("");
      setBcBody("");
      setBcFile(null);
      setStatusNotice(isFa ? "پیام همگانی با موفقیت ارسال شد." : "Broadcast dispatched successfully.");
      await loadAll();
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Broadcast failed");
    } finally {
      setBcSending(false);
    }
  };

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">{t.admin.title}</h1>
          <p className="text-xs text-slate-400 mt-1">{t.admin.subtitle}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => handleExportCsv("users")}>
            <Download className="w-3.5 h-3.5" />
            <span>{t.admin.exportUsers}</span>
          </Button>
          <Button size="sm" variant="outline" onClick={() => handleExportCsv("trades")}>
            <Download className="w-3.5 h-3.5" />
            <span>{t.admin.exportTrades}</span>
          </Button>
        </div>
      </div>

      {/* Responsive 2-Column Visual Card Tabs (Zero Horizontal Scroll on Mobile) */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
        {(
          [
            {
              id: "overview",
              label: t.admin.tabs.overview,
              icon: Activity,
              tone: "border-emerald-500/50 bg-gradient-to-br from-emerald-500/20 via-emerald-500/10 to-slate-900/90 text-emerald-100 shadow-lg shadow-emerald-500/15",
              iconBg: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
            },
            {
              id: "users",
              label: t.admin.tabs.users,
              icon: Users,
              tone: "border-cyan-500/50 bg-gradient-to-br from-cyan-500/20 via-cyan-500/10 to-slate-900/90 text-cyan-100 shadow-lg shadow-cyan-500/15",
              iconBg: "bg-cyan-500/20 text-cyan-300 border-cyan-500/40",
            },
            {
              id: "plans",
              label: t.admin.tabs.plans,
              icon: CreditCard,
              tone: "border-amber-500/50 bg-gradient-to-br from-amber-500/20 via-amber-500/10 to-slate-900/90 text-amber-100 shadow-lg shadow-amber-500/15",
              iconBg: "bg-amber-500/20 text-amber-300 border-amber-500/40",
            },
            {
              id: "broadcasts",
              label: t.admin.tabs.broadcasts,
              icon: Megaphone,
              tone: "border-violet-500/50 bg-gradient-to-br from-violet-500/20 via-violet-500/10 to-slate-900/90 text-violet-100 shadow-lg shadow-violet-500/15",
              iconBg: "bg-violet-500/20 text-violet-300 border-violet-500/40",
            },
            {
              id: "audit",
              label: t.admin.tabs.audit,
              icon: History,
              tone: "border-rose-500/50 bg-gradient-to-br from-rose-500/20 via-rose-500/10 to-slate-900/90 text-rose-100 shadow-lg shadow-rose-500/15",
              iconBg: "bg-rose-500/20 text-rose-300 border-rose-500/40",
            },
          ] as const
        ).map((tb, idx) => {
          const Icon = tb.icon;
          const active = tab === tb.id;
          return (
            <button
              key={tb.id}
              type="button"
              onClick={() => setTab(tb.id)}
              className={cn(
                "rounded-2xl p-3 text-start border transition-all duration-200 cursor-pointer flex items-center gap-2.5 min-w-0 hover:scale-[1.01] active:scale-[0.98]",
                idx === 4 ? "col-span-2 sm:col-span-1" : "",
                active
                  ? tb.tone
                  : "border-[#1E293B] bg-[#0B101C]/85 text-slate-400 hover:text-slate-200 hover:border-slate-700",
              )}
            >
              <span
                className={cn(
                  "w-8 h-8 rounded-xl border flex items-center justify-center shrink-0",
                  active ? tb.iconBg : "bg-slate-900/80 border-slate-800 text-slate-400",
                )}
              >
                <Icon className="w-4 h-4" />
              </span>
              <span className="text-xs font-semibold leading-snug line-clamp-2">{tb.label}</span>
            </button>
          );
        })}
      </div>

      {statusNotice && (
        <div className="rounded-xl bg-cyan-500/15 border border-cyan-500/35 px-4 py-2.5 text-xs text-cyan-200">
          {statusNotice}
        </div>
      )}

      {loading && !overview ? (
        <Card className="p-8 flex items-center justify-center gap-2 text-xs text-slate-400">
          <Loader2 className="w-4 h-4 animate-spin text-cyan-400" />
          <span>{isFa ? "در حال بارگذاری..." : "Loading..."}</span>
        </Card>
      ) : null}

      {tab === "overview" && overview && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[
              { label: isFa ? "کل کاربران" : "Total Users", val: overview.total_users, tone: "text-slate-100" },
              { label: isFa ? "حساب‌های متصل زنده" : "Online MT Accounts", val: `${overview.connected_accounts_now}/${overview.total_accounts}`, tone: "text-emerald-400" },
              { label: isFa ? "معاملات زنده / سوابق" : "Live / History Trades", val: `${overview.live_trades_count}/${overview.history_trades_count}`, tone: "text-cyan-400" },
              { label: isFa ? "درخواست‌های AI (۳۰ روز)" : "AI Calls (30d)", val: overview.ai_calls_30d, tone: "text-violet-400" },
            ].map((k) => (
              <Card key={k.label} className="p-4 space-y-1">
                <div className="text-[11px] text-slate-400">{k.label}</div>
                <div className={`text-xl font-bold font-num ${k.tone}`}>{k.val}</div>
              </Card>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card
              title={isFa ? "روند مصرف روزانه دستیار هوشمند (۱۴ روز)" : "14-Day AI Usage Trend"}
              className="lg:col-span-2"
            >
              <EChartsBox option={aiChartOption} height={240} />
            </Card>
            <Card title={isFa ? "توزیع بسته‌های اشتراک" : "Subscription Distribution"} className="space-y-3">
              {overview.plan_breakdown.map((pb) => (
                <div
                  key={pb.plan_code}
                  className="flex items-center justify-between rounded-xl bg-slate-900/70 border border-[#1E293B] px-3 py-2 text-xs"
                >
                  <span className="font-semibold text-slate-200">{pb.plan_code}</span>
                  <Badge tone="cyan" className="font-num">{pb.users_count}</Badge>
                </div>
              ))}
              <div className="pt-2 border-t border-[#1E293B] flex items-center justify-between text-xs text-slate-400">
                <span>{isFa ? "کاربران مسدود:" : "Blocked users:"}</span>
                <span className="font-num text-red-400 font-semibold">{overview.blocked_users}</span>
              </div>
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>{isFa ? "توکن مصرفی ۳۰ روز:" : "30d AI tokens:"}</span>
                <span className="font-num text-slate-200">{overview.tokens_used_30d.toLocaleString()}</span>
              </div>
            </Card>
          </div>
        </div>
      )}

      {tab === "users" && (
        <div className="space-y-4">
          <Card className="p-3 sm:p-4 overflow-visible">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute top-3 start-3" />
                <Input
                  value={userSearch}
                  onChange={(e) => setUserSearch(e.target.value)}
                  placeholder={t.admin.searchPlaceholder}
                  className="ps-9"
                />
              </div>
              <StyledSelect
                ariaLabel={isFa ? "فیلتر بسته اشتراک" : "Plan filter"}
                value={planFilter}
                onChange={(val) => setPlanFilter(val)}
                options={[
                  { value: "ALL", label: isFa ? "همه بسته‌ها" : "All Plans" },
                  ...plans.map((p) => ({
                    value: p.code,
                    label: isFa ? p.name_fa : p.name_en,
                    badge: p.code,
                  })),
                ]}
              />
              <StyledSelect
                ariaLabel={isFa ? "فیلتر وضعیت کاربر" : "User status filter"}
                value={activeFilter}
                onChange={(val) => setActiveFilter(val)}
                options={[
                  { value: "ALL", label: isFa ? "همه وضعیت‌ها" : "All Statuses" },
                  { value: "ACTIVE", label: isFa ? "فقط فعال" : "Active Only" },
                  { value: "BLOCKED", label: isFa ? "فقط مسدود" : "Blocked Only" },
                ]}
              />
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-3">
            {users.map((u) => (
              <Card key={u.id} className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-sm text-slate-100">{u.username}</span>
                    <Badge tone={u.role === "admin" ? "cyan" : "neutral"}>
                      {u.role === "admin" ? (isFa ? "مدیر" : "Admin") : isFa ? "معامله‌گر" : "Trader"}
                    </Badge>
                    <Badge tone={u.is_active ? "emerald" : "crimson"}>
                      {u.is_active ? (isFa ? "فعال" : "Active") : (isFa ? "مسدود" : "Blocked")}
                    </Badge>
                    <Badge tone="amber" className="font-num">
                      {u.plan_code} ({u.ai_requests_used_this_month}/{u.monthly_ai_requests})
                    </Badge>
                  </div>
                  <div className="text-[11px] font-num text-slate-400 flex flex-wrap gap-3">
                    <span>{u.phone_number}</span>
                    {u.telegram_id && <span>{isFa ? "تلگرام:" : "TG:"} {u.telegram_id}</span>}
                    <span>{isFa ? `حساب: ${u.accounts_count}` : `Accts: ${u.accounts_count}`}</span>
                    <span>{isFa ? `معامله: ${u.trades_count}` : `Trades: ${u.trades_count}`}</span>
                  </div>
                  {u.blocked_reason && (
                    <div className="text-[11px] text-red-400">{u.blocked_reason}</div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setEditModalUser(u);
                      setEditFullName(u.full_name || "");
                      setEditLocale((u.locale === "en" ? "en" : "fa"));
                      setEditTimezone("UTC");
                      setEditRole(u.role === "admin" ? "admin" : "trader");
                    }}
                  >
                    <Pencil className="w-3.5 h-3.5" />
                    <span>{isFa ? "ویرایش" : "Edit"}</span>
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setAssignModalUser(u);
                      setAssignPlanCode(u.plan_code);
                    }}
                  >
                    <Layers className="w-3.5 h-3.5" />
                    <span>{t.admin.assignPlan}</span>
                  </Button>
                  <Button
                    size="sm"
                    variant={u.is_active ? "danger" : "primary"}
                    disabled={u.id === user.id}
                    onClick={() => handleToggleBlock(u)}
                  >
                    {u.is_active ? <Ban className="w-3.5 h-3.5" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                    <span>{u.is_active ? t.admin.blockUser : t.admin.unblockUser}</span>
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={u.id === user.id}
                    onClick={() => handleDeleteUser(u)}
                    className="text-red-400 hover:bg-red-500/15"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                </div>
              </Card>
            ))}
          </div>

          {editModalUser && (
            <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
              <ActionForm
                onSubmit={handleSaveUserEdit}
                className="w-full max-w-md glass-card rounded-2xl p-5 space-y-4 border border-cyan-500/30"
              >
                <h3 className="text-sm font-bold text-slate-100">
                  {isFa ? "ویرایش اطلاعات کاربر" : "Edit User"} — {editModalUser.username}
                </h3>
                <div className="space-y-3 text-xs">
                  <div>
                    <label className="block text-slate-400 mb-1.5">{isFa ? "نام و نام خانوادگی" : "Full Name"}</label>
                    <Input value={editFullName} onChange={(e) => setEditFullName(e.target.value)} />
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-slate-400 mb-1.5">{isFa ? "زبان" : "Locale"}</label>
                      <SegmentedControl
                        layoutId="admin-edit-locale"
                        columns={2}
                        value={editLocale}
                        onChange={(val) => setEditLocale(val as "fa" | "en")}
                        options={[
                          { value: "fa", label: "فارسی", tone: "emerald" },
                          { value: "en", label: "English", tone: "cyan" },
                        ]}
                      />
                    </div>
                    <div>
                      <label className="block text-slate-400 mb-1.5">{isFa ? "نقش" : "Role"}</label>
                      <SegmentedControl
                        layoutId="admin-edit-role"
                        columns={2}
                        value={editRole}
                        onChange={(val) => setEditRole(val as "trader" | "admin")}
                        options={[
                          { value: "trader", label: isFa ? "معامله‌گر" : "Trader", tone: "cyan" },
                          { value: "admin", label: isFa ? "مدیر" : "Admin", tone: "amber" },
                        ]}
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-slate-400 mb-1.5">{isFa ? "منطقه زمانی" : "Timezone"}</label>
                    <Input value={editTimezone} onChange={(e) => setEditTimezone(e.target.value)} dir="ltr" />
                  </div>
                </div>
                <div className="flex justify-end gap-2">
                  <Button type="button" variant="ghost" onClick={() => { setEditModalUser(null); cancelledFeedback(); }}>
                    {isFa ? "انصراف" : "Cancel"}
                  </Button>
                  <Button type="submit">{isFa ? "ذخیره تغییرات" : "Save Changes"}</Button>
                </div>
              </ActionForm>
            </div>
          )}

          {assignModalUser && (
            <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
              <ActionForm
                onSubmit={handleAssignSubscription}
                className="w-full max-w-md glass-card rounded-2xl p-5 space-y-4 border border-cyan-500/30"
              >
                <h3 className="text-sm font-bold text-slate-100">
                  {t.admin.assignPlan} — {assignModalUser.username}
                </h3>
                <div className="space-y-3 text-xs">
                  <div>
                    <label className="block text-slate-400 mb-1.5">{isFa ? "انتخاب بسته" : "Select Plan"}</label>
                    <StyledSelect
                      ariaLabel={isFa ? "انتخاب بسته" : "Select Plan"}
                      value={assignPlanCode}
                      onChange={(val) => setAssignPlanCode(val)}
                      options={plans.map((p) => ({
                        value: p.code,
                        label: isFa ? p.name_fa : p.name_en,
                        badge: `${p.code} • ${p.monthly_ai_requests} AI`,
                      }))}
                    />
                  </div>
                  <div>
                    <label className="block text-slate-400 mb-1">{isFa ? "مدت اعتبار (روز)" : "Duration (days)"}</label>
                    <Input
                      type="number"
                      min={1}
                      value={assignExpiresDays}
                      onChange={(e) => setAssignExpiresDays(e.target.value)}
                    />
                  </div>
                  <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={assignResetQuota}
                      onChange={(e) => setAssignResetQuota(e.target.checked)}
                    />
                    <span>{isFa ? "صفر کردن مصرف سهمیه این ماه" : "Reset monthly AI usage counter"}</span>
                  </label>
                </div>
                <div className="flex justify-end gap-2">
                  <Button type="button" variant="ghost" onClick={() => { setAssignModalUser(null); cancelledFeedback(); }}>
                    {isFa ? "انصراف" : "Cancel"}
                  </Button>
                  <Button type="submit">{t.admin.assignPlan}</Button>
                </div>
              </ActionForm>
            </div>
          )}
        </div>
      )}

      {tab === "plans" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {plans.map((p) => (
              <Card key={p.id} className="p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-bold text-sm text-slate-100">{isFa ? p.name_fa : p.name_en}</div>
                    <div className="text-[11px] font-num text-cyan-400">{p.code}</div>
                  </div>
                  <Badge tone={p.is_active ? "emerald" : "neutral"}>
                    {p.is_active ? (isFa ? "فعال" : "Active") : (isFa ? "غیرفعال" : "Inactive")}
                  </Badge>
                </div>
                <div className="text-xs space-y-1 text-slate-300 font-num">
                  <div>{isFa ? `سهمیه ماهانه AI: ${p.monthly_ai_requests}` : `Monthly AI Quota: ${p.monthly_ai_requests}`}</div>
                  <div>{isFa ? `حداکثر حساب متصل: ${p.max_trading_accounts}` : `Max Accounts: ${p.max_trading_accounts}`}</div>
                  <div>${p.price_usd}</div>
                </div>
                <Button size="sm" variant="outline" onClick={() => setEditingPlan(p)}>
                  {isFa ? "ویرایش سهمیه و قیمت" : "Edit Quota & Price"}
                </Button>
              </Card>
            ))}
          </div>

          {editingPlan && (
            <Card title={`${editingPlan.code}`} className="space-y-3 border-cyan-500/35">
              <ActionForm onSubmit={handleSavePlanEdit} className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
                <div>
                  <label className="block text-slate-400 mb-1">{isFa ? "نام فارسی" : "Name FA"}</label>
                  <Input
                    value={editingPlan.name_fa}
                    onChange={(e) => setEditingPlan({ ...editingPlan, name_fa: e.target.value })}
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">{isFa ? "سهمیه AI" : "Monthly AI"}</label>
                  <Input
                    type="number"
                    value={editingPlan.monthly_ai_requests}
                    onChange={(e) =>
                      setEditingPlan({ ...editingPlan, monthly_ai_requests: Number(e.target.value) })
                    }
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">{isFa ? "سقف حساب" : "Max Accounts"}</label>
                  <Input
                    type="number"
                    value={editingPlan.max_trading_accounts}
                    onChange={(e) =>
                      setEditingPlan({ ...editingPlan, max_trading_accounts: Number(e.target.value) })
                    }
                  />
                </div>
                <div className="flex items-end gap-2">
                  <Button type="submit">{isFa ? "ذخیره" : "Save"}</Button>
                  <Button type="button" variant="ghost" onClick={() => { setEditingPlan(null); cancelledFeedback(); }}>
                    {isFa ? "بستن" : "Close"}
                  </Button>
                </div>
              </ActionForm>
            </Card>
          )}

          <Card title={isFa ? "ایجاد بسته جدید" : "Create New Plan"}>
            <ActionForm onSubmit={handleCreatePlan} className="grid grid-cols-1 sm:grid-cols-6 gap-2.5 text-xs">
              <Input
                placeholder={isFa ? "کد بسته (مثلاً VIP)" : "Code (e.g. VIP)"}
                value={newPlanCode}
                onChange={(e) => setNewPlanCode(e.target.value)}
              />
              <Input
                placeholder={isFa ? "نام فارسی" : "Name (FA)"}
                value={newPlanNameFa}
                onChange={(e) => setNewPlanNameFa(e.target.value)}
              />
              <Input
                placeholder={isFa ? "نام انگلیسی" : "Name (EN)"}
                value={newPlanNameEn}
                onChange={(e) => setNewPlanNameEn(e.target.value)}
              />
              <Input
                type="number"
                placeholder={isFa ? "سهمیه AI" : "AI Limit"}
                value={newPlanAiLimit}
                onChange={(e) => setNewPlanAiLimit(e.target.value)}
              />
              <Input
                type="number"
                placeholder={isFa ? "سقف حساب" : "Max Accts"}
                value={newPlanAcctLimit}
                onChange={(e) => setNewPlanAcctLimit(e.target.value)}
              />
              <Button type="submit">
                <Plus className="w-3.5 h-3.5" />
                <span>{isFa ? "ساخت بسته" : "Add Plan"}</span>
              </Button>
            </ActionForm>
          </Card>
        </div>
      )}

      {tab === "broadcasts" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card title={t.admin.sendBroadcast} className="overflow-visible">
            <ActionForm onSubmit={handleSendBroadcast} className="space-y-3 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-slate-400 mb-1.5">{isFa ? "مخاطبان" : "Audience"}</label>
                  <StyledSelect
                    ariaLabel={isFa ? "مخاطبان" : "Audience"}
                    value={bcAudience}
                    onChange={(val) =>
                      setBcAudience(val as "ALL" | "PLAN" | "USER" | "ACTIVE_ONLY" | "EA_CONNECTED")
                    }
                    options={(["ALL", "ACTIVE_ONLY", "EA_CONNECTED", "PLAN", "USER"] as const).map((a) => ({
                      value: a,
                      label: formatEnumLabel(locale, "audience_type", a),
                    }))}
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1.5">{isFa ? "نوع پیام" : "Media Type"}</label>
                  <StyledSelect
                    ariaLabel={isFa ? "نوع پیام" : "Media Type"}
                    value={bcMediaType}
                    onChange={(val) =>
                      setBcMediaType(
                        val as "TEXT" | "PHOTO" | "VIDEO" | "VOICE" | "DOCUMENT",
                      )
                    }
                    options={(["TEXT", "PHOTO", "VIDEO", "VOICE", "DOCUMENT"] as const).map((mt) => ({
                      value: mt,
                      label: formatEnumLabel(locale, "media_type", mt),
                    }))}
                  />
                </div>
              </div>

              {bcAudience === "PLAN" && (
                <StyledSelect
                  ariaLabel={isFa ? "انتخاب بسته هدف" : "Target plan"}
                  value={bcTargetPlanCode}
                  onChange={(val) => setBcTargetPlanCode(val)}
                  options={plans.map((p) => ({
                    value: p.code,
                    label: isFa ? p.name_fa : p.name_en,
                    badge: p.code,
                  }))}
                />
              )}

              {bcAudience === "USER" && (
                <StyledSelect
                  ariaLabel={isFa ? "انتخاب کاربر هدف" : "Target user"}
                  searchable
                  value={bcTargetUserId}
                  onChange={(val) => setBcTargetUserId(val)}
                  placeholder={isFa ? "کاربر را انتخاب کنید..." : "Select target user..."}
                  options={[
                    { value: "", label: isFa ? "کاربر را انتخاب کنید..." : "Select target user..." },
                    ...users.map((u) => ({
                      value: u.id,
                      label: u.username,
                      sublabel: u.phone_number,
                    })),
                  ]}
                />
              )}

              <Input
                value={bcTitle}
                onChange={(e) => setBcTitle(e.target.value)}
                placeholder={isFa ? "عنوان پیام..." : "Broadcast title..."}
                required
              />

              <textarea
                rows={4}
                value={bcBody}
                onChange={(e) => setBcBody(e.target.value)}
                placeholder={isFa ? "متن کامل پیام..." : "Message body..."}
                required
                className="w-full rounded-xl border border-[#1E293B] bg-[#0B101C] p-3 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-500/30"
              />

              {bcMediaType !== "TEXT" && (
                <input
                  type="file"
                  onChange={(e) => setBcFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-300 file:me-3 file:rounded-lg file:border-0 file:bg-cyan-500/20 file:px-3 file:py-1.5 file:text-xs file:text-cyan-200"
                />
              )}

              <div className="flex flex-wrap gap-3">
                {["IN_APP", "TELEGRAM"].map((ch) => (
                  <label key={ch} className="flex items-center gap-1.5 text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={bcChannels.includes(ch)}
                      onChange={() =>
                        setBcChannels((prev) =>
                          prev.includes(ch)
                            ? prev.length > 1
                              ? prev.filter((x) => x !== ch)
                              : prev
                            : [...prev, ch],
                        )
                      }
                    />
                    <span>{ch === "IN_APP" ? (isFa ? "صندوق اعلان وب" : "In-App Inbox") : (isFa ? "تلگرام" : "Telegram")}</span>
                  </label>
                ))}
              </div>

              <Button type="submit" isLoading={bcSending} className="w-full">
                <Send className="w-3.5 h-3.5" />
                <span>{bcSending ? (isFa ? "در حال ارسال..." : "Sending...") : t.admin.sendBroadcast}</span>
              </Button>
            </ActionForm>
          </Card>

          <Card title={isFa ? "تاریخچه پیام‌های ارسال‌شده" : "Sent Broadcasts"} className="space-y-3">
            {broadcasts.length === 0 ? (
              <div className="text-xs text-slate-400">{isFa ? "هنوز پیامی ارسال نشده است." : "No broadcasts sent yet."}</div>
            ) : (
              broadcasts.map((b) => (
                <div key={b.id} className="rounded-xl bg-slate-900/70 border border-[#1E293B] p-3 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">{b.title}</span>
                    <Badge tone="cyan">{formatEnumLabel(locale, "media_type", b.media_type)}</Badge>
                  </div>
                  <p className="text-slate-300 line-clamp-2">{b.body_text}</p>
                  <div className="flex flex-wrap items-center gap-3 text-[11px] font-num text-slate-400">
                    <span>{formatEnumLabel(locale, "audience_type", b.audience_type)}</span>
                    <span>{isFa ? `مخاطب: ${b.total_recipients}` : `Recipients: ${b.total_recipients}`}</span>
                    <span>TG: {b.telegram_sent_count} ok / {b.telegram_failed_count} fail</span>
                  </div>
                </div>
              ))
            )}
          </Card>
        </div>
      )}

      {tab === "audit" && (
        <Card title={t.admin.tabs.audit} className="space-y-2.5">
          {auditLogs.map((log) => (
            <div
              key={log.id}
              className="rounded-xl bg-slate-900/70 border border-[#1E293B] px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
            >
              <div className="flex items-center gap-2 min-w-0">
                <Badge tone="cyan" className="font-num">{log.action}</Badge>
                <span className="font-num text-slate-300 truncate">
                  {log.target_type}: {log.target_id}
                </span>
              </div>
              <span className="font-num text-[11px] text-slate-500">
                {formatDateTime(log.created_at, locale)}
              </span>
            </div>
          ))}
        </Card>
      )}
    </AppShell>
  );
}
