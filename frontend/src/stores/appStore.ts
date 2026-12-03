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
      set({
        accounts: acctResp.data,
        summary: sumResp.data,
        trades: tradesResp.data,
        subscription: subResp ? subResp.data : get().subscription,
        loadingData: false,
      });
    } catch {
      set({ loadingData: false });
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
    });
  },

  handleRealtimeEvent: (eventType, _payload) => {
    set({ lastEventAt: Date.now() });
    if (eventType === "account.blocked") {
      void get().logout();
      return;
    }
    if (eventType === "notification.new") {
      set((state) => ({ unreadNotifications: state.unreadNotifications + 1 }));
      void get().refreshInbox();
      return;
    }
    if (realtimeDebounceTimer) {
      clearTimeout(realtimeDebounceTimer);
    }
    realtimeDebounceTimer = setTimeout(() => {
      realtimeDebounceTimer = null;
      void get().refreshDashboard();
    }, 600);
  },
}));
