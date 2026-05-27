import logging
import asyncio
import random
import os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo, FSInputFile
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# 📊 Matplotlib kutubxonasini ulaymiz (Rasm chizish uchun)
import matplotlib
matplotlib.use('Agg')  # Serverda muammosiz ishlashi uchun fon rejimi
import matplotlib.pyplot as plt

# database.py bilan ulanish
from database import (
    init_db, add_user, add_question, get_random_question, get_correct_answer, 
    update_score, get_leaderboard, get_user_stats, get_total_users_count, 
    get_all_users_list, get_daily_top_3, reset_daily_scores
)

logging.basicConfig(level=logging.INFO)

API_TOKEN = '8638777717:AAEtRSs1OF5HjGKD7tCv-9RqdUM6IYTk2_MINGIZ'
ADMIN_ID = 123456789  
GURUH_ID = -1001234567890  

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

active_timers = {}

def get_main_menu():
    builder = ReplyKeyboardBuilder()
    builder.button(text="🎲 Testni boshlash")
    builder.button(text="🏆 Reyting")
    builder.button(text="📊 Shaxsiy statistika")
    builder.button(text="ℹ️ Yordam")
    builder.adjust(2, 2)
    return builder.as_markup(resize_keyboard=True)

async def set_bot_commands(bot: Bot):
    commands = [
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="test", description="Yangi savol olish"),
        BotCommand(command="rating", description="Top-10 reyting"),
        BotCommand(command="stats", description="Sizning statistikangiz"),
        BotCommand(command="admin", description="Admin paneli")
    ]
    await bot.set_my_commands(commands)

def build_shuffled_keyboard(q_id, opt_a, opt_b, opt_c, opt_d):
    options_list = [
        {"text": opt_a, "key": "A"},
        {"text": opt_b, "key": "B"},
        {"text": opt_c, "key": "C"},
        {"text": opt_d, "key": "D"}
    ]
    random.shuffle(options_list)
    builder = InlineKeyboardBuilder()
    for i, opt in enumerate(options_list):
        letter = chr(65 + i)
        builder.button(text=f"{letter}) {opt['text']}", callback_data=f"ans_{q_id}_{opt['key']}")
    builder.adjust(1)
    return builder.as_markup()

# Kunlik g'oliblarni e'lon qilish
async def send_daily_winners():
    top_3 = await get_daily_top_3()
    if top_3:
        text = "🎉 **KUNLIK MUSOBAQA YAKUNLANDI!** 🎉\n\nBugun testlarda eng yuqori faollik ko'rsatgan kun qahramonlari:\n\n"
        medals = ["🥇", "🥈", "🥉"]
        for idx, (username, daily_score) in enumerate(top_3):
            text += f"{medals[idx]} @{username} — Bugun **{daily_score} ball** to'pladi!\n"
        text += f"\nAjoyib Natija! 👏 Ertangi kunlik g'oliblik uchun musobaqa hozirdan boshlandi. Omad!"
    else:
        text = "📢 Bugun guruhda hech kim test ishlamadi, shuning uchun kunlik g'oliblar aniqlanmadi."
    
    try:
        await bot.send_message(chat_id=GURUH_ID, text=text, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Guruhga yuborishda xato: {e}")
    await reset_daily_scores()

# ⏱ Taymer funksiyasi
async def question_timer(msg_id, chat_id, correct_option):
    await asyncio.sleep(30) 
    if active_timers.get(msg_id) == "pending":
        try:
            text = f"⏰ **Vaqt tugadi!**\n\nAfsuski, ushbu savolga 30 soniya ichida hech kim javob bera olmadi. 🤷‍♂️\n✔️ **To'g'ri javob:** {correct_option}"
            next_builder = InlineKeyboardBuilder()
            next_builder.button(text="➡️ Keyingi savol", callback_data="next_question")
            await bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=text, reply_markup=next_builder.as_markup(), parse_mode="Markdown")
            active_timers.pop(msg_id, None)
        except Exception as e:
            logging.error(f"Taymer xatosi: {e}")

@dp.message(Command("start"))
async def send_welcome(message: types.Message):
    username = message.from_user.username or message.from_user.first_name
    chat_title = message.chat.title if message.chat.type in ["group", "supergroup"] else "Shaxsiy chat"
    await add_user(message.from_user.id, username, chat_title)
    await message.reply("Salom! Quiz botga xush kelibsiz. Quyidagi tugmalardan foydalaning 👇", reply_markup=get_main_menu())

