"use client";

import {
  Activity,
  BookOpen,
  Bot,
  ChevronRight,
  Cpu,
  FlaskConical,
  Globe,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  NotebookPen,
  Settings,
  ShieldAlert,
  Trophy,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { dictionary } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const locale = useAppStore((s) => s.locale);
  const setLocale = useAppStore((s) => s.setLocale);
  const user = useAppStore((s) => s.user);
  const authChecked = useAppStore((s) => s.authChecked);
  const wsStatus = useAppStore((s) => s.wsStatus);
  const accounts = useAppStore((s) => s.accounts);
  const selectedAccountId = useAppStore((s) => s.selectedAccountId);
  const setSelectedAccountId = useAppStore((s) => s.setSelectedAccountId);
  const logout = useAppStore((s) => s.logout);

  const t = dictionary[locale];

  useEffect(() => {
    if (authChecked && !user) {
      router.replace("/login");
    }
  }, [authChecked, user, router]);

  if (!authChecked || !user) {
    return (
      <div className="min-h-screen bg-[#090D16] flex items-center justify-center">
        <div className="glass-card rounded-2xl px-6 py-4 flex items-center gap-3">
          <Activity className="w-5 h-5 text-cyan-400 animate-spin" />
          <span className="text-sm text-slate-300">{t.brand}</span>
        </div>
      </div>
    );
  }

  const activeNav = [
    { href: "/", label: t.nav.commandCenter, icon: LayoutDashboard },
    { href: "/journal", label: t.nav.journal, icon: NotebookPen },
    { href: "/quant", label: t.nav.quantLab, icon: FlaskConical },
    { href: "/playbook", label: t.nav.playbook, icon: BookOpen },
    { href: "/settings", label: t.nav.settings, icon: Settings },
  ];

  const upcomingNav = [
    { label: t.nav.aiCopilot, icon: Bot },
    { label: t.nav.propGuard, icon: ShieldAlert },
    { label: t.nav.arena, icon: Trophy },
  ];

  const wsTone =
    wsStatus === "connected"
      ? "emerald"
      : wsStatus === "reconnecting" || wsStatus === "connecting"
        ? "amber"
        : "neutral";

  const sidebarContent = (
    <div className="flex flex-col h-full p-4 justify-between">
      <div className="space-y-6">
        <div className="flex items-center justify-between px-2">
          <Link href="/" className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-emerald-500/20 to-cyan-500/20 border border-emerald-500/40 flex items-center justify-center">
              <Cpu className="w-5 h-5 text-emerald-400" />
            </div>
            <div>
              <div className="text-sm font-bold text-slate-100 tracking-tight">{t.brand}</div>
              <div className="text-[11px] text-slate-400">{t.subtitle}</div>
            </div>
          </Link>
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileNavOpen(false)}
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:bg-slate-800 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="space-y-1.5" aria-label="Primary Navigation">
          {activeNav.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileNavOpen(false)}
                className={cn(
                  "flex items-center justify-between px-3 py-2.5 rounded-xl text-sm transition-colors",
                  active
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-medium"
                    : "text-slate-300 hover:bg-slate-800/60 border border-transparent",
                )}
              >
                <span className="flex items-center gap-3">
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                {active && <ChevronRight className="w-4 h-4 rtl:rotate-180 opacity-70" />}
              </Link>
            );
          })}
        </nav>

        <div className="pt-4 border-t border-[#1E293B] space-y-1.5">
          {upcomingNav.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.label}
                aria-disabled="true"
                className="flex items-center justify-between px-3 py-2 rounded-xl text-xs text-slate-500 select-none"
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4 shrink-0 opacity-60" />
                  <span>{item.label}</span>
                </span>
                <span className="inline-flex items-center gap-1 rounded-full bg-slate-900/90 border border-slate-800 px-2 py-0.5 text-[10px] text-slate-500">
                  <Lock className="w-2.5 h-2.5" />
                  {t.nav.phase34Lock}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div className="pt-4 border-t border-[#1E293B] space-y-3">
        <div className="px-2">
          <div className="text-xs font-medium text-slate-200 truncate">{user.username}</div>
          <div className="text-[11px] font-num text-slate-500 truncate">{user.phone_number}</div>
        </div>
        <Button
          variant="outline"
          size="sm"
          className="w-full justify-start"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
        >
          <LogOut className="w-4 h-4" />
          <span>{t.auth.logout}</span>
        </Button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#090D16] text-slate-100 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-e border-[#1E293B] bg-[#0B101C]">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-10 w-72 bg-[#0B101C] border-e border-[#1E293B] h-full">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-16 border-b border-[#1E293B] bg-[#090D16]/85 backdrop-blur-md px-4 lg:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden p-2 rounded-xl border border-[#1E293B] text-slate-300 hover:bg-slate-800 cursor-pointer"
            >
              <Menu className="w-5 h-5" />
            </button>

            <select
              aria-label="Select trading account"
              value={selectedAccountId || ""}
              onChange={(e) => setSelectedAccountId(e.target.value || null)}
              className="h-9 rounded-xl border border-[#1E293B] bg-[#111827] px-3 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-500/30"
            >
              <option value="">{t.hud.allAccounts}</option>
              {accounts.map((acc) => (
                <option key={acc.id} value={acc.id}>
                  {acc.broker_name} ({acc.account_number}) • {acc.platform}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2.5">
            <Badge tone={wsTone}>
              <span
                className={cn(
                  "w-2 h-2 rounded-full",
                  wsStatus === "connected"
                    ? "bg-emerald-400 animate-pulse"
                    : wsStatus === "reconnecting" || wsStatus === "connecting"
                      ? "bg-amber-400"
                      : "bg-slate-500",
                )}
              />
              <span>{t.ws[wsStatus]}</span>
            </Badge>

            <Button
              variant="outline"
              size="sm"
              aria-label="Toggle language"
              onClick={() => setLocale(locale === "fa" ? "en" : "fa")}
              className="font-num"
            >
              <Globe className="w-3.5 h-3.5 text-cyan-400" />
              <span>{locale === "fa" ? "EN" : "FA"}</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-7xl w-full mx-auto space-y-6">
          {children}
        </main>
      </div>
    </div>
  );
}
