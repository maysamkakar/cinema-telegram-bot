import re
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from utils.logger import logger


def is_valid_invite_link(link: str) -> bool:
    link = link.strip()
    return bool(re.match(r"^https?://(t\.me|telegram\.me)/.+", link))


async def verify_bot_channel_access(bot: Bot, chat_identifier: str) -> tuple[bool, int | None, str]:
    """
    بررسی دسترسی ربات در کانال مورد نظر.
    خروجی: (موفقیت، آیدی عددی کانال، پیام وضعیت یا عنوان کانال)
    """
    chat_identifier = chat_identifier.strip()
    target: int | str = int(chat_identifier) if chat_identifier.lstrip("-").isdigit() else chat_identifier

    try:
        chat = await bot.get_chat(target)
        if chat.type not in ("channel", "supergroup"):
            return False, None, "❌ شناسه وارد شده مربوط به یک کانال یا سوپرگروه نیست."

        bot_info = await bot.get_me()
        member = await bot.get_chat_member(chat_id=chat.id, user_id=bot_info.id)

        if member.status not in ("administrator", "creator"):
            return False, None, "❌ ربات در این کانال **ادمین** نیست! لطفاً ابتدا ربات را در کانال ادمین کنید و دوباره تلاش کنید."

        return True, chat.id, chat.title or "بدون عنوان"

    except (TelegramBadRequest, TelegramForbiddenError) as e:
        logger.warning("Channel verification failed for %s: %s", chat_identifier, e)
        return False, None, "❌ کانال یافت نشد یا ربات دسترسی لازم را ندارد. مطمئن شوید ربات در کانال ادمین است."
    except Exception as e:
        logger.error("Unexpected error verifying channel %s: %s", chat_identifier, e)
        return False, None, "❌ خطایی در ارتباط با تلگرام رخ داد. لطفاً دوباره تلاش کنید."
