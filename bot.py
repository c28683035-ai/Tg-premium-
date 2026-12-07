# -*- coding: utf-8 -*-
import os
import json
import time
import threading
import io
import uuid
import asyncio
import qrcode
import requests
from flask import Flask
from telegram import Update, MessageEntity, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)
from telegram.error import BadRequest

# ================== CONFIG ==================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
GWX_API_KEY = os.environ.get("GWX_API_KEY", "gwx_wsZ0TD4m-lT7tMItKm4EVcP_8SdYNpTI")
GWX_SERVER_URL = os.environ.get("GWX_SERVER_URL", "https://mdxm85djgi.apps.bot-hosting.cloud").rstrip("/")
PORT = int(os.environ.get("PORT", 10000))
DATA_FILE = "tg_premium_bot.json"

VERIFY_INTERVAL = 5
ORDER_EXPIRY_SECONDS = 15 * 60

# ================== STYLISH FONTS ==================
FONT_MAP = {
    'a': '𝙰', 'b': '𝙱', 'c': '𝙲', 'd': '𝙳', 'e': '𝙴', 'f': '𝙵', 'g': '𝙶', 'h': '𝙷', 'i': '𝙸', 'j': '𝙹',
    'k': '𝙺', 'l': '𝙻', 'm': '𝙼', 'n': '𝙽', 'o': '𝙾', 'p': '𝙿', 'q': '𝚀', 'r': '𝚁', 's': '𝚂', 't': '𝚃',
    'u': '𝚄', 'v': '𝚅', 'w': '𝚆', 'x': '𝚇', 'y': '𝚈', 'z': '𝚉',
    'A': '𝙰', 'B': '𝙱', 'C': '𝙲', 'D': '𝙳', 'E': '𝙴', 'F': '𝙵', 'G': '𝙶', 'H': '𝙷', 'I': '𝙸', 'J': '𝙹',
    'K': '𝙺', 'L': '𝙻', 'M': '𝙼', 'N': '𝙽', 'O': '𝙾', 'P': '𝙿', 'Q': '𝚀', 'R': '𝚁', 'S': '𝚂', 'T': '𝚃',
    'U': '𝚄', 'V': '𝚅', 'W': '𝚆', 'X': '𝚇', 'Y': '𝚈', 'Z': '𝚉'
}

def style(text: str) -> str:
    return "".join(FONT_MAP.get(c, c) for c in text)

def u16len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2

def fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else f"{n:.2f}"

# ================== DATA STORAGE ==================
_lock = threading.Lock()

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE) as f:
            d = json.load(f)
    else:
        d = {}
    d.setdefault("owner_id", None)
    d.setdefault("upi_id", "vanshx9@ybl")
    d.setdefault("holder_name", "TG Premium Nexus")
    d.setdefault("orders", {})
    d.setdefault("stats", {"qr_generated": 0, "successful": 0, "total_amount_received": 0.0})
    d.setdefault("premium_file_id", None)
    d.setdefault("premium_file_text", "Thank you for your purchase! Enjoy your Premium.")
    return d

def save_data(d):
    with _lock:
        with open(DATA_FILE, "w") as f:
            json.dump(d, f)

data = load_data()
pending = {}

def is_owner(uid):
    return data["owner_id"] is not None and uid == data["owner_id"]

# ================== GATEWAY X API ==================
def gwx_create_order(order_id: str, amount: float):
    r = requests.post(
        f"{GWX_SERVER_URL}/api/order",
        json={"order_id": order_id, "amount": amount},
        headers={"X-API-Key": GWX_API_KEY},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()

def gwx_verify_order(order_id: str):
    r = requests.get(
        f"{GWX_SERVER_URL}/api/verify/{order_id}",
        headers={"X-API-Key": GWX_API_KEY},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()

# ================== MESSAGE BUILDER ==================
class Builder:
    def __init__(self):
        self.text = ""
        self.entities = []
        self.offset = 0

    def add(self, piece):
        self.text += piece
        self.offset += u16len(piece)
        return self

    def quote(self, start=0):
        self.entities.append(MessageEntity(
            type=MessageEntity.BLOCKQUOTE, offset=start, length=self.offset - start))
        return self

# ================== SAFE WRAPPERS ==================
async def safe_reply_text(message, text, entities=None, reply_markup=None):
    try:
        return await message.reply_text(text, entities=entities, reply_markup=reply_markup)
    except BadRequest as e:
        return await message.reply_text(text, reply_markup=reply_markup)

async def safe_reply_photo(message, photo, caption, caption_entities=None):
    try:
        return await message.reply_photo(photo=photo, caption=caption, caption_entities=caption_entities)
    except BadRequest as e:
        photo.seek(0)
        return await message.reply_photo(photo=photo, caption=caption)

# ================== START COMMAND ==================
async def start_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    uname = update.effective_user.username or "No Username"
    
    if data["owner_id"] is None:
        data["owner_id"] = uid
        save_data(data)

    b = Builder()
    b.add(style("Welcome To TG Premium Nexus Bot") + "\n\n")
    b.add(f"{style('User ID')} : {uid}\n\n")
    b.add(f"{style('Username')} : @{uname}\n\n")
    b.add(style("This Telegram Bot provides TG Premium at cheap prices without any risk with legal source."))
    b.quote()

    # Blue Colour Button
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(style("Buy TG Premium"), callback_data="buy_premium", style="primary")]
    ])
    await safe_reply_text(update.message, b.text, entities=b.entities, reply_markup=kb)

