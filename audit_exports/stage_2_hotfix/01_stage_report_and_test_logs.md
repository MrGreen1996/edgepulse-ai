# EdgePulse AI — Stage 2.1 Surgical Hotfix Audit Report

- **Generated At (UTC):** `2026-12-02T22:58:55.489397+00:00`
- **Git Branch:** `main`
- **Commit SHA:** `96902a1935997c1908b764aca8a51b93d418108e`

## 1. Executive Summary
All 5 Stage 2.1 production audit & VPS OOM hotfixes were completed cleanly while preserving all Stage 1 & Stage 2 functionality:
1. **Windows VPS `next build` OOM Fix:** Switched `frontend/src/components/quant/EChartsBox.tsx` to modular tree-shaken `echarts/core` + `echarts/charts` (`LineChart`, `BarChart`, `HeatmapChart`, `ScatterChart`) + `echarts/components` + `CanvasRenderer`; configured `frontend/next.config.mjs` for single-CPU low-memory builds; and updated `.github/workflows/deploy-windows-vps.yml` Gate 2 with `--max-old-space-size=1024`, `UV_THREADPOOL_SIZE=2`, strict pre-build `tsc --noEmit`, and temporary `EdgePulse-Web` stop/restore guard during `npm run build`.
2. **Visible Card Headings:** Fixed `frontend/src/components/ui/card.tsx` to destructure `title`, `subtitle`, and `action` props into a visible institutional header instead of leaking `title` onto the outer `<div>`.
3. **Post-Exit `close_time` Integrity & MQL Clamp:** Added strict `bar_time >= close_time` filtering in `quant_engine.evaluate_post_exit_bars` and `POST /api/v1/ea/events/post-exit-bars` (before persisting candles), and clamped `bars_count` (`MathMax(5, MathMin(60, barsCount))`) in `EdgePulse_Bridge.mq4` and `EdgePulse_Bridge.mq5`.
4. **Ghost Trade Delete, Auth Guards & Marker Snapping:** Added `DELETE /api/v1/ghost-trades/{ghost_id}` + frontend delete action, gated `/quant` and `/playbook` data loaders on `user`, and snapped replay markers cleanly onto real visible candlesticks in `TradeReplayPlayer.tsx`.
5. **Regression Tests & Audit Bundle:** Added deterministic regression tests covering pre-exit bar filtering and ghost deletion ownership isolation (`26 passed`), verified low-memory `next build`, and exported `audit_exports/stage_2_hotfix/`.

## 2. Git Status & Diff Summary
```text
$ git status --short (exit=0)


$ git diff --stat (exit=0)

```

## 3. Verbatim Verification Outputs

