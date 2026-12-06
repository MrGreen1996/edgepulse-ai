"use client";

import { create } from "zustand";

import {
  apiClient,
  clearTokens,
  DashboardSummary,
  getAccessToken,
  NotificationInboxItem,
  saveTokens,
  SourceScope,
  TradeSummary,
  TradingAccount,
  UserSubscriptionInfo,
  UserSummary,
} from "@/lib/api";
import type { Locale } from "@/lib/i18n";
import { toast } from "@/stores/toastStore";

export type WsStatus = "connecting" | "connected" | "reconnecting" | "disconnected";

interface AppState {
  locale: Locale;
  user: UserSummary | null;
  authChecked: boolean;
  wsStatus: WsStatus;
  accounts: TradingAccount[];
  selectedAccountId: string | null;
  sourceScope: SourceScope;
  summary: DashboardSummary | null;
  trades: TradeSummary[];
  subscription: UserSubscriptionInfo | null;
  unreadNotifications: number;
  notifications: NotificationInboxItem[];
  tourForceOpen: boolean;
  loadingData: boolean;
  lastEventAt: number;
  realtimeVersion: number;
  lastRealtimeEvent: { type: string; payload: Record<string, unknown>; receivedAt: number } | null;
  setLocale: (locale: Locale) => void;
  setWsStatus: (status: WsStatus) => void;
  setSession: (access: string, refresh: string, user: UserSummary) => void;
  updateUser: (partial: Partial<UserSummary>) => void;
  setSelectedAccountId: (accountId: string | null) => void;
  setSourceScope: (scope: SourceScope) => void;
  setTourForceOpen: (open: boolean) => void;
  hydrateAuth: () => Promise<boolean>;
  refreshDashboard: () => Promise<void>;
  refreshInbox: () => Promise<void>;
  logout: () => Promise<void>;
  handleRealtimeEvent: (eventType: string, payload: Record<string, unknown>) => void;
}

let realtimeDebounceTimer: ReturnType<typeof setTimeout> | null = null;
let dashboardRequestVersion = 0;

