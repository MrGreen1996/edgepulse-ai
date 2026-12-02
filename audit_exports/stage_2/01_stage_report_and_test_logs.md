# EdgePulse AI — Stage 2 Engineering Audit Report

- **Generated At (UTC):** `2026-12-02T22:39:24.124945+00:00`
- **Git Branch:** `main`
- **Commit SHA:** `0318760c441c0d388b9cff8229b0d8ba509b6963`

## 1. Executive Summary
All 9 tasks for Stage 2 (Institutional Quant Engine, RLS Hardening, What-If & Interactive Replay) have been implemented and verified:
1. **Supabase PostgreSQL RLS & Schema Hardening (`0002_rls_and_stage2_hardening.py`):** Enabled PostgreSQL Row-Level Security across all 22 application tables plus `alembic_version` (`23/23` tables), revoked public/default privileges from `anon` and `authenticated`, and added unique/composite constraints (`uq_economic_events_time_ccy_title`, `ix_post_exit_trade_window`, `ix_ghost_trades_user_status`).
2. **Pure-Python Institutional Quant Engine (`quant_engine.py`):** Stdlib-only (`math`, `statistics`, `decimal`, `datetime`) 3-level R:R & fear/greed gap analysis, MFE/MAE scatter & 80th/90th/75th optimal SL/TP percentiles, Expectancy/PF/Sharpe/Sortino/SQN/MaxDD/Disposition Ratio/Hour-Day Heatmap & Session metrics, plus Wilder ATR(14)/EMA(20/50)/ADX(14) regime auto-tagging and PDH/PDL/PSH/PSL key-level distances.
3. **Economic Calendar & News Proximity (`economic_calendar.py`, `calendar.py`):** ForexFactory JSON ingestion with idempotent upsert, 6h ARQ cron sync, symbol-currency decomposition (`EURUSD`, `XAUUSD`, indices), auto `news_proximity` tagging, and News-vs-Normal cohort analytics.
4. **Dual-Window Post-Exit Tracking & MT4/MT5 Upgrade (`ea.py`, `arq_worker.py`, `EdgePulse_Common.mqh`, `.mq4`/`.mq5`):** Scheduled delayed `FIXED_30M` (`1800s`) and `ADAPTIVE_BARS` (`min(25*tf, 72h)`) `FETCH_POST_EXIT_BARS` commands, Stop-Hunt & Left-on-Table evaluator (`/ea/events/post-exit-bars`), enhanced Near-Miss (`<= 0.20*ATR` or `<= 2*spread`), and MQL4/MQL5 `EP_StringToTimeframe` + `EA_POST_EXIT` screenshot flow.
5. **Counterfactual What-If Simulator (`what_if_engine.py`):** Interactive simulations for `SET_AND_FORGET` (chronological candle walk with conservative SL-first tie-breaker), `EXCLUDE_REVENGE_TILT`, `EXCLUDE_FILTERS`, and `FIXED_RISK` compounding.
6. **Living Playbook, Ghost Trades, Replay & Telegram `/ghost`:** Full Playbook CRUD + stats, dynamic weighted `A+/A/B/C` checklist grading, Ghost Trade ledger & hesitation cost metrics, chronological `GET /api/v1/trades/{trade_id}/replay`, and `/ghost` Telegram command.
7. **Stage 2 Frontend (`Quant Lab`, `Living Playbook`, `TradeReplayPlayer`, upgraded `TradeDrawer`):** Unlocked `/quant` and `/playbook` in `AppShell`, client-only `echarts` & `lightweight-charts` v5 visualizations with `ResizeObserver` & `.dispose()`/`.remove()` cleanup, and bilingual RTL/LTR support.
8. **Verification & Audit Export:** All Stage 1 + Stage 2 tests passing, `npx tsc --noEmit` & `npm run build` clean, live Supabase RLS `23/23` verified, and deterministic max-8 audit bundle exported.

