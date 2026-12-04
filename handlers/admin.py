import asyncio
from aiogram import Router, F
from aiogram.filters import Command, BaseFilter
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

from config import config
from database import db
from keyboards.admin_keyboard import (
    get_admin_main_menu,
    get_back_to_admin_keyboard,
    get_cancel_keyboard,
)
from keyboards.user_keyboard import get_user_start_keyboard
from utils.logger import logger

router = Router()


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return event.from_user is not None and event.from_user.id == config.admin_id


class AdminStates(StatesGroup):
    waiting_broadcast_message = State()
    waiting_block_user_id = State()


@router.message(IsAdmin(), Command("admin"))
@router.message(IsAdmin(), F.text == "⚙️ پنل مدیریت")
async def open_admin_panel(message: Message, state: FSMContext):
    await state.clear()
    bot_active = await db.get_setting("bot_active", "1") == "1"
    await message.answer(
        "🛠 **پنل مدیریت ربات**\n\nلطفاً یکی از بخش‌های زیر را انتخاب کنید:",
        reply_markup=get_admin_main_menu(bot_active),
        parse_mode="Markdown",
    )


@router.callback_query(IsAdmin(), F.data == "admin:panel")
async def callback_admin_panel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    bot_active = await db.get_setting("bot_active", "1") == "1"
    await callback.message.edit_text(
        "🛠 **پنل مدیریت ربات**\n\nلطفاً یکی از بخش‌های زیر را انتخاب کنید:",
        reply_markup=get_admin_main_menu(bot_active),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(IsAdmin(), F.data == "admin:back_home")
async def callback_back_home(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.delete()
    await callback.message.answer(
        "🏠 به منوی اصلی بازگشتید.",
        reply_markup=get_user_start_keyboard(is_admin=True),
    )
    await callback.answer()


@router.callback_query(IsAdmin(), F.data == "admin:toggle_bot")
async def callback_toggle_bot(callback: CallbackQuery):
    current = await db.get_setting("bot_active", "1") == "1"
    new_state = not current
    await db.set_setting("bot_active", "1" if new_state else "0")
    status_label = "روشن 🟢" if new_state else "خاموش 🔴"
    logger.info("Admin toggled bot status to: %s", status_label)
    await callback.message.edit_reply_markup(reply_markup=get_admin_main_menu(new_state))
    await callback.answer(f"وضعیت ربات به {status_label} تغییر کرد.", show_alert=True)


# --- پیام همگانی ---
@router.callback_query(IsAdmin(), F.data == "admin:broadcast")
async def start_broadcast(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_broadcast_message)
    await callback.message.answer(
        "📨 لطفاً **متن پیام همگانی** خود را ارسال کنید.\nبرای لغو روی دکمه «❌ انصراف» بزنید:",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(IsAdmin(), AdminStates.waiting_broadcast_message, F.text == "❌ انصراف")
@router.message(IsAdmin(), AdminStates.waiting_block_user_id, F.text == "❌ انصراف")
async def cancel_admin_action(message: Message, state: FSMContext):
    await state.clear()
    bot_active = await db.get_setting("bot_active", "1") == "1"
    await message.answer(
        "❌ عملیات لغو شد.",
        reply_markup=get_user_start_keyboard(is_admin=True),
    )
    await message.answer(
        "🛠 **پنل مدیریت ربات**",
        reply_markup=get_admin_main_menu(bot_active),
        parse_mode="Markdown",
    )


@router.message(IsAdmin(), AdminStates.waiting_broadcast_message)
async def process_broadcast(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ لطفاً فقط پیام متنی ارسال کنید.")
        return

    text_to_send = message.text
    await state.clear()

    conn = await db.connect()
    try:
        async with conn.execute("SELECT user_id FROM users WHERE is_blocked = 0") as cursor:
            users = await cursor.fetchall()
    finally:
        await conn.close()

    total = len(users)
    sent = 0
    failed = 0

    status_msg = await message.answer(
        f"⏳ در حال ارسال پیام همگانی به {total} کاربر...",
        reply_markup=get_user_start_keyboard(is_admin=True),
    )

    for row in users:
        uid = row["user_id"]
        try:
            await message.bot.send_message(chat_id=uid, text=text_to_send)
            sent += 1
            await asyncio.sleep(0.05)
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                await message.bot.send_message(chat_id=uid, text=text_to_send)
                sent += 1
            except Exception:
                failed += 1
        except (TelegramForbiddenError, Exception):
            failed += 1

    await status_msg.edit_text(
        f"✅ **ارسال پیام همگانی به پایان رسید.**\n\n"
        f"👥 کل کاربران هدف: {total}\n"
        f"✔️ ارسال موفق: {sent}\n"
        f"❌ ناموفق (بلاک کرده یا خطا): {failed}",
        reply_markup=get_back_to_admin_keyboard(),
        parse_mode="Markdown",
    )


# --- مسدودسازی و رفع مسدودیت کاربر ---
@router.callback_query(IsAdmin(), F.data == "admin:block_user")
async def start_block_user(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_block_user_id)
    await callback.message.answer(
        "🚫 لطفاً **شناسه عددی (User ID)** کاربر مورد نظر را وارد کنید.\n"
        "اگر کاربر مسدود باشد، رفع مسدودیت می‌شود و اگر آزاد باشد، مسدود خواهد شد:",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(IsAdmin(), AdminStates.waiting_block_user_id)
async def process_block_user(message: Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        await message.answer("⚠️ لطفاً یک شناسه عددی معتبر وارد کنید.")
        return

    target_id = int(message.text.strip())
    if target_id == config.admin_id:
        await message.answer("⚠️ نمی‌توانید ادمین اصلی را مسدود کنید!")
        return

    conn = await db.connect()
    try:
        async with conn.execute("SELECT is_blocked FROM users WHERE user_id = ?", (target_id,)) as cursor:
            row = await cursor.fetchone()

        if not row:
            await conn.execute(
                "INSERT INTO users (user_id, is_blocked) VALUES (?, 1)",
                (target_id,),
            )
            new_status = 1
        else:
            new_status = 0 if row["is_blocked"] == 1 else 1
            await conn.execute(
                "UPDATE users SET is_blocked = ? WHERE user_id = ?",
                (new_status, target_id),
            )
        await conn.commit()
    finally:
        await conn.close()

    await state.clear()
    action_text = "مسدود شد 🚫" if new_status == 1 else "رفع مسدودیت شد ✅"
    await message.answer(
        f"کاربر با شناسه `{target_id}` با موفقیت **{action_text}**.",
        reply_markup=get_user_start_keyboard(is_admin=True),
        parse_mode="Markdown",
    )
    await message.answer(
        "بازگشت به پنل مدیریت:",
        reply_markup=get_back_to_admin_keyboard(),
    )
