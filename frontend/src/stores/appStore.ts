"use client";

import { create } from "zustand";

import {
  apiClient,
  clearTokens,
  DashboardSummary,
  getAccessToken,
  saveTokens,
  TradeSummary,
  TradingAccount,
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
  summary: DashboardSummary | null;
  trades: TradeSummary[];
  loadingData: boolean;
  lastEventAt: number;
  setLocale: (locale: Locale) => void;
  setWsStatus: (status: WsStatus) => void;
  setSession: (access: string, refresh: string, user: UserSummary) => void;
  setSelectedAccountId: (accountId: string | null) => void;
  hydrateAuth: () => Promise<boolean>;
  refreshDashboard: () => Promise<void>;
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
  summary: null,
  trades: [],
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

  setSelectedAccountId: (selectedAccountId) => {
    set({ selectedAccountId });
    void get().refreshDashboard();
  },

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
      await get().refreshDashboard();
      return true;
    } catch {
      clearTokens();
      set({ user: null, authChecked: true });
      return false;
    }
  },

  refreshDashboard: async () => {
    const { selectedAccountId, user } = get();
    if (!user) return;
    set({ loadingData: true });
    try {
      const [acctResp, sumResp, tradesResp] = await Promise.all([
        apiClient.getAccounts(),
        apiClient.getDashboardSummary(selectedAccountId),
        apiClient.listTrades({
          account_id: selectedAccountId || undefined,
          limit: 20,
        }),
      ]);
      set({
        accounts: acctResp.data,
        summary: sumResp.data,
        trades: tradesResp.data,
        loadingData: false,
      });
    } catch {
      set({ loadingData: false });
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
      wsStatus: "disconnected",
    });
  },

  handleRealtimeEvent: (_eventType, _payload) => {
    set({ lastEventAt: Date.now() });
    if (realtimeDebounceTimer) {
      clearTimeout(realtimeDebounceTimer);
    }
    realtimeDebounceTimer = setTimeout(() => {
      realtimeDebounceTimer = null;
      void get().refreshDashboard();
    }, 600);
  },
}));