@dp.message(Command("admin"))
async def admin_panel(message: types.Message):
    if message.from_user.id == ADMIN_ID:
        total_users = await get_total_users_count()
        users_list = await get_all_users_list()
        text = f"🛠 **SMART QUIZ BOT - ADMIN PANELI** 🛠\n\n👥 **Jami a'zolar soni:** {total_users} ta foydalanuvchi\n\n📋 **Foydalanuvchilar ro'yxati:**\n"
        for idx, (u_id, username, score, joined_from) in enumerate(users_list, 1):
            user_label = f"@{username}" if username and username != "None" else f"Foydalanuvchi {u_id}"
            text += f"{idx}. [{user_label}](tg://user?id={u_id}) — ⭐️ {score} ball | 📍 {joined_from}\n"
        await message.answer(text, parse_mode="Markdown")
    else:
        await message.answer("⚠️ Bu buyruq faqat bot admini uchun mo'ljallangan!")

@dp.message(F.text == "🎲 Testni boshlash")
@dp.message(Command("test"))
async def start_test(message: types.Message):
    row = await get_random_question()
    if row:
        q_id, q_text, opt_a, opt_b, opt_c, opt_d = row
        markup = build_shuffled_keyboard(q_id, opt_a, opt_b, opt_c, opt_d)
        msg = await message.answer(f"❓ **SAVOL:**\n{q_text}\n\n⏱ _Javob berish uchun 30 soniya vaqtingiz bor!_", reply_markup=markup, parse_mode="Markdown")
        correct_option = await get_correct_answer(q_id)
        active_timers[msg.message_id] = "pending"
        asyncio.create_task(question_timer(msg.message_id, message.chat.id, correct_option))
    else:
        await message.answer("Bazada savollar mavjud emas. Avval test faylini (.txt) yuklang.")

@dp.callback_query(F.data.startswith("ans_"))
async def check_answer(callback: types.CallbackQuery):
    msg_id = callback.message.message_id
    _, q_id, user_answer = callback.data.split("_")
    user_id = callback.from_user.id
    
    if msg_id not in active_timers:
        await callback.answer("⏰ Kechikdingiz! Bu savol uchun ajratilgan vaqt tugagan.", show_alert=True)
        return

    active_timers.pop(msg_id, None)
    correct_option = await get_correct_answer(q_id)
            
    if correct_option:
        if user_answer == correct_option:
            await update_score(user_id, 10)
            text = f"✅ **To'g'ri!** (Asl javob: {correct_option})\n👤 Javob berdi: {callback.from_user.full_name}\n💰 **+10 ball!**"
        else:
            await update_score(user_id, -2)
            text = f"❌ **Noto'g'ri!**\n👤 {callback.from_user.full_name} {user_answer} variantni tanladi.\n✔️ To'g'ri javob: {correct_option}\n📉 **-2 ball!**"
            
        next_builder = InlineKeyboardBuilder()
        next_builder.button(text="➡️ Keyingi savol", callback_data="next_question")
        await callback.message.edit_text(text, reply_markup=next_builder.as_markup(), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "next_question")
async def next_question_handler(callback: types.CallbackQuery):
    row = await get_random_question()
    if row:
        q_id, q_text, opt_a, opt_b, opt_c, opt_d = row
        markup = build_shuffled_keyboard(q_id, opt_a, opt_b, opt_c, opt_d)
        msg = await callback.message.answer(f"❓ **SAVOL:**\n{q_text}\n\n⏱ _Javob berish uchun 30 soniya vaqtingiz bor!_", reply_markup=markup, parse_mode="Markdown")
        await callback.message.edit_reply_markup(reply_markup=None)
        correct_option = await get_correct_answer(q_id)
        active_timers[msg.message_id] = "pending"
        asyncio.create_task(question_timer(msg.message_id, callback.message.chat.id, correct_option))
    else:
        await callback.message.answer("Bazada savollar tugadi yoki mavjud emas.")
    await callback.answer()

@dp.message(F.text == "🏆 Reyting")
@dp.message(Command("rating"))
async def show_leaderboard(message: types.Message):
    leaders = await get_leaderboard()
    if not leaders:
        await message.answer("Hozircha reyting shakllanmagan.")
        return
    text = "🏆 **TOP-10 FOYDALANUVCHILAR REYTINGI** 🏆\n\n"
    for idx, (username, score) in enumerate(leaders, 1):
        text += f"{idx}. @{username} — ⭐️ {score} ball\n"
    await message.answer(text, parse_mode="Markdown")

