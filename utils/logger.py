import logging
import os
import re
from logging.handlers import RotatingFileHandler

os.makedirs("logs", exist_ok=True)


class TokenMaskingFilter(logging.Filter):
    """جلوگیری از ثبت شدن توکن ربات در فایل‌های لاگ"""
    TOKEN_PATTERN = re.compile(r"\d{8,12}:[A-Za-z0-9_-]{30,50}")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self.TOKEN_PATTERN.sub("[REDACTED_TOKEN]", record.msg)
        if record.args:
            record.args = tuple(
                self.TOKEN_PATTERN.sub("[REDACTED_TOKEN]", str(arg))
                if isinstance(arg, str)
                else arg
                for arg in record.args
            )
        return True


def setup_logger(name: str = "cinema_bot") -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        "logs/bot.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(TokenMaskingFilter())

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(TokenMaskingFilter())

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


logger = setup_logger()
