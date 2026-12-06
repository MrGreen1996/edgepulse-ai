# EdgePulse AI — Stage 3.2 Surgical Hotfix Audit

Generated at (UTC): 2026-12-06T17:36:09.768321+00:00

Verified source commit (pushed to origin/main): `576453d1e90e5a277c6bfd85b17475839e5ecdd3`

## Hotfix checklist
Scope: the five authorized Stage 3.2 fixes; base origin/main was 5d6adcbda4472f7b13ac347ae16257246a805daf. Eight implementation/test/exporter files changed. All original 73 backend tests and 5 frontend tests remain passing.

FIX 1 PASS - metatrader/Include/EdgePulse_Common.mqh: all 24 references to the 12 requested extra timeframe constants in EP_TimeframeToString and EP_StringToTimeframe are enclosed by explicit #ifdef __MQL5__ blocks. Baseline MT4 timeframes remain outside those blocks.
FIX 2 PASS - metatrader/Include/EdgePulse_Common.mqh: EP_CaptureAnnotatedShot now invokes only the phase-aware EP_ShiftChartForTradeContext. POST_EXIT and absent entry timestamps select the latest bars without a zero-time iBarShift. CLOSE uses both entry/exit indexes, 20% historical context, right padding, and scale-2 zoom/recalculation for long trades. OPEN/OPEN HTF retain 20% backward context. Current-chart autoscroll is restored. The readiness loop warms TimeCurrent() when the anchor is absent. Temporary-chart cleanup and bounded readiness remain preserved.
FIX 3 PASS - metatrader/MQL4/Experts/EdgePulse_Bridge.mq4 and metatrader/MQL5/Experts/EdgePulse_Bridge.mq5: CAPTURE_TRADE_SCREENSHOT and FETCH_POST_EXIT_BARS prefer explicit Trade_Screenshot_Timeframe, otherwise use the command timeframe. Post-exit OHLC fetching retains its requested timeframe.
FIX 4 PASS - frontend/src/components/journal/TradeDrawer.tsx: stable applyJournalDetail populates initial and live form state. Each relevant realtime event fetches detail once without nulling the drawer, duplicate initialization, or tab reset. Field-change tracking covers custom selects, checkboxes, native journal controls and custom exit reasons; generic click tracking was removed. Save, authoritative voice completion and cancel clear dirty state. Cancel restores the latest available detail without refetch/loading. Footer Cancel uses shrink-0; Save uses flex-1.
FIX 5 PASS - backend/app/services/connection_status.py uses -5 <= age <= 25. backend/tests/test_stage3_1_enhancements_and_realtime.py adds 12 regression cases for enum guards, phase-aware screenshots, both command/platform combinations and clock skew. frontend/tests/stage3_1.test.cjs adds two deterministic drawer lifecycle regressions. infra/scripts/export_stage_audit.py exports a Stage 3.2-specific report and only changed source files.

Verification limits: Python tests ran on 3.14.2, with Python 3.12 grammar/annotation AST scanning. MQL verification is static; MetaEditor is not installed, so terminal compilation/runtime screenshots are not claimed. The requested CLOSE framing algorithm performs its prescribed scale-2 adjustment; an arbitrarily long trade can exceed any finite chart viewport. No schema migration was required. Existing production environment, Nginx configuration, dependencies, Telegram anti-spoofing, AI, RLS and Prop Guard features were preserved.


