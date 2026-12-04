from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton


def get_admin_main_menu(is_bot_active: bool = True) -> InlineKeyboardMarkup:
    status_text = "🟢 وضعیت ربات: روشن (کلیک برای خاموش کردن)" if is_bot_active else "🔴 وضعیت ربات: خاموش (کلیک برای روشن کردن)"
    buttons = [
        [InlineKeyboardButton(text="📢 مدیریت عضویت اجباری", callback_data="admin:channels")],
        [InlineKeyboardButton(text="🎬 دریافت فایل و مدیریت فیلم‌ها", callback_data="admin:files")],
        [InlineKeyboardButton(text="📊 آمار کلی ربات", callback_data="admin:stats")],
        [
            InlineKeyboardButton(text="📨 پیام همگانی", callback_data="admin:broadcast"),
            InlineKeyboardButton(text="🚫 مسدود/رفع مسدودیت", callback_data="admin:block_user"),
        ],
        [InlineKeyboardButton(text=status_text, callback_data="admin:toggle_bot")],
        [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی", callback_data="admin:back_home")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_back_to_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔙 بازگشت به پنل مدیریت", callback_data="admin:panel")]
        ]
    )


def get_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ انصراف")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