# ================== BUY PREMIUM MENU ==================
async def buy_premium_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    b = Builder()
    b.add(style("Choose Your Plan") + "\n\n")
    b.add(style("1 Month Telegram Premium @ 140rs") + "\n\n")
    b.add(style("3 Months Telegram Premium @ 340rs"))
    b.quote()

    # Blue Buttons
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(style("Buy 1 Month - 140rs"), callback_data="plan_140", style="primary")],
        [InlineKeyboardButton(style("Buy 3 Months - 340rs"), callback_data="plan_340", style="primary")]
    ])
    await q.edit_message_text(b.text, entities=b.entities, reply_markup=kb)

# ================== PLAN SELECTED -> GENERATE QR ==================
async def plan_selected_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id
    chat_id = q.message.chat_id
    await q.answer()

    plan_amount = float(q.data.split("_")[1])
    order_id = "ORD" + uuid.uuid4().hex[:10].upper()

    try:
        gwx_resp = gwx_create_order(order_id, plan_amount)
    except Exception as e:
        await safe_reply_text(q.message, style("Could not create order. Try again."))
        return

    order_id = gwx_resp.get("order_id", order_id)
    final_amount = gwx_resp.get("amount", plan_amount)

    link = f"upi://pay?pa={data['upi_id']}&pn={(data['holder_name'] or 'Merchant').replace(' ', '%20')}&cu=INR&am={final_amount:.2f}"
    img = qrcode.make(link)
    bio = io.BytesIO()
    img.save(bio, "PNG")
    bio.seek(0)

    caption_lines = [
        style("Scan & Pay") + "\n",
        f"{style('Amount')} : \u20b9{style(fmt(final_amount))}\n",
        f"{style('UPI ID')} : {data['upi_id']}\n",
        f"{style('Holder Name')} : {data['holder_name']}\n\n",
        style("Payment will verify automatically.") + "\n",
        style("Waiting for payment..."),
    ]
    caption_text = "\n".join(caption_lines)
    caption_entities = [MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=0, length=u16len(caption_text))]

    msg = await safe_reply_photo(q.message, bio, caption_text, caption_entities)

    data["orders"][order_id] = {
        "amount": final_amount, "status": "pending",
        "chat_id": chat_id, "message_id": msg.message_id,
        "user_id": uid, "created": time.time(),
        "session_collected": False
    }
    data["stats"]["qr_generated"] += 1
    save_data(data)

    loop = asyncio.get_running_loop()
    threading.Thread(target=watch_order, args=(order_id, ctx.application, loop), daemon=True).start()

# ================== BACKGROUND PAYMENT WATCHER ==================
def watch_order(order_id, application, loop):
    started = time.time()
    while time.time() - started < ORDER_EXPIRY_SECONDS:
        time.sleep(VERIFY_INTERVAL)
        order = data["orders"].get(order_id)
        if not order or order["status"] != "pending":
            return
        try:
            result = gwx_verify_order(order_id)
        except Exception as e:
            continue

        if result.get("status") in ("paid", "completed", "success"):
            order["status"] = "paid"
            data["stats"]["successful"] += 1
            data["stats"]["total_amount_received"] += order["amount"]
            save_data(data)

            utr = result.get("utr") or "-"

            async def finish():
                try:
                    await application.bot.delete_message(chat_id=order["chat_id"], message_id=order["message_id"])
                except: pass
                
                b = Builder()
                b.add(style("Payment Received") + "\n\n")
                b.add(f"{style('Amount')} : \u20b9{style(fmt(order['amount']))}\n\n")
                b.add(f"{style('UTR')} : {utr}\n\n")
                b.quote()
                
                await application.bot.send_message(chat_id=order["chat_id"], text=b.text, entities=b.entities)

                if data["premium_file_id"]:
                    await application.bot.send_document(
                        chat_id=order["chat_id"], 
                        document=data["premium_file_id"], 
                        caption=data["premium_file_text"]
                    )
                
                # Green Button for Session String
                await application.bot.send_message(
                    chat_id=order["chat_id"], 
                    text=style("Now send me your session string to complete the process."),
                    reply_markup=ReplyKeyboardMarkup([[KeyboardButton("Send Session String", style="success")]], resize_keyboard=True, one_time_keyboard=True)
                )

            try:
                future = asyncio.run_coroutine_threadsafe(finish(), loop)
                future.result(timeout=20)
            except Exception as e:
                pass
            return

