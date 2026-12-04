from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from database import db
from utils.logger import logger


class MembershipService:
    @staticmethod
    async def get_active_channels() -> list:
        conn = await db.connect()
        try:
            async with conn.execute(
                "SELECT id, chat_id, title, invite_link FROM channels WHERE is_active = 1 ORDER BY id ASC"
            ) as cursor:
                return await cursor.fetchall()
        finally:
            await conn.close()

    @staticmethod
    async def check_user_memberships(bot: Bot, user_id: int) -> tuple[bool, list]:
        """
        بررسی عضویت کاربر در تمام کانال‌های فعال.
        خروجی: (آیا عضو همه هست؟، لیست کانال‌هایی که هنوز عضو نیست)
        """
        active_channels = await MembershipService.get_active_channels()
        if not active_channels:
            return True, []

        not_joined = []
        conn = await db.connect()
        try:
            for ch in active_channels:
                try:
                    member = await bot.get_chat_member(chat_id=ch["chat_id"], user_id=user_id)
                    if member.status in ("member", "administrator", "creator"):
                        await conn.execute(
                            """
                            INSERT INTO channel_memberships (user_id, channel_id, verified_at, last_checked_at)
                            VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                            ON CONFLICT(user_id, channel_id) DO UPDATE SET last_checked_at = CURRENT_TIMESTAMP
                            """,
                            (user_id, ch["id"]),
                        )
                    else:
                        not_joined.append(ch)
                except (TelegramBadRequest, TelegramForbiddenError) as e:
                    logger.warning(
                        "Cannot check membership for user %s in channel %s (%s): %s",
                        user_id,
                        ch["title"],
                        ch["chat_id"],
                        e,
                    )
                    not_joined.append(ch)
                except Exception as e:
                    logger.error("Unexpected API error checking membership: %s", e)
                    not_joined.append(ch)

            await conn.commit()
        finally:
            await conn.close()

        return len(not_joined) == 0, not_joined
