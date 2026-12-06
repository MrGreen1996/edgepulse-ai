# EdgePulse AI — Stage 3.1 Recovery and Verification Audit

Generated at (UTC): 2026-12-06T15:52:49.355789+00:00

Verified source commit (pushed to origin/main): `70cfe690de7db3ad5051fe79b4977e86d9b8c2d5`

## Forensic recovery
Initial branch: main; local HEAD and origin/main: 6e4db6045ebfb7420b3bdfa4f45fd4e945734b55.
Recovered 49 modified tracked files plus 9 untracked implementation files. No reset, checkout, discard, duplicate migration, environment overwrite or Nginx edit was performed.
The repository already included completed Stage 4/4.1 features and migration 0003_enterprise_admin_history. The recovered exit migration was therefore correctly preserved as backend/alembic/versions/0004_exit_reason_enhancements.py, revising 0003. The current public schema has 28 tables, and all 28 retain RLS.

Requirement matrix at discovery and recovery result:
| Requirement | Discovered state | Final result |
| --- | --- | --- |
| 1.1 Model columns, migration, trimmed 280-character schema | PARTIAL: present; missing early non-custom normalization and validation before ORM mutation | PASS |
| 1.2 Discipline penalty and journal/detail serializers | DONE; ordinary journal completed_via was BROKEN (one pre-existing test regression) | PASS; baseline attribution restored |
| 1.3 Bilingual reason cards, autofocus, counter, saved text, Mini App drawer | DONE; reusable input IDs and draft click protection refined | PASS |
| 1.4 Telegram quick buttons, typed FSM, cancel, backend PATCH and pub/sub | DONE; outbound message source label incorrectly always said Web | PASS |
| 2.1 Both EA custom range inputs and shared validation/HUD | DONE | PASS |
| 2.2 MT4 strict close-time filtering, UTC, safe tickets and <=50 batches | DONE (enriched batches are 15 trades) | PASS |
| 2.3 MT5 early entry discovery and position-ID correlation | PARTIAL: HistorySelect(0, rangeEnd) present; partial exits still eligible as closed positions | PASS; signed remaining volume now excludes open positions/reversals |
| 2.4 Repeated/overlapping history idempotency and journal preservation | DONE; duplicate-within-batch map and account row lock already present | PASS |
| 3.1 Configurable trade screenshot TF, resolved event TF, readiness and chart closure | DONE | PASS |
| 3.2 20% MT viewport and Web replay context | PARTIAL: original autoscroll restoration missing; single-bar replay exceeded bounds | PASS |
| 4.1 Global deduplicated four-item/4s bilingual dark toast container | DONE; globally mounted through Providers | PASS |
| 4.2 Spinner button and layout-preserving async wrapper | PARTIAL: ActionForm disabled submit controls without spinner | PASS |
| 4.3 Action wiring across required pages, success/error/cancel feedback | DONE through async Button, ActionForm and API feedback; form context defect repaired | PASS |
| 5.1 JSON-safe event bus, durable commits, WS keepalive, heartbeat and 25s presence | PARTIAL: auth close happened before handshake; some mutation frames absent | PASS |
| 5.2 Bot TLS listener, isolation and reconnect/retry loops | PARTIAL: retries omitted uncertain response-read failures for safe methods | PASS |
| 5.3 Reactive stores/pages, reconnect, JWT refresh and status pills | PARTIAL: resync ran before server subscription readiness; stale socket generation guard incomplete | PASS |
| 5.4 MQL request diagnostics, offline UTF-8 queue, escaping and parser | DONE | PASS |
| 6.1 Deterministic regression tests | PARTIAL: recovered Stage 3.1 tests existed; baseline suite had 1 failure/64 passes | PASS; 73 backend tests and 5 frontend behavior tests |
| 6.2 Live migration/RLS, full suite, AST, install, TypeScript, constrained build, MQL/secret checks | MISSING completed recovery-session evidence | PASS; verbatim outputs below |
| 6.3 Stage 3.1 exporter report, <=8 exports, commit and push | MISSING | Exported by infra/scripts/export_stage_audit.py; implementation SHA recorded above, companion audit commit pushed with it |

Preserved all pre-existing passing Stage 1, 2, 3, 4 and 4.1 tests and source features, Share-Contact anti-spoofing, AI/mentor/admin features, Prop Guard and Hard Lock. No heavy dependency was added. Runtime Python is 3.14.2; Python 3.12 compatibility was checked by grammar/annotation AST scanning, not a second installed interpreter. MQL verification is static; no MetaEditor compilation or live terminal execution is claimed.