# ================== SESSION STRING HANDLER ==================
async def handle_session_string(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text.strip()

    has_paid_order = False
    for oid, order in data["orders"].items():
        if order["user_id"] == uid and order["status"] == "paid" and not order.get("session_collected"):
            has_paid_order = True
            order["session_collected"] = True
            save_data(data)
            break

    if has_paid_order:
        b = Builder()
        b.add(style("New Session String Received") + "\n\n")
        b.add(f"{style('User ID')} : {uid}\n\n")
        b.add(f"{style('Session')} :\n<code>{text}</code>\n\n")
        b.quote()
        
        try:
            await ctx.bot.send_message(chat_id=data["owner_id"], text=b.text, entities=b.entities)
            await update.message.reply_text(style("Session string received. Thank you!"))
        except Exception as e:
            await update.message.reply_text(style("Error sending to owner."))
    else:
        await update.message.reply_text(style("Please buy a premium plan first."))

# ================== OWNER PANEL ==================
async def owner_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_owner(uid):
        await update.message.reply_text(style("Only the owner can access this panel."))
        return

    s = data["stats"]
    b = Builder()
    b.add(style("Owner Panel") + "\n\n")
    b.add(f"{style('QR Generated')} : {s['qr_generated']}\n\n")
    b.add(f"{style('Successful Payments')} : {s['successful']}\n\n")
    b.add(f"{style('Total Amount')} : \u20b9{style(fmt(s['total_amount_received']))}")
    b.quote()

    # Green and Blue Buttons
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(style("Set UPI ID"), callback_data="panel_setupi", style="success"), InlineKeyboardButton(style("Set Premium File"), callback_data="panel_setfile", style="primary")],
        [InlineKeyboardButton(style("Set File Text"), callback_data="panel_settext", style="success")]
    ])
    await safe_reply_text(update.message, b.text, entities=b.entities, reply_markup=kb)

async def panel_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id
    await q.answer()
    if not is_owner(uid): return

    if q.data == "panel_setupi":
        pending[uid] = {"step": "owner_upi"}
        await q.edit_message_text(style("Send the UPI ID to receive payments."))

    elif q.data == "panel_setfile":
        pending[uid] = {"step": "owner_file"}
        await q.edit_message_text(style("Send the file to deliver after payment."))

    elif q.data == "panel_settext":
        pending[uid] = {"step": "owner_text"}
        await q.edit_message_text(style("Send the text to send along with the file."))

# ================== OWNER STATE HANDLERS ==================
async def owner_state_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in pending: return
    step = pending[uid]["step"]
    if step not in ["owner_upi", "owner_file", "owner_text"]: return

    if step == "owner_upi":
        text = update.message.text.strip()
        data["upi_id"] = text
        save_data(data)
        await update.message.reply_text(style("UPI ID saved."))
        del pending[uid]

    elif step == "owner_file":
        if update.message.document:
            data["premium_file_id"] = update.message.document.file_id
            save_data(data)
            await update.message.reply_text(style("Premium file saved."))
            del pending[uid]

    elif step == "owner_text":
        text = update.message.text.strip()
        data["premium_file_text"] = text
        save_data(data)
        await update.message.reply_text(style("File text saved."))
        del pending[uid]

# ================== FLASK WEB SERVER (RENDER) ==================
web = Flask(__name__)

@web.get("/health")
def health(): return {"status": "ok"}

@web.get("/")
def root(): return {"status": "bot running"}

def run_flask():
    web.run(host="0.0.0.0", port=PORT)

# ================== MAIN ==================
if __name__ == "__main__":
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("owner", owner_cmd))
    app.add_handler(CallbackQueryHandler(buy_premium_cb, pattern="^buy_premium$"))
    app.add_handler(CallbackQueryHandler(plan_selected_cb, pattern="^plan_"))
    app.add_handler(CallbackQueryHandler(panel_cb, pattern="^panel_"))
    
    app.add_handler(MessageHandler(filters.Regex("^Send Session String$"), lambda u,c: u.message.reply_text(style("Please paste your session string directly here."))))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_session_string), group=1)
    app.add_handler(MessageHandler(filters.ALL, owner_state_handler), group=0)

    threading.Thread(target=run_flask, daemon=True).start()
    print("Bot started successfully.")
    app.run_polling(drop_pending_updates=True, close_loop=False)
