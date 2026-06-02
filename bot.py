# bot.py
import logging
import asyncio
import random
import os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo, FSInputFile
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from database import (
    init_db, add_user, add_question, get_random_question, get_correct_answer, 
    update_score, get_leaderboard, get_user_stats, get_total_users_count, 
    get_all_users_list, get_daily_top_3, reset_daily_scores,
    set_user_lang, get_user_lang, start_group_session, check_and_lock_group_session,
    get_user_files, get_random_question_by_file, get_all_uploaded_files
)
from texts import TEXTS

logging.basicConfig(level=logging.INFO)

API_TOKEN = '8638777717:AAEtRSs1OF5HjGKD7tCv-9RqdUM6IYTk2_M'
ADMIN_ID = 5765845029  
GURUH_ID = -1001234567890  

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

active_timers = {}

def get_main_menu(lang):
    builder = ReplyKeyboardBuilder()
    builder.button(text=TEXTS[lang]['start_test'])
    builder.button(text=TEXTS[lang]['my_tests'])
    builder.button(text=TEXTS[lang]['rating'])
    builder.button(text=TEXTS[lang]['stats'])
    builder.button(text=TEXTS[lang]['help'])
    builder.adjust(2, 1, 2)
    return builder.as_markup(resize_keyboard=True)

def get_test_menu(lang):
    builder = ReplyKeyboardBuilder()
    builder.button(text=TEXTS[lang]['stop_test'])
    return builder.as_markup(resize_keyboard=True)

def get_lang_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🇺🇿 O'zbekcha", callback_data="setlang_uz")
    builder.button(text="🇷🇺 Русский", callback_data="setlang_ru")
    builder.button(text="🇬🇧 English", callback_data="setlang_en")
    builder.adjust(1)
    return builder.as_markup()

async def set_bot_commands(bot: Bot):
    commands = [
        BotCommand(command="start", description="Botni ishga tushirish / Restart"),
        BotCommand(command="test", description="Yangi savol / New test"),
        BotCommand(command="rating", description="Top-10 reyting"),
        BotCommand(command="stats", description="Statistika / Stats"),
        BotCommand(command="admin", description="Admin paneli")
    ]
    await bot.set_my_commands(commands)

def build_shuffled_keyboard(q_id, opt_a, opt_b, opt_c, opt_d, file_name=""):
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
        safe_file = file_name[:20] if file_name else "none"
        builder.button(text=f"{letter}) {opt['text']}", callback_data=f"ans_{q_id}_{opt['key']}_{safe_file}")
    builder.adjust(1)
    return builder.as_markup()

async def send_daily_winners():
    top_3 = await get_daily_top_3()
    if top_3:
        text = "🎉 **KUNLIK MUSOBAQA YAKUNLANDI!** 🎉\n\nBugun testlarda eng yuqori faollik ko'rsatgan kun qahramonlari:\n\n"
        medals = ["🥇", "🥈", "🥉"]
        for idx, (username, daily_score) in enumerate(top_3):
            text += f"{medals[idx]} @{username} — Bugun **{daily_score} ball** to'pladi!\n"
    else:
        text = "📢 Bugun guruhda hech kim test ishlamadi, shuning uchun kunlik g'oliblar aniqlanmadi."
    try:
        await bot.send_message(chat_id=GURUH_ID, text=text, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Guruhga yuborishda xato: {e}")
    await reset_daily_scores()

async def question_timer(msg_id, chat_id, correct_option, lang, file_name=""):
    await asyncio.sleep(30) 
    if active_timers.get(msg_id) == "pending":
        try:
            text = TEXTS[lang]['time_up'].format(correct=correct_option)
            next_builder = InlineKeyboardBuilder()
            next_builder.button(text=TEXTS[lang]['next_q'], callback_data=f"next_{file_name}")
            await bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=text, reply_markup=next_builder.as_markup(), parse_mode="Markdown")
            active_timers.pop(msg_id, None)
        except Exception as e:
            logging.error(f"Taymer xatosi: {e}")

