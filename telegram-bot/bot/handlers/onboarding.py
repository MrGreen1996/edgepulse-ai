import html
import logging

from aiogram import F, Router
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardRemove

from bot.config import get_bot_settings
from bot.keyboards.onboarding import (
    share_contact_keyboard,
    welcome_inline_keyboard,
)
from bot.services.api_client import BackendApiClient
from bot.states import OnboardingStates

logger = logging.getLogger(__name__)
router = Router(name="onboarding")


def _format_welcome_card(reg_data: dict) -> str:
    username = html.escape(str(reg_data.get("username", "")))
    if reg_data.get("already_registered"):
        prefix = html.escape(str(reg_data.get("ea_api_token_prefix") or ""))
        return (
            f"👋 <b>خوش برگشتید به EdgePulse AI</b>\n\n"
            f"• نام کاربری: <code>{username}</code>\n"
            f"• پیشوند کلید EA فعلی: <code>{prefix}...</code>\n\n"
            f"از دکمه‌های زیر می‌توانید مستقیماً وارد پنل وب یا مینی‌اپ شوید."
        )

    password = html.escape(str(reg_data.get("temporary_password", "")))
    ea_token = html.escape(str(reg_data.get("ea_api_token", "")))
    return (
        f"🎉 <b>حساب شما در EdgePulse AI ساخته شد!</b>\n\n"
        f"🔐 <b>مشخصات ورود یک‌باره:</b>\n"
        f"• نام کاربری: <code>{username}</code>\n"
        f"• رمز عبور: <code>{password}</code>\n"
        f"<i>(توصیه می‌شود پس از ورود، از بخش Settings رمز عبور خود را تغییر دهید)</i>\n\n"
        f"🤖 <b>کلید اتصال ربات متاتریدر (EA API Token):</b>\n"
        f"<code>{ea_token}</code>\n\n"
        f"📋 <b>اتصال سریع MT4 / MT5 در ۳ گام:</b>\n"
        f"۱) در متاتریدر به مسیر <code>Tools → Options → Expert Advisors</code> بروید و تیک <b>Allow WebRequest</b> را بزنید و آدرس <code>https://journal.samogroup.company</code> را اضافه کنید.\n"
        f"۲) اکسپرت <code>EdgePulse_Bridge</code> را روی یک چارت قرار دهید.\n"
        f"۳) مقدار <code>EA_API_Token</code> بالا را در تنظیمات اکسپرت Paste کرده و تایید بزنید."
    )


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    client = api_client or BackendApiClient()
    status_data = await client.get_user_status(message.from_user.id)
    if status_data.get("registered"):
        await state.clear()
        username = html.escape(str(status_data.get("username", "")))
        magic_url = status_data["magic_login_url"]
        miniapp_url = status_data["miniapp_url"]
        await message.answer(
            text=(
                f"👋 <b>سلام {username}!</b>\n"
                f"حساب شما فعال است. معاملات باز فعلی: <b>{status_data.get('open_trades_count', 0)}</b>\n"
                f"برای ورود فوری یا مشاهده ژورنال از دکمه‌های زیر استفاده کنید:"
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=welcome_inline_keyboard(magic_url, miniapp_url),
        )
        return

    await state.set_state(OnboardingStates.awaiting_contact)
    await message.answer(
        text=(
            "🚀 <b>به EdgePulse AI خوش آمدید</b>\n\n"
            "برای ثبت‌نام امن و ساخت خودکار حساب کاربری + کلید اتصال متاتریدر، لطفاً <b>فقط از طریق دکمه زیر</b> شماره تماس تلگرام خود را به اشتراک بگذارید.\n"
            "⚠️ <i>تایپ دستی شماره یا ارسال کانتکت دیگران مجاز نیست.</i>"
        ),
        parse_mode=ParseMode.HTML,
        reply_markup=share_contact_keyboard(),
    )


@router.message(StateFilter(OnboardingStates.awaiting_contact), F.contact)
@router.message(F.contact)
async def handle_contact_share(
    message: Message,
    state: FSMContext,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None or message.contact is None:
        return

    if message.contact.user_id is None or message.contact.user_id != message.from_user.id:
        logger.warning(
            "Rejected spoofed/forwarded contact share: from_user=%s contact_user_id=%s",
            message.from_user.id,
            message.contact.user_id,
        )
        await message.answer(
            text=(
                "⛔ <b>خطای امنیتی احراز هویت</b>\n"
                "شماره ارسال‌شده متعلق به حساب تلگرام شما نیست (امکان ارسال کانتکت فورواردی وجود ندارد).\n"
                "لطفاً فقط با دکمه «📱 اشتراک‌گذاری شماره تماس جهت ثبت‌نام» شماره خودتان را ارسال کنید."
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=share_contact_keyboard(),
        )
        return

    client = api_client or BackendApiClient()
    settings = get_bot_settings()
    try:
        reg_data = await client.register_contact(
            telegram_id=message.from_user.id,
            contact_user_id=message.contact.user_id,
            phone_number=message.contact.phone_number,
            full_name=message.from_user.full_name,
            telegram_username=message.from_user.username,
        )
    except Exception as exc:
        logger.error("Contact registration backend error: %s", exc)
        await message.answer(
            text=f"❌ خطا در ثبت‌نام: {html.escape(str(exc))}\nلطفاً دوباره دکمه اشتراک‌گذاری شماره را بزنید.",
            parse_mode=ParseMode.HTML,
            reply_markup=share_contact_keyboard(),
        )
        return

    await state.clear()
    await message.answer(
        text="✅ شماره تماس شما با موفقیت تایید شد.",
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(
        text=_format_welcome_card(reg_data),
        parse_mode=ParseMode.HTML,
        reply_markup=welcome_inline_keyboard(
            magic_url=reg_data["magic_login_url"],
            miniapp_url=reg_data.get("miniapp_url", settings.miniapp_url),
        ),
    )


@router.message(StateFilter(OnboardingStates.awaiting_contact))
async def handle_invalid_onboarding_input(message: Message) -> None:
    """Explicitly reject typed text (including phone digits), photos, voice, or stickers."""
    await message.answer(
        text=(
            "🚫 <b>ورود دستی شماره غیرفعال است</b>\n\n"
            "لطفاً شماره موبایل را تایپ نکنید و پیام متنی، ویس، عکس یا استیکر ارسال نفرمایید.\n"
            "جهت احراز هویت واقعی، فقط دکمه زیر را لمس کنید 👇"
        ),
        parse_mode=ParseMode.HTML,
        reply_markup=share_contact_keyboard(),
    )
