import os
import asyncio
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import config
from database import db
from handlers import admin, channels, files, statistics, users
from services.deletion_service import DeletionService
from utils.logger import logger


async def health_check(request):
    return web.Response(text="Cinema Bot is running 24/7!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Health check web server started on port %s", port)


async def main():
    logger.info("Starting Cinema Bot...")
    await db.init_db()
    await start_web_server()

    bot = Bot(token=config.bot_token)
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(admin.router)
    dp.include_router(channels.router)
    dp.include_router(files.router)
    dp.include_router(statistics.router)
    dp.include_router(users.router)

    await bot.delete_webhook(drop_pending_updates=True)
    await DeletionService.recover_pending_deletions(bot)

    logger.info("Bot polling started successfully.")

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot terminated by user.")