@dp.message(Command("start"))
async def send_welcome(message: types.Message):
    username = message.from_user.username or message.from_user.first_name
    chat_title = message.chat.title if message.chat.type in ["group", "supergroup"] else "Shaxsiy chat"
    await add_user(message.from_user.id, username, chat_title)
    
    if message.chat.type in ["group", "supergroup"]:
        await message.reply(TEXTS['uz']['welcome'], reply_markup=get_main_menu('uz'))
    else:
        await message.answer(TEXTS['uz']['choose_lang'], reply_markup=get_lang_keyboard())

@dp.callback_query(F.data.startswith("setlang_"))
async def save_language(callback: types.CallbackQuery):
    lang = callback.data.split("_")[1]
    await set_user_lang(callback.from_user.id, lang)
    await callback.message.delete()
    await callback.message.answer(TEXTS[lang]['welcome'], reply_markup=get_main_menu(lang))
    await callback.answer()

@dp.message(F.text.in_([TEXTS['uz']['start_test'], TEXTS['ru']['start_test'], TEXTS['en']['start_test']]))
@dp.message(F.text.in_([TEXTS['uz']['my_tests'], TEXTS['ru']['my_tests'], TEXTS['en']['my_tests']]))
@dp.message(Command("test"))
async def show_my_files(message: types.Message):
    is_group = message.chat.type in ["group", "supergroup"]
    lang = await get_user_lang(message.from_user.id) if not is_group else "uz"
    
    if is_group:
        row = await get_random_question()
        if row:
            q_id, q_text, opt_a, opt_b, opt_c, opt_d = row
            markup = build_shuffled_keyboard(q_id, opt_a, opt_b, opt_c, opt_d, "guruh")
            msg = await message.answer(f"❓ **SAVOL:**\n{q_text}", reply_markup=markup, parse_mode="Markdown")
            await start_group_session(msg.message_id)
            correct_option = await get_correct_answer(q_id)
            active_timers[msg.message_id] = "pending"
            asyncio.create_task(question_timer(msg.message_id, message.chat.id, correct_option, lang, "guruh"))
        else:
            await message.answer(TEXTS[lang]['no_questions'])
        return

    files = await get_user_files(message.from_user.id)
    if not files:
        await message.answer(TEXTS[lang]['no_files'])
        return
    
    builder = InlineKeyboardBuilder()
    for f_name in files:
        builder.button(text=f"📄 {f_name}", callback_data=f"runfile_{f_name}")
    builder.adjust(1)
    await message.answer(TEXTS[lang]['choose_file'], reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("runfile_"))
async def start_file_test(callback: types.CallbackQuery):
    file_name = callback.data.replace("runfile_", "")
    user_id = callback.from_user.id
    lang = await get_user_lang(user_id)
    
    row = await get_random_question_by_file(user_id, file_name)
    if row:
        await callback.message.delete()
        q_id, q_text, opt_a, opt_b, opt_c, opt_d = row
        markup = build_shuffled_keyboard(q_id, opt_a, opt_b, opt_c, opt_d, file_name)
        
        await callback.message.answer(TEXTS[lang]['test_mode'], reply_markup=get_test_menu(lang))
        msg = await callback.message.answer(f"❓ **SAVOL ({file_name}):**\n{q_text}", reply_markup=markup, parse_mode="Markdown")
        
        correct_option = await get_correct_answer(q_id)
        active_timers[msg.message_id] = "pending"
        asyncio.create_task(question_timer(msg.message_id, callback.message.chat.id, correct_option, lang, file_name))
    else:
        await callback.answer(TEXTS[lang]['no_questions'], show_alert=True)
    await callback.answer()

@dp.callback_query(F.data.startswith("ans_"))
async def check_answer(callback: types.CallbackQuery):
    msg_id = callback.message.message_id
    parts = callback.data.split("_")
    q_id = parts[1]
    user_answer = parts[2]
    file_name = parts[3] if len(parts) > 3 else "none"
    
    user_id = callback.from_user.id
    is_group = callback.message.chat.type in ["group", "supergroup"]
    lang = await get_user_lang(user_id) if not is_group else "uz"
    
    if msg_id not in active_timers:
        await callback.answer(TEXTS[lang]['late_answer'], show_alert=True)
        return

    if is_group:
        username = callback.from_user.username or callback.from_user.first_name
        if not await check_and_lock_group_session(msg_id, username):
            await callback.answer(TEXTS[lang]['group_locked'], show_alert=True)
            return

    active_timers.pop(msg_id, None)
    correct_option = await get_correct_answer(q_id)
            
    if correct_option:
        if user_answer == correct_option:
            await update_score(user_id, 10)
            text = TEXTS[lang]['correct_msg'].format(name=callback.from_user.full_name, answer=user_answer)
        else:
            await update_score(user_id, -2)
            text = TEXTS[lang]['wrong_msg'].format(name=callback.from_user.full_name, answer=user_answer, correct=correct_option)
            
        next_builder = InlineKeyboardBuilder()
        next_builder.button(text=TEXTS[lang]['next_q'], callback_data=f"next_{file_name}")
        await callback.message.edit_text(text, reply_markup=next_builder.as_markup(), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data.startswith("next_"))