export const useAppStore = create<AppState>((set, get) => ({
  locale: "fa",
  user: null,
  authChecked: false,
  wsStatus: "disconnected",
  accounts: [],
  selectedAccountId: null,
  sourceScope: "WEIGHTED",
  summary: null,
  trades: [],
  subscription: null,
  unreadNotifications: 0,
  notifications: [],
  tourForceOpen: false,
  loadingData: false,
  lastEventAt: 0,
  realtimeVersion: 0,
  lastRealtimeEvent: null,

  setLocale: (locale) => {
    if (typeof window !== "undefined") {
      localStorage.setItem("ep_locale", locale);
      document.documentElement.lang = locale;
      document.documentElement.dir = locale === "fa" ? "rtl" : "ltr";
    }
    set({ locale });
  },

  setWsStatus: (wsStatus) => set({ wsStatus }),

  setSession: (access, refresh, user) => {
    saveTokens(access, refresh);
    set({ user, authChecked: true });
  },

  updateUser: (partial) => {
    const cur = get().user;
    if (!cur) return;
    set({ user: { ...cur, ...partial } });
  },

  setSelectedAccountId: (selectedAccountId) => {
    set({ selectedAccountId });
    void get().refreshDashboard();
  },

  setSourceScope: (sourceScope) => {
    set({ sourceScope });
    void get().refreshDashboard();
  },

  setTourForceOpen: (tourForceOpen) => set({ tourForceOpen }),

  hydrateAuth: async () => {
    if (typeof window !== "undefined") {
      const savedLocale = localStorage.getItem("ep_locale");
      if (savedLocale === "en" || savedLocale === "fa") {
        get().setLocale(savedLocale);
      } else {
        get().setLocale("fa");
      }
    }

    const token = getAccessToken();
    if (!token) {
      set({ user: null, authChecked: true });
      return false;
    }

    try {
      const me = await apiClient.getMe();
      set({ user: me.data, authChecked: true });
      await Promise.all([get().refreshDashboard(), get().refreshInbox()]);
      return true;
    } catch {
      clearTokens();
      set({ user: null, authChecked: true });
      return false;
    }
  },

  refreshDashboard: async () => {
    const { selectedAccountId, sourceScope, user } = get();
    if (!user) return;
    const requestVersion = ++dashboardRequestVersion;
    set({ loadingData: true });
    try {
      const [acctResp, sumResp, tradesResp, subResp] = await Promise.all([
        apiClient.getAccounts(),
        apiClient.getDashboardSummary(selectedAccountId, sourceScope),
        apiClient.listTrades({
          account_id: selectedAccountId || undefined,
          limit: 20,
        }),
        apiClient.getMySubscription().catch(() => null),
      ]);
      if (requestVersion !== dashboardRequestVersion || get().user?.id !== user.id) return;
      set({
        accounts: acctResp.data,
        summary: sumResp.data,
        trades: tradesResp.data,
        subscription: subResp ? subResp.data : get().subscription,
        loadingData: false,
      });
    } catch {
      if (requestVersion === dashboardRequestVersion) set({ loadingData: false });
    }
  },

  refreshInbox: async () => {
    const { user } = get();
    if (!user) return;
    try {
      const resp = await apiClient.getNotificationInbox(1, 25, false);
      set({
        notifications: resp.data.items,
        unreadNotifications: resp.data.unread_count,
      });
    } catch {
      // ignore transient inbox poll errors
    }
  },

  logout: async () => {
    dashboardRequestVersion++;
    if (realtimeDebounceTimer) clearTimeout(realtimeDebounceTimer);
    realtimeDebounceTimer = null;
    try {
      await apiClient.logout();
    } catch {
      // ignore logout transport failures
    }
    clearTokens();
    set({
      user: null,
      accounts: [],
      summary: null,
      trades: [],
      subscription: null,
      notifications: [],
      unreadNotifications: 0,
      wsStatus: "disconnected",
      realtimeVersion: 0,
      lastRealtimeEvent: null,
    });
  },

  handleRealtimeEvent: (eventType, payload) => {
    const receivedAt = Date.now();
    set((state) => ({
      realtimeVersion: state.realtimeVersion + 1,
      lastRealtimeEvent: { type: eventType, payload, receivedAt },
      ...(eventType !== "ea.heartbeat" ? { lastEventAt: Math.max(receivedAt, state.lastEventAt + 1) } : {}),
    }));
    if (eventType === "ea.heartbeat") {
      set((state) => ({ accounts: state.accounts.map((account) => account.id === payload.account_id ? {
        ...account,
        last_heartbeat_at: typeof payload.last_heartbeat_at === "string" ? payload.last_heartbeat_at : account.last_heartbeat_at,
        current_balance: String(payload.current_balance ?? account.current_balance),
        current_equity: String(payload.current_equity ?? account.current_equity),
        is_hard_locked: Boolean(payload.is_hard_locked),
        is_ea_connected: true,
      } : account) }));
    }
    if (eventType === "journal.updated" && payload.completed_via === "TELEGRAM") {
      toast.info(get().locale === "fa" ? "ژورنال از تلگرام بروزرسانی شد" : "Journal updated from Telegram");
    } else if (eventType === "trade.opened") {
      toast.info(get().locale === "fa" ? "معامله جدید از متاتریدر ثبت شد" : "New trade received from MetaTrader");
    } else if (eventType === "history.imported") {
      toast.info(get().locale === "fa" ? "تاریخچه متاتریدر همگام شد" : "MetaTrader history synchronized");
    }
    if (eventType === "account.blocked") {
      void get().logout();
      return;
    }
    if (eventType === "notification.new") {
      set((state) => ({ unreadNotifications: state.unreadNotifications + 1 }));
      void get().refreshInbox();
      return;
    }
    if (realtimeDebounceTimer) return;
    realtimeDebounceTimer = setTimeout(() => {
      realtimeDebounceTimer = null;
      void get().refreshDashboard();
    }, 150);
  },
}));
