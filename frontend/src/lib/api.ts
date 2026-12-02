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
  checklist_snapshot?: Record<string, unknown> | null;
  is_completed: boolean;
  completed_via: string | null;
  updated_at: string;
}

export interface PostExitAnalysisItem {
  id: string;
  window_type: string;
  bars_evaluated: number;
  hit_tp_after_sl: boolean;
  max_favorable_after_exit_r: number | null;
  left_on_table_r: number | null;
  stop_hunt_distance_atr: number | null;
  ai_micro_report: string | null;
  evaluated_at?: string | null;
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
  market_regime?: Record<string, unknown> | null;
  news_proximity?: Record<string, unknown> | null;
  potential_gap?: Record<string, unknown> | null;
  post_exit_analyses?: PostExitAnalysisItem[];
  journal_entry: TradeJournalEntry | null;
  interventions: TradeIntervention[];
  media: TradeMediaItem[];
  candle_counts: Record<string, number>;
}

export interface BacktestStats {
  total_trades: number;
  win_count: number;
  loss_count: number;
  breakeven_count: number;
  win_rate_pct: number;
  buy_count: number;
  buy_win_rate_pct: number | null;
  sell_count: number;
  sell_win_rate_pct: number | null;
  expectancy_r: number | null;
  avg_win_r: number | null;
  avg_loss_r: number | null;
  avg_rr_planned: number | null;
  avg_rr_realized: number | null;
  total_r: number;
  gross_wins_usd: number;
  gross_losses_abs_usd: number;
  net_pnl_usd: number;
  profit_factor: number | null;
  profit_factor_infinite: boolean;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  sqn: number | null;
  sqn_rating: string;
  max_win_streak: number;
  max_loss_streak: number;
  current_streak: number;
  max_drawdown_usd: number;
  max_drawdown_pct: number;
  max_drawdown_r: number;
  avg_holding_win_seconds: number | null;
  avg_holding_loss_seconds: number | null;
  disposition_ratio: number | null;
  disposition_bias_flag: boolean;
  avg_entry_efficiency_pct: number | null;
  avg_exit_efficiency_pct: number | null;
  early_exit_fear_count: number;
  greed_flag_count: number;
  choked_stop_count: number;
  equity_curve: Array<{
    index: number;
    trade_id: string;
    symbol: string;
    direction: string;
    close_time: string | null;
    net_pnl: number;
    rr_realized: number | null;
    cumulative_pnl: number;
    cumulative_equity: number;
    cumulative_r: number;
    drawdown_usd: number;
    drawdown_r: number;
  }>;
  hour_heatmap: Array<{ hour: number; trades: number; win_rate_pct: number; total_r: number; net_pnl: number }>;
  day_of_week_heatmap: Array<{ day_index: number; day: string; trades: number; win_rate_pct: number; total_r: number; net_pnl: number }>;
  hour_day_matrix: Array<{ day_index: number; day: string; hour: number; trades: number; win_rate_pct: number; total_r: number; net_pnl: number }>;
  session_breakdown: Array<{ session: string; trades: number; win_rate_pct: number; expectancy_r: number | null; total_r: number; net_pnl: number }>;
}

export interface RegimeBreakdownItem {
  regime: string;
  trades: number;
  win_rate_pct: number;
  expectancy_r: number | null;
  total_r: number;
  net_pnl: number;
  avg_adx: number | null;
  choked_stops: number;
}

export interface QuantOverviewResponse {
  starting_balance: number;
  symbols_available: string[];
  backtest: BacktestStats;
  regime_breakdown: RegimeBreakdownItem[];
  news_vs_normal: {
    news_days: Record<string, number | null>;
    normal_days: Record<string, number | null>;
    delta_win_rate_pct: number;
    delta_expectancy_r: number | null;
  };
}

export interface MfeMaeResponse {
  trade_count: number;
  winner_count: number;
  scatter_points: Array<{
    trade_id: string;
    symbol: string;
    direction: string;
    status: string;
    outcome: "WIN" | "LOSS" | "BE";
    mae_r: number | null;
    mfe_r: number | null;
    rr_realized: number | null;
    net_pnl: number | null;
  }>;
  optimal_sl_80th_r: number | null;
  optimal_sl_90th_r: number | null;
  optimal_tp_median_r: number | null;
  optimal_tp_75th_r: number | null;
  baseline_expectancy_r: number | null;
  simulated_sl_expectancy_r: number | null;
  sl_expectancy_uplift_pct: number | null;
  simulated_tp_expectancy_r: number | null;
  tp_expectancy_uplift_pct: number | null;
  sl_recommendation_en: string;
  sl_recommendation_fa: string;
  tp_recommendation_en: string;
  tp_recommendation_fa: string;
}

