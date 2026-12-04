import html
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database import db
from handlers.admin import IsAdmin
from keyboards.admin_keyboard import get_cancel_keyboard, get_admin_main_menu
from keyboards.user_keyboard import get_user_start_keyboard
from services.file_service import FileService
from utils.logger import logger

router = Router()


class FileStates(StatesGroup):
    waiting_file_upload = State()
    waiting_search_query = State()
    waiting_main_channel = State()
    waiting_banner_media = State()


def get_files_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📤 آپلود فیلم و ساخت بنر کانال", callback_data="file:add")],
            [
                InlineKeyboardButton(text="📋 فهرست فیلم‌ها", callback_data="file:list:0"),
                InlineKeyboardButton(text="🔍 جست‌وجوی فیلم", callback_data="file:search"),
            ],
            [InlineKeyboardButton(text="📢 تنظیم کانال انتشار (ادمین)", callback_data="file:set_main_ch")],
            [InlineKeyboardButton(text="🔙 بازگشت به پنل مدیریت", callback_data="admin:panel")],
        ]
    )


def get_file_detail_keyboard(file_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📤 انتشار بنر در کانال", callback_data=f"file:make_banner:{file_id}")],
            [InlineKeyboardButton(text="🗑 حذف فیلم", callback_data=f"file:confirm_del:{file_id}")],
            [InlineKeyboardButton(text="🔙 بازگشت به فهرست فیلم‌ها", callback_data="file:list:0")],
        ]
    )


@router.callback_query(IsAdmin(), F.data == "admin:files")
async def show_files_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    total_files = await FileService.count_active_files()
    main_ch = await db.get_setting("main_cinema_channel_title", "تنظیم نشده ❌")
    await callback.message.edit_text(
        f"🎬 <b>مدیریت فیلم‌ها و انتشار در کانال</b>\n\n"
        f"• تعداد فیلم‌های ثبت‌شده: <b>{total_files}</b>\n"
        f"• کانال متصل برای انتشار: <b>{html.escape(main_ch)}</b>\n\n"
        "گزینه مورد نظر را انتخاب کنید:",
        reply_markup=get_files_main_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(IsAdmin(), FileStates.waiting_file_upload, F.text == "❌ انصراف")
@router.message(IsAdmin(), FileStates.waiting_search_query, F.text == "❌ انصراف")
@router.message(IsAdmin(), FileStates.waiting_main_channel, F.text == "❌ انصراف")
@router.message(IsAdmin(), FileStates.waiting_banner_media, F.text == "❌ انصراف")
async def cancel_file_flow(message: Message, state: FSMContext):
    await state.clear()
    bot_active = await db.get_setting("bot_active", "1") == "1"
    await message.answer("❌ لغو شد.", reply_markup=get_user_start_keyboard(is_admin=True))
    await message.answer("🛠 <b>پنل مدیریت</b>", reply_markup=get_admin_main_menu(bot_active), parse_mode="HTML")


@router.callback_query(IsAdmin(), F.data == "file:add")
async def start_file_upload(callback: CallbackQuery, state: FSMContext):
    await state.set_state(FileStates.waiting_file_upload)
    await callback.message.answer(
        "📤 <b>فیلم یا فایل را همین‌جا بفرستید:</b>",
        reply_markup=get_cancel_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(IsAdmin(), FileStates.waiting_file_upload)
async def process_file_upload(message: Message, state: FSMContext):
    if message.video:
        file_id = message.video.file_id
        file_unique_id = message.video.file_unique_id
        file_type = "video"
        raw_title = message.caption or message.video.file_name or "فیلم جدید"
    elif message.document:
        file_id = message.document.file_id
        file_unique_id = message.document.file_unique_id
        file_type = "document"
        raw_title = message.caption or message.document.file_name or "فایل جدید"
    else:
        await message.answer("⚠️ فقط فایل ویدیو یا داکیومنت بفرستید.")
        return

    title = raw_title.strip()[:200]
    new_id = await FileService.add_file(file_id, file_unique_id, title, file_type)
    await state.clear()

    main_ch_title = await db.get_setting("main_cinema_channel_title", "")
    ch_label = f"📤 انتشار بنر در «{main_ch_title}»" if main_ch_title else "📤 انتخاب کانال و انتشار بنر"

    action_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=ch_label, callback_data=f"file:make_banner:{new_id}")],
            [InlineKeyboardButton(text="⚡ انتشار با بنر پیش‌فرض (بدون عکس)", callback_data=f"file:quick_post:{new_id}")],
        ]
    )

    await message.answer(
        f"✅ <b>فیلم ثبت شد!</b> (شناسه: <code>{new_id}</code>)\n\n"
        "حالا انتخاب کنید چطور در کانال منتشر شود:",
        reply_markup=action_kb,
        parse_mode="HTML",
    )