## All backend and Telegram tests
```text
$ cd backend; python -m pytest -v --tb=short (exit=0)
============================= test session starts =============================
platform win32 -- Python 3.14.2, pytest-9.2.0, pluggy-1.7.0 -- C:\Mohmmad\edgepulse-ai\.venv\Scripts\python.exe
rootdir: C:\Mohmmad\edgepulse-ai\backend
configfile: pytest.ini
testpaths: tests
plugins: aiogram-3.34.0, anyio-4.16.0, asyncio-1.5.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 85 items

tests/test_auth_and_security.py::test_argon2id_password_hashing PASSED   [  1%]
tests/test_auth_and_security.py::test_login_and_refresh_token_rotation_and_reuse_detection PASSED [  2%]
tests/test_auth_and_security.py::test_magic_login_single_use_and_expiry PASSED [  3%]
tests/test_auth_and_security.py::test_telegram_miniapp_hmac_validation PASSED [  4%]
tests/test_auth_and_security.py::test_ea_api_token_authentication PASSED [  5%]
tests/test_auth_and_security.py::test_accounts_token_rotation_notifications_and_change_password PASSED [  7%]
tests/test_ea_ingestion_and_sync.py::test_ea_full_lifecycle_ingestion_and_bidirectional_journal_sync PASSED [  8%]
tests/test_health_and_schema.py::test_all_22_tables_registered_in_sqlalchemy_metadata PASSED [  9%]
tests/test_health_and_schema.py::test_health_endpoint_contract PASSED    [ 10%]
tests/test_hotfix_regressions.py::test_rr_realized_uses_initial_sl_before_balance_fallback PASSED [ 11%]
tests/test_hotfix_regressions.py::test_zero_sl_tp_normalized_to_none_and_sl_removal_detected PASSED [ 12%]
tests/test_hotfix_regressions.py::test_prev_trade_outcome_sequence_none_win_loss_be PASSED [ 14%]
tests/test_hotfix_regressions.py::test_smart_scalper_throttling_counts_opens_only PASSED [ 15%]
tests/test_hotfix_regressions.py::test_sync_listener_reconnects_and_resubscribes_on_redis_disconnect PASSED [ 16%]
tests/test_stage2_quant_and_modules.py::test_pure_python_quant_engine_exact_metrics PASSED [ 17%]
tests/test_stage2_quant_and_modules.py::test_economic_calendar_sync_idempotency_and_news_proximity PASSED [ 18%]
tests/test_stage2_quant_and_modules.py::test_dual_window_post_exit_scheduling_stop_hunt_and_near_miss PASSED [ 20%]
tests/test_stage2_quant_and_modules.py::test_what_if_counterfactual_scenarios PASSED [ 21%]
tests/test_stage2_quant_and_modules.py::test_playbook_crud_dynamic_checklist_autograding_and_replay PASSED [ 22%]
tests/test_stage2_quant_and_modules.py::test_ghost_trades_api_and_telegram_ghost_command PASSED [ 23%]
tests/test_stage2_quant_and_modules.py::test_rls_migration_covers_all_23_tables PASSED [ 24%]
tests/test_stage2_quant_and_modules.py::test_post_exit_ignores_pre_exit_candles_before_close_time PASSED [ 25%]
tests/test_stage2_quant_and_modules.py::test_ghost_trade_delete_ownership_isolation PASSED [ 27%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload0-200] PASSED [ 28%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload1-200] PASSED [ 29%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload2-422] PASSED [ 30%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload3-422] PASSED [ 31%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload4-422] PASSED [ 32%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload5-200] PASSED [ 34%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload6-422] PASSED [ 35%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload7-200] PASSED [ 36%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload8-200] PASSED [ 37%]
tests/test_stage3_1_enhancements_and_realtime.py::test_switching_custom_reason_clears_text_and_preserves_partial_journal PASSED [ 38%]
tests/test_stage3_1_enhancements_and_realtime.py::test_custom_text_only_patch_is_validated_before_changing_saved_journal PASSED [ 40%]
tests/test_stage3_1_enhancements_and_realtime.py::test_plan_nonadherence_reduces_only_plan_component PASSED [ 41%]
tests/test_stage3_1_enhancements_and_realtime.py::test_telegram_inline_and_typed_custom_reason_reach_backend_and_pubsub PASSED [ 42%]
tests/test_stage3_1_enhancements_and_realtime.py::test_overlapping_history_and_duplicate_tickets_preserve_journal PASSED [ 43%]
tests/test_stage3_1_enhancements_and_realtime.py::test_single_history_batch_with_duplicate_ticket_is_idempotent PASSED [ 44%]
tests/test_stage3_1_enhancements_and_realtime.py::test_authenticated_websocket_receives_telegram_ea_heartbeat_and_media PASSED [ 45%]
tests/test_stage3_1_enhancements_and_realtime.py::test_heartbeat_throttle_transitions_and_25_second_status PASSED [ 47%]
tests/test_stage3_1_enhancements_and_realtime.py::test_redis_event_serializer_supports_uuid_decimal_datetime_and_unicode PASSED [ 48%]
tests/test_stage3_1_enhancements_and_realtime.py::test_listener_survives_malformed_messages_then_reconnects PASSED [ 49%]
tests/test_stage3_1_enhancements_and_realtime.py::test_bot_retry_transport_retries_safe_503_but_does_not_duplicate_post PASSED [ 50%]
tests/test_stage3_1_enhancements_and_realtime.py::test_bot_retry_transport_retries_uncertain_network_failure_only_for_safe_methods PASSED [ 51%]
tests/test_stage3_1_enhancements_and_realtime.py::test_websocket_invalid_jwt_exposes_refresh_close_code PASSED [ 52%]
tests/test_stage3_1_enhancements_and_realtime.py::test_websocket_redis_drop_uses_transient_reconnect_code PASSED [ 54%]
tests/test_stage3_1_enhancements_and_realtime.py::test_realtime_trade_updates_ignore_disabled_web_notification_preference PASSED [ 55%]
tests/test_stage3_1_enhancements_and_realtime.py::test_mql_features_ticket_safety_and_balanced_delimiters[MQL4/Experts/EdgePulse_Bridge.mq4] PASSED [ 56%]
tests/test_stage3_1_enhancements_and_realtime.py::test_mql_features_ticket_safety_and_balanced_delimiters[MQL5/Experts/EdgePulse_Bridge.mq5] PASSED [ 57%]
tests/test_stage3_1_enhancements_and_realtime.py::test_mql_features_ticket_safety_and_balanced_delimiters[Include/EdgePulse_Common.mqh] PASSED [ 58%]
tests/test_stage3_1_enhancements_and_realtime.py::test_screenshot_shift_math_keeps_entry_visible_and_reveals_more_history PASSED [ 60%]
tests/test_stage3_1_enhancements_and_realtime.py::test_mql5_only_timeframes_are_strictly_guarded_for_mql4 PASSED [ 61%]
tests/test_stage3_1_enhancements_and_realtime.py::test_screenshot_phase_navigation_and_latest_bar_readiness PASSED [ 62%]
tests/test_stage3_1_enhancements_and_realtime.py::test_server_screenshots_prefer_explicit_timeframe_then_trade_timeframe[CAPTURE_TRADE_SCREENSHOT-MQL4] PASSED [ 63%]
tests/test_stage3_1_enhancements_and_realtime.py::test_server_screenshots_prefer_explicit_timeframe_then_trade_timeframe[CAPTURE_TRADE_SCREENSHOT-MQL5] PASSED [ 64%]
tests/test_stage3_1_enhancements_and_realtime.py::test_server_screenshots_prefer_explicit_timeframe_then_trade_timeframe[FETCH_POST_EXIT_BARS-MQL4] PASSED [ 65%]
tests/test_stage3_1_enhancements_and_realtime.py::test_server_screenshots_prefer_explicit_timeframe_then_trade_timeframe[FETCH_POST_EXIT_BARS-MQL5] PASSED [ 67%]
tests/test_stage3_1_enhancements_and_realtime.py::test_ea_connection_status_tolerates_small_clock_skew[-6-False] PASSED [ 68%]
tests/test_stage3_1_enhancements_and_realtime.py::test_ea_connection_status_tolerates_small_clock_skew[-5-True] PASSED [ 69%]
tests/test_stage3_1_enhancements_and_realtime.py::test_ea_connection_status_tolerates_small_clock_skew[-1-True] PASSED [ 70%]
tests/test_stage3_1_enhancements_and_realtime.py::test_ea_connection_status_tolerates_small_clock_skew[0-True] PASSED [ 71%]
tests/test_stage3_1_enhancements_and_realtime.py::test_ea_connection_status_tolerates_small_clock_skew[25-True] PASSED [ 72%]
tests/test_stage3_1_enhancements_and_realtime.py::test_ea_connection_status_tolerates_small_clock_skew[26-False] PASSED [ 74%]
tests/test_stage3_final_release.py::test_voice_journal_and_vision_audit_end_to_end PASSED [ 75%]
tests/test_stage3_final_release.py::test_flight_check_deterministic_red_guardrails PASSED [ 76%]
tests/test_stage3_final_release.py::test_edge_chat_user_isolation_and_debrief_quest_creation PASSED [ 77%]
tests/test_stage3_final_release.py::test_cold_start_dna_reality_gap_and_suppression PASSED [ 78%]
tests/test_stage3_final_release.py::test_process_gamification_badges_and_zero_usd_leaderboard PASSED [ 80%]
tests/test_stage3_final_release.py::test_prop_guard_90pct_dd_auto_lock_and_expiry_unlock PASSED [ 81%]
tests/test_stage3_final_release.py::test_mentor_portal_redaction_comments_and_verified_cards PASSED [ 82%]
tests/test_stage3_final_release.py::test_telegram_internal_stage3_handlers_fcm_and_rate_limiter PASSED [ 83%]
tests/test_stage4_enterprise.py::test_stage4_bug_remediations_and_mentor_comment_preservation PASSED [ 84%]
tests/test_stage4_enterprise.py::test_admin_security_auto_promotion_and_user_management PASSED [ 85%]
tests/test_stage4_enterprise.py::test_subscription_quota_enforcement_and_account_limit PASSED [ 87%]
tests/test_stage4_enterprise.py::test_enriched_history_import_consent_and_weighted_quant PASSED [ 88%]
tests/test_stage4_enterprise.py::test_multichannel_broadcast_inbox_and_mobile_bootstrap PASSED [ 89%]
tests/test_stage4_enterprise.py::test_migration_0003_rls_and_27_tables PASSED [ 90%]
tests/test_stage4_polish.py::test_historical_full_replay_and_request_screenshot PASSED [ 91%]
tests/test_stage4_polish.py::test_pre_news_proactive_alert_job_inbox_ws_telegram_and_dedup PASSED [ 92%]
tests/test_stage4_polish.py::test_notification_dispatcher_system_inbox_persistence_and_bilingual_quant PASSED [ 94%]
tests/test_stage4_polish.py::test_admin_quota_bypass_audiences_and_patch_user PASSED [ 95%]
tests/test_stage4_polish.py::test_export_stage_audit_smoke_all_stages PASSED [ 96%]
tests/test_telegram_contact_auth.py::test_telegram_onboarding_rejects_manual_text_and_spoofed_contact_and_accepts_own_contact PASSED [ 97%]
tests/test_telegram_contact_auth.py::test_backend_internal_endpoint_rejects_spoofed_contact_user_id PASSED [ 98%]
tests/test_telegram_contact_auth.py::test_telegram_bidirectional_sync_and_callback_update PASSED [100%]

============================= 85 passed in 44.27s =============================

```

