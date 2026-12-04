import html
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from handlers.admin import IsAdmin
from services.statistics_service import StatisticsService

router = Router()


def get_stats_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 به‌روزرسانی آمار", callback_data="admin:stats")],
            [InlineKeyboardButton(text="🔙 بازگشت به پنل مدیریت", callback_data="admin:panel")],
        ]
    )


@router.callback_query(IsAdmin(), F.data == "admin:stats")
async def show_bot_statistics(callback: CallbackQuery):
    stats = await StatisticsService.get_overall_stats()

    text = (
        "📊 <b>آمار کلی و زنده ربات</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👥 کل کاربران ثبت‌شده: <b>{stats['total_users']}</b> نفر\n"
        f"🆕 کاربران جدید امروز: <b>{stats['new_users_today']}</b> نفر\n"
        f"⚡ کاربران فعال (۷ روز اخیر): <b>{stats['active_users_7d']}</b> نفر\n\n"
        f"🎬 فیلم‌های فعال ثبت‌شده: <b>{stats['active_files']}</b> مورد\n"
        f"📥 کل درخواست‌های فیلم: <b>{stats['total_requests']}</b> بار\n"
        f"✅ کل ارسال‌های موفق: <b>{stats['total_successful_sends']}</b> بار\n"
        f"📢 کانال‌های فعال عضویت اجباری: <b>{stats['active_channels']}</b> کانال\n"
    )

    if stats["channels_breakdown"]:
        text += "\n📡 <b>آمار کانال‌های عضویت اجباری:</b>\n"
        for ch in stats["channels_breakdown"]:
            safe_ch = html.escape(ch["title"])
            text += f"• {safe_ch}: <b>{ch['verified_count']}</b> کاربر تأییدشده\n"

    if stats["top_files"]:
        text += "\n🔥 <b>محبوب‌ترین فیلم‌ها (بر اساس ارسال موفق):</b>\n"
        for f in stats["top_files"]:
            safe_title = html.escape(f["title"][:28])
            text += f"• [{f['id']}] {safe_title} — <b>{f['successful_sends']}</b> دانلود\n"

    try:
        await callback.message.edit_text(
            text,
            reply_markup=get_stats_keyboard(),
            parse_mode="HTML",
        )
    except Exception:
        pass
    await callback.answer("✅ آمار به‌روزرسانی شد.")