# 📊 YANGILANGAN STATISTIKA: INFOGRAFIKA (DIAGRAMMA) BILAN CHIQLASH
@dp.message(F.text == "📊 Shaxsiy statistika")
@dp.message(Command("stats"))
async def show_my_stats(message: types.Message):
    user_id = message.from_user.id
    stats = await get_user_stats(user_id)
    
    if stats and stats[1] > 0:
        score, total_attempts = stats
        
        # Matematik hisob-kitoblar (To'g'ri va xato foizini aniqlash)
        # Har bir to'g'ri javob 10 ball, agar xato bo'lsa -2 chegirilgan.
        # Maksimal ball = jami urinishlar * 10. Shunga qarab taxminiy to'g'ri javoblar sonini topamiz:
        correct_guesses = max(0, int((score + 2 * total_attempts) / 12))
        wrong_guesses = max(0, total_attempts - correct_guesses)
        
        # 🎨 INFOGRAFIKA: Diagramma chizish jarayoni
        labels = ['To\'g\'ri javoblar', 'Xato javoblar']
        sizes = [correct_guesses, wrong_guesses]
        colors = ['#2ecc71', '#e74c3c'] # Yashil va Qizil ranglar
        explode = (0.05, 0) # To'g'ri javobni biroz ajratib ko'rsatish
        
        plt.figure(figsize=(6, 5))
        plt.pie(sizes, explode=explode, labels=labels, colors=colors, autopct='%1.1f%%',
                shadow=True, startangle=140, textprops={'fontsize': 12, 'weight': 'bold'})
        plt.title(f"@{message.from_user.username or 'Talaba'} - Bilim Diagrammasi\n(Jami savollar: {total_attempts} ta)", fontsize=14, weight='bold', pad=20)
        
        # Rasmni vaqtincha saqlash
        file_path = f"stats_{user_id}.png"
        plt.savefig(file_path, bbox_inches='tight', dpi=150)
        plt.close() # Xotirani bo'shatish
        
        # Rasmni foydalanuvchiga matn bilan birga yuborish
        photo = FSInputFile(file_path)
        text = (
            f"📊 **Sizning umumiy natijalaringiz:**\n\n"
            f"⭐️ **To'plangan umumiy ball:** {score} ball\n"
            f"📝 **Jami yechilgan testlar:** {total_attempts} ta\n"
            f"✅ **To'g'ri topilgan:** {correct_guesses} ta\n"
            f"❌ **Xato topilgan:** {wrong_guesses} ta\n"
        )
        await message.answer_photo(photo=photo, caption=text, parse_mode="Markdown")
        
        # Vaqtinchalik faylni o'chirib tashlaymiz
        if os.path.exists(file_path):
            os.remove(file_path)
    else:
        await message.answer("Siz hali birorta ham test topshirmadingiz. Statistika mavjud emas.")

@dp.message(F.text == "ℹ️ Yordam")
async def show_help(message: types.Message):
    await message.answer("ℹ️ **Botdan foydalanish yo'riqnomasi:**\n\n1. Menga savollar yozilgan `.txt` fayl yuboring.\n2. Fayl formati har bir blok boshida `#` belgisi, to'g'ri variantda `+` va noto'g'rilarida `-` bo'lishi kerak.\n3. Har safar test ishlaganingizda variantlar o'rni **avtomatik ravishda aralashadi**.", parse_mode="Markdown")

@dp.message(F.document)
async def handle_document(message: types.Message):
    document = message.document
    if document.file_name.endswith('.txt'):
        file_info = await bot.get_file(document.file_id)
        file_content = await bot.download_file(file_info.file_path)
        text_data = file_content.read().decode('utf-8')
        blocks = text_data.strip().split('#')
        saved_questions = 0
        
        for block in blocks:
            if not block.strip(): continue
            lines = [line.strip() for line in block.strip().split('\n') if line.strip()]
            if len(lines) >= 5:
                q_text = lines[0]
                options = lines[1:5]
                clean_options = []
                correct_option = ""
                for i, opt in enumerate(options):
                    letter = chr(65 + i)
                    if opt.startswith('+'):
                        correct_option = letter
                        clean_options.append(opt[1:].strip())
                    elif opt.startswith('-'):
                        clean_options.append(opt[1:].strip())
                    else:
                        clean_options.append(opt.strip())
                if len(clean_options) == 4 and correct_option:
                    await add_question(document.file_name, q_text, clean_options[0], clean_options[1], clean_options[2], clean_options[3], correct_option)
                    saved_questions += 1
        await message.reply(f"🔥 Bazaga jami {saved_questions} ta savol muvaffaqiyatli yuklandi.")
    else:
        await message.reply("Faqat `.txt` formatidagi fayl yuboring.")

async def main():
    await init_db()
    await set_bot_commands(bot)
    
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(
            text="✍️ Xato haqida xabar berish",
            web_app=WebAppInfo(url="https://forms.gle/ypL8UHvS7JM8Ud5v5")
        )
    )
    
    scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
    scheduler.add_job(send_daily_winners, 'cron', hour=22, minute=0)
    scheduler.start()
    
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())