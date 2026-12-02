from uuid import UUID

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def quick_journal_keyboard(trade_id: str | UUID) -> InlineKeyboardMarkup:
    trade_hex = UUID(str(trade_id)).hex
    return InlineKeyboardMarkup(
        inline_keyboard=[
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
                    text="⚡ FOMO",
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
