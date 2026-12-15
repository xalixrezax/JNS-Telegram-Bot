import os
import sqlite3
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ContextTypes, ConversationHandler, filters
)

TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "640069797"))
CARD_NUMBER = os.getenv("CARD_NUMBER", "")
CARD_HOLDER = os.getenv("CARD_HOLDER", "علیرضا خیاطی")
DB_PATH = os.getenv("DB_PATH", "jns.sqlite3")
AMOUNTS = [100000, 150000, 200000, 250000, 1000000]
TITLE, DESCRIPTION, PRICE, FILE = range(4)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("JNS")

def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0)""")
    con.execute("""CREATE TABLE IF NOT EXISTS topups(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER,
        status TEXT DEFAULT 'pending', receipt_file_id TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, description TEXT,
        price INTEGER, file_id TEXT, file_type TEXT)""")
    con.commit()
    return con

def money(n):
    return f"{n:,} تومان"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    with db() as con:
        con.execute("INSERT OR IGNORE INTO users(user_id) VALUES(?)", (u.id,))
    kb = [
        [InlineKeyboardButton("🛍 محصولات", callback_data="products"),
         InlineKeyboardButton("💳 کیف پول", callback_data="wallet")],
        [InlineKeyboardButton("➕ شارژ کیف پول", callback_data="topup")]
    ]
    await update.message.reply_text(
        f"💥 به فروشگاه دیجیتال JNS خوش اومدی، {u.first_name}!",
        reply_markup=InlineKeyboardMarkup(kb)
    )

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "wallet":
        with db() as con:
            row = con.execute("SELECT balance FROM users WHERE user_id=?",
                              (q.from_user.id,)).fetchone()
        bal = row[0] if row else 0
        await q.message.reply_text(f"💰 موجودی کیف پول شما: {money(bal)}")
    elif q.data == "topup":
        kb = [[InlineKeyboardButton(money(a), callback_data=f"amount:{a}")]
              for a in AMOUNTS]
        await q.message.reply_text("مبلغ شارژ را انتخاب کن:",
                                   reply_markup=InlineKeyboardMarkup(kb))
    elif q.data == "products":
        with db() as con:
            rows = con.execute("SELECT id,title,description,price FROM products ORDER BY id DESC").fetchall()
        if not rows:
            await q.message.reply_text("فعلاً محصولی ثبت نشده است.")
        for pid, title, desc, price in rows:
            kb = InlineKeyboardMarkup([[InlineKeyboardButton(
                f"🛒 خرید {money(price)}", callback_data=f"buy:{pid}")]])
            await q.message.reply_text(f"📦 {title}\n{desc}\n💵 {money(price)}", reply_markup=kb)
    elif q.data.startswith("amount:"):
        amount = int(q.data.split(":")[1])
        context.user_data["topup_amount"] = amount
        await q.message.reply_text(
            f"💳 مبلغ انتخابی: {money(amount)}\n"
            f"صاحب کارت: {CARD_HOLDER}\nشماره کارت: {CARD_NUMBER}\n\n"
            "پس از پرداخت، تصویر یا فایل رسید را همین‌جا ارسال کن."
        )

async def receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    amount = context.user_data.get("topup_amount")
    if not amount:
        return
    msg = update.message
    file_id = msg.photo[-1].file_id if msg.photo else msg.document.file_id
    with db() as con:
        cur = con.execute("INSERT INTO topups(user_id,amount,receipt_file_id) VALUES(?,?,?)",
                          (update.effective_user.id, amount, file_id))
        tid = cur.lastrowid
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ تأیید شارژ", callback_data=f"approve:{tid}"),
        InlineKeyboardButton("❌ رد", callback_data=f"reject:{tid}")
    ]])
    caption = (f"رسید شارژ #{tid}\nکاربر: {update.effective_user.id}\n"
               f"مبلغ: {money(amount)}")
    if msg.photo:
        await context.bot.send_photo(ADMIN_ID, file_id, caption=caption, reply_markup=kb)
    else:
        await context.bot.send_document(ADMIN_ID, file_id, caption=caption, reply_markup=kb)
    context.user_data.pop("topup_amount", None)
    await msg.reply_text("رسیدت برای مدیر ارسال شد. بعد از بررسی، کیف پولت شارژ می‌شود.")

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != ADMIN_ID:
        await q.message.reply_text("این عملیات فقط برای مدیر مجاز است.")
        return
    action, raw_id = q.data.split(":")
    tid = int(raw_id)
    with db() as con:
        row = con.execute("SELECT user_id,amount,status FROM topups WHERE id=?", (tid,)).fetchone()
        if not row or row[2] != "pending":
            await q.message.reply_text("این رسید قبلاً بررسی شده یا وجود ندارد.")
            return
        uid, amount, _ = row
        status = "approved" if action == "approve" else "rejected"
        con.execute("UPDATE topups SET status=? WHERE id=?", (status, tid))
        if action == "approve":
            con.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (amount, uid))
    await q.edit_message_reply_markup(reply_markup=None)
    await context.bot.send_message(uid, "✅ شارژ کیف پول تأیید شد." if action == "approve"
                                   else "❌ رسید پرداخت رد شد. در صورت نیاز با مدیر تماس بگیر.")

async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    pid = int(q.data.split(":")[1])
    with db() as con:
        product = con.execute("SELECT title,price,file_id,file_type FROM products WHERE id=?", (pid,)).fetchone()
        user = con.execute("SELECT balance FROM users WHERE user_id=?", (q.from_user.id,)).fetchone()
        if not product or not user:
            await q.message.reply_text("محصول یا حساب کاربری پیدا نشد.")
            return
        title, price, file_id, file_type = product
        if user[0] < price:
            await q.message.reply_text("موجودی کافی نیست؛ ابتدا کیف پولت را شارژ کن.")
            return
        con.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (price, q.from_user.id))
    await q.message.reply_text(f"✅ خرید «{title}» انجام شد. فایل در حال ارسال است.")
    if file_type == "document":
        await context.bot.send_document(q.from_user.id, file_id)
    elif file_type == "video":
        await context.bot.send_video(q.from_user.id, file_id)
    elif file_type == "audio":
        await context.bot.send_audio(q.from_user.id, file_id)
    else:
        await context.bot.send_document(q.from_user.id, file_id)

async def addproduct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return ConversationHandler.END
    await update.message.reply_text("عنوان محصول را بفرست:")
    return TITLE

async def get_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["p_title"] = update.message.text
    await update.message.reply_text("توضیحات محصول را بفرست:")
    return DESCRIPTION

async def get_desc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["p_desc"] = update.message.text
    await update.message.reply_text("قیمت محصول را به تومان و فقط به‌صورت عدد بفرست:")
    return PRICE

async def get_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["p_price"] = int(update.message.text.replace(",", ""))
    except ValueError:
        await update.message.reply_text("لطفاً قیمت را فقط با عدد وارد کن:")
        return PRICE
    await update.message.reply_text("حالا فایل محصول را ارسال کن (سند، صوت یا ویدئو):")
    return FILE

async def get_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if msg.document:
        file_id, typ = msg.document.file_id, "document"
    elif msg.audio:
        file_id, typ = msg.audio.file_id, "audio"
    elif msg.video:
        file_id, typ = msg.video.file_id, "video"
    else:
        await msg.reply_text("لطفاً فایل را به شکل سند، صوت یا ویدئو ارسال کن.")
        return FILE
    with db() as con:
        con.execute("INSERT INTO products(title,description,price,file_id,file_type) VALUES(?,?,?,?,?)",
                    (context.user_data["p_title"], context.user_data["p_desc"],
                     context.user_data["p_price"], file_id, typ))
    context.user_data.clear()
    await msg.reply_text("✅ محصول با موفقیت ثبت شد.")
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("لغو شد.")
    return ConversationHandler.END

async def productsadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    with db() as con:
        rows = con.execute("SELECT id,title,price FROM products ORDER BY id DESC").fetchall()
    await update.message.reply_text("\n".join([f"#{i} {t} — {money(p)}" for i,t,p in rows]) or "محصولی ثبت نشده.")

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID or not context.args:
        return
    uid = int(context.args[0])
    with db() as con:
        row = con.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
    await update.message.reply_text(money(row[0]) if row else "کاربر یافت نشد.")

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing")
    app = Application.builder().token(TOKEN).build()
    conv = ConversationHandler(
        entry_points=[CommandHandler("addproduct", addproduct)],
        states={
            TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_title)],
            DESCRIPTION: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_desc)],
            PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_price)],
            FILE: [MessageHandler(filters.Document.ALL | filters.AUDIO | filters.VIDEO, get_file)],
        },
        fallbacks=[CommandHandler("cancel", cancel)]
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)
    app.add_handler(CommandHandler("productsadmin", productsadmin))
    app.add_handler(CommandHandler("balance", balance))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern=r"^(approve|reject):"))
    app.add_handler(CallbackQueryHandler(buy, pattern=r"^buy:"))
    app.add_handler(CallbackQueryHandler(menu))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.ALL, receipt))
    app.run_polling()

if __name__ == "__main__":
    main()
