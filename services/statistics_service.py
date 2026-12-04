from database import db


class StatisticsService:
    @staticmethod
    async def get_overall_stats() -> dict:
        conn = await db.connect()
        try:
            stats = {}

            async with conn.execute("SELECT COUNT(*) AS c FROM users") as cur:
                stats["total_users"] = (await cur.fetchone())["c"]

            async with conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE DATE(first_seen) = DATE('now')"
            ) as cur:
                stats["new_users_today"] = (await cur.fetchone())["c"]

            async with conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE last_seen >= DATETIME('now', '-7 days')"
            ) as cur:
                stats["active_users_7d"] = (await cur.fetchone())["c"]

            async with conn.execute("SELECT COUNT(*) AS c FROM files WHERE is_active = 1") as cur:
                stats["active_files"] = (await cur.fetchone())["c"]

            async with conn.execute(
                "SELECT COALESCE(SUM(request_count), 0) AS reqs, COALESCE(SUM(successful_sends), 0) AS sends FROM files"
            ) as cur:
                row = await cur.fetchone()
                stats["total_requests"] = row["reqs"]
                stats["total_successful_sends"] = row["sends"]

            async with conn.execute("SELECT COUNT(*) AS c FROM channels WHERE is_active = 1") as cur:
                stats["active_channels"] = (await cur.fetchone())["c"]

            # آمار تفکیکی کانال‌های فعال
            async with conn.execute(
                """
                SELECT c.title, COUNT(DISTINCT cm.user_id) AS verified_count
                FROM channels c
                LEFT JOIN channel_memberships cm ON c.id = cm.channel_id
                WHERE c.is_active = 1
                GROUP BY c.id
                ORDER BY verified_count DESC
                """
            ) as cur:
                stats["channels_breakdown"] = await cur.fetchall()

            # ۵ فیلم پرطرفدار
            async with conn.execute(
                """
                SELECT id, title, request_count, successful_sends
                FROM files
                WHERE is_active = 1
                ORDER BY successful_sends DESC, request_count DESC
                LIMIT 5
                """
            ) as cur:
                stats["top_files"] = await cur.fetchall()

            return stats
        finally:
            await conn.close()
