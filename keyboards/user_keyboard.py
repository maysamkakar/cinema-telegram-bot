from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton


def get_user_start_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    buttons = [[KeyboardButton(text="🎬 راهنمای دریافت فیلم")]]
    if is_admin:
        buttons.append([KeyboardButton(text="⚙️ پنل مدیریت")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_force_sub_keyboard(channels: list, file_id: int) -> InlineKeyboardMarkup:
    buttons = []
    for ch in channels:
        buttons.append([InlineKeyboardButton(text=f"📢 {ch['title']}", url=ch["invite_link"])])
    buttons.append([InlineKeyboardButton(text="✅ عضو شدم، بررسی کن", callback_data=f"check_sub:{file_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)
