from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)


def share_contact_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="📱 اشتراک‌گذاری شماره تماس جهت ثبت‌نام",
                    request_contact=True,
                )
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def welcome_inline_keyboard(magic_url: str, miniapp_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔗 ورود یک‌کلیکی به پنل وب",
                    url=magic_url,
                )
            ],
            [
                InlineKeyboardButton(
                    text="📊 باز کردن مینی‌اپ ژورنال",
                    web_app=WebAppInfo(url=miniapp_url),
                )
            ],
        ]
    )