## 2. Git Status & Diff Summary
```text
$ git status --short (exit=0)


$ git diff --stat (exit=0)

```

## 3. Verbatim Verification Outputs

### 3.1 Alembic Online Migration (`alembic upgrade head` & `alembic current`)
```text
$ C:\Mohmmad\edgepulse-ai\.venv\Scripts\alembic.exe upgrade head (exit=0)
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.

$ C:\Mohmmad\edgepulse-ai\.venv\Scripts\alembic.exe current (exit=0)
0002_rls_and_stage2_hardening (head)

INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.

--- Live Supabase RLS Verification ---
pg_class_total=23 relrowsecurity_true=23
  ai_interactions_and_debriefs: relrowsecurity=True
  alembic_version: relrowsecurity=True
  auth_tokens: relrowsecurity=True
  daily_readiness: relrowsecurity=True
  ea_command_queue: relrowsecurity=True
  economic_events: relrowsecurity=True
  gamification_profiles: relrowsecurity=True
  gamification_quests_badges: relrowsecurity=True
  ghost_trades: relrowsecurity=True
  mentor_shares_and_comments: relrowsecurity=True
  notification_preferences: relrowsecurity=True
  pending_near_misses: relrowsecurity=True
  playbooks: relrowsecurity=True
  post_exit_analyses: relrowsecurity=True
  risk_and_prop_profiles: relrowsecurity=True
  trade_candles: relrowsecurity=True
  trade_interventions: relrowsecurity=True
  trade_journal_entries: relrowsecurity=True
  trade_media: relrowsecurity=True
  trader_dna_profiles: relrowsecurity=True
  trades: relrowsecurity=True
  trading_accounts: relrowsecurity=True
  users: relrowsecurity=True
```

### 3.2 Backend & Bot Automated Tests (`pytest -v --tb=short`)
```text
$ C:\Mohmmad\edgepulse-ai\.venv\Scripts\python.exe -m pytest backend/tests -v --tb=short (exit=0)
============================= test session starts =============================
platform win32 -- Python 3.14.2, pytest-9.2.0, pluggy-1.7.0 -- C:\Mohmmad\edgepulse-ai\.venv\Scripts\python.exe
rootdir: C:\Mohmmad\edgepulse-ai\backend
configfile: pytest.ini
plugins: aiogram-3.34.0, anyio-4.16.0, asyncio-1.5.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 24 items

backend\tests\test_auth_and_security.py::test_argon2id_password_hashing PASSED [  4%]
backend\tests\test_auth_and_security.py::test_login_and_refresh_token_rotation_and_reuse_detection PASSED [  8%]
backend\tests\test_auth_and_security.py::test_magic_login_single_use_and_expiry PASSED [ 12%]
backend\tests\test_auth_and_security.py::test_telegram_miniapp_hmac_validation PASSED [ 16%]
backend\tests\test_auth_and_security.py::test_ea_api_token_authentication PASSED [ 20%]
backend\tests\test_auth_and_security.py::test_accounts_token_rotation_notifications_and_change_password PASSED [ 25%]
backend\tests\test_ea_ingestion_and_sync.py::test_ea_full_lifecycle_ingestion_and_bidirectional_journal_sync PASSED [ 29%]
backend\tests\test_health_and_schema.py::test_all_22_tables_registered_in_sqlalchemy_metadata PASSED [ 33%]
backend\tests\test_health_and_schema.py::test_health_endpoint_contract PASSED [ 37%]
backend\tests\test_hotfix_regressions.py::test_rr_realized_uses_initial_sl_before_balance_fallback PASSED [ 41%]
backend\tests\test_hotfix_regressions.py::test_zero_sl_tp_normalized_to_none_and_sl_removal_detected PASSED [ 45%]
backend\tests\test_hotfix_regressions.py::test_prev_trade_outcome_sequence_none_win_loss_be PASSED [ 50%]
backend\tests\test_hotfix_regressions.py::test_smart_scalper_throttling_counts_opens_only PASSED [ 54%]
backend\tests\test_hotfix_regressions.py::test_sync_listener_reconnects_and_resubscribes_on_redis_disconnect PASSED [ 58%]
backend\tests\test_stage2_quant_and_modules.py::test_pure_python_quant_engine_exact_metrics PASSED [ 62%]
backend\tests\test_stage2_quant_and_modules.py::test_economic_calendar_sync_idempotency_and_news_proximity PASSED [ 66%]
backend\tests\test_stage2_quant_and_modules.py::test_dual_window_post_exit_scheduling_stop_hunt_and_near_miss PASSED [ 70%]
backend\tests\test_stage2_quant_and_modules.py::test_what_if_counterfactual_scenarios PASSED [ 75%]
backend\tests\test_stage2_quant_and_modules.py::test_playbook_crud_dynamic_checklist_autograding_and_replay PASSED [ 79%]
backend\tests\test_stage2_quant_and_modules.py::test_ghost_trades_api_and_telegram_ghost_command PASSED [ 83%]
backend\tests\test_stage2_quant_and_modules.py::test_rls_migration_covers_all_23_tables PASSED [ 87%]
backend\tests\test_telegram_contact_auth.py::test_telegram_onboarding_rejects_manual_text_and_spoofed_contact_and_accepts_own_contact PASSED [ 91%]
backend\tests\test_telegram_contact_auth.py::test_backend_internal_endpoint_rejects_spoofed_contact_user_id PASSED [ 95%]
backend\tests\test_telegram_contact_auth.py::test_telegram_bidirectional_sync_and_callback_update PASSED [100%]

============================= 24 passed in 7.43s ==============================
```