@router.callback_query(IsAdmin(), F.data == "file:set_main_ch")
async def start_set_main_channel(callback: CallbackQuery, state: FSMContext):
    await state.set_state(FileStates.waiting_main_channel)
    await callback.message.answer(
        "📢 <b>یوزرنیم کانال</b> (مثل <code>@mychannel</code>) یا <b>آیدی عددی کانال</b> (مثل <code>-100123456789</code>) را بفرستید:\n"
        "<i>(ربات باید در کانال ادمین باشد)</i>",
        reply_markup=get_cancel_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(IsAdmin(), FileStates.waiting_main_channel)
async def save_main_channel(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ یوزرنیم یا آیدی کانال را بفرستید.")
        return

    ch_input = message.text.strip()
    target = int(ch_input) if ch_input.lstrip("-").isdigit() else ch_input

    try:
        chat = await message.bot.get_chat(target)
        bot_me = await message.bot.get_me()
        member = await message.bot.get_chat_member(chat.id, bot_me.id)
        if member.status not in ("administrator", "creator"):
            await message.answer("❌ ربات در این کانال ادمین نیست! ابتدا ربات را ادمین کنید.")
            return

        await db.set_setting("main_cinema_channel", str(chat.id))
        await db.set_setting("main_cinema_channel_title", chat.title or ch_input)
        await state.clear()
        await message.answer(
            f"✅ کانال <b>{html.escape(chat.title or ch_input)}</b> با موفقیت متصل شد!",
            reply_markup=get_user_start_keyboard(is_admin=True),
            parse_mode="HTML",
        )
        await message.answer("مدیریت فیلم‌ها:", reply_markup=get_files_main_keyboard())
    except Exception as e:
        logger.error("Channel setup error: %s", e)
        await message.answer("❌ کانال یافت نشد یا ربات دسترسی ندارد.")


@router.callback_query(IsAdmin(), F.data.startswith("file:make_banner:"))
async def start_make_banner(callback: CallbackQuery, state: FSMContext):
    main_ch = await db.get_setting("main_cinema_channel", "")
    if not main_ch:
        await callback.answer("⚠️ ابتدا کانال انتشار را تنظیم کنید!", show_alert=True)
        await start_set_main_channel(callback, state)
        return

    file_db_id = int(callback.data.split(":")[2])
    await state.update_data(banner_file_id=file_db_id)
    await state.set_state(FileStates.waiting_banner_media)
    await callback.message.answer(
        "🎨 <b>عکس پوستر فیلم به همراه متن دلخواه (کپشن) را بفرستید:</b>\n"
        "<i>(ربات دکمه دانلود را دقیقاً زیر همین بنر قرار می‌دهد و در کانال می‌فرستد)</i>",
        reply_markup=get_cancel_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(IsAdmin(), FileStates.waiting_banner_media)
async def publish_banner_to_channel(message: Message, state: FSMContext):
    data = await state.get_data()
    file_db_id = data["banner_file_id"]
    main_ch = await db.get_setting("main_cinema_channel", "")

    bot_info = await message.bot.get_me()
    deep_link = f"https://t.me/{bot_info.username}?start=file_{file_db_id}"

    post_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📥 برای دانلود فیلم اینجا کلیک کنید", url=deep_link)]
        ]
    )

    try:
        if message.photo:
            await message.bot.send_photo(
                chat_id=int(main_ch),
                photo=message.photo[-1].file_id,
                caption=message.caption or "🎬 برای دانلود فیلم روی دکمه زیر کلیک کنید 👇",
                reply_markup=post_kb,
            )
        elif message.text:
            await message.bot.send_message(
                chat_id=int(main_ch),
                text=message.text,
                reply_markup=post_kb,
            )
        else:
            await message.answer("⚠️ لطفاً عکس پوستر یا متن بنر را بفرستید.")
            return

        await state.clear()
        await message.answer(
            "✅ <b>بنر با دکمه دانلود در کانال منتشر شد!</b>",
            reply_markup=get_user_start_keyboard(is_admin=True),
            parse_mode="HTML",
        )
    except Exception as e:
        logger.error("Banner publish error: %s", e)
        await message.answer("❌ خطا در ارسال به کانال! مطمئن شوید ربات در کانال ادمین است.")


@router.callback_query(IsAdmin(), F.data.startswith("file:quick_post:"))
async def publish_quick_banner(callback: CallbackQuery, state: FSMContext):
    main_ch = await db.get_setting("main_cinema_channel", "")
    if not main_ch:
        await callback.answer("⚠️ ابتدا کانال انتشار را تنظیم کنید!", show_alert=True)
        await start_set_main_channel(callback, state)
        return

    file_db_id = int(callback.data.split(":")[2])
    bot_info = await callback.bot.get_me()
    deep_link = f"https://t.me/{bot_info.username}?start=file_{file_db_id}"

    post_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📥 برای دانلود فیلم اینجا کلیک کنید", url=deep_link)]
        ]
    )

    try:
        await callback.bot.send_message(
            chat_id=int(main_ch),
            text="🎬 <b>برای دانلود فیلم اینجا کلیک کنید</b> 👇",
            reply_markup=post_kb,
            parse_mode="HTML",
        )
        await callback.answer("✅ پست با بنر پیش‌فرض در کانال منتشر شد!", show_alert=True)
    except Exception as e:
        logger.error("Quick post error: %s", e)
        await callback.answer("❌ خطا در ارسال به کانال!", show_alert=True)