## Real-time findings
The recovered dispatcher already moved Web cache invalidation outside notification-channel preferences and committed durable state before publication. This was preserved and tested with WEB notifications disabled.
Fixed journal completed_via attribution for ordinary patches; custom text-only validation now rejects blank/None before changing saved ORM fields, and non-custom reasons clear stale text before field validation.
Accepted the WS handshake before auth failure so browsers receive 4001; preserved 4003 for blocked users and 1012 for transient Redis loss. Frames carry type/payload/timestamp, with compatibility ts. Server/client keepalive interval remains 25 seconds. Reconnect resync now waits for the server connected frame emitted after Redis subscription; stale sockets are rejected by generation.
Added mutation invalidation for EA command acknowledgements and Telegram registration, flight checks and chat, while retaining journal, voice, check-in, ghost, risk lock/unlock, EA lifecycle, screenshot upload, history and heartbeat events.
Preserved heartbeat DB commits and 15-second quiet-state publication with immediate balance/lock transitions; account/dashboard presence expires after 25 seconds. Dashboard refresh is debounced by 150ms; pages and open drawer react to event versions. Click-based journal selectors now also protect unsaved local drafts.
Bot HTTP retries cover 502/503/504 and transient connect/read/write/protocol failures with bounded backoff, while uncertain non-idempotent POST delivery is not replayed. TLS Redis keepalive and health checks remain configured; malformed frames and Redis drops are isolated and tested. Telegram journal message attribution now reflects Telegram versus Web correctly.
Authenticated ASGI WebSocket tests exercise the real application routes with an isolated in-memory Redis transport. Live Supabase migration/RLS was independently verified; no claim is made of sending production Telegram messages during tests.
Existing npm audit advisories: 2 total (1 moderate for next, 1 high for its transitive postcss dependency). npm suggests a Next.js 16 major upgrade; dependency versions were preserved for this Stage 3.1 task. These are advisories, not install, TypeScript or build failures.

## Live Alembic and public-table RLS
```text
$ python infra/scripts/verify_stage_3_1.py --live (exit=0)
$ python -m alembic upgrade head (exit=0)
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.

$ python -m alembic current (exit=0)
0004_exit_reason_enhancements (head)
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.

public.admin_audit_logs: relrowsecurity=True
public.admin_broadcasts: relrowsecurity=True
public.ai_interactions_and_debriefs: relrowsecurity=True
public.alembic_version: relrowsecurity=True
public.auth_tokens: relrowsecurity=True
public.daily_readiness: relrowsecurity=True
public.ea_command_queue: relrowsecurity=True
public.economic_events: relrowsecurity=True
public.gamification_profiles: relrowsecurity=True
public.gamification_quests_badges: relrowsecurity=True
public.ghost_trades: relrowsecurity=True
public.mentor_shares_and_comments: relrowsecurity=True
public.notification_preferences: relrowsecurity=True
public.pending_near_misses: relrowsecurity=True
public.playbooks: relrowsecurity=True
public.post_exit_analyses: relrowsecurity=True
public.risk_and_prop_profiles: relrowsecurity=True
public.subscription_plans: relrowsecurity=True
public.trade_candles: relrowsecurity=True
public.trade_interventions: relrowsecurity=True
public.trade_journal_entries: relrowsecurity=True
public.trade_media: relrowsecurity=True
public.trader_dna_profiles: relrowsecurity=True
public.trades: relrowsecurity=True
public.trading_accounts: relrowsecurity=True
public.user_notifications: relrowsecurity=True
public.user_subscriptions: relrowsecurity=True
public.users: relrowsecurity=True
LIVE_RLS=28/28; ALEMBIC_HEAD=0004_exit_reason_enhancements
Journal exit columns: exit_reason, exit_reason_custom
LIVE_EXIT=0

```

