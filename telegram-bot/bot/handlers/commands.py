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
