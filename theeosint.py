import logging
import re
import requests
import pytz
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# --- Config ---
BOT_TOKEN = "8225988981:AAGoBHpJHjeTRXIUWsTdw8w0jLHQ-K4V2Hs"   # <- apna token daalna
OWNER_ID = 6503195177          # <- apna Telegram user ID daalna

PHONE_OSINT_API_URL   = "http://meowmeow.rf.gd/uu.php?num="
AADHAAR_API_URL       = "http://meowmeow.rf.gd/addhar.php/info?aadhar="
VEHICLE_API_URL       = "https://api-vehicle-osint.vercel.app/?rc="

# --- Data Stores ---
user_credits = {}
referred_users = set()

# --- Logging ---
logging.basicConfig(level=logging.INFO)

# --- Detectors ---
def is_aadhaar_number(query):
    return bool(re.match(r"^\d{12}$", query))

def is_vehicle_number(query):
    return bool(re.match(r"^[A-Z]{2}\d{1,2}[A-Z]{1,2}\d{4}$", query.upper().replace(" ", "")))

def is_phone_number(query):
    return bool(re.match(r"^(?:\+91|91)?\d{10}$", query))

# --- API Fetcher ---
async def fetch_api(url):
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200 and r.text.strip():
            try:
                return r.json()
            except:
                return r.text
    except Exception as e:
        logging.error(f"API fetch error: {e}")
    return None

# --- Formatters ---
def format_vehicle_info(info: dict) -> str:
    result = "🚗 <b>Vehicle Details:</b>\n"
    result += "══════════════════════\n"
    mapping = {
        "rc_number": "🆔 RC Number",
        "owner_name": "👤 Owner Name",
        "father_name": "👨‍👦 Father's Name",
        "owner_serial_no": "🔢 Owner Serial No",
        "model_name": "🚘 Model Name",
        "vehicle_class": "📂 Vehicle Class",
        "fuel_type": "⛽ Fuel Type",
        "registration_date": "📅 Registration Date",
        "rto": "🏢 RTO",
        "address": "🏠 Address",
        "city": "🌆 City",
        "phone": "📞 Phone",
        "owner_cd": "🆔 Owner Code"
    }
    if isinstance(info, dict):
        for key, label in mapping.items():
            if key in info and info[key]:
                result += f"{label}: <code>{info[key]}</code>\n"
    return result

def format_generic_info(info) -> str:
    result = "📋 <b>OSINT Results:</b>\n"
    result += "══════════════════════\n"
    if isinstance(info, dict):
        for k, v in info.items():
            if v:
                result += f"🔹 {k.title()}: <code>{v}</code>\n"
    elif isinstance(info, list):
        for i, item in enumerate(info, 1):
            result += f"\n#️⃣ Record {i}\n"
            for k, v in item.items():
                if v:
                    result += f"🔹 {k.title()}: <code>{v}</code>\n"
    else:
        result += str(info)
    return result

# --- Keyboards ---
main_keyboard = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("🔍 Search", callback_data="search"),
        InlineKeyboardButton("💰 Balance", callback_data="balance")
    ],
    [
        InlineKeyboardButton("💎 Referral", callback_data="referral")
    ],
    [
        InlineKeyboardButton("🔐 Contact Admin", url="https://t.me/YourUsername")
    ]
])

# --- Handlers ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in user_credits:
        user_credits[uid] = 5
    await update.message.reply_text(
        "🕵️ Welcome! Send me:\n"
        "📞 Phone (10 digits)\n"
        "🆔 Aadhaar (12 digits)\n"
        "🚗 Vehicle RC (e.g. UP32AB1234)",
        reply_markup=main_keyboard
    )

async def handle_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id

    if query.data == "search":
        await query.message.reply_text("📨 Send Phone / Aadhaar / Vehicle RC to search.")
    elif query.data == "balance":
        coins = user_credits.get(uid, 0)
        await query.message.reply_text(f"💰 Your balance: {coins} coins")
    elif query.data == "referral":
        bot_info = await context.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{uid}"
        await query.message.reply_text(
            f"💎 Invite friends & earn coins!\n🔗 {ref_link}"
        )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    query = update.message.text.strip()

    if uid not in user_credits:
        user_credits[uid] = 5
    if user_credits[uid] < 5:
        await update.message.reply_text("❌ Not enough credits. Contact admin.")
        return

    searching_msg = await update.message.reply_text("🔍 Searching...")

    response = None
    formatted = None

    # Aadhaar
    if is_aadhaar_number(query):
        response = await fetch_api(AADHAAR_API_URL + query)
        if response:
            formatted = format_generic_info(response)

    # Vehicle
    elif is_vehicle_number(query):
        response = await fetch_api(VEHICLE_API_URL + query)
        if response:
            formatted = format_vehicle_info(response)

    # Phone
    elif is_phone_number(query):
        response = await fetch_api(PHONE_OSINT_API_URL + query)
        if response:
            formatted = format_generic_info(response)

    else:
        await searching_msg.edit_text("❌ Invalid input. Only Phone, Aadhaar, Vehicle RC supported.")
        return

    if response and formatted:
        user_credits[uid] -= 5
        await searching_msg.edit_text(f"{formatted}\n\n💰 Coins Left: {user_credits[uid]}", parse_mode="HTML")
    else:
        await searching_msg.edit_text("❌ No data found.")

async def addcoin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("❌ Unauthorized")
        return
    args = context.args
    if len(args) != 2:
        await update.message.reply_text("Usage: /addcoin <user_id> <amount>")
        return
    try:
        user_id = int(args[0])
        amount = int(args[1])
        user_credits[user_id] = user_credits.get(user_id, 0) + amount
        await update.message.reply_text(f"✅ Added {amount} coins to user {user_id}.")
        try:
            await context.bot.send_message(user_id, f"💰 You've received {amount} coins. Balance: {user_credits[user_id]}")
        except:
            pass
    except:
        await update.message.reply_text("⚠️ Invalid input")

# --- Main ---
if __name__ == "__main__":
    print("✅ Bot starting...")
    scheduler = AsyncIOScheduler(timezone=pytz.UTC)
    app = Application.builder().token(BOT_TOKEN).build()
    app.job_queue.scheduler = scheduler

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addcoin", addcoin))
    app.add_handler(CallbackQueryHandler(handle_buttons))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    try:
        app.run_polling(drop_pending_updates=True)
    except Exception as e:
        print(f"❌ Error: {e}")
