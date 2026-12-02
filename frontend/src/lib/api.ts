export interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta: Record<string, unknown>;
  error: { code: string; message: string } | null;
}

export interface UserSummary {
  id: string;
  telegram_id: number | null;
  phone_number: string;
  username: string;
  full_name: string | null;
  locale: string;
  timezone: string;
  role: string;
  created_at: string;
}

export interface TokenPairResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_at: string;
  user: UserSummary;
}

export interface TradingAccount {
  id: string;
  broker_name: string;
  server_name: string | null;
  account_number: string;
  platform: string;
  currency: string;
  account_type: string;
  ea_api_token_prefix: string;
  initial_balance: string;
  current_balance: string;
  current_equity: string;
  last_heartbeat_at: string | null;
  is_hard_locked: boolean;
  hard_lock_until: string | null;
  hard_lock_reason: string | null;
  created_at: string;
  ea_api_token?: string;
}

export interface DashboardSummary {
  total_trades: number;
  open_trades: number;
  pending_trades: number;
  closed_trades: number;
  win_count: number;
  loss_count: number;
  breakeven_count: number;
  win_rate_pct: number;
  total_net_pnl: number;
  profit_factor: number | null;
  avg_rr_realized: number | null;
  expectancy_r: number | null;
  avg_discipline_score: number | null;
  accounts_count: number;
  connected_accounts_count: number;
  total_balance: number;
  total_equity: number;
  hud: {
    daily_hp_remaining_pct: number;
    tilt_meter_score: number;
    total_xp: number;
    level_rank: string;
    current_discipline_streak: number;
    calibration_stage: number;
    calibration_progress_pct: number;
    is_hard_locked: boolean;
    hard_lock_until: string | null;
  };
}

export interface TradeSummary {
  id: string;
  account_id: string;
  broker_ticket: number;
  symbol: string;
  direction: "BUY" | "SELL";
  order_type: string;
  status: string;
  entry_tf: string | null;
  analysis_tf: string | null;
  session: string | null;
  open_time: string | null;
  close_time: string | null;
  volume_lots: string;
  actual_entry_price: string | null;
  exit_price: string | null;
  initial_sl: string | null;
  final_sl: string | null;
  initial_tp: string | null;
  final_tp: string | null;
  net_pnl: string | null;
  rr_planned: string | null;
  rr_realized: string | null;
  rr_max_potential: string | null;
  mfe_pips: string | null;
  mae_pips: string | null;
  mfe_r: string | null;
  mae_r: string | null;
  discipline_score: number | null;
  is_imported_history: boolean;
  journal_completed: boolean;
  updated_at: string;
}

export interface TradeIntervention {
  id: string;
  event_time: string;
  intervention_type: string;
  old_sl: string | null;
  new_sl: string | null;
  old_tp: string | null;
  new_tp: string | null;
  closed_volume: string | null;
  price_at_event: string | null;
  r_at_event: string | null;
  user_justification: string | null;
}

export interface TradeMediaItem {
  id: string;
  media_type: string;
  timeframe: string | null;
  storage_path: string;
  signed_url: string | null;
  captured_at: string;
}

export interface TradeJournalEntry {
  id: string;
  trade_id: string;
  setup_id: string | null;
  setup_grade: string | null;
  htf_bias: "BULLISH" | "BEARISH" | "NEUTRAL" | null;
  htf_aligned: boolean | null;
  sl_reason: string | null;
  tp_reason: string | null;
  confidence_pct: number | null;
  emotion_before: string[] | null;
  emotion_during: string[] | null;
  emotion_after: string[] | null;
  error_category: string;
  error_tags: string[] | null;
  notes_text: string | null;
  is_completed: boolean;
  completed_via: string | null;
  updated_at: string;
}

export interface TradeDetail extends TradeSummary {
  planned_entry_price: string | null;
  slippage_points: string | null;
  spread_at_entry: string | null;
  commission: string;
  swap: string;
  gross_pnl: string | null;
  risk_amount_usd: string | null;
  risk_percent: string | null;
  entry_efficiency_pct: string | null;
  exit_efficiency_pct: string | null;
  holding_seconds: number | null;
  atr_entry: string | null;
  atr_exit: string | null;
  stop_to_atr_ratio: string | null;
  journal_entry: TradeJournalEntry | null;
  interventions: TradeIntervention[];
  media: TradeMediaItem[];
  candle_counts: Record<string, number>;
}

export interface NotificationPrefs {
  id: string;
  user_id: string;
  risk_alerts_channels: string[];
  trade_qna_channels: string[];
  debrief_channels: string[];
  scalper_throttle_enabled: boolean;
  throttle_window_mins: number;
  throttle_max_trades: number;
  registered_devices_count: number;
}

