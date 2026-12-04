from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database import db
from handlers.admin import IsAdmin
from keyboards.admin_keyboard import get_cancel_keyboard, get_admin_main_menu
from keyboards.user_keyboard import get_user_start_keyboard
from utils.validators import verify_bot_channel_access, is_valid_invite_link
from utils.logger import logger

router = Router()


class ChannelStates(StatesGroup):
    waiting_chat_id = State()
    waiting_invite_link = State()
    waiting_title = State()
    waiting_edit_title = State()
    waiting_edit_link = State()


def get_channels_menu_keyboard(channels: list) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="➕ افزودن کانال جدید", callback_data="ch:add")]
    ]
    for ch in channels:
        buttons.append(
            [InlineKeyboardButton(text=f"📢 {ch['title']}", callback_data=f"ch:detail:{ch['id']}")]
        )
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل مدیریت", callback_data="admin:panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_channel_detail_keyboard(channel_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ ویرایش نام", callback_data=f"ch:edit_title:{channel_id}"),
                InlineKeyboardButton(text="🔗 ویرایش لینک", callback_data=f"ch:edit_link:{channel_id}"),
            ],
            [InlineKeyboardButton(text="🗑 حذف کانال", callback_data=f"ch:delete:{channel_id}")],
            [InlineKeyboardButton(text="🔙 بازگشت به لیست کانال‌ها", callback_data="admin:channels")],
        ]
    )


async def fetch_active_channels_with_stats() -> list:
    conn = await db.connect()
    try:
        query = """
            SELECT 
                c.id, c.chat_id, c.title, c.invite_link, c.is_active,
                COUNT(DISTINCT cm.user_id) AS verified_users
            FROM channels c
            LEFT JOIN channel_memberships cm ON c.id = cm.channel_id
            WHERE c.is_active = 1
            GROUP BY c.id
            ORDER BY c.id ASC
        """
        async with conn.execute(query) as cursor:
            return await cursor.fetchall()
    finally:
        await conn.close()


@router.callback_query(IsAdmin(), F.data == "admin:channels")
async def show_channels_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    channels = await fetch_active_channels_with_stats()

    text = "📢 **مدیریت کانال‌های عضویت اجباری**\n\n"
    if not channels:
        text += "در حال حاضر هیچ کانال فعالی ثبت نشده است."
    else:
        text += f"تعداد کانال‌های فعال: **{len(channels)}**\n\n"
        for idx, ch in enumerate(channels, start=1):
            text += (
                f"{idx}. **{ch['title']}**\n"
                f"   • آیدی: `{ch['chat_id']}`\n"
                f"   • لینک: {ch['invite_link']}\n"
                f"   • وضعیت: فعال ✅\n"
                f"   • کاربران تأییدشده توسط ربات: **{ch['verified_users']}** نفر\n\n"
            )
        text += "برای مدیریت یا حذف هر کانال، روی نام آن کلیک کنید:"

    await callback.message.edit_text(
        text,
        reply_markup=get_channels_menu_keyboard(channels),
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )
    await callback.answer()


