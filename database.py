import aiosqlite
from datetime import datetime

DB_PATH = "vault54.db"

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                phone TEXT,
                joined_at TEXT,
                keys INTEGER DEFAULT 0,
                orders_count INTEGER DEFAULT 0,
                free_delivery_activated INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS items (
                article TEXT PRIMARY KEY,
                category TEXT,
                size TEXT,
                condition TEXT,
                price INTEGER,
                photos TEXT,
                created_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                article TEXT,
                city TEXT,
                total_price INTEGER,
                status INTEGER DEFAULT 0,
                track TEXT,
                created_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                referrer_id INTEGER,
                referred_id INTEGER,
                order_completed INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                user_id INTEGER,
                article TEXT,
                rating INTEGER,
                text TEXT,
                sent_at TEXT
            )
        """)
        await db.commit()

async def save_user(user_id, username, first_name, phone):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO users (user_id, username, first_name, phone, joined_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, username, first_name, phone, datetime.now().isoformat())
        )
        await db.commit()

async def get_user(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return {
                    "user_id": row[0],
                    "username": row[1],
                    "first_name": row[2],
                    "phone": row[3],
                    "joined_at": row[4],
                    "keys": row[5],
                    "orders_count": row[6],
                    "free_delivery_activated": row[7]
                }
            return None

async def save_item(article, category, size, condition, price, photos):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO items (article, category, size, condition, price, photos, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (article, category, size, condition, price, photos, datetime.now().isoformat())
        )
        await db.commit()

async def get_item(article):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM items WHERE article = ?", (article,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return {
                    "article": row[0],
                    "category": row[1],
                    "size": row[2],
                    "condition": row[3],
                    "price": row[4],
                    "photos": row[5]
                }
            return None

async def save_order(user_id, article, city, total_price):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO orders (user_id, article, city, total_price, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, article, city, total_price, datetime.now().isoformat())
        )
        await db.commit()

async def get_orders_by_user(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC", (user_id,)) as cursor:
            rows = await cursor.fetchall()
            return [{
                "id": r[0],
                "user_id": r[1],
                "article": r[2],
                "city": r[3],
                "total_price": r[4],
                "status": r[5],
                "track": r[6],
                "created_at": r[7]
            } for r in rows]

async def update_order_status(order_id, status):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        await db.commit()

async def update_order_track(order_id, track):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE orders SET track = ?, status = 5 WHERE id = ?", (track, order_id))
        await db.commit()

async def add_referral(referrer_id, referred_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO referrals (referrer_id, referred_id) VALUES (?, ?)",
            (referrer_id, referred_id)
        )
        await db.commit()

async def mark_referral_paid(referred_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE referrals SET order_completed = 1 WHERE referred_id = ?",
            (referred_id,)
        )
        async with db.execute("SELECT referrer_id FROM referrals WHERE referred_id = ?", (referred_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                referrer_id = row[0]
                await db.execute("UPDATE users SET keys = keys + 1 WHERE user_id = ?", (referrer_id,))
                await db.commit()
                return referrer_id
        return None

async def activate_free_delivery(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET free_delivery_activated = 1 WHERE user_id = ?", (user_id,))
        await db.commit()

async def use_free_delivery(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET free_delivery_activated = 0 WHERE user_id = ?", (user_id,))
        await db.commit()

async def save_review(user_id, article, rating, text):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO reviews (user_id, article, rating, text, sent_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, article, rating, text, datetime.now().isoformat())
        )
        await db.commit()