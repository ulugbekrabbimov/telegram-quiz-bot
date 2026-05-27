import aiosqlite

DB_NAME = 'smart_quiz.db'

# Jadvallarni yaratish va yangilash
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        # daily_score ustunini qo'shdik
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                score INTEGER DEFAULT 0,
                daily_score INTEGER DEFAULT 0,
                total_attempts INTEGER DEFAULT 0,
                joined_from TEXT DEFAULT 'Shaxsiy chat'
            )
        ''')
        # 4 variantli savollar jadvali
        await db.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_name TEXT,
                question_text TEXT,
                option_a TEXT,
                option_b TEXT,
                option_c TEXT,
                option_d TEXT,
                correct_option TEXT
            )
        ''')
        await db.commit()

# Foydalanuvchini guruh ma'lumoti bilan qo'shish
async def add_user(user_id, username, joined_from):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, joined_from) VALUES (?, ?, ?)",
            (user_id, username, joined_from)
        )
        await db.commit()

# Admin uchun jami a'zolar sonini hisoblash
async def get_total_users_count():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0

# Admin panelida foydalanuvchilar ro'yxati
async def get_all_users_list():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT user_id, username, score, joined_from FROM users ORDER BY score DESC") as cursor:
            return await cursor.fetchall()

# Ballarni yangilash (Ham umumiy, ham kunlik ball oshadi)
async def update_score(user_id, points):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE users SET score = score + ?, daily_score = daily_score + ?, total_attempts = total_attempts + 1 WHERE user_id = ?",
            (points, points, user_id)
        )
        await db.commit()

# Shaxsiy statistikani olish
async def get_user_stats(user_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT score, total_attempts FROM users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone()

# Top-10 umumiy reytingni olish
async def get_leaderboard():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT username, score FROM users ORDER BY score DESC LIMIT 10") as cursor:
            return await cursor.fetchall()

# 🏆 KUNLIK TOP-3 TALABANI OLISH
async def get_daily_top_3():
    async with aiosqlite.connect(DB_NAME) as db:
        # Faqat bugun musobaqada qatnashgan va bali 0 dan katta bo'lganlarni saralaymiz
        async with db.execute("SELECT username, daily_score FROM users WHERE daily_score > 0 ORDER BY daily_score DESC LIMIT 3") as cursor:
            return await cursor.fetchall()

# 🔄 KUNLIK BALLARNI NOLLASH
async def reset_daily_scores():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE users SET daily_score = 0")
        await db.commit()

# Savol qo'shish
async def add_question(file_name, q, a, b, c, d, correct):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO questions (file_name, question_text, option_a, option_b, option_c, option_d, correct_option) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (file_name, q, a, b, c, d, correct)
        )
        await db.commit()

# Tasodifiy savol olish
async def get_random_question():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT id, question_text, option_a, option_b, option_c, option_d FROM questions ORDER BY RANDOM() LIMIT 1") as cursor:
            return await cursor.fetchone()

# To'g'ri javob kalitini olish
async def get_correct_answer(q_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT correct_option FROM questions WHERE id = ?", (q_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None