### 3.3 Frontend TypeScript Check (`npx tsc --noEmit`)
```text
$ npx tsc --noEmit (exit=0)

```

### 3.4 Frontend Production Build (`npm run build`)
```text
$ npm run build (exit=0)
> edgepulse-frontend@1.0.0 build
> next build

   ▲ Next.js 15.5.29

   Creating an optimized production build ...
 ✓ Compiled successfully in 13.7s
   Linting and checking validity of types ...
   Collecting page data ...
   Generating static pages (0/11) ...
   Generating static pages (2/11) 
   Generating static pages (5/11) 
   Generating static pages (8/11) 
 ✓ Generating static pages (11/11)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                                 Size  First Load JS
┌ ○ /                                    4.34 kB         183 kB
├ ○ /_not-found                            996 B         104 kB
├ ○ /auth/magic                          1.12 kB         127 kB
├ ○ /journal                             1.99 kB         180 kB
├ ○ /login                               1.84 kB         164 kB
├ ○ /miniapp                             3.28 kB         169 kB
├ ○ /playbook                            3.66 kB         182 kB
├ ○ /quant                               11.8 kB         138 kB
└ ○ /settings                            6.41 kB         132 kB
+ First Load JS shared by all             103 kB
  ├ chunks/255-73938ce8a8eac1ad.js       46.6 kB
  ├ chunks/4bd1b696-c023c6e3521b1417.js  54.2 kB
  └ other shared chunks (total)          2.09 kB


○  (Static)  prerendered as static content
```

### 3.5 Static Placeholder, Secret & MQL Syntax Audit
```text
C:/Mohmmad/edgepulse-ai/metatrader/Include/EdgePulse_Common.mqh: parens=0 braces=0 brackets=0 int_ticket_casts=[]
C:/Mohmmad/edgepulse-ai/metatrader/MQL4/Experts/EdgePulse_Bridge.mq4: parens=0 braces=0 brackets=0 int_ticket_casts=[]
C:/Mohmmad/edgepulse-ai/metatrader/MQL5/Experts/EdgePulse_Bridge.mq5: parens=0 braces=0 brackets=0 int_ticket_casts=[]
requirements_bloat=[]
next.config.mjs=True, next.config.ts=False
```
