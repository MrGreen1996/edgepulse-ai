"use client";

import { Bell, Check, Copy, Database, KeyRound, Plus, RefreshCw, Shield, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { cancelledFeedback, toast } from "@/stores/toastStore";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { apiClient, NotificationPrefs, TradingAccount } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

const CHANNELS = ["TELEGRAM", "WEB", "MT_PANEL", "FCM"] as const;

export default function SettingsPage() {
  const locale = useAppStore((s) => s.locale);
  const user = useAppStore((s) => s.user);
  const subscription = useAppStore((s) => s.subscription);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);
  const t = dictionary[locale];
  const isFa = locale === "fa";

  const [accounts, setAccounts] = useState<TradingAccount[]>([]);
  const [revealedToken, setRevealedToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [historySyncMsg, setHistorySyncMsg] = useState<string | null>(null);
  const [syncingId, setSyncingId] = useState<string | null>(null);

  const [brokerName, setBrokerName] = useState("");
  const [accountNumber, setAccountNumber] = useState("");
  const [platform, setPlatform] = useState("MT5");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwMessage, setPwMessage] = useState<string | null>(null);

  const [prefs, setPrefs] = useState<NotificationPrefs | null>(null);
  const [prefsSaved, setPrefsSaved] = useState(false);
  const [savedPrefs, setSavedPrefs] = useState<NotificationPrefs | null>(null);

  const loadAll = async () => {
    const [acctRes, prefRes] = await Promise.all([
      apiClient.getAccounts(),
      apiClient.getNotificationPrefs(),
    ]);
    setAccounts(acctRes.data);
    setPrefs(prefRes.data);
    setSavedPrefs(prefRes.data);
  };

  useEffect(() => {
    if (user) {
      void loadAll();
    }
  }, [user]);

  const handleCopy = async (txt: string) => {
    await navigator.clipboard.writeText(txt);
    setCopied(true);
    toast.success(isFa ? "کپی شد" : "Copied to clipboard");
    setTimeout(() => setCopied(false), 2000);
  };

  const handleRotate = async (accountId: string) => {
    const res = await apiClient.rotateAccountToken(accountId);
    setRevealedToken(res.data.ea_api_token);
    await loadAll();
  };

  const handleSyncHistory = async (accountId: string) => {
    setSyncingId(accountId);
    setHistorySyncMsg(null);
    try {
      await apiClient.triggerAccountHistorySync(accountId);
      setHistorySyncMsg(t.settings.syncHistorySent);
    } catch (err) {
      setHistorySyncMsg(err instanceof Error ? err.message : t.settings.syncHistorySent);
    } finally {
      setSyncingId(null);
    }
  };

  const handleAddAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiClient.createAccount({
      broker_name: brokerName.trim(),
      account_number: accountNumber.trim(),
      platform,
      currency: "USD",
      account_type: "personal",
      initial_balance: 0,
    });
    if (res.data.ea_api_token) setRevealedToken(res.data.ea_api_token);
    setBrokerName("");
    setAccountNumber("");
    await loadAll();
    await refreshDashboard();
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMessage(null);
    try {
      await apiClient.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setPwMessage("OK");
    } catch (err) {
      setPwMessage(err instanceof Error ? err.message : "Error");
    }
  };

  const toggleChannel = (
    group: "risk_alerts_channels" | "trade_qna_channels" | "debrief_channels",
    channel: string,
  ) => {
    if (!prefs) return;
    const current = prefs[group];
    const next = current.includes(channel)
      ? current.filter((c) => c !== channel)
      : [...current, channel];
    setPrefs({ ...prefs, [group]: next });
  };

  const handleSavePrefs = async () => {
    if (!prefs) return;
    setPrefsSaved(false);
    const res = await apiClient.updateNotificationPrefs({
      risk_alerts_channels: prefs.risk_alerts_channels,
      trade_qna_channels: prefs.trade_qna_channels,
      debrief_channels: prefs.debrief_channels,
      scalper_throttle_enabled: prefs.scalper_throttle_enabled,
    });
    setPrefs(res.data);
    setSavedPrefs(res.data);
    setPrefsSaved(true);
  };

  return (
    <AppShell>
      <h1 className="text-xl font-bold text-slate-100">{t.settings.title}</h1>

      {subscription && (
        <Card className="border-cyan-500/30 bg-gradient-to-br from-slate-900/90 to-[#0B1220] p-4 sm:p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-cyan-400" />
              <span className="text-sm font-semibold text-slate-100">{t.settings.subscriptionTitle}</span>
            </div>
            <Badge tone="emerald">
              {isFa ? subscription.plan.name_fa : subscription.plan.name_en} ({subscription.plan_code})
            </Badge>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
            <div className="rounded-xl bg-slate-950/60 border border-[#1E293B] p-3">
              <div className="text-slate-400">{isFa ? "سهمیه ماهانه دستیار هوشمند" : "Monthly AI Requests"}</div>
              <div className="text-base font-bold font-num text-cyan-300 mt-1">
                {subscription.ai_requests_used_this_month} / {subscription.monthly_ai_requests}
              </div>
            </div>
            <div className="rounded-xl bg-slate-950/60 border border-[#1E293B] p-3">
              <div className="text-slate-400">{isFa ? "سقف حساب‌های متصل" : "Trading Accounts Limit"}</div>
              <div className="text-base font-bold font-num text-emerald-300 mt-1">
                {subscription.accounts_used ?? accounts.length} / {subscription.max_trading_accounts}
              </div>
            </div>
            <div className="rounded-xl bg-slate-950/60 border border-[#1E293B] p-3 col-span-2 sm:col-span-1">
              <div className="text-slate-400">{isFa ? "وضعیت طرح" : "Plan Status"}</div>
              <div className="text-base font-bold text-slate-100 mt-1">
                {subscription.status === "ACTIVE" ? (isFa ? "فعال" : "Active") : subscription.status}
              </div>
            </div>
          </div>
        </Card>
      )}

      {historySyncMsg && (
        <Card className="border-cyan-500/40 bg-cyan-500/10 px-4 py-2.5 text-xs text-cyan-200">
          {historySyncMsg}
        </Card>
      )}

      {revealedToken && (
        <Card className="border-emerald-500/40 bg-emerald-500/10 space-y-2">
          <div className="text-xs font-semibold text-emerald-300">{t.settings.newTokenWarning}</div>
          <div className="flex flex-wrap items-center justify-between gap-2 bg-[#090D16] rounded-xl px-3 py-2 border border-[#1E293B]">
            <code className="font-num text-xs text-emerald-300 break-all" dir="ltr">
              {revealedToken}
            </code>
            <Button size="sm" variant="outline" onClick={() => handleCopy(revealedToken)}>
              {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copied ? t.settings.copied : t.settings.copy}</span>
            </Button>
          </div>
        </Card>
      )}

      {/* Trading Accounts & EA Tokens */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-slate-100">{t.settings.accountsTitle}</h2>
        </div>

        <div className="space-y-3">
          {accounts.map((acc) => (
            <div
              key={acc.id}
              className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-4 flex flex-wrap items-center justify-between gap-3"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-sm text-slate-100">{acc.broker_name}</span>
                  <Badge tone="cyan">{acc.platform}</Badge>
                  <span className="font-num text-xs text-slate-400">{acc.account_number}</span>
                </div>
                <div className="text-xs text-slate-400 font-num">
                  {t.settings.tokenPrefix}: {acc.ea_api_token_prefix}...
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  isLoading={syncingId === acc.id}
                  onClick={() => handleSyncHistory(acc.id)}
                >
                  <Database className="w-3.5 h-3.5 text-cyan-400" />
                  <span>{t.settings.syncHistoryBtn}</span>
                </Button>
                <Button variant="outline" size="sm" onClick={() => handleRotate(acc.id)}>
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>{t.settings.rotateToken}</span>
                </Button>
              </div>
            </div>
          ))}
        </div>

        <ActionForm
          onSubmit={handleAddAccount}
          className="pt-4 border-t border-[#1E293B] grid grid-cols-1 sm:grid-cols-4 gap-3"
        >
          <Input
            placeholder={t.settings.broker}
            value={brokerName}
            onChange={(e) => setBrokerName(e.target.value)}
            required
          />
          <Input
            placeholder={t.settings.accountNo}
            value={accountNumber}
            onChange={(e) => setAccountNumber(e.target.value)}
            required
            dir="ltr"
          />
          <SegmentedControl
            layoutId="settings-platform"
            columns={2}
            value={platform}
            onChange={(val) => setPlatform(val)}
            options={[
              { value: "MT5", label: "MT5", tone: "cyan" },
              { value: "MT4", label: "MT4", tone: "emerald" },
            ]}
          />
          <Button type="submit" variant="secondary">
            <Plus className="w-4 h-4" />
            <span>{t.settings.createAccount}</span>
          </Button>
        </ActionForm>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Change Password */}
        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-slate-100">{t.settings.passwordTitle}</h2>
          </div>

          <ActionForm onSubmit={handleChangePassword} className="space-y-3">
            <Input
              type="password"
              placeholder={t.settings.currentPassword}
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
              dir="ltr"
            />
            <Input
              type="password"
              placeholder={t.settings.newPassword}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              minLength={8}
              required
              dir="ltr"
            />
            {pwMessage && (
              <div className="text-xs text-cyan-300 font-num">{pwMessage}</div>
            )}
            <Button type="submit" variant="primary" size="sm">
              {t.settings.updatePassword}
            </Button>
          </ActionForm>
        </Card>

        {/* Notification Hub */}
        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <Bell className="w-4 h-4 text-amber-400" />
            <h2 className="text-sm font-semibold text-slate-100">{t.settings.notifTitle}</h2>
          </div>

          {prefs && (
            <div className="space-y-4 text-xs">
              {(
                [
                  ["risk_alerts_channels", t.settings.riskChannels],
                  ["trade_qna_channels", t.settings.qnaChannels],
                  ["debrief_channels", t.settings.debriefChannels],
                ] as const
              ).map(([group, label]) => (
                <div key={group} className="space-y-1.5">
                  <div className="text-slate-400">{label}</div>
                  <div className="flex flex-wrap gap-2">
                    {CHANNELS.map((ch) => {
                      const active = prefs[group].includes(ch);
                      return (
                        <button
                          key={ch}
                          type="button"
                          onClick={() => toggleChannel(group, ch)}
                          className={`px-3 py-1.5 rounded-lg border font-num cursor-pointer transition-colors ${
                            active
                              ? "bg-emerald-500/20 border-emerald-500/40 text-emerald-300"
                              : "bg-[#090D16] border-[#1E293B] text-slate-400"
                          }`}
                        >
                          {ch}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}

              <label className="flex items-center gap-2.5 cursor-pointer pt-2">
                <input
                  type="checkbox"
                  checked={prefs.scalper_throttle_enabled}
                  onChange={(e) =>
                    setPrefs({ ...prefs, scalper_throttle_enabled: e.target.checked })
                  }
                  className="rounded border-slate-700 bg-[#090D16]"
                />
                <span className="text-slate-300">{t.settings.scalperThrottle}</span>
              </label>

              <div className="flex items-center gap-3">
                <Button type="button" size="sm" variant="outline" onClick={() => { setPrefs(savedPrefs); setPrefsSaved(false); cancelledFeedback(); }}>{isFa ? "لغو تغییرات" : "Cancel changes"}</Button>
                <Button size="sm" onClick={() => handleSavePrefs()}>
                  {t.settings.savePrefs}
                </Button>
                {prefsSaved && <Badge tone="emerald">Saved</Badge>}
              </div>
            </div>
          )}
        </Card>
      </div>
    </AppShell>
  );
}
