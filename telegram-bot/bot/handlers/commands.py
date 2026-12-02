from __future__ import annotations

import html

from aiogram import Router
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from bot.config import get_bot_settings
from bot.keyboards.onboarding import share_contact_keyboard, welcome_inline_keyboard
from bot.services.api_client import BackendApiClient
from bot.states import OnboardingStates

router = Router(name="commands")


@router.message(Command("webapp"))
async def cmd_webapp(message: Message) -> None:
    settings = get_bot_settings()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📊 باز کردن مینی‌اپ ژورنال",
                    web_app=WebAppInfo(url=settings.miniapp_url),
                )
            ]
        ]
    )
    await message.answer(
        text="📱 برای مشاهده زنده معاملات و ثبت سریع ژورنال، مینی‌اپ زیر را باز کنید:",
        reply_markup=kb,
    )


@router.message(Command("account", "status"))
async def cmd_account_status(
    message: Message,
    state: FSMContext,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    client = api_client or BackendApiClient()
    data = await client.get_user_status(message.from_user.id)
    if not data.get("registered"):
        await state.set_state(OnboardingStates.awaiting_contact)
        await message.answer(
            text="⚠️ هنوز ثبت‌نام نکرده‌اید. لطفاً شماره تماس خود را از دکمه زیر به اشتراک بگذارید:",
            reply_markup=share_contact_keyboard(),
        )
        return

    accounts = data.get("accounts") or []
    lines = [
        f"👤 <b>وضعیت حساب کاربری EdgePulse AI</b>",
        f"• نام کاربری: <code>{html.escape(str(data.get('username', '')))}</code>",
        f"• کل معاملات ثبت‌شده: <b>{data.get('total_trades_count', 0)}</b> (باز: <b>{data.get('open_trades_count', 0)}</b>)",
        "",
        "🏦 <b>حساب‌های معاملاتی متصل:</b>",
    ]
    for acc in accounts:
        hb = acc.get("last_heartbeat_at")
        conn_icon = "🟢 متصل" if hb else "🟡 در انتظار اتصال EA"
        lock_badge = " 🔒 <b>قفل سخت فعال</b>" if acc.get("is_hard_locked") else ""
        lines.append(
            f"• <b>{html.escape(str(acc.get('broker_name', '-')))}</b> "
            f"(<code>{html.escape(str(acc.get('account_number', '-')))}</code> | {acc.get('platform')})\n"
            f"  بالانس: <code>{acc.get('current_balance', 0)}</code> | اکوییتی: <code>{acc.get('current_equity', 0)}</code>\n"
            f"  وضعیت: {conn_icon}{lock_badge} | پیشوند توکن: <code>{acc.get('ea_api_token_prefix', '')}...</code>"
        )

    await message.answer(
        text="\n".join(lines),
        parse_mode=ParseMode.HTML,
        reply_markup=welcome_inline_keyboard(
            magic_url=data["magic_login_url"],
            miniapp_url=data["miniapp_url"],
        ),
    )


@router.message(Command("ghost"))
async def cmd_ghost_trade(
    message: Message,
    state: FSMContext,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    text = (message.text or "").strip()
    parts = text.split()
    if len(parts) < 6:
        await message.answer(
            text=(
                "👻 <b>ثبت معامله شبح (Ghost Trade)</b>\n"
                "فرمت ارسال سریع:\n"
                "<code>/ghost SYMBOL BUY|SELL ENTRY SL TP [EMOTION] [REASON]</code>\n"
                "مثال:\n"
                "<code>/ghost EURUSD BUY 1.0850 1.0830 1.0910 FEAR Missed London entry due to hesitation</code>"
            ),
            parse_mode=ParseMode.HTML,
        )
        return

    symbol = parts[1].upper()
    direction = parts[2].upper()
    if direction not in {"BUY", "SELL"}:
        await message.answer("⚠️ جهت معامله باید BUY یا SELL باشد.")
        return

    try:
        entry = float(parts[3])
        sl = float(parts[4])
        tp = float(parts[5])
        if entry <= 0 or sl <= 0 or tp <= 0:
            raise ValueError("prices must be positive")
    except ValueError:
        await message.answer("⚠️ مقادیر Entry، SL و TP باید اعداد معتبر و بزرگتر از صفر باشند.")
        return

    emotion_tag = parts[6].upper()[:64] if len(parts) >= 7 else "HESITATION"
    hesitation_reason = " ".join(parts[7:])[:2000] if len(parts) >= 8 else "Logged via Telegram /ghost"

    client = api_client or BackendApiClient()
    try:
        created = await client.create_ghost_trade(
            telegram_id=message.from_user.id,
            payload={
                "symbol": symbol,
                "direction": direction,
                "planned_entry": entry,
                "planned_sl": sl,
                "planned_tp": tp,
                "emotion_tag": emotion_tag,
                "hesitation_reason": hesitation_reason,
            },
        )
    except Exception as exc:
        err_text = str(exc)
        if "not registered" in err_text.lower():
            await state.set_state(OnboardingStates.awaiting_contact)
            await message.answer(
                text="⚠️ ابتدا با اشتراک‌گذاری شماره تماس ثبت‌نام کنید:",
                reply_markup=share_contact_keyboard(),
            )
            return
        await message.answer(f"❌ خطا در ثبت معامله شبح: {html.escape(err_text)}")
        return

    rr_text = f"{created['planned_rr']}R" if created.get("planned_rr") is not None else "-"
    await message.answer(
        text=(
            f"👻 <b>معامله شبح با موفقیت ثبت شد</b>\n"
            f"• نماد: <b>{html.escape(created['symbol'])}</b> ({created['direction']})\n"
            f"• ورود: <code>{created['planned_entry']}</code> | SL: <code>{created['planned_sl']}</code> | TP: <code>{created['planned_tp']}</code>\n"
            f"• R:R برنامه‌ریزی‌شده: <b>{rr_text}</b> | احساس: <b>{html.escape(str(created.get('emotion_tag') or '-'))}</b>\n"
            f"• وضعیت: <code>TRACKING</code>"
        ),
        parse_mode=ParseMode.HTML,
    )
