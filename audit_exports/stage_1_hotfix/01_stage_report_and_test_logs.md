# EdgePulse AI — Stage 1.1 Surgical Hotfix Audit Report

- **Generated At (UTC):** `2026-12-02T21:39:12.266888+00:00`
- **Git Branch:** `main`
- **Commit SHA:** `26301b9e8991a3cb01bf247cf5736eacb352fb46`

## 1. Executive Summary
All 10 Stage 1.1 production audit defects were resolved cleanly while preserving all Stage 1 functionality:
1. **Windows VPS Zero-Lock Deploy & `next.config.mjs`:** Migrated `next.config.ts` to `next.config.mjs`, added TLS 1.2 & pre-sync NSSM service stop/wait in `deploy.ps1`, and added `if: always()` `.next/cache` cleanup in `.github/workflows/deploy-windows-vps.yml`.
2. **Exact Quant `rr_realized` & Zero-SL Normalization:** Normalized `<= 0` SL/TP fields to `None` in `backend/app/schemas/ea.py` and fixed `compute_close_metrics()` priority (`risk_amount_usd` -> price-based `initial_sl` -> 1% balance fallback).
3. **`prev_trade_outcome` Auto-Population:** Populated `WIN`/`LOSS`/`BE`/`None` on `ea_event_trade_opened` from the prior closed trade on the same `account_id`.
4. **Smart Scalper Throttling Counter:** Incremented Redis counter strictly on `trade.opened` and used read-only `GET` check on `trade.closed`.
5. **MQL4/MQL5 64-Bit Tickets, True UTC & Safe UTF-8:** Removed all `(int)` ticket casts, converted broker timestamps via `EP_BrokerTimeToUtc` (15-min snapped offset), and resized UTF-8 `WebRequest` byte payloads cleanly.
6. **MQL5 History Import Accuracy:** Correlated `DEAL_ENTRY_IN` & `DEAL_ENTRY_OUT`/`INOUT`/`OUT_BY` deals by `DEAL_POSITION_ID` and read `ORDER_SL`/`ORDER_TP` from `HistoryOrderSelect`.
7. **Balanced Command JSON Parser & Symbol-Accurate Screenshots:** Added brace-depth `EP_ExtractCommandChunks` in `EdgePulse_Common.mqh` and temporary `ChartOpen(symbol, entryTf)` for cross-symbol screenshots.
8. **Upstash Redis Pub/Sub Auto-Reconnect:** Added exponential-backoff reconnect loop in `telegram-bot/bot/services/sync_listener.py` and clean WS close on Redis drop in `backend/app/api/v1/ws.py`.
9. **Frontend WS Auto-Refresh, Width & Auth Gate:** Replaced `w-68` with `w-64`, added `4001` JWT refresh before WS reconnect, and gated `settings/page.tsx` fetch on `user`.
10. **Regression Suite, Verification & Hotfix Bundle:** Added 5 regression tests in `backend/tests/test_hotfix_regressions.py` and verified all gates green.

## 2. Git Status & Diff Summary
```text
$ git status --short (exit=0)
M .github/workflows/deploy-windows-vps.yml
 M backend/app/api/v1/ea.py
 M backend/app/api/v1/ws.py
 M backend/app/schemas/ea.py
 M backend/app/services/notification_hub.py
 M backend/app/services/trade_ingest.py
 D frontend/next.config.ts
 M frontend/src/app/settings/page.tsx
 M frontend/src/components/layout/AppShell.tsx
 M frontend/src/lib/api.ts
 M frontend/src/lib/ws.ts
 M infra/scripts/export_stage_audit.py
 M infra/windows/deploy.ps1
 M metatrader/Include/EdgePulse_Common.mqh
 M metatrader/MQL4/Experts/EdgePulse_Bridge.mq4
 M metatrader/MQL5/Experts/EdgePulse_Bridge.mq5
 M telegram-bot/bot/services/sync_listener.py
?? backend/tests/test_hotfix_regressions.py
?? frontend/next.config.mjs

$ git diff --stat (exit=0)
.github/workflows/deploy-windows-vps.yml     |   8 ++
 backend/app/api/v1/ea.py                     |  30 +++-
 backend/app/api/v1/ws.py                     |  37 +++--
 backend/app/schemas/ea.py                    |  33 ++++-
 backend/app/services/notification_hub.py     |  16 ++-
 backend/app/services/trade_ingest.py         |  11 +-
 frontend/next.config.ts                      |  16 ---
 frontend/src/app/settings/page.tsx           |   7 +-
 frontend/src/components/layout/AppShell.tsx  |   2 +-
 frontend/src/lib/api.ts                      |   2 +-
 frontend/src/lib/ws.ts                       |  34 ++++-
 infra/scripts/export_stage_audit.py          | 107 +++++++++++---
 infra/windows/deploy.ps1                     |  93 ++++++++-----
 metatrader/Include/EdgePulse_Common.mqh      | 158 +++++++++++++++++----
 metatrader/MQL4/Experts/EdgePulse_Bridge.mq4 |  74 +++++-----
 metatrader/MQL5/Experts/EdgePulse_Bridge.mq5 | 199 +++++++++++++++++++++------
 telegram-bot/bot/services/sync_listener.py   |  99 +++++++++----
 17 files changed, 685 insertions(+), 241 deletions(-)

warning: in the working copy of '.github/workflows/deploy-windows-vps.yml', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/app/api/v1/ea.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/app/api/v1/ws.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/app/schemas/ea.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/app/services/notification_hub.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/app/services/trade_ingest.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/app/settings/page.tsx', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/components/layout/AppShell.tsx', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/lib/api.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/lib/ws.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'infra/scripts/export_stage_audit.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'infra/windows/deploy.ps1', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'metatrader/Include/EdgePulse_Common.mqh', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'metatrader/MQL4/Experts/EdgePulse_Bridge.mq4', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'metatrader/MQL5/Experts/EdgePulse_Bridge.mq5', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'telegram-bot/bot/services/sync_listener.py', LF will be replaced by CRLF the next time Git touches it
```

