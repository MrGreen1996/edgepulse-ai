import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage

from bot.config import get_bot_settings
from bot.handlers.commands import router as commands_router
from bot.handlers.journal_callbacks import router as journal_callbacks_router
from bot.handlers.onboarding import router as onboarding_router
from bot.services.api_client import BackendApiClient
from bot.services.sync_listener import run_outbound_sync_listener

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def build_dispatcher(storage: RedisStorage | None = None) -> Dispatcher:
    dp = Dispatcher(storage=storage)
    dp["api_client"] = BackendApiClient()
    dp.include_router(onboarding_router)
    dp.include_router(commands_router)
    dp.include_router(journal_callbacks_router)
    return dp


async def main() -> None:
    settings = get_bot_settings()
    if not settings.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required to run the Telegram bot")

    storage = RedisStorage.from_url(settings.redis_tls_url)
    bot = Bot(
        token=settings.TELEGRAM_BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = build_dispatcher(storage=storage)

    sync_task = asyncio.create_task(
        run_outbound_sync_listener(bot=bot, redis_url=settings.redis_tls_url)
    )
    logger.info("Starting EdgePulse AI Telegram Bot (@%s)", settings.TELEGRAM_BOT_USERNAME)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        sync_task.cancel()
        try:
            await sync_task
        except asyncio.CancelledError:
            pass
        await storage.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
