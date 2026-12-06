from __future__ import annotations

import logging
import html
from uuid import UUID

from aiogram import F, Router
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton

from bot.services.api_client import BackendApiClient
from bot.states import JournalStates

logger = logging.getLogger(__name__)
router = Router(name="journal_callbacks")


@router.callback_query(F.data.startswith("jr:"))
async def handle_quick_journal_callback(
    callback: CallbackQuery,
    api_client: BackendApiClient | None = None,
    state: FSMContext | None = None,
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
    if field_code == "x" and value == "CUSTOM":
        if state is None or callback.message is None:
            await callback.answer("لطفاً دوباره تلاش کنید", show_alert=True)
            return
        await state.set_state(JournalStates.awaiting_custom_exit_reason)
        await state.update_data(custom_exit_trade_id=trade_id, custom_exit_chat_id=callback.message.chat.id, custom_exit_message_id=callback.message.message_id)
        await callback.message.answer(
            "✍️ دلیل شخصی خروج را بنویسید (۱ تا ۲۸۰ نویسه).\nType your exit reason (1–280 characters).",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="انصراف / Cancel", callback_data="exit-reason:cancel")]]),
        )
        await callback.answer()
        return
    if field_code == "x" and value == "NOT_FOLLOWING_PLAN":
        patch_payload["exit_reason"] = value
        label = "🚫 عدم پایبندی به برنامه"
    elif field_code == "h" and value in ("BULLISH", "BEARISH", "NEUTRAL"):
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


@router.callback_query(F.data == "exit-reason:cancel")
async def cancel_custom_exit_reason(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("لغو شد / Cancelled")
    if callback.message:
        await callback.message.edit_text("ثبت دلیل شخصی لغو شد. / Custom reason cancelled.", reply_markup=None)


@router.message(JournalStates.awaiting_custom_exit_reason)
async def handle_custom_exit_reason(message: Message, state: FSMContext, api_client: BackendApiClient | None = None) -> None:
    reason = (message.text or "").strip()
    if reason.casefold() in ("/cancel", "انصراف", "cancel"):
        await state.clear()
        await message.answer("لغو شد / Cancelled")
        return
    if not reason or len(reason) > 280:
        await message.answer("دلیل خروج باید بین ۱ تا ۲۸۰ نویسه باشد. / Enter 1–280 characters.")
        return
    data = await state.get_data()
    trade_id = data.get("custom_exit_trade_id")
    if not trade_id or message.from_user is None:
        await state.clear()
        await message.answer("جلسه منقضی شد؛ دوباره از کارت معامله شروع کنید. / Session expired; reopen the trade card.")
        return
    try:
        await (api_client or BackendApiClient()).patch_trade_journal(
            telegram_id=message.from_user.id, trade_id=trade_id,
            patch_payload={"exit_reason": "CUSTOM", "exit_reason_custom": reason},
        )
    except Exception as exc:
        logger.warning("Custom exit reason save failed: %s", exc)
        await message.answer("ذخیره نشد؛ دوباره تلاش کنید یا انصراف بزنید. / Save failed; retry or cancel.")
        return
    await state.clear()
    await message.answer(f"✅ دلیل خروج ذخیره و با وب همگام شد:\n{html.escape(reason)}", parse_mode=ParseMode.HTML)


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
