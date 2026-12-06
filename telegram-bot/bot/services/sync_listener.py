from __future__ import annotations

import asyncio
import html
import json
import logging
from collections.abc import Callable
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import RedisError
from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import URLInputFile

from bot.keyboards.journal import quick_journal_keyboard, risk_cooldown_keyboard

logger = logging.getLogger(__name__)
TG_MSG_TTL_SECONDS = 7 * 24 * 3600


def _format_trade_card(event_type: str, p: dict[str, Any]) -> str:
    symbol = p.get("symbol", "-")
    direction = p.get("direction", "-")
    dir_badge = "🟢 خرید (BUY)" if direction == "BUY" else "🔴 فروش (SELL)"

    if event_type == "trade.opened":
        return (
            f"⚡ <b>معامله جدید باز شد</b>\n"
            f"• نماد: <b>{symbol}</b> | {dir_badge}\n"
            f"• حجم: <code>{p.get('volume_lots', '-')}</code> لات\n"
            f"• قیمت ورود: <code>{p.get('actual_entry_price', '-')}</code>\n"
            f"• حد ضرر / سود: <code>{p.get('initial_sl', '-')}</code> / <code>{p.get('initial_tp', '-')}</code>\n"
            f"• سشن: <b>{p.get('session', '-')}</b>\n\n"
            f"👇 ژورنال سریع تک‌کلیکی:"
        )

    if event_type == "trade.modified":
        itype = p.get("intervention_type", "MODIFIED")
        warn = "⚠️ <b>هشدار مداخله (بزرگ‌شدن استاپ!)</b>" if itype == "SL_WIDENED" else "🛠 <b>تغییر در معامله باز</b>"
        return (
            f"{warn}\n"
            f"• نماد: <b>{symbol}</b> | نوع: <code>{itype}</code>\n"
            f"• SL قبلی ← جدید: <code>{p.get('old_sl', '-')}</code> ← <code>{p.get('new_sl', '-')}</code>\n"
            f"• R لحظه‌ای: <code>{p.get('r_at_event', '-')}</code>\n\n"
            f"👇 وضعیت ذهنی الان را ثبت کنید:"
        )

    # trade.closed
    net_pnl = p.get("net_pnl", 0)
    pnl_icon = "✅" if float(net_pnl or 0) >= 0 else "❌"
    return (
        f"{pnl_icon} <b>معامله بسته شد</b>\n"
        f"• نماد: <b>{symbol}</b> | {dir_badge}\n"
        f"• سود/زیان خالص: <code>{net_pnl}</code>\n"
        f"• R محقق‌شده / پتانسیل: <code>{p.get('rr_realized', '-')}R</code> / <code>{p.get('rr_max_potential', '-')}R</code>\n"
        f"• MFE / MAE (پیپ): <code>{p.get('mfe_pips', '-')}</code> / <code>{p.get('mae_pips', '-')}</code>\n\n"
        f"👇 جمع‌بندی احساسی و بایاس HTF:"
    )


