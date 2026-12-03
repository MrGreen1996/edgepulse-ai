from __future__ import annotations

import html
import io

from aiogram import F, Router
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from bot.config import get_bot_settings
from bot.keyboards.onboarding import share_contact_keyboard, welcome_inline_keyboard
from bot.services.api_client import BackendApiClient
from bot.states import OnboardingStates

router = Router(name="commands")


async def _handle_unregistered_if_needed(
    message: Message,
    state: FSMContext | None,
    exc: Exception,
) -> bool:
    if "not registered" in str(exc).lower():
        if state is not None:
            await state.set_state(OnboardingStates.awaiting_contact)
        await message.answer(
            text="⚠️ ابتدا با اشتراک‌گذاری شماره تماس ثبت‌نام کنید:",
            reply_markup=share_contact_keyboard(),
        )
        return True
    return False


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
        "👤 <b>وضعیت حساب کاربری EdgePulse AI</b>",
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
                "👻 <b>ثبت فرصت ازدست‌رفته (معامله نگرفته)</b>\n"
                "فرمت ارسال سریع:\n"
                "<code>/ghost SYMBOL BUY|SELL ENTRY SL TP [EMOTION] [REASON]</code>\n"
                "مثال:\n"
                "<code>/ghost EURUSD BUY 1.0850 1.0830 1.0910 FEAR ورود لندن به دلیل تردید از دست رفت</code>"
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
            f"👻 <b>فرصت ازدست‌رفته با موفقیت ثبت شد</b>\n"
            f"• نماد: <b>{html.escape(created['symbol'])}</b> ({created['direction']})\n"
            f"• ورود: <code>{created['planned_entry']}</code> | حد ضرر: <code>{created['planned_sl']}</code> | حد سود: <code>{created['planned_tp']}</code>\n"
            f"• نسبت سود به ریسک: <b>{rr_text}</b> | حس لحظه‌ای: <b>{html.escape(str(created.get('emotion_tag') or '-'))}</b>\n"
            f"• وضعیت: <code>در حال پیگیری</code>"
        ),
        parse_mode=ParseMode.HTML,
    )


