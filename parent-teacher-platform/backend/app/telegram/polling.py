"""Local development without a public HTTPS URL: python -m app.telegram.polling"""
import asyncio
import logging

from app.core.config import get_settings
from app.telegram.bot import dispatcher, make_bot


async def main():
    logging.basicConfig(level=logging.INFO)
    get_settings().validate_for_startup()
    bot = make_bot()
    await bot.delete_webhook()
    await dispatcher().start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
