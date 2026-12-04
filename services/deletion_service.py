import asyncio
import time
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from database import db
from utils.logger import logger


class DeletionService:
    @staticmethod
    async def schedule_deletion(bot: Bot, chat_id: int, message_id: int, delay_seconds: int = 30) -> None:
        delete_at = time.time() + delay_seconds
        conn = await db.connect()
        try:
            cursor = await conn.execute(
                """
                INSERT INTO scheduled_deletions (chat_id, message_id, delete_at, status)
                VALUES (?, ?, ?, 'pending')
                """,
                (chat_id, message_id, delete_at),
            )
            await conn.commit()
            record_id = cursor.lastrowid
        finally:
            await conn.close()

        asyncio.create_task(
            DeletionService._wait_and_delete(bot, record_id, chat_id, message_id, delay_seconds)
        )

    @staticmethod
    async def _wait_and_delete(
        bot: Bot, record_id: int, chat_id: int, message_id: int, delay: float
    ) -> None:
        if delay > 0:
            await asyncio.sleep(delay)

        status = "deleted"
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except (TelegramBadRequest, TelegramForbiddenError) as e:
            logger.warning("Could not delete message %s in chat %s: %s", message_id, chat_id, e)
            status = "failed"
        except Exception as e:
            logger.error("Unexpected error deleting message %s: %s", message_id, e)
            status = "failed"

        conn = await db.connect()
        try:
            await conn.execute(
                "UPDATE scheduled_deletions SET status = ? WHERE id = ?",
                (status, record_id),
            )
            await conn.commit()
        finally:
            await conn.close()

    @staticmethod
    async def recover_pending_deletions(bot: Bot) -> None:
        """بازیابی تایمرهای حذف پیام باقی‌مانده در صورت ری‌استارت شدن ربات"""
        conn = await db.connect()
        try:
            async with conn.execute(
                "SELECT id, chat_id, message_id, delete_at FROM scheduled_deletions WHERE status = 'pending'"
            ) as cursor:
                rows = await cursor.fetchall()
        finally:
            await conn.close()

        if not rows:
            return

        now = time.time()
        logger.info("Recovering %d pending message deletions...", len(rows))
        for row in rows:
            remaining = max(0.0, row["delete_at"] - now)
            asyncio.create_task(
                DeletionService._wait_and_delete(
                    bot, row["id"], row["chat_id"], row["message_id"], remaining
                )
            )
