# database.py
import aiosqlite

DB_NAME = 'smart_quiz.db'

async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                score INTEGER DEFAULT 0,
                daily_score INTEGER DEFAULT 0,
                total_attempts INTEGER DEFAULT 0,
                joined_from TEXT DEFAULT 'Shaxsiy chat',
                lang TEXT DEFAULT 'uz'
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_name TEXT,
                question_text TEXT,
                option_a TEXT,
                option_b TEXT,
                option_c TEXT,
                option_d TEXT,
                correct_option TEXT,
                uploaded_by INTEGER
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS group_sessions (
                msg_id INTEGER PRIMARY KEY,
                answered_by TEXT DEFAULT NULL
            )
        ''')
        await db.commit()

async def add_user(user_id, username, joined_from):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, joined_from) VALUES (?, ?, ?)",
            (user_id, username, joined_from)
        )
        await db.commit()

async def set_user_lang(user_id, lang):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, user_id))
        await db.commit()

async def get_user_lang(user_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 'uz'

async def get_total_users_count():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0

async def get_all_users_list():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT user_id, username, score, joined_from FROM users ORDER BY score DESC") as cursor:
            return await cursor.fetchall()

async def update_score(user_id, points):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE users SET score = score + ?, daily_score = daily_score + ?, total_attempts = total_attempts + 1 WHERE user_id = ?",
            (points, points, user_id)
        )
        await db.commit()

async def get_user_stats(user_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT score, total_attempts FROM users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone()

async def get_leaderboard():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT username, score FROM users ORDER BY score DESC LIMIT 10") as cursor:
            return await cursor.fetchall()

async def get_daily_top_3():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT username, daily_score FROM users WHERE daily_score > 0 ORDER BY daily_score DESC LIMIT 3") as cursor:
            return await cursor.fetchall()

async def reset_daily_scores():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE users SET daily_score = 0")
        await db.commit()

async def add_question(file_name, q, a, b, c, d, correct, uploaded_by):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO questions (file_name, question_text, option_a, option_b, option_c, option_d, correct_option, uploaded_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (file_name, q, a, b, c, d, correct, uploaded_by)
        )
        await db.commit()

async def get_user_files(user_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT DISTINCT file_name FROM questions WHERE uploaded_by = ?", (user_id,)) as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]

# ADMIN UCHUN: Har bir yuklangan faylni egasining ID si bilan alohida ajratib olish
async def get_all_uploaded_files():
    async with aiosqlite.connect(DB_NAME) as db:
        query = '''
            SELECT q.file_name, q.uploaded_by, u.username, COUNT(q.id)
            FROM questions q
            LEFT JOIN users u ON q.uploaded_by = u.user_id
            GROUP BY q.file_name, q.uploaded_by
        '''
        async with db.execute(query) as cursor:
            return await cursor.fetchall()

async def get_random_question_by_file(user_id, file_name):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT id, question_text, option_a, option_b, option_c, option_d FROM questions WHERE uploaded_by = ? AND file_name = ? ORDER BY RANDOM() LIMIT 1",
            (user_id, file_name)
        ) as cursor:
            return await cursor.fetchone()

async def get_random_question():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT id, question_text, option_a, option_b, option_c, option_d FROM questions ORDER BY RANDOM() LIMIT 1") as cursor:
            return await cursor.fetchone()

async def get_correct_answer(q_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT correct_option FROM questions WHERE id = ?", (q_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None

async def start_group_session(msg_id):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT OR REPLACE INTO group_sessions (msg_id, answered_by) VALUES (?, NULL)", (msg_id,))
        await db.commit()

async def check_and_lock_group_session(msg_id, username):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT answered_by FROM group_sessions WHERE msg_id = ?", (msg_id,)) as cursor:
            row = await cursor.fetchone()
            if row and row[0] is None:
                await db.execute("UPDATE group_sessions SET answered_by = ? WHERE msg_id = ?", (username, msg_id))
                await db.commit()
                return True
            return False