## All backend and Telegram regression tests
```text
$ cd backend; python -m pytest -v --tb=short (exit=0)
============================= test session starts =============================
platform win32 -- Python 3.14.2, pytest-9.2.0, pluggy-1.7.0 -- C:\Mohmmad\edgepulse-ai\.venv\Scripts\python.exe
rootdir: C:\Mohmmad\edgepulse-ai\backend
configfile: pytest.ini
testpaths: tests
plugins: aiogram-3.34.0, anyio-4.16.0, asyncio-1.5.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 73 items

tests/test_auth_and_security.py::test_argon2id_password_hashing PASSED   [  1%]
tests/test_auth_and_security.py::test_login_and_refresh_token_rotation_and_reuse_detection PASSED [  2%]
tests/test_auth_and_security.py::test_magic_login_single_use_and_expiry PASSED [  4%]
tests/test_auth_and_security.py::test_telegram_miniapp_hmac_validation PASSED [  5%]
tests/test_auth_and_security.py::test_ea_api_token_authentication PASSED [  6%]
tests/test_auth_and_security.py::test_accounts_token_rotation_notifications_and_change_password PASSED [  8%]
tests/test_ea_ingestion_and_sync.py::test_ea_full_lifecycle_ingestion_and_bidirectional_journal_sync PASSED [  9%]
tests/test_health_and_schema.py::test_all_22_tables_registered_in_sqlalchemy_metadata PASSED [ 10%]
tests/test_health_and_schema.py::test_health_endpoint_contract PASSED    [ 12%]
tests/test_hotfix_regressions.py::test_rr_realized_uses_initial_sl_before_balance_fallback PASSED [ 13%]
tests/test_hotfix_regressions.py::test_zero_sl_tp_normalized_to_none_and_sl_removal_detected PASSED [ 15%]
tests/test_hotfix_regressions.py::test_prev_trade_outcome_sequence_none_win_loss_be PASSED [ 16%]
tests/test_hotfix_regressions.py::test_smart_scalper_throttling_counts_opens_only PASSED [ 17%]
tests/test_hotfix_regressions.py::test_sync_listener_reconnects_and_resubscribes_on_redis_disconnect PASSED [ 19%]
tests/test_stage2_quant_and_modules.py::test_pure_python_quant_engine_exact_metrics PASSED [ 20%]
tests/test_stage2_quant_and_modules.py::test_economic_calendar_sync_idempotency_and_news_proximity PASSED [ 21%]
tests/test_stage2_quant_and_modules.py::test_dual_window_post_exit_scheduling_stop_hunt_and_near_miss PASSED [ 23%]
tests/test_stage2_quant_and_modules.py::test_what_if_counterfactual_scenarios PASSED [ 24%]
tests/test_stage2_quant_and_modules.py::test_playbook_crud_dynamic_checklist_autograding_and_replay PASSED [ 26%]
tests/test_stage2_quant_and_modules.py::test_ghost_trades_api_and_telegram_ghost_command PASSED [ 27%]
tests/test_stage2_quant_and_modules.py::test_rls_migration_covers_all_23_tables PASSED [ 28%]
tests/test_stage2_quant_and_modules.py::test_post_exit_ignores_pre_exit_candles_before_close_time PASSED [ 30%]
tests/test_stage2_quant_and_modules.py::test_ghost_trade_delete_ownership_isolation PASSED [ 31%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload0-200] PASSED [ 32%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload1-200] PASSED [ 34%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload2-422] PASSED [ 35%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload3-422] PASSED [ 36%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload4-422] PASSED [ 38%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload5-200] PASSED [ 39%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload6-422] PASSED [ 41%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload7-200] PASSED [ 42%]
tests/test_stage3_1_enhancements_and_realtime.py::test_exit_reason_validation_persistence_and_detail[payload8-200] PASSED [ 43%]
tests/test_stage3_1_enhancements_and_realtime.py::test_switching_custom_reason_clears_text_and_preserves_partial_journal PASSED [ 45%]
tests/test_stage3_1_enhancements_and_realtime.py::test_custom_text_only_patch_is_validated_before_changing_saved_journal PASSED [ 46%]
tests/test_stage3_1_enhancements_and_realtime.py::test_plan_nonadherence_reduces_only_plan_component PASSED [ 47%]
tests/test_stage3_1_enhancements_and_realtime.py::test_telegram_inline_and_typed_custom_reason_reach_backend_and_pubsub PASSED [ 49%]
tests/test_stage3_1_enhancements_and_realtime.py::test_overlapping_history_and_duplicate_tickets_preserve_journal PASSED [ 50%]
tests/test_stage3_1_enhancements_and_realtime.py::test_single_history_batch_with_duplicate_ticket_is_idempotent PASSED [ 52%]
tests/test_stage3_1_enhancements_and_realtime.py::test_authenticated_websocket_receives_telegram_ea_heartbeat_and_media PASSED [ 53%]
tests/test_stage3_1_enhancements_and_realtime.py::test_heartbeat_throttle_transitions_and_25_second_status PASSED [ 54%]
tests/test_stage3_1_enhancements_and_realtime.py::test_redis_event_serializer_supports_uuid_decimal_datetime_and_unicode PASSED [ 56%]
tests/test_stage3_1_enhancements_and_realtime.py::test_listener_survives_malformed_messages_then_reconnects PASSED [ 57%]
tests/test_stage3_1_enhancements_and_realtime.py::test_bot_retry_transport_retries_safe_503_but_does_not_duplicate_post PASSED [ 58%]
tests/test_stage3_1_enhancements_and_realtime.py::test_bot_retry_transport_retries_uncertain_network_failure_only_for_safe_methods PASSED [ 60%]
tests/test_stage3_1_enhancements_and_realtime.py::test_websocket_invalid_jwt_exposes_refresh_close_code PASSED [ 61%]
tests/test_stage3_1_enhancements_and_realtime.py::test_websocket_redis_drop_uses_transient_reconnect_code PASSED [ 63%]
tests/test_stage3_1_enhancements_and_realtime.py::test_realtime_trade_updates_ignore_disabled_web_notification_preference PASSED [ 64%]
tests/test_stage3_1_enhancements_and_realtime.py::test_mql_features_ticket_safety_and_balanced_delimiters[MQL4/Experts/EdgePulse_Bridge.mq4] PASSED [ 65%]
tests/test_stage3_1_enhancements_and_realtime.py::test_mql_features_ticket_safety_and_balanced_delimiters[MQL5/Experts/EdgePulse_Bridge.mq5] PASSED [ 67%]
tests/test_stage3_1_enhancements_and_realtime.py::test_mql_features_ticket_safety_and_balanced_delimiters[Include/EdgePulse_Common.mqh] PASSED [ 68%]
tests/test_stage3_1_enhancements_and_realtime.py::test_screenshot_shift_math_keeps_entry_visible_and_reveals_more_history PASSED [ 69%]
tests/test_stage3_final_release.py::test_voice_journal_and_vision_audit_end_to_end PASSED [ 71%]
tests/test_stage3_final_release.py::test_flight_check_deterministic_red_guardrails PASSED [ 72%]
tests/test_stage3_final_release.py::test_edge_chat_user_isolation_and_debrief_quest_creation PASSED [ 73%]
tests/test_stage3_final_release.py::test_cold_start_dna_reality_gap_and_suppression PASSED [ 75%]
tests/test_stage3_final_release.py::test_process_gamification_badges_and_zero_usd_leaderboard PASSED [ 76%]
tests/test_stage3_final_release.py::test_prop_guard_90pct_dd_auto_lock_and_expiry_unlock PASSED [ 78%]
tests/test_stage3_final_release.py::test_mentor_portal_redaction_comments_and_verified_cards PASSED [ 79%]
tests/test_stage3_final_release.py::test_telegram_internal_stage3_handlers_fcm_and_rate_limiter PASSED [ 80%]
tests/test_stage4_enterprise.py::test_stage4_bug_remediations_and_mentor_comment_preservation PASSED [ 82%]
tests/test_stage4_enterprise.py::test_admin_security_auto_promotion_and_user_management PASSED [ 83%]
tests/test_stage4_enterprise.py::test_subscription_quota_enforcement_and_account_limit PASSED [ 84%]
tests/test_stage4_enterprise.py::test_enriched_history_import_consent_and_weighted_quant PASSED [ 86%]
tests/test_stage4_enterprise.py::test_multichannel_broadcast_inbox_and_mobile_bootstrap PASSED [ 87%]
tests/test_stage4_enterprise.py::test_migration_0003_rls_and_27_tables PASSED [ 89%]
tests/test_stage4_polish.py::test_historical_full_replay_and_request_screenshot PASSED [ 90%]
tests/test_stage4_polish.py::test_pre_news_proactive_alert_job_inbox_ws_telegram_and_dedup PASSED [ 91%]
tests/test_stage4_polish.py::test_notification_dispatcher_system_inbox_persistence_and_bilingual_quant PASSED [ 93%]
tests/test_stage4_polish.py::test_admin_quota_bypass_audiences_and_patch_user PASSED [ 94%]
tests/test_stage4_polish.py::test_export_stage_audit_smoke_all_stages PASSED [ 95%]
tests/test_telegram_contact_auth.py::test_telegram_onboarding_rejects_manual_text_and_spoofed_contact_and_accepts_own_contact PASSED [ 97%]
tests/test_telegram_contact_auth.py::test_backend_internal_endpoint_rejects_spoofed_contact_user_id PASSED [ 98%]
tests/test_telegram_contact_auth.py::test_telegram_bidirectional_sync_and_callback_update PASSED [100%]

======================== 73 passed in 62.20s (0:01:02) ========================

```