@router.callback_query(IsAdmin(), F.data.startswith("file:list:"))
async def list_files(callback: CallbackQuery):
    offset = int(callback.data.split(":")[2])
    limit = 8
    files = await FileService.get_recent_files(limit=limit, offset=offset)
    total = await FileService.count_active_files()

    if not files and offset == 0:
        await callback.message.edit_text("📭 هنوز فیلمی ثبت نشده است.", reply_markup=get_files_main_keyboard())
        await callback.answer()
        return

    buttons = [
        [InlineKeyboardButton(text=f"🎬 [{f['id']}] {f['title'][:30]}", callback_data=f"file:detail:{f['id']}")]
        for f in files
    ]

    nav_row = []
    if offset > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️ قبلی", callback_data=f"file:list:{max(0, offset - limit)}"))
    if offset + limit < total:
        nav_row.append(InlineKeyboardButton(text="بعدی ➡️", callback_data=f"file:list:{offset + limit}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data="admin:files")])

    await callback.message.edit_text(
        f"📋 <b>فهرست فیلم‌ها</b> (کل: {total}):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(IsAdmin(), F.data.startswith("file:detail:"))
async def show_file_detail(callback: CallbackQuery):
    file_db_id = int(callback.data.split(":")[2])
    f = await FileService.get_file_by_id(file_db_id)

    if not f or f["is_active"] == 0:
        await callback.answer("❌ فیلم یافت نشد.", show_alert=True)
        return

    safe_title = html.escape(f["title"])
    text = (
        f"🎬 <b>{safe_title}</b>\n\n"
        f"• شناسه: <code>{f['id']}</code>\n"
        f"• درخواست‌ها: <b>{f['request_count']}</b> | دانلود موفق: <b>{f['successful_sends']}</b>"
    )
    await callback.message.edit_text(text, reply_markup=get_file_detail_keyboard(f["id"]), parse_mode="HTML")
    await callback.answer()


@router.callback_query(IsAdmin(), F.data.startswith("file:confirm_del:"))
async def confirm_delete_file(callback: CallbackQuery):
    file_db_id = int(callback.data.split(":")[2])
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ بله، حذف شود", callback_data=f"file:delete:{file_db_id}"),
                InlineKeyboardButton(text="❌ خیر", callback_data=f"file:detail:{file_db_id}"),
            ]
        ]
    )
    await callback.message.edit_text(
        f"⚠️ فیلم با شناسه <code>{file_db_id}</code> حذف شود؟",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(IsAdmin(), F.data.startswith("file:delete:"))
async def execute_delete_file(callback: CallbackQuery):
    file_db_id = int(callback.data.split(":")[2])
    await FileService.deactivate_file(file_db_id)
    await callback.answer("🗑 حذف شد.", show_alert=True)
    await callback.message.edit_text("🗑 فیلم حذف شد.", reply_markup=get_files_main_keyboard())


@router.callback_query(IsAdmin(), F.data == "file:search")
async def start_search_file(callback: CallbackQuery, state: FSMContext):
    await state.set_state(FileStates.waiting_search_query)
    await callback.message.answer("🔍 شناسه یا نام فیلم را بفرستید:", reply_markup=get_cancel_keyboard())
    await callback.answer()


@router.message(IsAdmin(), FileStates.waiting_search_query)
async def process_search_file(message: Message, state: FSMContext):
    if not message.text:
        return
    results = await FileService.search_files(message.text.strip())
    await state.clear()

    if not results:
        await message.answer("❌ فیلمی یافت نشد.", reply_markup=get_user_start_keyboard(is_admin=True))
        return

    buttons = [
        [InlineKeyboardButton(text=f"🎬 [{f['id']}] {f['title'][:30]}", callback_data=f"file:detail:{f['id']}")]
        for f in results
    ]
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data="admin:files")])

    await message.answer("🔍 نتایج جست‌وجو:", reply_markup=get_user_start_keyboard(is_admin=True))
    await message.answer("انتخاب کنید:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
