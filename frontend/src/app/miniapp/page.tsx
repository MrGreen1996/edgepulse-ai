"use client";

import { Activity, CheckCircle2, Loader2, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { TraderHud } from "@/components/dashboard/TraderHud";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { apiClient, getAccessToken } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { formatMoney, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export default function MiniAppPage() {
  const locale = useAppStore((s) => s.locale);
  const user = useAppStore((s) => s.user);
  const summary = useAppStore((s) => s.summary);
  const trades = useAppStore((s) => s.trades);
  const loadingData = useAppStore((s) => s.loadingData);
  const setSession = useAppStore((s) => s.setSession);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);
  const wsStatus = useAppStore((s) => s.wsStatus);

  const t = dictionary[locale];
  const [authState, setAuthState] = useState<"loading" | "ready" | "error">("loading");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [taggingId, setTaggingId] = useState<string | null>(null);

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
          await refreshDashboard();
          setAuthState("ready");
          return;
        }
      } catch (err) {
        if (!active) return;
        setErrMsg(err instanceof Error ? err.message : t.miniapp.fallbackNotice);
      }

      if (!active) return;
      if (getAccessToken()) {
        await refreshDashboard();
        setAuthState("ready");
      } else {
        setAuthState("error");
      }
    }

    void initMiniApp();
    return () => {
      active = false;
    };
  }, [setSession, refreshDashboard, t.miniapp.fallbackNotice]);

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

  if (authState === "loading") {
    return (
      <div className="min-h-screen bg-[#090D16] flex flex-col items-center justify-center p-4 gap-3">
        <Loader2 className="w-7 h-7 text-cyan-400 animate-spin" />
        <p className="text-xs text-slate-300">{t.miniapp.authenticating}</p>
      </div>
    );
  }

  if (authState === "error" && !user) {
    return (
      <div className="min-h-screen bg-[#090D16] flex items-center justify-center p-4">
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
    <div className="min-h-screen bg-[#090D16] p-3 pb-10 space-y-4 max-w-lg mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-base font-bold text-slate-100">{t.miniapp.title}</h1>
          <p className="text-[11px] text-slate-400">{user?.username}</p>
        </div>
        <Badge tone={wsStatus === "connected" ? "emerald" : "amber"}>
          <Activity className="w-3 h-3" />
          <span>{t.ws[wsStatus]}</span>
        </Badge>
      </div>

      <TraderHud summary={summary} loading={loadingData} />

      <div className="space-y-3">
        {trades.length === 0 ? (
          <Card className="text-center text-xs text-slate-400 py-8">{t.journal.empty}</Card>
        ) : (
          trades.map((tr) => (
            <Card key={tr.id} className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-sm text-slate-100">{tr.symbol}</span>
                  <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>
                    {tr.direction}
                  </Badge>
                  <Badge tone="neutral">{tr.status}</Badge>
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
                <Button
                  size="sm"
                  variant="outline"
                  disabled={taggingId === tr.id}
                  onClick={() => handleQuickTag(tr.id, { htf_bias: "BULLISH" })}
                >
                  HTF Bullish
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={taggingId === tr.id}
                  onClick={() => handleQuickTag(tr.id, { htf_bias: "BEARISH" })}
                >
                  HTF Bearish
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={taggingId === tr.id}
                  onClick={() => handleQuickTag(tr.id, { emotion_before: ["CALM"] })}
                >
                  Calm
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={taggingId === tr.id}
                  onClick={() => handleQuickTag(tr.id, { emotion_before: ["FOMO"] })}
                >
                  FOMO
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
    </div>
  );
}
