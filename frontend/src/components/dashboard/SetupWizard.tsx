"use client";

import { ArrowUpRight, Database, KeyRound, Loader2, PlugZap, Terminal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

export function SetupWizard() {
  const locale = useAppStore((s) => s.locale);
  const accounts = useAppStore((s) => s.accounts);
  const t = dictionary[locale];
  const [syncing, setSyncing] = useState(false);
  const [syncNotice, setSyncNotice] = useState<string | null>(null);

  const steps = [
    { icon: KeyRound, title: t.wizard.step1Title, desc: t.wizard.step1Desc },
    { icon: PlugZap, title: t.wizard.step2Title, desc: t.wizard.step2Desc },
    { icon: Terminal, title: t.wizard.step3Title, desc: t.wizard.step3Desc },
  ];

  const handleSyncHistory = async () => {
    const targetAcc = accounts[0];
    if (!targetAcc) return;
    setSyncing(true);
    setSyncNotice(null);
    try {
      await apiClient.triggerAccountHistorySync(targetAcc.id);
      setSyncNotice(t.wizard.syncQueued);
    } catch (err) {
      setSyncNotice(err instanceof Error ? err.message : t.wizard.syncQueued);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <Card className="border-cyan-500/30 bg-gradient-to-br from-[#111827] to-[#0B1220]">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
        <div className="space-y-1">
          <h3 className="text-base font-bold text-slate-100">{t.wizard.title}</h3>
          <p className="text-sm text-slate-400 max-w-2xl">{t.wizard.desc}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {accounts.length > 0 && (
            <Button
              variant="outline"
              size="md"
              disabled={syncing}
              onClick={() => void handleSyncHistory()}
            >
              {syncing ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Database className="w-4 h-4 text-cyan-400" />
              )}
              <span>{t.wizard.syncNow}</span>
            </Button>
          )}
          <Link href="/settings">
            <Button variant="primary" size="md">
              <span>{t.wizard.goSettings}</span>
              <ArrowUpRight className="w-4 h-4" />
            </Button>
          </Link>
        </div>
      </div>

      {syncNotice && (
        <div className="mb-4 rounded-xl bg-cyan-500/15 border border-cyan-500/30 px-3.5 py-2.5 text-xs text-cyan-200">
          {syncNotice}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {steps.map((step) => {
          const Icon = step.icon;
          return (
            <div
              key={step.title}
              className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-4 space-y-2"
            >
              <div className="w-8 h-8 rounded-lg bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center">
                <Icon className="w-4 h-4 text-cyan-400" />
              </div>
              <div className="text-sm font-semibold text-slate-200">{step.title}</div>
              <p className="text-xs text-slate-400 leading-relaxed">{step.desc}</p>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