### 3.1 Alembic Online Migration (`alembic upgrade head` & `alembic current`)
```text
Not supplied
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
collecting ... collected 26 items

backend\tests\test_auth_and_security.py::test_argon2id_password_hashing PASSED [  3%]
backend\tests\test_auth_and_security.py::test_login_and_refresh_token_rotation_and_reuse_detection PASSED [  7%]
backend\tests\test_auth_and_security.py::test_magic_login_single_use_and_expiry PASSED [ 11%]
backend\tests\test_auth_and_security.py::test_telegram_miniapp_hmac_validation PASSED [ 15%]
backend\tests\test_auth_and_security.py::test_ea_api_token_authentication PASSED [ 19%]
backend\tests\test_auth_and_security.py::test_accounts_token_rotation_notifications_and_change_password PASSED [ 23%]
backend\tests\test_ea_ingestion_and_sync.py::test_ea_full_lifecycle_ingestion_and_bidirectional_journal_sync PASSED [ 26%]
backend\tests\test_health_and_schema.py::test_all_22_tables_registered_in_sqlalchemy_metadata PASSED [ 30%]
backend\tests\test_health_and_schema.py::test_health_endpoint_contract PASSED [ 34%]
backend\tests\test_hotfix_regressions.py::test_rr_realized_uses_initial_sl_before_balance_fallback PASSED [ 38%]
backend\tests\test_hotfix_regressions.py::test_zero_sl_tp_normalized_to_none_and_sl_removal_detected PASSED [ 42%]
backend\tests\test_hotfix_regressions.py::test_prev_trade_outcome_sequence_none_win_loss_be PASSED [ 46%]
backend\tests\test_hotfix_regressions.py::test_smart_scalper_throttling_counts_opens_only PASSED [ 50%]
backend\tests\test_hotfix_regressions.py::test_sync_listener_reconnects_and_resubscribes_on_redis_disconnect PASSED [ 53%]
backend\tests\test_stage2_quant_and_modules.py::test_pure_python_quant_engine_exact_metrics PASSED [ 57%]
backend\tests\test_stage2_quant_and_modules.py::test_economic_calendar_sync_idempotency_and_news_proximity PASSED [ 61%]
backend\tests\test_stage2_quant_and_modules.py::test_dual_window_post_exit_scheduling_stop_hunt_and_near_miss PASSED [ 65%]
backend\tests\test_stage2_quant_and_modules.py::test_what_if_counterfactual_scenarios PASSED [ 69%]
backend\tests\test_stage2_quant_and_modules.py::test_playbook_crud_dynamic_checklist_autograding_and_replay PASSED [ 73%]
backend\tests\test_stage2_quant_and_modules.py::test_ghost_trades_api_and_telegram_ghost_command PASSED [ 76%]
backend\tests\test_stage2_quant_and_modules.py::test_rls_migration_covers_all_23_tables PASSED [ 80%]
backend\tests\test_stage2_quant_and_modules.py::test_post_exit_ignores_pre_exit_candles_before_close_time PASSED [ 84%]
backend\tests\test_stage2_quant_and_modules.py::test_ghost_trade_delete_ownership_isolation PASSED [ 88%]
backend\tests\test_telegram_contact_auth.py::test_telegram_onboarding_rejects_manual_text_and_spoofed_contact_and_accepts_own_contact PASSED [ 92%]
backend\tests\test_telegram_contact_auth.py::test_backend_internal_endpoint_rejects_spoofed_contact_user_id PASSED [ 96%]
backend\tests\test_telegram_contact_auth.py::test_telegram_bidirectional_sync_and_callback_update PASSED [100%]

============================= 26 passed in 6.20s ==============================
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
   - Experiments (use with caution):
     · cpus: 1
     ⨯ webpackBuildWorker

   Creating an optimized production build ...
 ✓ Compiled successfully in 15.3s
   Skipping validation of types
   Skipping linting
   Collecting page data ...
   Generating static pages (0/11) ...
   Generating static pages (2/11) 
   Generating static pages (5/11) 
   Generating static pages (8/11) 
 ✓ Generating static pages (11/11)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                                 Size  First Load JS
┌ ○ /                                    4.36 kB         183 kB
├ ○ /_not-found                             1 kB         104 kB
├ ○ /auth/magic                          1.14 kB         127 kB
├ ○ /journal                                2 kB         181 kB
├ ○ /login                               1.85 kB         164 kB
├ ○ /miniapp                             3.29 kB         169 kB
├ ○ /playbook                            3.68 kB         182 kB
├ ○ /quant                               12.2 kB         138 kB
└ ○ /settings                            6.44 kB         133 kB
+ First Load JS shared by all             103 kB
  ├ chunks/255-d1a5c4d6b601e986.js       46.3 kB
  ├ chunks/4bd1b696-409494caf8c83275.js  54.2 kB
  └ other shared chunks (total)          2.21 kB


○  (Static)  prerendered as static content
```

### 3.5 Static Placeholder, Secret & MQL Syntax Audit
```text
C:/Mohmmad/edgepulse-ai/metatrader/Include/EdgePulse_Common.mqh: parens=0 braces=0 brackets=0 int_ticket_casts=[]
C:/Mohmmad/edgepulse-ai/metatrader/MQL4/Experts/EdgePulse_Bridge.mq4: parens=0 braces=0 brackets=0 int_ticket_casts=[]
C:/Mohmmad/edgepulse-ai/metatrader/MQL5/Experts/EdgePulse_Bridge.mq5: parens=0 braces=0 brackets=0 int_ticket_casts=[]
todo_fixme_mockdata_hits=[]
next.config.mjs=True, next.config.ts=False
```