## Python 3.12 AST, MQL compatibility, delimiters and credentials
```text
$ python infra/scripts/verify_stage_3_1.py (exit=0)
Python 3.12 AST: 98 files; MQL delimiters/tickets: 3 files
Postponed annotations / shadowing / source markers / dependencies / protected files / configured secrets: 0 issues
STATIC_EXIT=0

$ git diff --check (exit=0)
MQL5-only enums: 24/24 references guarded. MQL phase/command regression cases: 6 passed. Clock-skew regression cases: 6 passed.

```

## TypeScript
```text
$ cd frontend; npx tsc --noEmit (exit=0)

```

## Frontend regression tests
```text
$ cd frontend; node --test tests/stage3_1.test.cjs (exit=0)
ظ£¤ toast deduplication, four-item cap, dismissal and 4s expiry (107.6863ms)
ظ£¤ buttons retain their label space, expose busy state and disable loading clicks (166.7904ms)
ظ£¤ ActionForm busy context also renders a submit spinner (54.9205ms)
ظ£¤ replay entry and extra history stay inside candle bounds including single bars (8.2778ms)
ظ£¤ Persian and English custom reasons render accessible selectable cards (106.0661ms)
ظ£¤ drawer realtime updates make one request and keep the replay tab mounted (297.7445ms)
ظ£¤ drawer field edits survive realtime while clicks, cancel, save and voice reset correctly (285.8912ms)
ظ╣ tests 7
ظ╣ suites 0
ظ╣ pass 7
ظ╣ fail 0
ظ╣ cancelled 0
ظ╣ skipped 0
ظ╣ todo 0
ظ╣ duration_ms 1545.5556

```

