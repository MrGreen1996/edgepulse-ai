"use client";

import { ArrowUpRight, KeyRound, PlugZap, Terminal } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { dictionary } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

export function SetupWizard() {
  const locale = useAppStore((s) => s.locale);
  const t = dictionary[locale];

  const steps = [
    { icon: KeyRound, title: t.wizard.step1Title, desc: t.wizard.step1Desc },
    { icon: PlugZap, title: t.wizard.step2Title, desc: t.wizard.step2Desc },
    { icon: Terminal, title: t.wizard.step3Title, desc: t.wizard.step3Desc },
  ];

  return (
    <Card className="border-cyan-500/30 bg-gradient-to-br from-[#111827] to-[#0B1220]">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
        <div className="space-y-1">
          <h3 className="text-base font-bold text-slate-100">{t.wizard.title}</h3>
          <p className="text-sm text-slate-400 max-w-2xl">{t.wizard.desc}</p>
        </div>
        <Link href="/settings">
          <Button variant="primary" size="md">
            <span>{t.wizard.goSettings}</span>
            <ArrowUpRight className="w-4 h-4" />
          </Button>
        </Link>
      </div>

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