async def handle_outbound_event(
    bot: Bot,
    redis_client: aioredis.Redis,
    envelope: dict[str, Any],
) -> None:
    event_type = envelope.get("type", "")
    payload = envelope.get("payload") or {}
    if not isinstance(payload, dict):
        return
    trade_id = payload.get("trade_id")
    telegram_id = payload.get("telegram_id")

    if event_type in ("tilt.alert", "risk.alert"):
        if not telegram_id:
            return
        chat_id = int(telegram_id)
        title = "🔥 <b>هشدار فشار روانی و معامله احساسی</b>" if event_type == "tilt.alert" else "🚨 <b>هشدار ریسک و محافظ سرمایه</b>"
        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"{title}\n"
                f"• امتیاز تیلت: <b>{payload.get('tilt_score', 0)}/100</b>\n"
                f"• ظرفیت ریسک باقیمانده (HP): <b>{payload.get('daily_hp_remaining_pct', 100)}%</b>\n"
                f"• دراودان روزانه: <code>{payload.get('daily_dd_pct', 0)}%</code>\n\n"
                f"برای حفظ سرمایه، قفل موقت متاتریدر را فعال کنید:"
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=risk_cooldown_keyboard(),
        )
        return

    if event_type == "news.upcoming" and telegram_id:
        mins = payload.get("minutes_away", 15)
        ccy = html.escape(str(payload.get("currency") or "USD"))
        impact = html.escape(str(payload.get("impact") or "HIGH"))
        title = html.escape(str(payload.get("title") or "خبر اقتصادی"))
        forecast = html.escape(str(payload.get("forecast") or "-"))
        previous = html.escape(str(payload.get("previous") or "-"))
        await bot.send_message(
            chat_id=int(telegram_id),
            text=(
                f"⏰ <b>هشدار خبر اقتصادی مهم تا {mins} دقیقه دیگر</b>\n"
                f"• ارز: <b>{ccy}</b> (<code>{impact}</code>)\n"
                f"• عنوان: <b>{title}</b>\n"
                f"• پیش‌بینی: <code>{forecast}</code> | قبلی: <code>{previous}</code>\n\n"
                f"پیش از انتشار خبر، ریسک و معاملات باز خود را مدیریت کنید."
            ),
            parse_mode=ParseMode.HTML,
        )
        return

    if event_type == "risk.hard_locked" and telegram_id:
        await bot.send_message(
            chat_id=int(telegram_id),
            text=(
                f"🔒 <b>قفل سخت متاتریدر فعال شد</b>\n"
                f"• دلیل: <code>{payload.get('reason', 'HARD_LOCK')}</code>\n"
                f"• مدت زمان: <b>{payload.get('duration_minutes', 30)} دقیقه</b>"
            ),
            parse_mode=ParseMode.HTML,
        )
        return

    if event_type == "admin.broadcast" and telegram_id:
        chat_id = int(telegram_id)
        media_type = str(payload.get("media_type") or "TEXT").upper()
        title = html.escape(str(payload.get("title") or "").strip())
        body_text = html.escape(str(payload.get("body_text") or "").strip())
        formatted = f"📣 <b>{title}</b>\n\n{body_text}" if title else body_text
        media_url = payload.get("media_url")
        caption = formatted[:1021] + "..." if len(formatted) > 1024 else formatted

        if media_type == "PHOTO" and media_url:
            await bot.send_photo(chat_id=chat_id, photo=media_url, caption=caption, parse_mode=ParseMode.HTML)
        elif media_type == "VIDEO" and media_url:
            await bot.send_video(chat_id=chat_id, video=media_url, caption=caption, parse_mode=ParseMode.HTML)
        elif media_type == "VOICE" and media_url:
            await bot.send_voice(chat_id=chat_id, voice=media_url, caption=caption, parse_mode=ParseMode.HTML)
        elif media_type == "DOCUMENT" and media_url:
            await bot.send_document(
                chat_id=chat_id,
                document=URLInputFile(media_url, filename=payload.get("media_filename") or "document"),
                caption=caption,
                parse_mode=ParseMode.HTML,
            )
        else:
            msg_text = formatted[:4093] + "..." if len(formatted) > 4096 else formatted
            await bot.send_message(chat_id=chat_id, text=msg_text, parse_mode=ParseMode.HTML)
        return

    if event_type == "mentor.commented" and telegram_id:
        await bot.send_message(
            chat_id=int(telegram_id),
            text=(
                f"🎓 <b>نظر جدید مربی درباره {payload.get('symbol', '')}</b>\n"
                f"• مربی: <b>{payload.get('mentor_name', 'مربی')}</b>\n"
                f"• متن: {payload.get('comment_text', '')}"
            ),
            parse_mode=ParseMode.HTML,
        )
        return

    if event_type in ("trade.opened", "trade.modified", "trade.closed"):
        if not telegram_id or not trade_id:
            return
        chat_id = int(telegram_id)
        if payload.get("throttled"):
            throttle_notice_key = f"tg_throttle_notice:{chat_id}"
            already_sent = await redis_client.get(throttle_notice_key)
            if not already_sent:
                await redis_client.set(throttle_notice_key, "1", ex=900)
                await bot.send_message(
                    chat_id=chat_id,
                    text=(
                        "🛡 <b>حالت ضداسپم اسکالپر فعال شد</b>\n"
                        "بیش از ۳ معامله در ۱۵ دقیقه باز/بسته شد. برای حفظ تمرکز، پرسش‌های تکی موقتاً متوقف شدند و در پنل وب قابل ثبت هستند."
                    ),
                    parse_mode=ParseMode.HTML,
                )
            return

        if payload.get("suppress_repetitive_qna") and event_type == "trade.opened":
            await bot.send_message(
                chat_id=chat_id,
                text=(
                    f"⚡ معامله <b>{payload.get('symbol')}</b> ({payload.get('direction')}) باز شد "
                    f"(حالت اصطکاک کم فاز ۳ — همگام‌سازی خودکار بدون مزاحمت)."
                ),
                parse_mode=ParseMode.HTML,
            )
            return

        text = _format_trade_card(event_type, payload)
        sent = await bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=quick_journal_keyboard(trade_id),
        )
        msg_record = json.dumps(
            {
                "chat_id": chat_id,
                "message_id": sent.message_id,
                "base_text": text,
            }
        )
        msg_key = f"tg_msg:{trade_id}:{event_type}"
        await redis_client.set(msg_key, msg_record, ex=TG_MSG_TTL_SECONDS)
        await redis_client.set(
            f"tg_msg_trade:{chat_id}:{sent.message_id}",
            str(trade_id),
            ex=TG_MSG_TTL_SECONDS,
        )
        await redis_client.sadd(f"tg_msg_keys:{trade_id}", msg_key)
        await redis_client.expire(f"tg_msg_keys:{trade_id}", TG_MSG_TTL_SECONDS)
        return

    if event_type == "journal.updated" and trade_id:
        keys_set = f"tg_msg_keys:{trade_id}"
        msg_keys = await redis_client.smembers(keys_set)
        for msg_key in msg_keys:
            raw = await redis_client.get(msg_key)
            if not raw:
                continue
            info = json.loads(raw)
            base_text = info.get("base_text", "")
            reason = payload.get("exit_reason_custom") or ("عدم پایبندی به برنامه" if payload.get("exit_reason") == "NOT_FOLLOWING_PLAN" else payload.get("exit_reason"))
            if reason:
                base_text += f"\n✍️ {html.escape(str(reason))}"
            source = "تلگرام" if payload.get("completed_via") == "TELEGRAM" else "پنل وب"
            updated_text = f"{base_text}\n\n✅ ثبت شد از طریق {source}"
            try:
                await bot.edit_message_text(
                    chat_id=int(info["chat_id"]),
                    message_id=int(info["message_id"]),
                    text=updated_text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=quick_journal_keyboard(trade_id),
                )
            except TelegramBadRequest:
                pass