## Production build with 1024 MB heap and two libuv threads
```text
$env:NODE_OPTIONS='--max-old-space-size=1024'
$env:NEXT_TELEMETRY_DISABLED='1'
$env:UV_THREADPOOL_SIZE='2'
$ cd frontend; npm run build (exit=0)

> edgepulse-frontend@1.0.0 build
> next build

   ظû▓ Next.js 15.5.29
   - Experiments (use with caution):
     ┬╖ cpus: 1
     ظذ» webpackBuildWorker

   Creating an optimized production build ...
 ظ£ô Compiled successfully in 10.5s
   Skipping validation of types
   Skipping linting
   Collecting page data ...
   Generating static pages (0/15) ...
   Generating static pages (3/15) 
   Generating static pages (7/15) 
   Generating static pages (11/15) 
 ظ£ô Generating static pages (15/15)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                                 Size  First Load JS
ظ¤î ظùï /                                     7.4 kB         222 kB
ظ¤£ ظùï /_not-found                             1 kB         104 kB
ظ¤£ ظùï /admin                               10.7 kB         214 kB
ظ¤£ ظùï /arena                               5.61 kB         209 kB
ظ¤£ ظùï /auth/magic                          1.93 kB         139 kB
ظ¤£ ظùï /copilot                             10.4 kB         214 kB
ظ¤£ ظùï /journal                             4.23 kB         219 kB
ظ¤£ ظùï /login                               1.94 kB         179 kB
ظ¤£ ╞ْ /mentor/[token]                      4.72 kB         184 kB
ظ¤£ ظùï /miniapp                             6.31 kB         214 kB
ظ¤£ ظùï /playbook                            5.77 kB         220 kB
ظ¤£ ظùï /prop-guard                          7.65 kB         211 kB
ظ¤£ ظùï /quant                                 12 kB         215 kB
ظ¤¤ ظùï /settings                             5.2 kB         208 kB
+ First Load JS shared by all             103 kB
  ظ¤£ chunks/255-d1a5c4d6b601e986.js       46.3 kB
  ظ¤£ chunks/4bd1b696-409494caf8c83275.js  54.2 kB
  ظ¤¤ other shared chunks (total)          2.22 kB


ظùï  (Static)   prerendered as static content
╞ْ  (Dynamic)  server-rendered on demand


```

## Source commit and workspace status
```text
Implementation commit: 576453d1e90e5a277c6bfd85b17475839e5ecdd3
Base commit: 5d6adcbda4472f7b13ac347ae16257246a805daf
Source workspace clean before audit generation. The implementation and companion audit commit are pushed together; final delivery identifies both SHAs.
```
