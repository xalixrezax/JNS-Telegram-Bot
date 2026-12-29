
import os
import random
import sqlite3
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DB = "jns_world.sqlite3"

logging.basicConfig(level=logging.INFO)


def database():
    con = sqlite3.connect(DB)
    con.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            name TEXT,
            score INTEGER DEFAULT 0
        )
    """)
    con.commit()
    return con


def main_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🎮 بازی و سرگرمی", callback_data="games"),
            InlineKeyboardButton("🤖 هوش مصنوعی", callback_data="ai"),
        ],
        [
            InlineKeyboardButton("🎲 تاس و سکه", callback_data="chance"),
            InlineKeyboardButton("😂 طنز", callback_data="fun"),
        ],
        [
            InlineKeyboardButton("👤 پروفایل من", callback_data="profile"),
            InlineKeyboardButton("🏆 امتیازات", callback_data="ranking"),
        ],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with database() as con:
        con.execute(
            "INSERT OR IGNORE INTO users(user_id,name) VALUES(?,?)",
            (user.id, user.first_name)
        )

    await update.message.reply_text(
        f"🌍 به JNS WORLD خوش اومدی {user.first_name}!\n\n"
        "دنیای بازی، سرگرمی و امکانات جذاب!",
        reply_markup=main_menu()
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    uid = q.from_user.id

    if data == "home":
        await q.edit_message_text(
            "🌍 منوی اصلی JNS WORLD",
            reply_markup=main_menu()
        )

    elif data == "games":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🧠 مسابقه اطلاعات عمومی", callback_data="quiz")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="home")]
        ])
        await q.edit_message_text("🎮 بخش بازی‌ها", reply_markup=kb)

    elif data == "quiz":
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🌍 تهران", callback_data="wrong"),
                InlineKeyboardButton("🇫🇷 پاریس", callback_data="correct")
            ],
            [InlineKeyboardButton("🔙 منو", callback_data="home")]
        ])
        await q.edit_message_text(
            "🧠 پایتخت کشور فرانسه کدام شهر است؟",
            reply_markup=kb
        )

    elif data == "correct":
        with database() as con:
            con.execute(
                "UPDATE users SET score=score+1 WHERE user_id=?",
                (uid,)
            )
        await q.edit_message_text(
            "🎉 آفرین! پاسخ درست بود و یک امتیاز گرفتی!",
            reply_markup=main_menu()
        )

    elif data == "wrong":
        await q.edit_message_text(
            "❌ پاسخ اشتباه بود! دوباره تلاش کن.",
            reply_markup=main_menu()
        )

    elif data == "chance":
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🎲 انداختن تاس", callback_data="dice"),
                InlineKeyboardButton("🪙 شیر یا خط", callback_data="coin")
            ],
            [InlineKeyboardButton("🔙 منو", callback_data="home")]
        ])
        await q.edit_message_text("🎲 شانس خودت رو امتحان کن!", reply_markup=kb)

    elif data == "dice":
        await q.message.reply_dice(emoji="🎲")

    elif data == "coin":
        result = random.choice(["🪙 شیر", "🪙 خط"])
        await q.message.reply_text(result)

    elif data == "fun":
        jokes = [
            "😂 چرا کامپیوتر سرما خورد؟ چون ویندوزش باز بود!",
            "🤣 به ساعت گفتم چرا وایسادی؟ گفت وقت ندارم!",
            "😎 زندگی مثل وای‌فای است؛ بعضی وقت‌ها قطع می‌شود!"
        ]
        await q.message.reply_text(
            random.choice(jokes),
            reply_markup=main_menu()
        )

    elif data == "ai":
        await q.edit_message_text(
            "🤖 بخش هوش مصنوعی به‌زودی با امکانات رایگان اضافه می‌شود.",
            reply_markup=main_menu()
        )

    elif data == "profile":
        with database() as con:
            row = con.execute(
                "SELECT score FROM users WHERE user_id=?",
                (uid,)
            ).fetchone()
        score = row[0] if row else 0
        await q.edit_message_text(
            f"👤 پروفایل شما\n\n"
            f"🆔 شناسه: {uid}\n"
            f"🏆 امتیاز: {score}",
            reply_markup=main_menu()
        )

    elif data == "ranking":
        with database() as con:
            rows = con.execute(
                "SELECT name,score FROM users ORDER BY score DESC LIMIT 10"
            ).fetchall()

        result = "\n".join(
            f"{i+1}. {name or 'کاربر'} — {score} امتیاز"
            for i, (name, score) in enumerate(rows)
        ) or "هنوز امتیازی ثبت نشده."

        await q.edit_message_text(
            "🏆 جدول امتیازات\n\n" + result,
            reply_markup=main_menu()
        )


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    with database() as con:
        count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    await update.message.reply_text(f"👥 تعداد کاربران: {count}")


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN تنظیم نشده است")

    database()

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CallbackQueryHandler(buttons))

    app.run_polling()


if __name__ == "__main__":
    main()
