"use client";

import {
  Activity,
  Bell,
  BookOpen,
  Bot,
  ChevronRight,
  Compass,
  Cpu,
  FlaskConical,
  Globe,
  LayoutDashboard,
  LogOut,
  Menu,
  NotebookPen,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Trophy,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { NotificationInboxDrawer } from "@/components/notifications/NotificationInboxDrawer";
import { MandatoryOnboardingModal } from "@/components/onboarding/MandatoryOnboardingModal";
import { SpotlightTour } from "@/components/tour/SpotlightTour";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AmbientBackdrop } from "@/components/ui/MotionPrimitives";
import { StyledSelect } from "@/components/ui/StyledSelect";
import { dictionary } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [inboxOpen, setInboxOpen] = useState(false);

  const locale = useAppStore((s) => s.locale);
  const setLocale = useAppStore((s) => s.setLocale);
  const user = useAppStore((s) => s.user);
  const authChecked = useAppStore((s) => s.authChecked);
  const wsStatus = useAppStore((s) => s.wsStatus);
  const accounts = useAppStore((s) => s.accounts);
  const selectedAccountId = useAppStore((s) => s.selectedAccountId);
  const setSelectedAccountId = useAppStore((s) => s.setSelectedAccountId);
  const subscription = useAppStore((s) => s.subscription);
  const unreadNotifications = useAppStore((s) => s.unreadNotifications);
  const setTourForceOpen = useAppStore((s) => s.setTourForceOpen);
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
    { href: "/", label: t.nav.commandCenter, icon: LayoutDashboard, tourId: "nav-dashboard" },
    { href: "/journal", label: t.nav.journal, icon: NotebookPen, tourId: "nav-journal" },
    { href: "/quant", label: t.nav.quantLab, icon: FlaskConical, tourId: "nav-quant" },
    { href: "/playbook", label: t.nav.playbook, icon: BookOpen, tourId: "nav-playbook" },
    { href: "/copilot", label: t.nav.aiCopilot, icon: Bot, tourId: "nav-copilot" },
    { href: "/prop-guard", label: t.nav.propGuard, icon: ShieldAlert, tourId: "nav-prop-guard" },
    { href: "/arena", label: t.nav.arena, icon: Trophy, tourId: "nav-arena" },
    { href: "/settings", label: t.nav.settings, icon: Settings, tourId: "nav-settings" },
    ...(user.role === "admin"
      ? [{ href: "/admin", label: t.nav.admin, icon: ShieldCheck, tourId: "nav-admin" }]
      : []),
  ];

  const bottomTabs = [
    { href: "/", label: t.nav.commandCenter, icon: LayoutDashboard, mobileTourId: "mobile-nav-dashboard" },
    { href: "/journal", label: t.nav.journal, icon: NotebookPen, mobileTourId: "mobile-nav-journal" },
    { href: "/quant", label: t.nav.quantLab, icon: FlaskConical, mobileTourId: "mobile-nav-quant" },
    { href: "/copilot", label: t.nav.aiCopilot, icon: Bot, mobileTourId: "mobile-nav-copilot" },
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
                data-tour={item.tourId}
                onClick={() => setMobileNavOpen(false)}
                className={cn(
                  "flex items-center justify-between px-3 py-2.5 rounded-xl text-sm transition-colors",
                  active
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-medium"
                    : "text-slate-300 hover:bg-slate-800/60 border border-transparent",
                )}
              >
                <span className="flex items-center gap-3 min-w-0">
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {active && <ChevronRight className="w-4 h-4 rtl:rotate-180 opacity-70 shrink-0" />}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="pt-4 border-t border-[#1E293B] space-y-3">
        <div className="px-2 space-y-1">
          <div className="flex items-center justify-between gap-2">
            <div className="text-xs font-medium text-slate-200 truncate">{user.username}</div>
            {subscription && (
              <Badge tone="cyan" className="text-[10px]">
                {locale === "fa" ? subscription.plan.name_fa : subscription.plan.name_en}
              </Badge>
            )}
          </div>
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
    <div className="relative min-h-screen bg-[#070B14] text-slate-100 flex">
      <AmbientBackdrop />
      {/* Desktop Sidebar */}
      <aside className="relative z-10 hidden lg:block w-64 shrink-0 border-e border-[#1E293B] bg-[#0B101C]/90">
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
        <header className="sticky top-0 z-30 h-16 border-b border-[#1E293B] bg-[#090D16]/85 backdrop-blur-md px-3 sm:px-4 lg:px-6 flex items-center justify-between gap-2 sm:gap-3">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden p-2 rounded-xl border border-[#1E293B] text-slate-300 hover:bg-slate-800 cursor-pointer shrink-0"
            >
              <Menu className="w-5 h-5" />
            </button>

            <StyledSelect
              ariaLabel={locale === "fa" ? "انتخاب حساب معاملاتی" : "Select trading account"}
              dataTour="account-switcher"
              size="sm"
              className="w-[155px] sm:w-[240px]"
              value={selectedAccountId || ""}
              onChange={(val) => setSelectedAccountId(val || null)}
              options={[
                { value: "", label: t.hud.allAccounts },
                ...accounts.map((acc) => ({
                  value: acc.id,
                  label: `${acc.broker_name} (${acc.account_number})`,
                  badge: acc.platform,
                })),
              ]}
            />
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            <Button
              variant="ghost"
              size="sm"
              aria-label={t.nav.replayTour}
              title={t.nav.replayTour}
              onClick={() => setTourForceOpen(true)}
              className="px-2 sm:px-2.5 text-slate-300"
            >
              <Compass className="w-4 h-4 text-emerald-400" />
              <span className="hidden md:inline text-xs">{t.nav.replayTour}</span>
            </Button>

            <button
              type="button"
              data-tour="inbox-bell"
              aria-label={t.inbox.title}
              onClick={() => setInboxOpen(true)}
              className="relative p-2 rounded-xl border border-[#1E293B] bg-[#111827]/80 text-slate-300 hover:text-cyan-300 hover:border-cyan-500/40 cursor-pointer transition-colors"
            >
              <Bell className="w-4 h-4" />
              {unreadNotifications > 0 && (
                <span className="absolute -top-1 -end-1 min-w-[18px] h-[18px] px-1 rounded-full bg-emerald-500 text-[#041016] text-[10px] font-bold font-num flex items-center justify-center">
                  {unreadNotifications > 9 ? "9+" : unreadNotifications}
                </span>
              )}
            </button>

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
              <span className="hidden sm:inline">{t.ws[wsStatus]}</span>
            </Badge>

            <Button
              variant="outline"
              size="sm"
              aria-label="Toggle language"
              onClick={() => setLocale(locale === "fa" ? "en" : "fa")}
              className="font-num px-2.5 sm:px-3"
            >
              <Globe className="w-3.5 h-3.5 text-cyan-400" />
              <span>{locale === "fa" ? "EN" : "FA"}</span>
            </Button>
          </div>
        </header>

        <main className="relative z-10 flex-1 min-w-0 max-w-full overflow-x-hidden p-3 sm:p-4 lg:p-6 pb-24 lg:pb-6 max-w-7xl w-full mx-auto space-y-6">
          {children}
        </main>
      </div>

      <MandatoryOnboardingModal />
      <SpotlightTour />
      <NotificationInboxDrawer open={inboxOpen} onClose={() => setInboxOpen(false)} />

      {/* Mobile Fixed Bottom Navigation Bar */}
      <nav
        aria-label="Mobile Bottom Navigation"
        className="lg:hidden fixed bottom-0 inset-x-0 z-40 glass-card border-t border-[#1E293B] bg-[#0B101C]/95 backdrop-blur-md px-1 py-1.5 grid grid-cols-5 gap-1"
      >
        {bottomTabs.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              data-tour={item.mobileTourId}
              className={cn(
                "flex flex-col items-center justify-center gap-1 py-1 rounded-xl text-[10px] transition-colors min-w-0",
                active ? "text-emerald-300 bg-emerald-500/10 font-medium" : "text-slate-400",
              )}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate max-w-full px-1">{item.label}</span>
            </Link>
          );
        })}
        <button
          type="button"
          data-tour="mobile-nav-more"
          onClick={() => setMobileNavOpen(true)}
          className="flex flex-col items-center justify-center gap-1 py-1 rounded-xl text-[10px] text-slate-400 cursor-pointer"
        >
          <Menu className="w-4 h-4 shrink-0" />
          <span className="truncate max-w-full px-1">{t.nav.more}</span>
        </button>
      </nav>
    </div>
  );
}