export interface PostExitNearMissResponse {
  stop_hunt_summary: {
    total_analyzed: number;
    stop_hunts_detected: number;
    stop_hunt_rate_pct: number;
    avg_left_on_table_r: number;
    total_left_on_table_r: number;
    items: Array<PostExitAnalysisItem & { trade_id: string; broker_ticket: number; symbol: string; direction: string }>;
  };
  near_miss_summary: {
    total_near_misses: number;
    would_have_won_count: number;
    items: Array<{
      id: string;
      trade_id: string;
      broker_ticket: number;
      symbol: string;
      direction: string;
      requested_entry: number;
      closest_market_price: number | null;
      distance_points: number | null;
      distance_to_atr_ratio: number | null;
      spread_at_closest: number | null;
      would_have_hit_tp: boolean | null;
      hypothetical_rr: number | null;
      tag: string | null;
      evaluated_at: string | null;
    }>;
  };
}

export interface WhatIfResponse {
  starting_balance: number;
  real_curve: BacktestStats["equity_curve"];
  simulated_curve: BacktestStats["equity_curve"];
  real_stats: Omit<BacktestStats, "equity_curve">;
  simulated_stats: Omit<BacktestStats, "equity_curve">;
  excluded_trade_count: number;
  modified_trade_count: number;
  delta: {
    net_pnl_usd: number | null;
    total_r: number | null;
    win_rate_pct: number | null;
    expectancy_r: number | null;
    profit_factor: number | null;
    max_drawdown_usd: number | null;
    max_drawdown_r: number | null;
  };
}

export interface PlaybookChecklistItem {
  id: string;
  label: string;
  weight: number;
}

export interface PlaybookStats {
  total_trades: number;
  closed_trades: number;
  win_rate_pct: number;
  expectancy_r: number | null;
  profit_factor: number | null;
  total_r: number;
  net_pnl_usd: number;
  best_session: string | null;
  best_regime: string | null;
  best_symbol: string | null;
  grade_breakdown: Array<{ grade: string; trades: number; win_rate_pct: number; expectancy_r: number | null }>;
  regime_breakdown: RegimeBreakdownItem[];
  best_trades: Array<{ id: string; symbol: string; direction: string; net_pnl: number | null; rr_realized: number | null; setup_grade: string | null }>;
  worst_trades: Array<{ id: string; symbol: string; direction: string; net_pnl: number | null; rr_realized: number | null; setup_grade: string | null }>;
}

export interface PlaybookItem {
  id: string;
  user_id: string;
  name: string;
  style_category: string | null;
  description: string | null;
  entry_rules: Record<string, unknown> | unknown[] | null;
  exit_rules: Record<string, unknown> | unknown[] | null;
  invalidation_rules: Record<string, unknown> | unknown[] | null;
  checklist_items: PlaybookChecklistItem[];
  preferred_sessions: string[];
  preferred_symbols: string[];
  allowed_htf_tfs: string[];
  is_active: boolean;
  created_at: string | null;
  updated_at: string | null;
  stats: PlaybookStats | null;
}

export interface GhostTradeItem {
  id: string;
  user_id: string;
  account_id: string;
  symbol: string;
  direction: "BUY" | "SELL";
  setup_id: string | null;
  planned_entry: number;
  planned_sl: number;
  planned_tp: number;
  planned_rr: number | null;
  hesitation_reason: string | null;
  emotion_tag: string | null;
  status: string;
  hypothetical_r: number | null;
  cost_of_hesitation_usd: number | null;
  created_at: string | null;
  resolved_at: string | null;
}

export interface GhostTradesResponse {
  items: GhostTradeItem[];
  summary: {
    total_count: number;
    tracking_count: number;
    won_count: number;
    lost_count: number;
    missed_win_rate_pct: number;
    total_cost_of_hesitation_usd: number;
    total_hypothetical_r: number;
  };
}

export interface EconomicEventItem {
  id: string;
  event_time: string;
  currency: string;
  impact: "HIGH" | "MEDIUM";
  title: string;
  forecast: string | null;
  previous: string | null;
  actual: string | null;
  source: string;
}

