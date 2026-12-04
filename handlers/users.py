import time
import html
from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import Message, CallbackQuery

from config import config
from database import db
from keyboards.user_keyboard import get_user_start_keyboard, get_force_sub_keyboard
from services.membership import MembershipService
from services.file_service import FileService
from services.deletion_service import DeletionService
from utils.logger import logger

router = Router()

# جلوگیری از کلیک‌های مکرر و اسپم روی یک فایل (کاربر، شناسه فایل) -> زمان آخرین ارسال
_recent_deliveries: dict[tuple[int, int], float] = {}


async def register_or_update_user(user) -> bool:
    conn = await db.connect()
    try:
        async with conn.execute("SELECT is_blocked FROM users WHERE user_id = ?", (user.id,)) as cursor:
            row = await cursor.fetchone()

        if row:
            await conn.execute(
                """
                UPDATE users
                SET username = ?, full_name = ?, last_seen = CURRENT_TIMESTAMP
                WHERE user_id = ?
                """,
                (user.username, user.full_name, user.id),
            )
            await conn.commit()
            return row["is_blocked"] == 1
        else:
            await conn.execute(
                """
                INSERT INTO users (user_id, username, full_name)
                VALUES (?, ?, ?)
                """,
                (user.id, user.username, user.full_name),
            )
            await conn.commit()
            logger.info("New user registered: %s (@%s)", user.id, user.username)
            return False
    finally:
        await conn.close()


async def send_requested_file(message_or_chat, bot, user_id: int, file_record) -> None:
    file_db_id = file_record["id"]
    now = time.time()

    # جلوگیری از ارسال چندباره یک فیلم بر اثر کلیک‌های پشت‌سرهم (محدودیت ۱۰ ثانیه‌ای)
    last_time = _recent_deliveries.get((user_id, file_db_id), 0)
    if now - last_time < 10:
        return
    _recent_deliveries[(user_id, file_db_id)] = now

    safe_title = html.escape(file_record["title"])
    caption_text = (
        f"🎬 <b>{safe_title}</b>\n\n"
        f"📥 فایل شما آماده دریافت است.\n"
        f"⚠️ لطفاً فایل را ذخیره کنید؛ این پیام تا <b>{config.auto_delete_seconds} ثانیه</b> دیگر به‌صورت خودکار حذف می‌شود."
    )

    try:
        if file_record["file_type"] == "video":
            sent_msg = await bot.send_video(
                chat_id=user_id,
                video=file_record["file_id"],
                caption=caption_text,
                parse_mode="HTML",
            )
        else:
            sent_msg = await bot.send_document(
                chat_id=user_id,
                document=file_record["file_id"],
                caption=caption_text,
                parse_mode="HTML",
            )

        # ثبت آمار دانلود موفق در دیتابیس
        conn = await db.connect()
        try:
            await conn.execute(
                "UPDATE files SET successful_sends = successful_sends + 1 WHERE id = ?",
                (file_db_id,),
            )
            await conn.execute(
                """
                INSERT INTO downloads (user_id, file_id, sent_at, status)
                VALUES (?, ?, CURRENT_TIMESTAMP, 'sent')
                """,
                (user_id, file_db_id),
            )
            await conn.commit()
        finally:
            await conn.close()

        # زمان‌بندی حذف خودکار بعد از ۳۰ ثانیه
        await DeletionService.schedule_deletion(
            bot=bot,
            chat_id=user_id,
            message_id=sent_msg.message_id,
            delay_seconds=config.auto_delete_seconds,
        )

    except Exception as e:
        logger.error("Failed to send file %s to user %s: %s", file_db_id, user_id, e)
        await bot.send_message(chat_id=user_id, text="❌ خطایی در ارسال فایل رخ داد. لطفاً کمی بعد دوباره تلاش کنید.")