async def run_outbound_sync_listener(
    bot: Bot,
    redis_url: str,
    *,
    redis_factory: Callable[..., Any] = aioredis.from_url,
    base_backoff: float = 1.0,
    max_backoff: float = 30.0,
) -> None:
    """Background task listening to Redis Pub/Sub channel telegram:outbound with auto-reconnect."""
    backoff = base_backoff
    while True:
        redis_client = None
        pubsub = None
        try:
            connection_options = {"decode_responses": True}
            if redis_factory is aioredis.from_url:
                connection_options.update(socket_connect_timeout=5, socket_timeout=5, socket_keepalive=True, health_check_interval=30)
            redis_client = redis_factory(redis_url, **connection_options)
            pubsub = redis_client.pubsub()
            await pubsub.subscribe("telegram:outbound")
            logger.info("Telegram outbound Redis sync listener subscribed")
            backoff = base_backoff

            while True:
                try:
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if msg and msg.get("data"):
                        raw_data = msg["data"]
                        if isinstance(raw_data, bytes):
                            raw_data = raw_data.decode("utf-8")
                        envelope = json.loads(raw_data)
                        if not isinstance(envelope, dict):
                            continue
                        await handle_outbound_event(bot, redis_client, envelope)
                    else:
                        await asyncio.sleep(0.05)
                except asyncio.CancelledError:
                    raise
                except (RedisError, ConnectionError, OSError) as exc:
                    logger.warning(
                        "Telegram Redis Pub/Sub connection lost (%s); reconnecting in %.1fs",
                        exc,
                        backoff,
                    )
                    break
                except Exception as exc:
                    logger.error("Error processing outbound Telegram event: %s", exc)
                    await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            raise
        except (RedisError, ConnectionError, OSError) as exc:
            logger.warning(
                "Failed subscribing to Redis Pub/Sub (%s); retrying in %.1fs",
                exc,
                backoff,
            )
        finally:
            if pubsub is not None:
                try:
                    await pubsub.unsubscribe("telegram:outbound")
                except Exception:
                    pass
                try:
                    await pubsub.aclose()
                except Exception:
                    pass
            if redis_client is not None:
                try:
                    await redis_client.aclose()
                except Exception:
                    pass

        await asyncio.sleep(backoff)
        backoff = min(max_backoff, backoff * 2.0)