## Clean frontend dependency installation
```text
$ cd frontend; npm ci (exit=0)

added 122 packages, and audited 123 packages in 1m

30 packages are looking for funding
  run `npm fund` for details

2 vulnerabilities (1 moderate, 1 high)

To address all issues (including breaking changes), run:
  npm audit fix --force

Run `npm audit` for details.

```

## TypeScript
```text
$ cd frontend; npx tsc --noEmit (exit=0)

```

## Frontend behavior and responsive browser checks
```text
$ cd frontend; node --test tests/stage3_1.test.cjs (exit=0)
ظ£¤ toast deduplication, four-item cap, dismissal and 4s expiry (149.3472ms)
ظ£¤ buttons retain their label space, expose busy state and disable loading clicks (194.2031ms)
ظ£¤ ActionForm busy context also renders a submit spinner (109.568ms)
ظ£¤ replay entry and extra history stay inside candle bounds including single bars (15.6218ms)
ظ£¤ Persian and English custom reasons render accessible selectable cards (123.8066ms)
ظ╣ tests 5
ظ╣ suites 0
ظ╣ pass 5
ظ╣ fail 0
ظ╣ cancelled 0
ظ╣ skipped 0
ظ╣ todo 0
ظ╣ duration_ms 1199.6316

Browser tools: Chromium loaded the production Next.js /login page at http://127.0.0.1:3020/login. Same-origin viewport frames were measured after font loading and two animation frames.
[
  {
    "locale": "fa",
    "width": 360,
    "dir": "rtl",
    "scrollWidth": 360,
    "clientWidth": 360,
    "overflow": false,
    "buttons": 2
  },
  {
    "locale": "fa",
    "width": 375,
    "dir": "rtl",
    "scrollWidth": 375,
    "clientWidth": 375,
    "overflow": false,
    "buttons": 2
  },
  {
    "locale": "fa",
    "width": 390,
    "dir": "rtl",
    "scrollWidth": 390,
    "clientWidth": 390,
    "overflow": false,
    "buttons": 2
  },
  {
    "locale": "fa",
    "width": 430,
    "dir": "rtl",
    "scrollWidth": 430,
    "clientWidth": 430,
    "overflow": false,
    "buttons": 2
  },
  {
    "locale": "en",
    "width": 360,
    "dir": "ltr",
    "scrollWidth": 360,
    "clientWidth": 360,
    "overflow": false,
    "buttons": 2
  },
  {
    "locale": "en",
    "width": 375,
    "dir": "ltr",
    "scrollWidth": 375,
    "clientWidth": 375,
    "overflow": false,
    "buttons": 2
  },
  {
    "locale": "en",
    "width": 390,
    "dir": "ltr",
    "scrollWidth": 390,
    "clientWidth": 390,
    "overflow": false,
    "buttons": 2
  },
  {
    "locale": "en",
    "width": 430,
    "dir": "ltr",
    "scrollWidth": 430,
    "clientWidth": 430,
    "overflow": false,
    "buttons": 2
  }
]
Browser responsive cases: 8 passed, 0 horizontal overflows. Scope: public login page, not authenticated dashboard pages.

```

## Production build with 1024 MB heap and two libuv threads
```text
$env:NODE_OPTIONS='--max-old-space-size=1024'; $env:NEXT_TELEMETRY_DISABLED='1'; $env:UV_THREADPOOL_SIZE='2'
$ cd frontend; npm run build (exit=0)

> edgepulse-frontend@1.0.0 build
> next build

   ظû▓ Next.js 15.5.29
   - Experiments (use with caution):
     ┬╖ cpus: 1
     ظذ» webpackBuildWorker

   Creating an optimized production build ...
 ظ£ô Compiled successfully in 16.6s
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

## Python 3.12 AST, MQL, source integrity and credential audit
```text
$ python infra/scripts/verify_stage_3_1.py (exit=0)
Python 3.12 AST: 98 files; MQL delimiters/tickets: 3 files
Postponed annotations / shadowing / source markers / dependencies / protected files / configured secrets: 0 issues
STATIC_EXIT=0

$ git diff --check (exit=0)
Exporter smoke test: 1 passed (exit=0).

```

## Final source status
```text
Verified implementation commit: 70cfe690de7db3ad5051fe79b4977e86d9b8c2d5
Source worktree clean before audit export. Companion audit commit is recorded in the final delivery response; both commits are pushed to origin/main.
```