## 3. Verbatim Verification Outputs

### 3.1 Alembic Online Migration (`alembic upgrade head` & `alembic current`)
```text
$ C:\Mohmmad\edgepulse-ai\.venv\Scripts\alembic.exe upgrade head (exit=0)
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.

$ C:\Mohmmad\edgepulse-ai\.venv\Scripts\alembic.exe current (exit=0)
0001_initial_schema (head)

INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
```

### 3.2 Backend & Bot Automated Tests (`pytest -v --tb=short`)
```text
$ C:\Mohmmad\edgepulse-ai\.venv\Scripts\pytest.exe -v --tb=short (exit=0)
============================= test session starts =============================
platform win32 -- Python 3.14.2, pytest-9.2.0, pluggy-1.7.0 -- C:\Mohmmad\edgepulse-ai\.venv\Scripts\python.exe
rootdir: C:\Mohmmad\edgepulse-ai\backend
configfile: pytest.ini
testpaths: tests
plugins: aiogram-3.34.0, anyio-4.16.0, asyncio-1.5.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 17 items

tests/test_auth_and_security.py::test_argon2id_password_hashing PASSED   [  5%]
tests/test_auth_and_security.py::test_login_and_refresh_token_rotation_and_reuse_detection PASSED [ 11%]
tests/test_auth_and_security.py::test_magic_login_single_use_and_expiry PASSED [ 17%]
tests/test_auth_and_security.py::test_telegram_miniapp_hmac_validation PASSED [ 23%]
tests/test_auth_and_security.py::test_ea_api_token_authentication PASSED [ 29%]
tests/test_auth_and_security.py::test_accounts_token_rotation_notifications_and_change_password PASSED [ 35%]
tests/test_ea_ingestion_and_sync.py::test_ea_full_lifecycle_ingestion_and_bidirectional_journal_sync PASSED [ 41%]
tests/test_health_and_schema.py::test_all_22_tables_registered_in_sqlalchemy_metadata PASSED [ 47%]
tests/test_health_and_schema.py::test_health_endpoint_contract PASSED    [ 52%]
tests/test_hotfix_regressions.py::test_rr_realized_uses_initial_sl_before_balance_fallback PASSED [ 58%]
tests/test_hotfix_regressions.py::test_zero_sl_tp_normalized_to_none_and_sl_removal_detected PASSED [ 64%]
tests/test_hotfix_regressions.py::test_prev_trade_outcome_sequence_none_win_loss_be PASSED [ 70%]
tests/test_hotfix_regressions.py::test_smart_scalper_throttling_counts_opens_only PASSED [ 76%]
tests/test_hotfix_regressions.py::test_sync_listener_reconnects_and_resubscribes_on_redis_disconnect PASSED [ 82%]
tests/test_telegram_contact_auth.py::test_telegram_onboarding_rejects_manual_text_and_spoofed_contact_and_accepts_own_contact PASSED [ 88%]
tests/test_telegram_contact_auth.py::test_backend_internal_endpoint_rejects_spoofed_contact_user_id PASSED [ 94%]
tests/test_telegram_contact_auth.py::test_telegram_bidirectional_sync_and_callback_update PASSED [100%]

============================= 17 passed in 4.33s ==============================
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
 ✓ Compiled successfully in 6.6s
   Linting and checking validity of types ...
   Collecting page data ...
   Generating static pages (0/9) ...
   Generating static pages (2/9) 
   Generating static pages (4/9) 
   Generating static pages (6/9) 
 ✓ Generating static pages (9/9)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                                 Size  First Load JS
┌ ○ /                                     4.3 kB         175 kB
├ ○ /_not-found                            996 B         104 kB
├ ○ /auth/magic                          1.12 kB         124 kB
├ ○ /journal                             1.99 kB         173 kB
├ ○ /login                               1.84 kB         161 kB
├ ○ /miniapp                             3.28 kB         166 kB
└ ○ /settings                             6.4 kB         129 kB
+ First Load JS shared by all             103 kB
  ├ chunks/255-73938ce8a8eac1ad.js       46.6 kB
  ├ chunks/4bd1b696-c023c6e3521b1417.js  54.2 kB
  └ other shared chunks (total)          2.01 kB


○  (Static)  prerendered as static content
```

### 3.5 Static Placeholder, Secret & MQL Syntax Audit
```text
Placeholder/Mock Scan: 0 violations
MQL 32-bit (int)ticket Cast Scan: 0 violations
Next Config Check: frontend/next.config.mjs present, next.config.ts absent
metatrader/Include/EdgePulse_Common.mqh: braces=71/71, parens=518/518, balanced=True
metatrader/MQL4/Experts/EdgePulse_Bridge.mq4: braces=67/67, parens=423/423, balanced=True
metatrader/MQL5/Experts/EdgePulse_Bridge.mq5: braces=77/77, parens=440/440, balanced=True
```