@router.message(Command("checkin"))
async def cmd_daily_checkin(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 4:
        await message.answer(
            "🧘 <b>چک‌این ۳۰ ثانیه‌ای آمادگی پیش از بازار</b>\n"
            "لطفاً اعداد ۱ تا ۱۰ را به ترتیب <code>خواب استرس تمرکز</code> بفرستید:\n"
            "<code>/checkin 8 3 9 Ready for London</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    try:
        sleep = max(1, min(10, int(parts[1])))
        stress = max(1, min(10, int(parts[2])))
        focus = max(1, min(10, int(parts[3])))
    except ValueError:
        await message.answer("⚠️ مقادیر خواب، استرس و تمرکز باید اعداد صحیح بین ۱ تا ۱۰ باشند.")
        return
    notes = " ".join(parts[4:]) if len(parts) >= 5 else None

    client = api_client or BackendApiClient()
    try:
        res = await client.daily_checkin(message.from_user.id, sleep, stress, focus, notes)
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا در ثبت چک‌این: {html.escape(str(exc))}")
        return

    news_count = len(res.get("upcoming_news") or [])
    await message.answer(
        text=(
            f"🧠 <b>گزارش آمادگی امروز ثبت شد</b>\n"
            f"• شاخص آمادگی (Readiness): <b>{res.get('readiness_index')}/100</b>\n"
            f"• تمرکز کلیدی امروز: <i>{html.escape(str(res.get('daily_focus_rule_fa') or res.get('daily_focus_rule') or '-'))}</i>\n"
            f"• رویدادهای خبری ۲۴ ساعت آینده: <b>{news_count}</b> مورد"
        ),
        parse_mode=ParseMode.HTML,
    )


@router.message(Command("hud"))
async def cmd_hud(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    client = api_client or BackendApiClient()
    try:
        hud = await client.get_hud(message.from_user.id)
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا در دریافت HUD: {html.escape(str(exc))}")
        return

    lock_txt = "🔒 <b>قفل موقت فعال</b>" if hud.get("is_hard_locked") else "🟢 آماده معامله"
    await message.answer(
        text=(
            f"🎮 <b>وضعیت لحظه‌ای معامله‌گر (Trader HUD • {html.escape(str(hud.get('username', '')))})</b>\n"
            f"• سطح / لیگ: <b>{hud.get('level_rank')} • {hud.get('league_tier')}</b> (<code>{hud.get('total_xp')} امتیاز</code>)\n"
            f"• ظرفیت ریسک روزانه: <b>{hud.get('daily_hp_remaining_pct')}%</b>\n"
            f"• شاخص هیجان و خشم: <b>{hud.get('tilt_meter_score')}/100</b>\n"
            f"• زنجیره روزهای منظم: <b>{hud.get('discipline_streak')}</b> | محافظ سرمایه: {lock_txt}"
        ),
        parse_mode=ParseMode.HTML,
    )


@router.message(Command("card"))
async def cmd_verified_card(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    client = api_client or BackendApiClient()
    try:
        png_bytes = await client.get_verified_card_png(message.from_user.id)
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا در تولید کارت تاییدشده: {html.escape(str(exc))}")
        return

    photo = BufferedInputFile(png_bytes, filename="edgepulse_verified_card.png")
    await message.answer_photo(
        photo=photo,
        caption=(
            "🏅 <b>کارت عملکرد تاییدشده EdgePulse AI</b>\n"
            "• مبتنی بر R-Multiple و نمره دیسیپلین (بدون افشای موجودی دلاری)"
        ),
        parse_mode=ParseMode.HTML,
    )


@router.message(Command("lock"))
async def cmd_lock(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").strip().split()
    mins = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 30
    client = api_client or BackendApiClient()
    try:
        await client.control_lock(message.from_user.id, action="LOCK", duration_minutes=mins)
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا: {html.escape(str(exc))}")
        return
    await message.answer(f"🔒 قفل سخت و دستور بستن فوری برای <b>{mins} دقیقه</b> در متاتریدر صف شد.", parse_mode=ParseMode.HTML)


@router.message(Command("unlock"))
async def cmd_unlock(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    client = api_client or BackendApiClient()
    try:
        await client.control_lock(message.from_user.id, action="UNLOCK")
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا: {html.escape(str(exc))}")
        return
    await message.answer("🔓 دستور آزادسازی قفل سخت برای متاتریدر صف شد.")


@router.message(Command("ask"))
async def cmd_ask_edge(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").strip()
    question = raw[4:].strip() if raw.lower().startswith("/ask") else raw
    if not question:
        await message.answer("💬 سوال خود را بنویسید، مثلاً:\n<code>/ask عملکرد من بعد از معاملات ضررده چطور بوده؟</code>", parse_mode=ParseMode.HTML)
        return

    client = api_client or BackendApiClient()
    try:
        res = await client.edge_chat(message.from_user.id, question)
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا در تحلیل کوانت: {html.escape(str(exc))}")
        return
    await message.answer(
        text=f"🤖 <b>پاسخ دستیار هوشمند</b>\n\n{html.escape(str(res.get('answer_markdown', '')))}",
        parse_mode=ParseMode.HTML,
    )


@router.message(Command("flightcheck"))
async def cmd_flight_check(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 3:
        await message.answer(
            "✈️ <b>چک‌لیست پیش‌پرواز ۵ ثانیه‌ای</b>\n"
            "<code>/flightcheck SYMBOL BUY|SELL [توضیح ایده]</code>\n"
            "یا عکس چارت را با کپشن <code>/flightcheck EURUSD BUY</code> بفرستید.",
            parse_mode=ParseMode.HTML,
        )
        return
    sym = parts[1].upper()
    direction = "SELL" if parts[2].upper() == "SELL" else "BUY"
    idea = " ".join(parts[3:]) if len(parts) >= 4 else None
    client = api_client or BackendApiClient()
    try:
        fc = await client.flight_check(message.from_user.id, sym, direction, idea_text=idea)
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا: {html.escape(str(exc))}")
        return
    icon = "🟢" if fc.get("verdict") == "GREEN" else ("🟡" if fc.get("verdict") == "YELLOW" else "🔴")
    summary = fc.get("summary_fa") or fc.get("summary_en") or ""
    await message.answer(
        text=(
            f"{icon} <b>نتیجه بررسی پیش از ورود: {fc.get('verdict')} ({fc.get('readiness_score')}/100)</b>\n"
            f"• نماد: <b>{sym} {direction}</b>\n"
            f"• جمع‌بندی: {html.escape(str(summary))}"
        ),
        parse_mode=ParseMode.HTML,
    )


@router.message(F.voice)
async def handle_voice_journal(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None or message.voice is None:
        return

    replied_trade_id: str | None = None
    if message.reply_to_message is not None and state is not None:
        redis_conn = getattr(getattr(state, "storage", None), "redis", None)
        if redis_conn is not None:
            try:
                val = await redis_conn.get(
                    f"tg_msg_trade:{message.chat.id}:{message.reply_to_message.message_id}"
                )
                if val:
                    replied_trade_id = val.decode("utf-8") if isinstance(val, bytes) else str(val)
            except Exception:
                replied_trade_id = None

    audio_bytes: bytes = getattr(message.voice, "raw_bytes", b"")
    if not audio_bytes and message.bot is not None:
        buf = io.BytesIO()
        tg_file = await message.bot.get_file(message.voice.file_id)
        await message.bot.download_file(tg_file.file_path, destination=buf)
        audio_bytes = buf.getvalue()

    client = api_client or BackendApiClient()
    try:
        res = await client.voice_to_journal(
            telegram_id=message.from_user.id,
            audio_bytes=audio_bytes,
            mime_type=getattr(message.voice, "mime_type", None) or "audio/ogg",
            trade_id=replied_trade_id,
        )
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا در پردازش ویس ژورنال: {html.escape(str(exc))}")
        return

    await message.answer(
        text=(
            f"🎙 <b>ویس ژورنال با موفقیت ثبت شد</b>\n"
            f"• معامله: <b>{html.escape(str(res.get('symbol', '-')))}</b> ({res.get('direction', '-')})\n"
            f"• بایاس HTF: <code>{res.get('htf_bias') or '-'}</code> | اطمینان: <code>{res.get('confidence_pct') or '-'}%</code>\n"
            f"• نمره دیسیپلین: <b>{res.get('discipline_score') or '-'}/100</b>\n"
            f"• متن استخراج‌شده: <i>{html.escape(str(res.get('transcript') or ''))}</i>"
        ),
        parse_mode=ParseMode.HTML,
    )


@router.message(F.photo)
async def handle_chart_photo_flightcheck(
    message: Message,
    state: FSMContext | None = None,
    api_client: BackendApiClient | None = None,
) -> None:
    if message.from_user is None or not message.photo:
        return
    caption = (message.caption or "").strip()
    if not caption:
        return
    tokens = caption.split()
    if tokens[0].lower().startswith("/flightcheck"):
        tokens = tokens[1:]
    sym = tokens[0].upper() if len(tokens) >= 1 else "EURUSD"
    direction = "SELL" if (len(tokens) >= 2 and tokens[1].upper() == "SELL") else "BUY"

    img_bytes: bytes = getattr(message.photo[-1], "raw_bytes", b"")
    if not img_bytes and message.bot is not None:
        buf = io.BytesIO()
        tg_file = await message.bot.get_file(message.photo[-1].file_id)
        await message.bot.download_file(tg_file.file_path, destination=buf)
        img_bytes = buf.getvalue()

    client = api_client or BackendApiClient()
    try:
        fc = await client.flight_check(
            message.from_user.id,
            symbol=sym,
            direction=direction,
            idea_text=caption,
            image_bytes=img_bytes or None,
        )
    except Exception as exc:
        if await _handle_unregistered_if_needed(message, state, exc):
            return
        await message.answer(f"❌ خطا در چک چارت: {html.escape(str(exc))}")
        return
    icon = "🟢" if fc.get("verdict") == "GREEN" else ("🟡" if fc.get("verdict") == "YELLOW" else "🔴")
    summary = fc.get("summary_fa") or fc.get("summary_en") or ""
    await message.answer(
        text=f"{icon} <b>بررسی نمودار پیش از ورود: {fc.get('verdict')} ({fc.get('readiness_score')}/100)</b>\n{html.escape(str(summary))}",
        parse_mode=ParseMode.HTML,
    )