const TOKEN_KEY = "ep_access_token";
const REFRESH_KEY = "ep_refresh_token";

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL || "https://journal.samogroup.company/api/v1";
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if ((host === "localhost" || host === "127.0.0.1") && configured.includes("journal.samogroup.company")) {
      return "http://127.0.0.1:8020/api/v1";
    }
  }
  return configured.replace(/\/$/, "");
}

export function getWsBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_WS_URL || "wss://journal.samogroup.company/ws/v1";
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if ((host === "localhost" || host === "127.0.0.1") && configured.includes("journal.samogroup.company")) {
      return "ws://127.0.0.1:8020/ws/v1";
    }
  }
  return configured.replace(/\/$/, "");
}

export function saveTokens(access: string, refresh: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_KEY);
}

let refreshInFlight: Promise<string | null> | null = null;

export async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;
  const rt = getRefreshToken();
  if (!rt) return null;

  refreshInFlight = (async () => {
    try {
      const resp = await fetch(`${getApiBaseUrl()}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: rt }),
      });
      const json = (await resp.json()) as ApiEnvelope<TokenPairResponse>;
      if (!resp.ok || !json.success) {
        clearTokens();
        return null;
      }
      saveTokens(json.data.access_token, json.data.refresh_token);
      return json.data.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  auth = true,
): Promise<ApiEnvelope<T>> {
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }

  const url = `${getApiBaseUrl()}${path}`;
  let resp = await fetch(url, { ...options, headers });

  if (resp.status === 401 && auth) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      headers.set("Authorization", `Bearer ${newAccess}`);
      resp = await fetch(url, { ...options, headers });
    }
  }

  const parsed = (await resp.json()) as ApiEnvelope<T>;
  if (!resp.ok || !parsed.success) {
    throw new Error(parsed.error?.message || `HTTP ${resp.status}`);
  }
  return parsed;
}

export const apiClient = {
  login: (identifier: string, password: string) =>
    apiRequest<TokenPairResponse>(
      "/auth/login",
      { method: "POST", body: JSON.stringify({ identifier, password }) },
      false,
    ),
  magicLogin: (token: string) =>
    apiRequest<TokenPairResponse>(
      "/auth/magic-login",
      { method: "POST", body: JSON.stringify({ token }) },
      false,
    ),
  telegramMiniAppAuth: (initData: string) =>
    apiRequest<TokenPairResponse>(
      "/auth/telegram-miniapp",
      { method: "POST", body: JSON.stringify({ init_data: initData }) },
      false,
    ),
  logout: () =>
    apiRequest<{ logged_out: boolean }>("/auth/logout", {
      method: "POST",
      body: JSON.stringify({ refresh_token: getRefreshToken() }),
    }),
  changePassword: (currentPassword: string, newPassword: string) =>
    apiRequest<{ password_updated: boolean }>("/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  getMe: () => apiRequest<UserSummary>("/auth/me"),
  getAccounts: () => apiRequest<TradingAccount[]>("/accounts"),
  createAccount: (payload: {
    broker_name: string;
    account_number: string;
    platform: string;
    currency: string;
    account_type: string;
    initial_balance: number;
  }) =>
    apiRequest<TradingAccount>("/accounts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rotateAccountToken: (accountId: string) =>
    apiRequest<{ account_id: string; ea_api_token: string; ea_api_token_prefix: string }>(
      `/accounts/${accountId}/rotate-token`,
      { method: "POST" },
    ),
  getNotificationPrefs: () => apiRequest<NotificationPrefs>("/notifications/preferences"),
  updateNotificationPrefs: (payload: Partial<NotificationPrefs>) =>
    apiRequest<NotificationPrefs>("/notifications/preferences", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getDashboardSummary: (accountId?: string | null) => {
    const qs = accountId ? `?account_id=${encodeURIComponent(accountId)}` : "";
    return apiRequest<DashboardSummary>(`/dashboard/summary${qs}`);
  },
  listTrades: (params: Record<string, string | number | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") sp.set(k, String(v));
    });
    const qs = sp.toString();
    return apiRequest<TradeSummary[]>(`/trades${qs ? `?${qs}` : ""}`);
  },
  getTradeDetail: (tradeId: string) => apiRequest<TradeDetail>(`/trades/${tradeId}`),
  patchTradeJournal: (
    tradeId: string,
    payload: {
      htf_bias?: "BULLISH" | "BEARISH" | "NEUTRAL" | null;
      confidence_pct?: number | null;
      emotion_before?: string[] | null;
      sl_reason?: string | null;
      tp_reason?: string | null;
      notes_text?: string | null;
      completed_via?: "WEB" | "TELEGRAM" | "MT_PANEL" | "ANDROID";
    },
  ) =>
    apiRequest<TradeJournalEntry>(`/trades/${tradeId}/journal`, {
      method: "PATCH",
      body: JSON.stringify({ ...payload, completed_via: payload.completed_via || "WEB" }),
    }),
};