async def next_question_handler(callback: types.CallbackQuery):
    file_name = callback.data.replace("next_", "")
    user_id = callback.from_user.id
    is_group = callback.message.chat.type in ["group", "supergroup"]
    lang = await get_user_lang(user_id) if not is_group else "uz"
    
    if is_group or file_name == "guruh":
        row = await get_random_question()
    else:
        row = await get_random_question_by_file(user_id, file_name)
        
    if row:
        q_id, q_text, opt_a, opt_b, opt_c, opt_d = row
        markup = build_shuffled_keyboard(q_id, opt_a, opt_b, opt_c, opt_d, file_name)
        msg = await callback.message.answer(f"❓ **SAVOL:**\n{q_text}", reply_markup=markup, parse_mode="Markdown")
        await callback.message.edit_reply_markup(reply_markup=None)
        
        if is_group:
            await start_group_session(msg.message_id)
            
        correct_option = await get_correct_answer(q_id)
        active_timers[msg.message_id] = "pending"
        asyncio.create_task(question_timer(msg.message_id, callback.message.chat.id, correct_option, lang, file_name))
    else:
        await callback.message.answer(TEXTS[lang]['no_questions'])
    await callback.answer()

@dp.message(F.text.in_([TEXTS['uz']['stop_test'], TEXTS['ru']['stop_test'], TEXTS['en']['stop_test']]))
async def stop_test_ui(message: types.Message):
    lang = await get_user_lang(message.from_user.id)
    await message.answer("🛑 Test to'xtatildi.", reply_markup=get_main_menu(lang))

@dp.message(F.text.in_([TEXTS['uz']['rating'], TEXTS['ru']['rating'], TEXTS['en']['rating']]))
@dp.message(Command("rating"))
async def show_leaderboard(message: types.Message):
    lang = await get_user_lang(message.from_user.id) if message.chat.type == "private" else "uz"
    leaders = await get_leaderboard()
    if not leaders:
        await message.answer(TEXTS[lang]['no_leaderboard'])
        return
    text = TEXTS[lang]['leaderboard_title']
    for idx, (username, score) in enumerate(leaders, 1):
        text += f"{idx}. @{username} — ⭐️ {score}\n"
    await message.answer(text, parse_mode="Markdown")

@dp.message(F.text.in_([TEXTS['uz']['stats'], TEXTS['ru']['stats'], TEXTS['en']['stats']]))
@dp.message(Command("stats"))
async def show_my_stats(message: types.Message):
    user_id = message.from_user.id
    lang = await get_user_lang(user_id) if message.chat.type == "private" else "uz"
    stats = await get_user_stats(user_id)
    
    if stats and stats[1] > 0:
        score, total_attempts = stats
        correct_guesses = max(0, int((score + 2 * total_attempts) / 12))
        wrong_guesses = max(0, total_attempts - correct_guesses)
        
        labels = [TEXTS[lang]['pie_correct'], TEXTS[lang]['pie_wrong']]
        sizes = [correct_guesses, wrong_guesses]
        colors = ['#2ecc71', '#e74c3c']
        
        plt.figure(figsize=(6, 5))
        plt.pie(sizes, explode=(0.05, 0), labels=labels, colors=colors, autopct='%1.1f%%',
                shadow=True, startangle=140, textprops={'fontsize': 12, 'weight': 'bold'})
        
        title_text = TEXTS[lang]['stats_title'].format(username=message.from_user.username or 'User', total=total_attempts)
        plt.title(title_text, fontsize=12, weight='bold', pad=20)
        
        file_path = f"stats_{user_id}.png"
        plt.savefig(file_path, bbox_inches='tight', dpi=150)
        plt.close()
        
        photo = FSInputFile(file_path)
        caption_text = TEXTS[lang]['stats_msg'].format(score=score, total=total_attempts, correct=correct_guesses, wrong=wrong_guesses)
        
        await message.answer_photo(photo=photo, caption=caption_text, parse_mode="Markdown")
        if os.path.exists(file_path): os.remove(file_path)
    else:
        await message.answer(TEXTS[lang]['no_stats'])

