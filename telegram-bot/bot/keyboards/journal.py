from __future__ import annotations

from uuid import UUID

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def quick_journal_keyboard(trade_id: str | UUID) -> InlineKeyboardMarkup:
    trade_hex = UUID(str(trade_id)).hex
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🚫 عدم پایبندی به برنامه", callback_data=f"jr:{trade_hex}:x:NOT_FOLLOWING_PLAN"),
                InlineKeyboardButton(text="✍️ دلیل شخصی", callback_data=f"jr:{trade_hex}:x:CUSTOM"),
            ],
            [
                InlineKeyboardButton(
                    text="📈 صعودی",
                    callback_data=f"jr:{trade_hex}:h:BULLISH",
                ),
                InlineKeyboardButton(
                    text="📉 نزولی",
                    callback_data=f"jr:{trade_hex}:h:BEARISH",
                ),
                InlineKeyboardButton(
                    text="⚖️ خنثی",
                    callback_data=f"jr:{trade_hex}:h:NEUTRAL",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🎯 اطمینان ۶۰٪",
                    callback_data=f"jr:{trade_hex}:c:60",
                ),
                InlineKeyboardButton(
                    text="🎯 ۸۰٪",
                    callback_data=f"jr:{trade_hex}:c:80",
                ),
                InlineKeyboardButton(
                    text="🎯 ۹۵٪",
                    callback_data=f"jr:{trade_hex}:c:95",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🧘 آرام",
                    callback_data=f"jr:{trade_hex}:e:CALM",
                ),
                InlineKeyboardButton(
                    text="⚡ عجله برای ورود",
                    callback_data=f"jr:{trade_hex}:e:FOMO",
                ),
                InlineKeyboardButton(
                    text="😰 ترس",
                    callback_data=f"jr:{trade_hex}:e:FEAR",
                ),
                InlineKeyboardButton(
                    text="🛡 منظم",
                    callback_data=f"jr:{trade_hex}:e:DISCIPLINED",
                ),
            ],
        ]
    )


def risk_cooldown_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="❄️ توقف موقت (۳۰ دقیقه)",
                    callback_data="cooldown:30",
                ),
                InlineKeyboardButton(
                    text="🔒 قفل حساب (۶۰ دقیقه)",
                    callback_data="cooldown:60",
                ),
            ]
        ]
    )