# --- افزودن کانال جدید ---
@router.callback_query(IsAdmin(), F.data == "ch:add")
async def start_add_channel(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ChannelStates.waiting_chat_id)
    await callback.message.answer(
        "📢 **افزودن کانال جدید (مرحله ۱ از ۳)**\n\n"
        "لطفاً **شناسه عددی کانال** (مثلاً `-1001234567890`) یا **یوزرنیم کانال** (مثلاً `@mychannel`) را ارسال کنید:\n\n"
        "⚠️ *نکته: ربات باید از قبل در کانال ادمین باشد.*",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(IsAdmin(), ChannelStates.waiting_chat_id, F.text == "❌ انصراف")
@router.message(IsAdmin(), ChannelStates.waiting_invite_link, F.text == "❌ انصراف")
@router.message(IsAdmin(), ChannelStates.waiting_title, F.text == "❌ انصراف")
@router.message(IsAdmin(), ChannelStates.waiting_edit_title, F.text == "❌ انصراف")
@router.message(IsAdmin(), ChannelStates.waiting_edit_link, F.text == "❌ انصراف")
async def cancel_channel_flow(message: Message, state: FSMContext):
    await state.clear()
    bot_active = await db.get_setting("bot_active", "1") == "1"
    await message.answer("❌ عملیات لغو شد.", reply_markup=get_user_start_keyboard(is_admin=True))
    await message.answer("🛠 **پنل مدیریت ربات**", reply_markup=get_admin_main_menu(bot_active), parse_mode="Markdown")


@router.message(IsAdmin(), ChannelStates.waiting_chat_id)
async def process_channel_chat_id(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ لطفاً آیدی یا یوزرنیم کانال را به صورت متنی بفرستید.")
        return

    checking_msg = await message.answer("⏳ در حال بررسی دسترسی ربات در کانال...")
    ok, real_chat_id, info = await verify_bot_channel_access(message.bot, message.text)

    if not ok or real_chat_id is None:
        await checking_msg.edit_text(info, parse_mode="Markdown")
        return

    # بررسی تکراری نبودن کانال فعال
    conn = await db.connect()
    try:
        async with conn.execute(
            "SELECT id FROM channels WHERE chat_id = ? AND is_active = 1", (real_chat_id,)
        ) as cursor:
            if await cursor.fetchone():
                await checking_msg.edit_text("⚠️ این کانال قبلاً در لیست کانال‌های فعال ثبت شده است!")
                return
    finally:
        await conn.close()

    await state.update_data(chat_id=real_chat_id, default_title=info)
    await state.set_state(ChannelStates.waiting_invite_link)
    await checking_msg.delete()
    await message.answer(
        f"✅ دسترسی ربات در کانال **{info}** (`{real_chat_id}`) تأیید شد.\n\n"
        "**مرحله ۲ از ۳:** لطفاً **لینک عضویت کانال** (مثلاً `https://t.me` یا لینک خصوصی) را ارسال کنید:",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )


@router.message(IsAdmin(), ChannelStates.waiting_invite_link)
async def process_channel_link(message: Message, state: FSMContext):
    if not message.text or not is_valid_invite_link(message.text):
        await message.answer("⚠️ لینک نامعتبر است! لینک باید با `https://t.me` شروع شود.")
        return

    await state.update_data(invite_link=message.text.strip())
    await state.set_state(ChannelStates.waiting_title)
    await message.answer(
        "**مرحله ۳ از ۳:** لطفاً **نام نمایشی کانال** (نامی که روی دکمه به کاربران نشان داده می‌شود) را ارسال کنید:",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )


@router.message(IsAdmin(), ChannelStates.waiting_title)
async def process_channel_title(message: Message, state: FSMContext):
    if not message.text or len(message.text.strip()) < 2:
        await message.answer("⚠️ لطفاً یک نام معتبر (حداقل ۲ کاراکتر) وارد کنید.")
        return

    data = await state.get_data()
    title = message.text.strip()
    chat_id = data["chat_id"]
    invite_link = data["invite_link"]

    conn = await db.connect()
    try:
        await conn.execute(
            "INSERT INTO channels (chat_id, title, invite_link, is_active) VALUES (?, ?, ?, 1)",
            (chat_id, title, invite_link),
        )
        await conn.commit()
    finally:
        await conn.close()

    await state.clear()
    logger.info("Admin added new force-sub channel: %s (%s)", title, chat_id)

    await message.answer(
        f"✅ کانال **{title}** با موفقیت به لیست عضویت اجباری اضافه شد.",
        reply_markup=get_user_start_keyboard(is_admin=True),
        parse_mode="Markdown",
    )
    channels = await fetch_active_channels_with_stats()
    await message.answer(
        "📢 **مدیریت کانال‌های عضویت اجباری**",
        reply_markup=get_channels_menu_keyboard(channels),
        parse_mode="Markdown",
    )


# --- جزئیات، ویرایش و حذف کانال ---
@router.callback_query(IsAdmin(), F.data.startswith("ch:detail:"))
async def channel_detail(callback: CallbackQuery):
    channel_id = int(callback.data.split(":")[2])
    conn = await db.connect()
    try:
        query = """
            SELECT c.id, c.chat_id, c.title, c.invite_link, c.is_active,
                   COUNT(DISTINCT cm.user_id) AS verified_users
            FROM channels c
            LEFT JOIN channel_memberships cm ON c.id = cm.channel_id
            WHERE c.id = ?
            GROUP BY c.id
        """
        async with conn.execute(query, (channel_id,)) as cursor:
            ch = await cursor.fetchone()
    finally:
        await conn.close()

    if not ch or ch["is_active"] == 0:
        await callback.answer("❌ این کانال یافت نشد یا حذف شده است.", show_alert=True)
        return

    text = (
        f"📢 **جزئیات کانال: {ch['title']}**\n\n"
        f"• شناسه عددی: `{ch['chat_id']}`\n"
        f"• لینک عضویت: {ch['invite_link']}\n"
        f"• وضعیت: فعال ✅\n"
        f"• کاربران یکتای تأییدشده توسط ربات: **{ch['verified_users']}** نفر\n\n"
        "*(نکته: این آمار فقط کاربرانی را نشان می‌دهد که با ربات تعامل داشته‌اند و عضویتشان بررسی شده است)*"
    )
    await callback.message.edit_text(
        text,
        reply_markup=get_channel_detail_keyboard(channel_id),
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )
    await callback.answer()


@router.callback_query(IsAdmin(), F.data.startswith("ch:delete:"))
async def delete_channel(callback: CallbackQuery, state: FSMContext):
    channel_id = int(callback.data.split(":")[2])
    conn = await db.connect()
    try:
        await conn.execute("UPDATE channels SET is_active = 0 WHERE id = ?", (channel_id,))
        await conn.commit()
    finally:
        await conn.close()

    logger.info("Admin deactivated channel ID: %s", channel_id)
    await callback.answer("🗑 کانال با موفقیت حذف شد (آمار تاریخی حفظ گردید).", show_alert=True)
    await show_channels_menu(callback, state)



@router.callback_query(IsAdmin(), F.data.startswith("ch:edit_title:"))
async def start_edit_title(callback: CallbackQuery, state: FSMContext):
    channel_id = int(callback.data.split(":")[2])
    await state.update_data(edit_channel_id=channel_id)
    await state.set_state(ChannelStates.waiting_edit_title)
    await callback.message.answer(
        "✏️ لطفاً **نام نمایشی جدید** کانال را ارسال کنید:",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(IsAdmin(), ChannelStates.waiting_edit_title)
async def process_edit_title(message: Message, state: FSMContext):
    if not message.text or len(message.text.strip()) < 2:
        await message.answer("⚠️ نام نامعتبر است.")
        return

    data = await state.get_data()
    channel_id = data["edit_channel_id"]
    new_title = message.text.strip()

    conn = await db.connect()
    try:
        await conn.execute("UPDATE channels SET title = ? WHERE id = ?", (new_title, channel_id))
        await conn.commit()
    finally:
        await conn.close()

    await state.clear()
    await message.answer(
        f"✅ نام کانال به **{new_title}** تغییر یافت.",
        reply_markup=get_user_start_keyboard(is_admin=True),
        parse_mode="Markdown",
    )
    channels = await fetch_active_channels_with_stats()
    await message.answer(
        "📢 **مدیریت کانال‌های عضویت اجباری**",
        reply_markup=get_channels_menu_keyboard(channels),
        parse_mode="Markdown",
    )


@router.callback_query(IsAdmin(), F.data.startswith("ch:edit_link:"))
async def start_edit_link(callback: CallbackQuery, state: FSMContext):
    channel_id = int(callback.data.split(":")[2])
    await state.update_data(edit_channel_id=channel_id)
    await state.set_state(ChannelStates.waiting_edit_link)
    await callback.message.answer(
        "🔗 لطفاً **لینک عضویت جدید** کانال را ارسال کنید:",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(IsAdmin(), ChannelStates.waiting_edit_link)
async def process_edit_link(message: Message, state: FSMContext):
    if not message.text or not is_valid_invite_link(message.text):
        await message.answer("⚠️ لینک باید با `https://t.me` شروع شود.")
        return

    data = await state.get_data()
    channel_id = data["edit_channel_id"]
    new_link = message.text.strip()

    conn = await db.connect()
    try:
        await conn.execute("UPDATE channels SET invite_link = ? WHERE id = ?", (new_link, channel_id))
        await conn.commit()
    finally:
        await conn.close()

    await state.clear()
    await message.answer(
        "✅ لینک عضویت کانال با موفقیت به‌روزرسانی شد.",
        reply_markup=get_user_start_keyboard(is_admin=True),
    )
    channels = await fetch_active_channels_with_stats()
    await message.answer(
        "📢 **مدیریت کانال‌های عضویت اجباری**",
        reply_markup=get_channels_menu_keyboard(channels),
        parse_mode="Markdown",
    )