@dp.message(F.text.in_([TEXTS['uz']['help'], TEXTS['ru']['help'], TEXTS['en']['help']]))
async def show_help(message: types.Message):
    lang = await get_user_lang(message.from_user.id) if message.chat.type == "private" else "uz"
    await message.answer(TEXTS[lang]['help_msg'], parse_mode="Markdown")

@dp.message(Command("admin"))
async def admin_panel(message: types.Message):
    if message.from_user.id == ADMIN_ID:
        total_users = await get_total_users_count()
        users_list = await get_all_users_list()
        all_files = await get_all_uploaded_files()
        
        text = f"🛠 **MUKAMMAL ADMIN PANEL** 🛠\n\n👥 **Jami a'zolar soni:** {total_users}\n\n"
        
        text += "📊 **A'zolar Ro'yxati (Reyting tartibida):**\n"
        for idx, (u_id, username, score, joined_from) in enumerate(users_list, 1):
            text += f"{idx}. @{username} (ID: `{u_id}`) — ⭐️ {score} ball | 📍 {joined_from}\n"
        
        text += "\n📁 **Foydalanuvchilar Yuklagan Test Fayllari:**\n"
        if all_files:
            for idx, (f_name, u_id, u_name, q_count) in enumerate(all_files, 1):
                owner_username = f"@{u_name}" if u_name else "Username yo'q"
                text += f"{idx}. 📄 `{f_name}`\n   👤 **Yuklovchi:** {owner_username} (ID: `{u_id}`) — 📊 {q_count} ta savol\n"
        else:
            text += "📭 Hozircha hech kim test fayli yuklamadi.\n"
            
        await message.answer(text, parse_mode="Markdown")

@dp.message(F.document)
async def handle_document(message: types.Message):
    document = message.document
    user_id = message.from_user.id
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
                clean_options, correct_option = [], ""
                for i, opt in enumerate(options):
                    letter = chr(65 + i)
                    if opt.startswith('+'):
                        correct_option = letter
                        clean_options.append(opt[1:].strip())
                    else:
                        clean_options.append(opt[1:].strip() if opt.startswith('-') else opt.strip())
                if len(clean_options) == 4 and correct_option:
                    await add_question(document.file_name, q_text, clean_options[0], clean_options[1], clean_options[2], clean_options[3], correct_option, user_id)
                    saved_questions += 1
        await message.reply(f"🔥 Bazaga o'zingizga tegishli jami {saved_questions} ta savol muvaffaqiyatli yuklandi. Uni '📁 Mening testlarim' bo'limidan ko'rib ishla olasiz.")
    else:
        await message.reply("Faqat `.txt` formatidagi fayl yuboring.")

# ⚠️ NOMA'LUM SO'ROVLAR HANDLERI (Eng oxirida bo'lishi shart!)
@dp.message()
async def handle_unknown_messages(message: types.Message):
    # Guruhlardagi oddiy gaplashuvlarga bot xalaqit bermaydi
    if message.chat.type in ["group", "supergroup"]:
        return
        
    # Shaxsiy chatda foydalanuvchining tanlagan tiliga qarab ogohlantirish beradi
    user_id = message.from_user.id
    lang = await get_user_lang(user_id)
    await message.answer(TEXTS[lang]['unknown_request'], parse_mode="Markdown")

async def main():
    await init_db()
    await set_bot_commands(bot)
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="✍️", web_app=WebAppInfo(url="https://forms.gle/ypL8UHvS7JM8Ud5v5")))
    
    scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
    scheduler.add_job(send_daily_winners, 'cron', hour=22, minute=0)
    scheduler.start()
    
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main()) 