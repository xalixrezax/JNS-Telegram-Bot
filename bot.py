
import os
import random
import sqlite3
import logging
import asyncio

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ConversationHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DB = "jns_world.sqlite3"

PHOTO, AD_TEXT, AD_LINK = range(3)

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

    con.execute("""
        CREATE TABLE IF NOT EXISTS ads (
            ad_id INTEGER PRIMARY KEY AUTOINCREMENT,
            photo_id TEXT NOT NULL,
            ad_text TEXT NOT NULL,
            ad_url TEXT NOT NULL
        )
    """)

    con.commit()
    return con


def is_admin(user_id):
    return user_id == ADMIN_ID and ADMIN_ID != 0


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


# ---------------- پنل تبلیغات ----------------

async def addad_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ دسترسی ندارید.")
        return ConversationHandler.END

    await update.message.reply_text(
        "📸 عکس تبلیغ را ارسال کن.\n\n"
        "برای لغو: /cancel"
    )
    return PHOTO


async def receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.photo:
        await update.message.reply_text("لطفاً یک عکس ارسال کن.")
        return PHOTO

    context.user_data["ad_photo"] = update.message.photo[-1].file_id

    await update.message.reply_text(
        "📝 حالا متن تبلیغ را ارسال کن."
    )
    return AD_TEXT


async def receive_ad_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["ad_text"] = update.message.text

    await update.message.reply_text(
        "🔗 حالا لینک تبلیغ را ارسال کن.\n"
        "مثال: https://example.com"
    )
    return AD_LINK


async def receive_ad_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text.strip()

    if not url.startswith(("https://", "http://")):
        await update.message.reply_text(
            "لینک معتبر نیست. لطفاً لینک را با https:// یا http:// بفرست."
        )
        return AD_LINK

    with database() as con:
        cur = con.execute(
            "INSERT INTO ads(photo_id,ad_text,ad_url) VALUES(?,?,?)",
            (
                context.user_data["ad_photo"],
                context.user_data["ad_text"],
                url
            )
        )
        ad_id = cur.lastrowid

    context.user_data.pop("ad_photo", None)
    context.user_data.pop("ad_text", None)

    await update.message.reply_text(
        f"✅ تبلیغ با موفقیت ثبت شد!\n"
        f"شناسه تبلیغ: {ad_id}"
    )

    return ConversationHandler.END


async def cancel_ad(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("ad_photo", None)
    context.user_data.pop("ad_text", None)

    await update.message.reply_text("❌ ثبت تبلیغ لغو شد.")
    return ConversationHandler.END


async def show_ads(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ دسترسی ندارید.")
        return

    with database() as con:
        rows = con.execute(
            "SELECT ad_id,ad_text,ad_url FROM ads ORDER BY ad_id DESC"
        ).fetchall()

    if not rows:
        await update.message.reply_text("هنوز تبلیغی ثبت نشده است.")
        return

    for ad_id, ad_text, ad_url in rows:
        await update.message.reply_text(
            f"🆔 تبلیغ شماره {ad_id}\n"
            f"📝 {ad_text}\n"
            f"🔗 {ad_url}"
        )


async def delete_ad(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ دسترسی ندارید.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text(
            "شناسه تبلیغ را وارد کن.\nمثال: /delad 2"
        )
        return

    ad_id = int(context.args[0])

    with database() as con:
        cur = con.execute(
            "DELETE FROM ads WHERE ad_id=?",
            (ad_id,)
        )

    if cur.rowcount:
        await update.message.reply_text("✅ تبلیغ حذف شد.")
    else:
        await update.message.reply_text("❌ تبلیغی با این شناسه پیدا نشد.")


# ---------------- بازی و سرگرمی ----------------

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    uid = q.from_user.id

    if data in ("correct", "wrong"):
        if context.user_data.get("quiz_answered"):
            await q.answer("این سؤال قبلاً پاسخ داده شده است!", show_alert=True)
            return

        context.user_data["quiz_answered"] = True

    await q.answer()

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
        context.user_data["quiz_answered"] = False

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
                "UPDATE users SET score=score+2 WHERE user_id=?",
                (uid,)
            )

        await q.edit_message_text(
            "🎉 آفرین! پاسخ درست بود!\n\n🏆 دو امتیاز گرفتی!",
            reply_markup=main_menu()
        )

    elif data == "wrong":
        with database() as con:
            row = con.execute(
                "SELECT score FROM users WHERE user_id=?",
                (uid,)
            ).fetchone()

            score = row[0] if row else 0

            if score > 0:
                con.execute(
                    "UPDATE users SET score=MAX(0,score-1) WHERE user_id=?",
                    (uid,)
                )

            ad = None
            if score == 0:
                ad = con.execute(
                    "SELECT photo_id,ad_text,ad_url FROM ads "
                    "ORDER BY RANDOM() LIMIT 1"
                ).fetchone()

        if score > 0:
            await q.edit_message_text(
                "❌ پاسخ اشتباه بود!\n\nیک امتیاز از دست دادی.",
                reply_markup=main_menu()
            )

        elif ad:
            await q.edit_message_text(
                "❌ پاسخ اشتباه بود!\n"
                "📢 تبلیغ زیر را ببین."
            )

            photo_id, ad_text, ad_url = ad

            ad_message = await q.message.reply_photo(
                photo=photo_id,
                caption=ad_text,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔗 مشاهده تبلیغ", url=ad_url)]
                ])
            )

            await asyncio.sleep(5)

            try:
                await ad_message.delete()
                await q.message.delete()
            except Exception:
                pass

            await q.message.reply_text(
                "✅ زمان تبلیغ تمام شد!",
                reply_markup=main_menu()
            )

        else:
            await q.edit_message_text(
                "❌ پاسخ اشتباه بود!\n\n"
                "📢 تبلیغ آزمایشی JNS WORLD\n"
                "فعلاً تبلیغی ثبت نشده است.\n\n"
                "⏳ پنج ثانیه صبر کن..."
            )

            await asyncio.sleep(5)

            await q.edit_message_text(
                "✅ تبلیغ تمام شد!",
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
        await q.edit_message_text(
            "🎲 شانس خودت رو امتحان کن!",
            reply_markup=kb
        )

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
            "🤖 بخش هوش مصنوعی به‌زودی اضافه می‌شود.",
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
    if not is_admin(update.effective_user.id):
        return

    with database() as con:
        count = con.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

    await update.message.reply_text(
        f"👥 تعداد کاربران: {count}"
    )


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN تنظیم نشده است")

    database()

    app = Application.builder().token(TOKEN).build()

    ad_conversation = ConversationHandler(
        entry_points=[CommandHandler("addad", addad_start)],
        states={
            PHOTO: [MessageHandler(filters.PHOTO, receive_photo)],
            AD_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_ad_text)],
            AD_LINK: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_ad_link)],
        },
        fallbacks=[CommandHandler("cancel", cancel_ad)],
    )

    app.add_handler(ad_conversation)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("ads", show_ads))
    app.add_handler(CommandHandler("delad", delete_ad))
    app.add_handler(CallbackQueryHandler(buttons))

    app.run_polling()


if __name__ == "__main__":
    main()
