from __future__ import annotations

import logging
from uuid import UUID

from aiogram import F, Router
from aiogram.enums import ParseMode
from aiogram.types import CallbackQuery

from bot.services.api_client import BackendApiClient

logger = logging.getLogger(__name__)
router = Router(name="journal_callbacks")


@router.callback_query(F.data.startswith("jr:"))
async def handle_quick_journal_callback(
    callback: CallbackQuery,
    api_client: BackendApiClient | None = None,
) -> None:
    if callback.data is None or callback.from_user is None:
        return

    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer("داده نامعتبر", show_alert=False)
        return

    _, trade_hex, field_code, value = parts
    try:
        trade_id = str(UUID(hex=trade_hex))
    except ValueError:
        await callback.answer("شناسه معامله نامعتبر", show_alert=False)
        return

    patch_payload: dict = {}
    label = ""
    if field_code == "h" and value in ("BULLISH", "BEARISH", "NEUTRAL"):
        patch_payload["htf_bias"] = value
        label = f"بایاس HTF: {value}"
    elif field_code == "c" and value.isdigit():
        patch_payload["confidence_pct"] = int(value)
        label = f"اطمینان: {value}٪"
    elif field_code == "e":
        patch_payload["emotion_before"] = [value]
        label = f"حس لحظه‌ای: {value}"
    else:
        await callback.answer("گزینه نامعتبر", show_alert=False)
        return

    client = api_client or BackendApiClient()
    try:
        await client.patch_trade_journal(
            telegram_id=callback.from_user.id,
            trade_id=trade_id,
            patch_payload=patch_payload,
        )
    except Exception as exc:
        logger.error("Failed patching journal from callback: %s", exc)
        await callback.answer("❌ خطا در ثبت ژورنال", show_alert=True)
        return

    await callback.answer(f"✅ {label} ثبت و با وب سینک شد", show_alert=False)
    if callback.message is not None and hasattr(callback.message, "text"):
        current_text = callback.message.html_text or callback.message.text or ""
        sync_line = f"\n✅ <b>ثبت‌شده در تلگرام:</b> {label}"
        if sync_line not in current_text:
            try:
                await callback.message.edit_text(
                    text=current_text + sync_line,
                    parse_mode=ParseMode.HTML,
                    reply_markup=callback.message.reply_markup,
                )
            except Exception:
                pass


@router.callback_query(F.data.startswith("cooldown:"))
async def handle_risk_cooldown_callback(
    callback: CallbackQuery,
    api_client: BackendApiClient | None = None,
) -> None:
    if callback.data is None or callback.from_user is None:
        return
    parts = callback.data.split(":", 1)
    mins = int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 30
    client = api_client or BackendApiClient()
    try:
        await client.control_lock(
            telegram_id=callback.from_user.id,
            action="LOCK",
            duration_minutes=mins,
            reason=f"TELEGRAM_COOLDOWN_{mins}M",
        )
    except Exception as exc:
        logger.error("Failed activating cooldown lock: %s", exc)
        await callback.answer("❌ خطا در فعال‌سازی قفل", show_alert=True)
        return

    await callback.answer(f"❄️ قفل سخت {mins} دقیقه‌ای در متاتریدر فعال شد", show_alert=True)
    if callback.message is not None and hasattr(callback.message, "edit_text"):
        cur = callback.message.html_text or callback.message.text or ""
        try:
            await callback.message.edit_text(
                text=cur + f"\n\n🔒 <b>Cool-Down {mins} دقیقه‌ای فعال شد.</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=None,
            )
        except Exception:
            pass