export interface TradeReplayResponse {
  trade: {
    id: string;
    broker_ticket: number;
    symbol: string;
    direction: "BUY" | "SELL";
    status: string;
    entry_tf: string;
    open_time: string | null;
    close_time: string | null;
    actual_entry_price: number | null;
    exit_price: number | null;
    initial_sl: number | null;
    final_sl: number | null;
    initial_tp: number | null;
    final_tp: number | null;
    net_pnl: number | null;
    rr_planned: number | null;
    rr_realized: number | null;
    rr_max_potential: number | null;
    mfe_r: number | null;
    mae_r: number | null;
    market_regime: Record<string, unknown> | null;
    news_proximity: Record<string, unknown> | null;
  };
  candles: Array<{
    bar_time: string;
    time_unix: number;
    open: number;
    high: number;
    low: number;
    close: number;
    tick_volume: number;
    bar_phase: string;
    timeframe: string;
  }>;
  markers: Array<{
    type: string;
    time_unix: number;
    time_iso: string;
    price: number | null;
    label: string;
    direction?: string;
    old_sl?: number | null;
    new_sl?: number | null;
    rr_realized?: number | null;
  }>;
  interventions: Array<{
    id: string;
    event_time: string;
    intervention_type: string;
    old_sl: number | null;
    new_sl: number | null;
    r_at_event: number | null;
  }>;
  post_exit_analyses: PostExitAnalysisItem[];
  media: Array<{ id: string; media_type: string; timeframe: string | null; signed_url: string | null; captured_at: string }>;
  journal: {
    setup_id: string | null;
    setup_grade: string | null;
    htf_bias: string | null;
    notes_text: string | null;
  };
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
  getTradeReplay: (tradeId: string) => apiRequest<TradeReplayResponse>(`/trades/${tradeId}/replay`),
  patchTradeJournal: (
    tradeId: string,
    payload: {
      setup_id?: string | null;
      setup_grade?: "A+" | "A" | "B" | "C" | null;
      htf_bias?: "BULLISH" | "BEARISH" | "NEUTRAL" | null;
      confidence_pct?: number | null;
      emotion_before?: string[] | null;
      emotion_during?: string[] | null;
      emotion_after?: string[] | null;
      error_category?: "NONE" | "SYSTEMIC_STOP" | "HUMAN_ERROR" | null;
      error_tags?: string[] | null;
      sl_reason?: string | null;
      tp_reason?: string | null;
      notes_text?: string | null;
      checklist_snapshot?: Record<string, unknown> | null;
      completed_via?: "WEB" | "TELEGRAM" | "MT_PANEL" | "ANDROID";
    },
  ) =>
    apiRequest<TradeJournalEntry>(`/trades/${tradeId}/journal`, {
      method: "PATCH",
      body: JSON.stringify({ ...payload, completed_via: payload.completed_via || "WEB" }),
    }),
  getQuantOverview: (params: Record<string, string | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "ALL") sp.set(k, String(v));
    });
    const qs = sp.toString();
    return apiRequest<QuantOverviewResponse>(`/quant/overview${qs ? `?${qs}` : ""}`);
  },
  getQuantMfeMae: (params: Record<string, string | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "ALL") sp.set(k, String(v));
    });
    const qs = sp.toString();
    return apiRequest<MfeMaeResponse>(`/quant/mfe-mae${qs ? `?${qs}` : ""}`);
  },
  getQuantPostExitNearMiss: (params: Record<string, string | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "ALL") sp.set(k, String(v));
    });
    const qs = sp.toString();
    return apiRequest<PostExitNearMissResponse>(`/quant/post-exit-and-near-miss${qs ? `?${qs}` : ""}`);
  },
  runWhatIf: (payload: {
    account_id?: string | null;
    symbol?: string | null;
    set_and_forget?: boolean;
    exclude_revenge_tilt?: boolean;
    exclude_symbols?: string[];
    exclude_sessions?: string[];
    exclude_news_trades?: boolean;
    fixed_risk_pct?: number | null;
  }) =>
    apiRequest<WhatIfResponse>("/quant/what-if", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listPlaybooks: (activeOnly = true) =>
    apiRequest<{ items: PlaybookItem[]; total: number }>(`/playbooks?active_only=${activeOnly}`),
  createPlaybook: (payload: {
    name: string;
    style_category?: string | null;
    description?: string | null;
    entry_rules?: Record<string, unknown> | unknown[] | null;
    exit_rules?: Record<string, unknown> | unknown[] | null;
    invalidation_rules?: Record<string, unknown> | unknown[] | null;
    checklist_items?: PlaybookChecklistItem[];
    preferred_sessions?: string[];
    preferred_symbols?: string[];
    allowed_htf_tfs?: string[];
  }) =>
    apiRequest<PlaybookItem>("/playbooks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updatePlaybook: (id: string, payload: Partial<PlaybookItem>) =>
    apiRequest<PlaybookItem>(`/playbooks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deletePlaybook: (id: string) =>
    apiRequest<{ id: string; is_active: boolean; deleted: boolean }>(`/playbooks/${id}`, {
      method: "DELETE",
    }),
  listGhostTrades: (status?: string) => {
    const qs = status && status !== "ALL" ? `?status=${encodeURIComponent(status)}` : "";
    return apiRequest<GhostTradesResponse>(`/ghost-trades${qs}`);
  },
  createGhostTrade: (payload: {
    symbol: string;
    direction: "BUY" | "SELL";
    planned_entry: number;
    planned_sl: number;
    planned_tp: number;
    hesitation_reason?: string;
    emotion_tag?: string;
  }) =>
    apiRequest<GhostTradeItem>("/ghost-trades", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resolveGhostTrade: (id: string, payload: { status: "WON" | "LOST" | "EXPIRED"; hypothetical_r?: number }) =>
    apiRequest<GhostTradeItem>(`/ghost-trades/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteGhostTrade: (id: string) =>
    apiRequest<{ id: string; deleted: boolean }>(`/ghost-trades/${id}`, {
      method: "DELETE",
    }),
  listCalendarEvents: (params: Record<string, string | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "ALL") sp.set(k, v);
    });
    const qs = sp.toString();
    return apiRequest<{ items: EconomicEventItem[]; total: number }>(`/calendar/events${qs ? `?${qs}` : ""}`);
  },
  syncCalendar: () =>
    apiRequest<{ synced_count: number; skipped_low_impact: number; feed_errors: string[] }>("/calendar/sync", {
      method: "POST",
    }),
};
