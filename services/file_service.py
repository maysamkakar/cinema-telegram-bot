from database import db


class FileService:
    @staticmethod
    async def add_file(file_id: str, file_unique_id: str, title: str, file_type: str) -> int:
        conn = await db.connect()
        try:
            cursor = await conn.execute(
                """
                INSERT INTO files (file_id, file_unique_id, title, file_type, is_active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (file_id, file_unique_id, title, file_type),
            )
            await conn.commit()
            return cursor.lastrowid
        finally:
            await conn.close()

    @staticmethod
    async def get_file_by_id(file_db_id: int):
        conn = await db.connect()
        try:
            async with conn.execute("SELECT * FROM files WHERE id = ?", (file_db_id,)) as cursor:
                return await cursor.fetchone()
        finally:
            await conn.close()

    @staticmethod
    async def get_recent_files(limit: int = 10, offset: int = 0) -> list:
        conn = await db.connect()
        try:
            async with conn.execute(
                "SELECT * FROM files WHERE is_active = 1 ORDER BY id DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ) as cursor:
                return await cursor.fetchall()
        finally:
            await conn.close()

    @staticmethod
    async def count_active_files() -> int:
        conn = await db.connect()
        try:
            async with conn.execute("SELECT COUNT(*) as total FROM files WHERE is_active = 1") as cursor:
                row = await cursor.fetchone()
                return row["total"] if row else 0
        finally:
            await conn.close()

    @staticmethod
    async def search_files(query_text: str) -> list:
        conn = await db.connect()
        try:
            q = query_text.strip()
            if q.isdigit():
                async with conn.execute(
                    "SELECT * FROM files WHERE is_active = 1 AND (id = ? OR title LIKE ?) ORDER BY id DESC LIMIT 15",
                    (int(q), f"%{q}%"),
                ) as cursor:
                    return await cursor.fetchall()
            else:
                async with conn.execute(
                    "SELECT * FROM files WHERE is_active = 1 AND title LIKE ? ORDER BY id DESC LIMIT 15",
                    (f"%{q}%",),
                ) as cursor:
                    return await cursor.fetchall()
        finally:
            await conn.close()

    @staticmethod
    async def deactivate_file(file_db_id: int) -> None:
        conn = await db.connect()
        try:
            await conn.execute("UPDATE files SET is_active = 0 WHERE id = ?", (file_db_id,))
            await conn.commit()
        finally:
            await conn.close()