async def handle_file_request(message: Message, user_id: int, file_db_id: int) -> None:
    file_record = await FileService.get_file_by_id(file_db_id)

    if not file_record or file_record["is_active"] == 0:
        await message.answer("❌ متأسفانه این فیلم یافت نشد یا توسط مدیریت حذف شده است.")
        return

    # ثبت بازدید لینک و افزایش تعداد درخواست‌ها
    conn = await db.connect()
    try:
        await conn.execute("UPDATE files SET request_count = request_count + 1 WHERE id = ?", (file_db_id,))
        await conn.execute(
            "INSERT INTO link_visits (user_id, file_id) VALUES (?, ?)",
            (user_id, file_db_id),
        )
        await conn.commit()
    finally:
        await conn.close()

    # بررسی عضویت اجباری (ادمین اصلی از عضویت اجباری معاف است یا می‌تواند مثل بقیه تست کند)
    is_member, not_joined_channels = await MembershipService.check_user_memberships(message.bot, user_id)

    if is_member:
        await send_requested_file(message, message.bot, user_id, file_record)
    else:
        await message.answer(
            "📢 <b>برای دریافت این فیلم، ابتدا باید در کانال‌های زیر عضو شوید.</b>\n\n"
            "پس از عضویت در تمام کانال‌ها، روی دکمه <b>«✅ عضو شدم، بررسی کن»</b> بزنید:",
            reply_markup=get_force_sub_keyboard(not_joined_channels, file_db_id),
            parse_mode="HTML",
        )


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject):
    is_admin = message.from_user.id == config.admin_id
    is_blocked = await register_or_update_user(message.from_user)

    if is_blocked and not is_admin:
        await message.answer("⛔ دسترسی شما به این ربات مسدود شده است.")
        return

    bot_active = await db.get_setting("bot_active", "1") == "1"
    if not bot_active and not is_admin:
        await message.answer("🔧 ربات موقتاً در حال به‌روزرسانی است. لطفاً ساعاتی دیگر مراجعه کنید.")
        return

    args = command.args
    if args and args.startswith("file_"):
        raw_id = args.replace("file_", "", 1).strip()
        if raw_id.isdigit():
            await handle_file_request(message, message.from_user.id, int(raw_id))
            return
        else:
            await message.answer("❌ لینک وارد شده نامعتبر است.")
            return

    await message.answer(
        f"سلام <b>{html.escape(message.from_user.first_name)}</b> عزیز! 👋\n\n"
        "به ربات دریافت فیلم خوش آمدید.\n"
        "برای دریافت هر فیلم، کافیست روی لینک اختصاصی آن در کانال کلیک کنید.",
        reply_markup=get_user_start_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("check_sub:"))
async def callback_check_subscription(callback: CallbackQuery):
    user_id = callback.from_user.id
    is_admin = user_id == config.admin_id
    is_blocked = await register_or_update_user(callback.from_user)

    if is_blocked and not is_admin:
        await callback.answer("⛔ دسترسی شما مسدود شده است.", show_alert=True)
        return

    bot_active = await db.get_setting("bot_active", "1") == "1"
    if not bot_active and not is_admin:
        await callback.answer("🔧 ربات موقتاً خاموش است.", show_alert=True)
        return

    file_db_id = int(callback.data.split(":")[1])
    file_record = await FileService.get_file_by_id(file_db_id)

    if not file_record or file_record["is_active"] == 0:
        await callback.message.edit_text("❌ متأسفانه این فیلم دیگر در دسترس نیست.")
        await callback.answer()
        return

    is_member, not_joined_channels = await MembershipService.check_user_memberships(callback.bot, user_id)

    if not is_member:
        await callback.answer("❌ شما هنوز در تمام کانال‌ها عضو نشده‌اید!", show_alert=True)
        try:
            await callback.message.edit_reply_markup(
                reply_markup=get_force_sub_keyboard(not_joined_channels, file_db_id)
            )
        except Exception:
            pass
        return

    await callback.answer("✅ عضویت شما تأیید شد! در حال ارسال فایل...")
    try:
        await callback.message.delete()
    except Exception:
        pass

    await send_requested_file(callback.message, callback.bot, user_id, file_record)


@router.message(F.text == "🎬 راهنمای دریافت فیلم")
async def help_message(message: Message):
    await register_or_update_user(message.from_user)
    await message.answer(
        "📖 <b>راهنمای استفاده از ربات:</b>\n\n"
        "۱. وارد کانال اصلی ما شوید و روی لینک دانلود فیلم مورد نظر کلیک کنید.\n"
        "۲. در صورت نیاز، در کانال‌های اسپانسر عضو شوید و دکمه «عضو شدم، بررسی کن» را بزنید.\n"
        "۳. فایل فیلم بلافاصله برای شما ارسال می‌شود و بعد از ۳۰ ثانیه از چت پاک می‌گردد.",
        parse_mode="HTML",
    )
