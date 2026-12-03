# EdgePulse AI — Production Android Mobile API Contract (Kotlin / Jetpack Compose)

- **Base URL (Production):** `https://journal.samogroup.company/api/v1`
- **WebSocket Stream:** `wss://journal.samogroup.company/ws/v1/stream?token={access_token}`
- **Envelope Format:** All JSON responses wrap payloads uniformly:
  ```json
  { "success": true, "data": { ... }, "meta": null }
  ```
  Errors return:
  ```json
  { "success": false, "error": { "code": "...", "message": "...", "details": {} } }
  ```

---

## 1. Authentication, Session Rotation & Account Blocking

| Endpoint | Method | Purpose | Request Body / Notes |
| --- | --- | --- | --- |
| `/auth/login` | `POST` | Password or phone login | `{ "identifier": "+989...", "password": "...", "device_info": {"os":"android","app_version":"1.0.0"} }` |
| `/auth/refresh` | `POST` | Single-use refresh rotation | `{ "refresh_token": "..." }` (reuse revokes all user sessions) |
| `/auth/logout` | `POST` | Revoke current or all refresh tokens | `{ "refresh_token": "..." }` |
| `/auth/me` | `GET` | Fetch profile + onboarding/tour flags | Includes `role`, `onboarding_completed`, `tour_completed`, `history_import_consent` |
| `/auth/tour-completed` | `POST` | Persist completed product spotlight tour | `{}` -> `{ "tour_completed": true }` |

### Mandatory Error Handling on Mobile Client
- **`HTTP 403` (`code: "ACCOUNT_BLOCKED"`):** Immediately clear encrypted local tokens (`EncryptedSharedPreferences`), disconnect WebSocket, and show the blocked account screen displaying `error.message`.
- **`HTTP 429` (`code: "AI_QUOTA_EXCEEDED"`):** Monthly AI allowance reached on the current subscription plan; prompt upgrade via `/subscriptions/plans`.
- **`HTTP 403` (`code: "PLAN_ACCOUNT_LIMIT_REACHED"`):** Max trading accounts reached on the user's current plan.

---

## 2. Single-Call App Bootstrap

### `GET /api/v1/mobile/bootstrap`
Requires `Authorization: Bearer <access_token>`. Returns everything the Jetpack Compose home screen needs in one round-trip:

- `user`: `{ id, username, full_name, phone_number, telegram_id, locale, timezone, role, onboarding_completed, tour_completed, history_import_consent }`
- `subscription`: `{ plan_code, status, ai_requests_used_this_month, monthly_ai_requests, ai_requests_remaining, max_trading_accounts, accounts_used, quota_reset_at, expires_at, plan }`
- `accounts`: Array of trading accounts with `is_online`, `is_hard_locked`, `current_balance`, `current_equity`
- `dashboard_summary`: `{ closed_trades, weighted_win_rate_pct, total_net_pnl, total_balance, total_equity }`
- `unread_notifications_count`: Integer badge count for Notification Inbox
- `playbooks`: Active strategy/setup list for one-tap journaling & pre-trade flight check
- `ws_stream_url`: `"/ws/v1/stream"`
- `feature_flags`: Feature booleans derived from active plan + server config
- `min_supported_version` & `latest_android_version`: Semantic version gates (`"1.0.0"`)

---

## 3. Onboarding & Enriched MetaTrader History Backfill

| Endpoint | Method | Payload | Notes |
| --- | --- | --- | --- |
| `/ai/dna/quiz` | `POST` | `{ trading_style, timeframes, markets, declared_max_risk_pct, preferred_sessions, account_type, tone_preference, q1..q8, complete_onboarding }` | Persists Trader DNA & risk defaults |
| `/ai/onboarding/history-consent` | `POST` | `{ "consent": "ACCEPTED" | "DECLINED", "account_id": null }` | Marks `onboarding_completed = true`; queues `IMPORT_ENRICHED_HISTORY` EA command if `ACCEPTED` |
| `/accounts/{account_id}/trigger-history-sync` | `POST` | Empty body | Queues 15-trade batched OHLC MFE/MAE + 50-bar ATR/regime + 20-bar post-exit scan |

### Weighted Analytics `source_scope` Query Parameter
Available on `GET /dashboard/summary`, `GET /quant/overview`, `GET /quant/mfe-mae`, `GET /quant/post-exit-and-near-miss`, and `POST /quant/what-if`:
- `WEIGHTED` *(default)*: Live EA trades weight `1.0`; imported MT4/MT5 history trades weight `0.35`.
- `LIVE_ONLY`: Live EA trades only (`1.0`).
- `HISTORY_ONLY`: Imported history trades only (`1.0` inside isolated view).
- `ALL_UNWEIGHTED`: Equal `1.0` weight across both sources.

---

## 4. Push Notifications & In-App Inbox

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/notifications/preferences` | `GET` / `PATCH` | Channel preferences (`TELEGRAM`, `WEB`, `MT_PANEL`, `PUSH`) & scalper throttling |
| `/notifications/devices` | `POST` | Register Firebase Cloud Messaging token `{ "device_token": "..." }` |
| `/notifications/devices/{token}` | `DELETE` | Unregister FCM device token on logout / token rotation |
| `/notifications/inbox` | `GET` | Paginated notifications (`page`, `page_size`, `unread_only`), signed `media_url` & `unread_count` |
| `/notifications/inbox/{id}/read` | `POST` | Mark single notification read |
| `/notifications/inbox/read-all` | `POST` | Clear unread badge count |

---

## 5. AI Co-Pilot Multipart & Edge Assistant Endpoints

- **`POST /ai/voice-to-journal`**: `multipart/form-data` with fields `file` (OGG/M4A/WAV/MP3, recommended `audio/ogg` or `audio/mp4`), optional `trade_id` (UUID), and `channel="ANDROID"`.
- **`POST /ai/flight-check`**: Accepts either `application/json` or `multipart/form-data` (for annotated chart screenshot upload `file` alongside `symbol`, `direction`, `setup_id`, `entry_price`, `sl_price`, `tp_price`, `risk_pct`, `idea_text`).
- **`POST /ai/vision-audit/{trade_id}`**: Audits stored MT4/MT5 screenshots against Playbook rules.
- **`POST /ai/debrief`**: Generates AI debrief (`period_days: 1..30`) + personalized quests.
- **`POST /ai/chat`**: Function-calling "Chat With Your Edge" assistant.
- **`POST /ai/daily-readiness`**: Set `checked_in_via="ANDROID"` with `sleep_score`, `stress_score`, `focus_score` (`1..10`).

---

## 6. Real-Time WebSocket Events (`/ws/v1/stream`)

Connect with Bearer access token in query string (`?token=...`). Server enforces `is_active` and closes blocked accounts with code `4003`.

| `type` | Trigger | Suggested Mobile Action |
| --- | --- | --- |
| `trade.opened` | Live trade synced from EA | Refresh open trades card; show quick journal notification |
| `trade.modified` | SL/TP change or partial close | Update live trade sheet; alert if `intervention_type == "SL_WIDENED"` |
| `trade.closed` | Live close settled | Update P&L KPI & prompt debrief / card share |
| `history.imported` | Enriched MT4/MT5 history batch saved | Reload dashboard/quant views (`enriched_count`, `imported_count`) |
| `risk.alert` / `tilt.alert` / `risk.hard_locked` | Prop Guard / Tilt Engine triggered | Display high-priority warning banner |
| `notification.new` | Admin broadcast or subscription update | Increment Inbox badge & prepend notification |
| `account.blocked` | Admin disabled account | Immediately revoke local session & navigate to Blocked screen |
