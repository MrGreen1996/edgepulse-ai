import { toast } from "@/stores/toastStore";

export interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta: Record<string, unknown>;
  error: { code: string; message: string } | null;
}

export type SourceScope = "WEIGHTED" | "LIVE_ONLY" | "HISTORY_ONLY" | "ALL_UNWEIGHTED";

export interface UserSummary {
  id: string;
  telegram_id: number | null;
  phone_number: string;
  username: string;
  full_name: string | null;
  locale: string;
  timezone: string;
  role: string;
  onboarding_completed: boolean;
  tour_completed: boolean;
  history_import_consent: string;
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
  is_ea_connected: boolean;
  is_hard_locked: boolean;
  hard_lock_until: string | null;
  hard_lock_reason: string | null;
  created_at: string;
  ea_api_token?: string;
}

export interface DashboardSummary {
  source_scope?: SourceScope | string;
  live_trades_count?: number;
  history_trades_count?: number;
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
  is_ea_connected: boolean;
  last_heartbeat_at: string | null;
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
  data_source?: string;
  mfe_precision?: string;
  analytics_weight?: string | number;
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

export interface VisionAuditResult {
  alignment_score: number;
  verdict: "ALIGNED" | "PARTIAL" | "CONTRADICTS";
  visual_observations: string[];
  rule_violations: string[];
  coaching_note_fa: string;
  coaching_note_en: string;
  discipline_score?: number | null;
}

export interface MentorCommentItem {
  id: string;
  trade_id?: string | null;
  mentor_name: string;
  comment_text: string;
  created_at: string | null;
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
  exit_reason: string | null;
  exit_reason_custom: string | null;
  confidence_pct: number | null;
  emotion_before: string[] | null;
  emotion_during: string[] | null;
  emotion_after: string[] | null;
  error_category: string;
  error_tags: string[] | null;
  notes_text: string | null;
  voice_transcript?: string | null;
  voice_storage_path?: string | null;
  ai_vision_audit?: VisionAuditResult | null;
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
  ai_micro_report_fa?: string | null;
  ai_micro_report_en?: string | null;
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
  mentor_comments?: MentorCommentItem[];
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

export interface VoiceToJournalResponse {
  trade_id: string;
  symbol: string;
  direction: string;
  setup_id: string | null;
  setup_name: string | null;
  voice_storage_path: string;
  discipline_score: number | null;
  transcript: string;
  htf_bias: "BULLISH" | "BEARISH" | "NEUTRAL" | null;
  htf_aligned: boolean | null;
  confidence_pct: number | null;
  emotion_before: string[];
  emotion_during: string[];
  emotion_after: string[];
  sl_reason: string | null;
  tp_reason: string | null;
  error_category: string;
  error_tags: string[];
  notes_text: string | null;
}

export interface FlightCheckResponse {
  verdict: "GREEN" | "YELLOW" | "RED";
  readiness_score: number;
  risk_check_ok: boolean;
  news_check_ok: boolean;
  playbook_check_ok: boolean;
  warnings: string[];
  forced_guardrails: string[];
  summary_fa: string;
  summary_en: string;
  news_proximity?: Record<string, unknown>;
  risk_snapshot?: {
    daily_hp_remaining_pct: number;
    tilt_meter_score: number;
    is_hard_locked: boolean;
  };
}

export interface DebriefResult {
  period_type: string;
  biggest_strength_fa: string;
  biggest_strength_en: string;
  biggest_leak_title: string;
  biggest_leak_usd: number;
  biggest_leak_r: number;
  prescription_rules: string[];
  suggested_quest: {
    code: string;
    title_fa: string;
    title_en: string;
    criteria_type: string;
    target_count: number;
    xp_reward: number;
  };
  created_quest_id?: string | null;
  telemetry?: Record<string, unknown>;
}

export interface DebriefHistoryItem {
  id: string;
  interaction_type: string;
  channel: string;
  structured_response: DebriefResult;
  model_used: string | null;
  tokens_used: number | null;
  created_at: string | null;
}

export interface EdgeChatResponse {
  question: string;
  answer_markdown: string;
  tool_data_used: Array<{ tool: string; args: Record<string, unknown>; result: unknown }>;
  chart_spec: {
    type: "bar" | "line";
    title: string;
    labels: string[];
    values: number[];
  } | null;
}

export interface RealityGapReport {
  generated_at: string;
  total_trades_analyzed: number;
  reality_gap_count: number;
  gaps: Array<{
    metric: string;
    severity: "HIGH" | "MEDIUM" | "LOW";
    declared_value: string;
    observed_value: string;
    message_fa: string;
    message_en: string;
  }>;
  summary_fa: string;
  summary_en: string;
}

export interface TraderDnaSnapshot {
  calibration_stage: number;
  total_tracked_trades: number;
  calibration_progress_pct: number;
  friction_mode: string;
  archetype_label: string | null;
  declared_profile: Record<string, unknown> | null;
  observed_profile: Record<string, unknown> | null;
  reality_gap_report: RealityGapReport | null;
  tone_preference: string;
}

export interface OnboardingQuizResponse {
  dna_id: string;
  calibration_stage: number;
  calibration_progress_pct: number;
  archetype_label: string;
  declared_profile: Record<string, unknown>;
  starter_playbooks: Array<{
    name: string;
    style_category: string;
    description: string;
    preferred_sessions: string[];
  }>;
}

export interface DailyReadinessSnapshot {
  trade_date: string;
  checked_in: boolean;
  sleep_score: number | null;
  stress_score: number | null;
  focus_score: number | null;
  readiness_index: number | null;
  daily_focus_rule: string;
  daily_focus_rule_fa?: string;
  daily_focus_rule_en?: string;
  notes: string | null;
  checked_in_via: string | null;
  active_quests: Array<{
    id: string;
    code: string;
    title: string;
    progress_current: number;
    progress_target: number;
    xp_reward: number;
  }>;
  upcoming_news: Array<{
    id: string;
    event_time: string | null;
    currency: string;
    impact: string;
    title: string;
  }>;
}

export interface GamificationOverview {
  profile: {
    total_xp: number;
    next_rank_xp: number;
    level_rank: string;
    league_tier: string;
    current_discipline_streak: number;
    longest_discipline_streak: number;
    current_journal_streak: number;
    tilt_meter_score: number;
    daily_hp_remaining_pct: number;
  };
  quests: Array<{
    id: string;
    code: string;
    title: string;
    title_fa?: string;
    title_en?: string;
    description: string | null;
    progress_current: number;
    progress_target: number;
    status: string;
    xp_reward: number;
    expires_at: string | null;
    earned_at: string | null;
  }>;
  badges: Array<{
    id: string;
    code: string;
    title: string;
    title_fa?: string;
    title_en?: string;
    description: string | null;
    description_fa?: string | null;
    description_en?: string | null;
    xp_reward: number;
    earned_at: string | null;
  }>;
  recent_scores: Array<{
    trade_id: string;
    symbol: string;
    direction: string;
    discipline_score: number;
    xp_awarded: number;
    close_time: string | null;
  }>;
}

export interface LeaderboardRow {
  rank: number;
  handle: string;
  is_self: boolean;
  level_rank: string;
  league_tier: string;
  avg_discipline_score: number;
  total_xp: number;
  total_r: number;
  discipline_streak: number;
}

export interface RiskPropProfile {
  id: string;
  account_id: string;
  daily_loss_limit_pct: number;
  daily_profit_target_pct: number | null;
  weekly_loss_limit_pct: number | null;
  monthly_loss_limit_pct: number | null;
  max_total_dd_pct: number;
  max_risk_per_trade_pct: number;
  prop_firm_name: string | null;
  dd_calculation_basis: "balance" | "equity" | "higher_of_both" | "trailing_eod";
  reset_timezone: string;
  phase_target_pct: number | null;
  consistency_rule_pct: number | null;
  news_restriction_mins: number;
  enforcement_mode: "SOFT_ALERT" | "HARD_LOCK";
  cooldown_minutes_default: number;
  allowed_trading_hours: Record<string, unknown> | null;
}

export interface RiskAccountStatus {
  account_id: string;
  dd_calculation_basis: string;
  daily_dd_pct: number;
  daily_loss_limit_pct: number;
  daily_hp_remaining_pct: number;
  total_dd_pct: number;
  max_total_dd_pct: number;
  phase_progress_pct: number | null;
  consistency_max_day_share_pct: number | null;
  consistency_ok: boolean;
  in_news_blackout: boolean;
  next_high_news_mins: number | null;
  next_high_news_title: string | null;
  tilt_meter_score: number;
  tilt_signals: Array<{
    code: string;
    severity: string;
    points: number;
    detail: string;
    detail_fa?: string;
    detail_en?: string;
  }>;
  consecutive_losses: number;
  enforcement_mode: string;
  is_hard_locked: boolean;
  hard_lock_until: string | null;
  hard_lock_reason: string | null;
  auto_triggered_lock: boolean;
}

export interface MentorShareSummary {
  id: string;
  scope: string;
  hide_balance: boolean;
  expires_at: string | null;
  created_at: string | null;
}

export interface MentorShareCreated {
  id: string;
  share_token: string;
  public_url: string;
  scope: string;
  hide_balance: boolean;
  expires_at: string | null;
}

export interface MentorPublicView {
  share: {
    scope: string;
    hide_balance: boolean;
    expires_at: string | null;
  };
  metrics: {
    username: string;
    level_rank: string;
    league_tier: string;
    total_xp: number;
    current_discipline_streak: number;
    closed_trades: number;
    win_rate_pct: number;
    expectancy_r: number | null;
    profit_factor: number | null;
    total_r: number;
    avg_discipline_score: number | null;
  };
  playbooks: Array<{ id: string; name: string; style_category: string | null }>;
  trades: Array<{
    id: string;
    symbol: string;
    direction: string;
    status: string;
    session: string | null;
    open_time: string | null;
    close_time: string | null;
    rr_planned: number | null;
    rr_realized: number | null;
    rr_max_potential: number | null;
    discipline_score: number | null;
    setup_grade: string | null;
    notes_text: string | null;
    net_pnl?: number | null;
  }>;
  comments: MentorCommentItem[];
}

export interface SubscriptionPlanItem {
  id: string;
  code: string;
  name_fa: string;
  name_en: string;
  description_fa: string | null;
  description_en: string | null;
  price_usd: number;
  price_irr: number | null;
  billing_cycle: string;
  max_trading_accounts: number;
  monthly_ai_requests: number;
  features_json: Record<string, boolean>;
  sort_order: number;
  is_active: boolean;
}

export interface UserSubscriptionInfo {
  id: string;
  status: string;
  starts_at: string | null;
  expires_at: string | null;
  quota_reset_at: string | null;
  ai_requests_used_this_month: number;
  monthly_ai_requests: number;
  ai_requests_remaining: number | null;
  max_trading_accounts: number;
  accounts_used?: number;
  plan_code: string;
  plan: SubscriptionPlanItem;
}

export interface NotificationInboxItem {
  id: string;
  category: string;
  title: string;
  body_text: string;
  media_type: string;
  media_filename: string | null;
  media_url: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string | null;
}

export interface NotificationInboxResponse {
  items: NotificationInboxItem[];
  unread_count: number;
  total: number;
  page: number;
  page_size: number;
}

export interface AdminOverviewResponse {
  total_users: number;
  active_users: number;
  blocked_users: number;
  total_accounts: number;
  connected_accounts_now: number;
  total_trades: number;
  live_trades_count: number;
  history_trades_count: number;
  ai_calls_30d: number;
  tokens_used_30d: number;
  daily_ai_usage: Array<{ date: string; ai_calls: number; tokens: number }>;
  plan_breakdown: Array<{ plan_code: string; users_count: number }>;
  total_broadcasts: number;
}

export interface AdminUserItem {
  id: string;
  username: string;
  full_name: string | null;
  phone_number: string;
  telegram_id: number | null;
  locale: string;
  role: string;
  is_active: boolean;
  blocked_reason: string | null;
  onboarding_completed: boolean;
  history_import_consent: string;
  last_active_at: string | null;
  created_at: string | null;
  accounts_count: number;
  trades_count: number;
  ai_calls_total: number;
  plan_code: string;
  plan_name_en: string;
  plan_name_fa: string;
  subscription_status: string;
  ai_requests_used_this_month: number;
  monthly_ai_requests: number;
  max_trading_accounts: number;
  expires_at: string | null;
}

export interface AdminBroadcastItem {
  id: string;
  audience_type: string;
  target_user_id: string | null;
  target_plan_code: string | null;
  media_type: string;
  title: string;
  body_text: string;
  media_filename: string | null;
  channels: string[];
  total_recipients: number;
  telegram_sent_count: number;
  telegram_failed_count: number;
  created_at: string | null;
}

export interface AdminAuditLogItem {
  id: string;
  admin_user_id: string | null;
  action: string;
  target_type: string;
  target_id: string;
  details_json: Record<string, unknown> | null;
  created_at: string | null;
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
  const mutates = Boolean(options.method && !["GET", "HEAD"].includes(options.method.toUpperCase()));
  const feedback = mutates && !/\/auth\/(refresh|telegram-miniapp|tour-completed)/.test(path);
  const isFa = typeof document !== "undefined" && document.documentElement.lang === "fa";
  try {
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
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
  if (feedback) {
    const message = options.method === "DELETE" ? (isFa ? "حذف شد" : "Deleted successfully")
      : /journal/.test(path) ? (isFa ? "ژورنال ذخیره شد" : "Journal saved")
      : /unlock/.test(path) ? (isFa ? "قفل غیرفعال شد" : "Account unlocked")
      : /cooldown/.test(path) ? (isFa ? "قفل محافظ فعال شد" : "Guard lock activated")
      : /history-sync|calendar\/sync|request-screenshot/.test(path) ? (isFa ? "درخواست همگام‌سازی ثبت شد" : "Sync request queued")
      : (isFa ? "عملیات با موفقیت انجام شد" : "Action completed successfully");
    toast.success(message);
  }
  return parsed;
  } catch (error) {
    if (feedback) toast.error(error instanceof Error ? error.message : (isFa ? "خطای ارتباط با سرور" : "Unable to reach the server"));
    throw error;
  }
}

export async function apiBlobRequest(path: string, auth = true): Promise<Blob> {
  const headers = new Headers();
  if (auth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  const url = `${getApiBaseUrl()}${path}`;
  let resp = await fetch(url, { headers });
  if (resp.status === 401 && auth) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      headers.set("Authorization", `Bearer ${newAccess}`);
      resp = await fetch(url, { headers });
    }
  }
  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status}`);
  }
  return await resp.blob();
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
  getDashboardSummary: (accountId?: string | null, sourceScope: SourceScope = "WEIGHTED") => {
    const sp = new URLSearchParams();
    if (accountId) sp.set("account_id", accountId);
    if (sourceScope) sp.set("source_scope", sourceScope);
    const qs = sp.toString();
    return apiRequest<DashboardSummary>(`/dashboard/summary${qs ? `?${qs}` : ""}`);
  },
  markTourCompleted: () =>
    apiRequest<{ tour_completed: boolean; user: UserSummary }>("/auth/tour-completed", { method: "POST" }),
  triggerAccountHistorySync: (accountId: string) =>
    apiRequest<{ command_id: string; account_id: string; command_type: string; status: string; already_queued: boolean }>(
      `/accounts/${accountId}/trigger-history-sync`,
      { method: "POST" },
    ),
  submitOnboardingHistoryConsent: (consent: "ACCEPTED" | "DECLINED", accountId?: string | null) =>
    apiRequest<{ consent: string; onboarding_completed: boolean; queued_commands: Array<Record<string, unknown>> }>(
      "/ai/onboarding/history-consent",
      {
        method: "POST",
        body: JSON.stringify({ consent, account_id: accountId || null }),
      },
    ),
  getMySubscription: () => apiRequest<UserSubscriptionInfo>("/subscriptions/me"),
  listPublicPlans: () => apiRequest<{ items: SubscriptionPlanItem[] }>("/subscriptions/plans"),
  getNotificationInbox: (page = 1, pageSize = 20, unreadOnly = false) =>
    apiRequest<NotificationInboxResponse>(
      `/notifications/inbox?page=${page}&page_size=${pageSize}&unread_only=${unreadOnly}`,
    ),
  markNotificationRead: (notificationId: string) =>
    apiRequest<{ id: string; is_read: boolean }>(`/notifications/inbox/${notificationId}/read`, {
      method: "POST",
    }),
  markAllNotificationsRead: () =>
    apiRequest<{ marked_all_read: boolean }>("/notifications/inbox/read-all", {
      method: "POST",
    }),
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
  requestTradeScreenshot: (tradeId: string) =>
    apiRequest<{ command_id: string; command_type: string; trade_id: string; status: string }>(
      `/trades/${tradeId}/request-screenshot`,
      { method: "POST" },
    ),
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
      exit_reason?: string | null;
      exit_reason_custom?: string | null;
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
    source_scope?: SourceScope;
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
  voiceToJournal: (file: Blob, filename: string, tradeId?: string | null) => {
    const fd = new FormData();
    fd.append("file", file, filename);
    if (tradeId) fd.append("trade_id", tradeId);
    fd.append("channel", "WEB");
    return apiRequest<VoiceToJournalResponse>("/ai/voice-to-journal", {
      method: "POST",
      body: fd,
    });
  },
  runVisionAudit: (tradeId: string) =>
    apiRequest<VisionAuditResult>(`/ai/vision-audit/${tradeId}`, {
      method: "POST",
    }),
  runFlightCheck: (payload: {
    symbol: string;
    direction: "BUY" | "SELL";
    setup_id?: string | null;
    entry_price?: number | null;
    sl_price?: number | null;
    tp_price?: number | null;
    risk_pct?: number | null;
    idea_text?: string | null;
    file?: File | null;
  }) => {
    if (payload.file) {
      const fd = new FormData();
      fd.append("symbol", payload.symbol);
      fd.append("direction", payload.direction);
      if (payload.setup_id) fd.append("setup_id", payload.setup_id);
      if (payload.entry_price) fd.append("entry_price", String(payload.entry_price));
      if (payload.sl_price) fd.append("sl_price", String(payload.sl_price));
      if (payload.tp_price) fd.append("tp_price", String(payload.tp_price));
      if (payload.risk_pct) fd.append("risk_pct", String(payload.risk_pct));
      if (payload.idea_text) fd.append("idea_text", payload.idea_text);
      fd.append("file", payload.file);
      return apiRequest<FlightCheckResponse>("/ai/flight-check", {
        method: "POST",
        body: fd,
      });
    }
    const { file: _omit, ...jsonBody } = payload;
    return apiRequest<FlightCheckResponse>("/ai/flight-check", {
      method: "POST",
      body: JSON.stringify(jsonBody),
    });
  },
  generateDebrief: (periodDays = 7) =>
    apiRequest<DebriefResult>("/ai/debrief", {
      method: "POST",
      body: JSON.stringify({ period_days: periodDays }),
    }),
  listDebriefs: () => apiRequest<{ items: DebriefHistoryItem[] }>("/ai/debriefs"),
  askEdgeChat: (question: string) =>
    apiRequest<EdgeChatResponse>("/ai/chat", {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  getTraderDna: () => apiRequest<TraderDnaSnapshot>("/ai/dna"),
  submitOnboardingQuiz: (payload: {
    trading_style: "SCALPING" | "DAY_TRADING" | "SWING";
    timeframes: string[];
    markets: string[];
    declared_max_risk_pct: number;
    preferred_sessions: string[];
    account_type: "personal" | "prop_challenge" | "prop_funded" | "demo";
    tone_preference: "strict" | "balanced" | "supportive";
    q1: number;
    q2: number;
    q3: number;
    q4: number;
    q5: number;
    q6: number;
    q7: number;
    q8: number;
    complete_onboarding?: boolean;
  }) =>
    apiRequest<OnboardingQuizResponse>("/ai/dna/quiz", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  computeRealityGap: () =>
    apiRequest<RealityGapReport>("/ai/dna/reality-gap", {
      method: "POST",
    }),
  submitDailyReadiness: (payload: {
    sleep_score: number;
    stress_score: number;
    focus_score: number;
    notes?: string | null;
    checked_in_via?: "WEB" | "TELEGRAM" | "MINIAPP" | "ANDROID";
  }) =>
    apiRequest<DailyReadinessSnapshot>("/ai/daily-readiness", {
      method: "POST",
      body: JSON.stringify({ ...payload, checked_in_via: payload.checked_in_via || "WEB" }),
    }),
  getTodayReadiness: () => apiRequest<DailyReadinessSnapshot>("/ai/daily-readiness/today"),
  getGamificationOverview: () => apiRequest<GamificationOverview>("/gamification/overview"),
  getLeaderboard: (limit = 25) => apiRequest<{ items: LeaderboardRow[] }>(`/gamification/leaderboard?limit=${limit}`),
  getRiskProfile: (accountId: string) => apiRequest<RiskPropProfile>(`/risk/profiles/${accountId}`),
  putRiskProfile: (accountId: string, payload: Omit<RiskPropProfile, "id" | "account_id">) =>
    apiRequest<RiskPropProfile>(`/risk/profiles/${accountId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getRiskStatus: (accountId: string) => apiRequest<RiskAccountStatus>(`/risk/accounts/${accountId}/status`),
  activateCooldown: (accountId: string, durationMinutes: number, reason = "MANUAL_COOLDOWN") =>
    apiRequest<{
      account_id: string;
      is_hard_locked: boolean;
      hard_lock_until: string | null;
      hard_lock_reason: string | null;
      command_id: string;
      command_type: string;
    }>(`/risk/accounts/${accountId}/cooldown`, {
      method: "POST",
      body: JSON.stringify({ duration_minutes: durationMinutes, reason }),
    }),
  unlockAccount: (accountId: string) =>
    apiRequest<{ account_id: string; is_hard_locked: boolean; command_id: string; command_type: string }>(
      `/risk/accounts/${accountId}/unlock`,
      { method: "POST" },
    ),
  listMentorShares: () => apiRequest<{ items: MentorShareSummary[] }>("/mentor/shares"),
  createMentorShare: (payload: {
    scope: "FULL_JOURNAL" | "PLAYBOOK_ONLY" | "VERIFIED_CARD";
    hide_balance: boolean;
    expires_days: number | null;
  }) =>
    apiRequest<MentorShareCreated>("/mentor/shares", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  revokeMentorShare: (shareId: string) =>
    apiRequest<{ id: string; revoked: boolean }>(`/mentor/shares/${shareId}`, {
      method: "DELETE",
    }),
  fetchVerifiedCardBlob: (format: "svg" | "png") =>
    apiBlobRequest(`/mentor/verified-card?format=${format}`, true),
  getPublicMentorView: (token: string) =>
    apiRequest<MentorPublicView>(`/mentor/public/${encodeURIComponent(token)}`, {}, false),
  postPublicMentorComment: (token: string, payload: { mentor_name: string; trade_id: string; comment_text: string }) =>
    apiRequest<MentorCommentItem>(
      `/mentor/public/${encodeURIComponent(token)}/comments`,
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),
  getAdminOverview: () => apiRequest<AdminOverviewResponse>("/admin/overview"),
  listAdminUsers: (params: { q?: string; role?: string; is_active?: string; plan_code?: string; page?: number; page_size?: number }) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "ALL") sp.set(k, String(v));
    });
    return apiRequest<{ items: AdminUserItem[]; total: number; page: number; page_size: number }>(
      `/admin/users?${sp.toString()}`,
    );
  },
  blockAdminUser: (userId: string, reason?: string) =>
    apiRequest<{ user_id: string; is_active: boolean; blocked_reason: string }>(`/admin/users/${userId}/block`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || null }),
    }),
  unblockAdminUser: (userId: string) =>
    apiRequest<{ user_id: string; is_active: boolean }>(`/admin/users/${userId}/unblock`, {
      method: "POST",
    }),
  updateAdminUserRole: (userId: string, role: "trader" | "admin") =>
    apiRequest<{ user_id: string; role: string }>(`/admin/users/${userId}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),
  patchAdminUser: (
    userId: string,
    payload: {
      full_name?: string | null;
      locale?: "fa" | "en";
      timezone?: string;
      role?: "trader" | "admin";
      is_active?: boolean;
    },
  ) =>
    apiRequest<{
      id: string;
      full_name: string | null;
      locale: string;
      timezone: string;
      role: string;
      is_active: boolean;
    }>(`/admin/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  assignAdminUserSubscription: (
    userId: string,
    payload: { plan_code: string; expires_days?: number | null; admin_notes?: string | null; reset_quota?: boolean },
  ) =>
    apiRequest<{ subscription_id: string; plan_code: string }>(`/admin/users/${userId}/subscription`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteAdminUser: (userId: string) =>
    apiRequest<{ deleted: boolean; user_id: string }>(`/admin/users/${userId}`, {
      method: "DELETE",
    }),
  listAdminPlans: () => apiRequest<{ items: SubscriptionPlanItem[] }>("/admin/plans"),
  createAdminPlan: (payload: Partial<SubscriptionPlanItem> & { code: string; name_fa: string; name_en: string }) =>
    apiRequest<SubscriptionPlanItem>("/admin/plans", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateAdminPlan: (planId: string, payload: Partial<SubscriptionPlanItem>) =>
    apiRequest<SubscriptionPlanItem>(`/admin/plans/${planId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  sendAdminBroadcastJson: (payload: {
    audience_type: "ALL" | "PLAN" | "USER" | "ACTIVE_ONLY" | "EA_CONNECTED";
    target_user_id?: string | null;
    target_plan_code?: string | null;
    media_type: "TEXT";
    title: string;
    body_text: string;
    channels: string[];
  }) =>
    apiRequest<AdminBroadcastItem>("/admin/broadcasts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sendAdminBroadcastMultipart: (formData: FormData) =>
    apiRequest<AdminBroadcastItem>("/admin/broadcasts", {
      method: "POST",
      body: formData,
    }),
  listAdminBroadcasts: (page = 1) =>
    apiRequest<{ items: AdminBroadcastItem[]; total: number; page: number; page_size: number }>(
      `/admin/broadcasts?page=${page}&page_size=20`,
    ),
  listAdminAuditLogs: (page = 1) =>
    apiRequest<{ items: AdminAuditLogItem[]; total: number; page: number; page_size: number }>(
      `/admin/audit-logs?page=${page}&page_size=30`,
    ),
  downloadAdminExportCsv: (kind: "users" | "trades") =>
    apiBlobRequest(`/admin/exports/${kind}.csv`, true),
};
