import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    bot_token: str
    admin_id: int
    db_path: str
    auto_delete_seconds: int


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    admin_id_raw = os.getenv("ADMIN_ID", "").strip()
    db_path = os.getenv("DB_PATH", "cinema_bot.db").strip()
    auto_delete_raw = os.getenv("AUTO_DELETE_SECONDS", "30").strip()

    if not bot_token or bot_token == "YOUR_REAL_BOT_TOKEN":
        raise ValueError("خطای امنیتی: مقدار BOT_TOKEN در فایل .env به درستی تنظیم نشده است.")

    if not admin_id_raw.isdigit():
        raise ValueError("خطای امنیتی: مقدار ADMIN_ID در فایل .env باید یک عدد معتبر باشد.")

    auto_delete_seconds = int(auto_delete_raw) if auto_delete_raw.isdigit() else 30

    return Config(
        bot_token=bot_token,
        admin_id=int(admin_id_raw),
        db_path=db_path,
        auto_delete_seconds=auto_delete_seconds,
    )


config = load_config()
