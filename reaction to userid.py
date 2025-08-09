import sqlite3
from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery

# ===== CONFIG =====
API_ID = 
API_HASH = ''
# API_ID = 
# API_HASH = " uuahahaba"
BOT_TOKEN = "https://t.me/+rPHrCFN3Wog0M2Nl"
CHANNEL_ID = -1002284900728
OWNER_ID = 5713819220

HATER_EMOJIS = ["💩", "👎", "🤮", "🗑️", "❌", "😡", "🤬"]
POSITIVE_EMOJIS = ["❤️", "👍", "🔥", "🎉", "🌟", "👏", "🙌"]

# ===== DATABASE =====
conn = sqlite3.connect('haters.db', check_same_thread=False)
c = conn.cursor()

c.execute('''CREATE TABLE IF NOT EXISTS haters
             (user_id INTEGER PRIMARY KEY,
              username TEXT,
              first_name TEXT,
              last_name TEXT,
              reactions INTEGER DEFAULT 1,
              is_banned INTEGER DEFAULT 0)''')

c.execute('''CREATE TABLE IF NOT EXISTS messages
             (message_id INTEGER,
              chat_id INTEGER,
              text TEXT,
              date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
              PRIMARY KEY (message_id, chat_id))''')

c.execute('''CREATE TABLE IF NOT EXISTS reactions
             (id INTEGER PRIMARY KEY AUTOINCREMENT,
              message_id INTEGER,
              chat_id INTEGER,
              user_id INTEGER,
              emoji TEXT,
              timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
              FOREIGN KEY(message_id, chat_id) REFERENCES messages(message_id, chat_id),
              FOREIGN KEY(user_id) REFERENCES haters(user_id))''')

conn.commit()

# ===== BOT SETUP =====
app = Client(
    "hater_capture_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

# ===== UTILS =====
async def save_user(user):
    c.execute('''INSERT OR IGNORE INTO haters
                 (user_id, username, first_name, last_name)
                 VALUES (?, ?, ?, ?)''',
              (user.id, user.username, user.first_name, user.last_name))
    c.execute('''UPDATE haters SET reactions = reactions + 1
                 WHERE user_id = ?''', (user.id,))
    conn.commit()

async def ban_user(user_id):
    c.execute('''UPDATE haters SET is_banned = 1
                 WHERE user_id = ?''', (user_id,))
    conn.commit()

def create_buttons():
    buttons = []
    buttons.append([InlineKeyboardButton(emoji, callback_data=f"react_{emoji}")
                   for emoji in HATER_EMOJIS[:4]])
    buttons.append([InlineKeyboardButton(emoji, callback_data=f"react_{emoji}")
                   for emoji in POSITIVE_EMOJIS[:4]])
    return InlineKeyboardMarkup(buttons)

# ===== MESSAGE HANDLER =====
@app.on_message(filters.chat(CHANNEL_ID) & ~filters.service)
async def auto_add_reactions(client: Client, message: Message):
    try:
        c.execute('''INSERT OR IGNORE INTO messages
                     (message_id, chat_id, text)
                     VALUES (?, ?, ?)''',
                  (message.id, message.chat.id, message.text or ""))
        conn.commit()

        if not message.reply_markup:
            await message.edit_reply_markup(reply_markup=create_buttons())
    except Exception as e:
        print(f"Error adding buttons: {e}")

# ===== REACTION HANDLER =====
@app.on_callback_query(filters.regex(r"^react_"))
async def handle_reaction(client: Client, callback: CallbackQuery):
    emoji = callback.data.split("_", 1)[1]
    user = callback.from_user
    msg = callback.message

    try:
        await save_user(user)

        # Check if user is banned
        c.execute('''SELECT is_banned FROM haters WHERE user_id = ?''', (user.id,))
        row = c.fetchone()
        if row is not None and row[0] == 1:
            await callback.answer("🚫 You're banned from reacting", show_alert=True)
            return

        # Save reaction
        c.execute('''INSERT INTO reactions
                     (message_id, chat_id, user_id, emoji)
                     VALUES (?, ?, ?, ?)''',
                  (msg.id, msg.chat.id, user.id, emoji))
        conn.commit()

        # Hater detection
        if emoji in HATER_EMOJIS:
            alert_msg = (
                f"🚨 HATER ALERT 🚨\n\n"
                f"User: {user.mention}\n"
                f"ID: `{user.id}`\n"
                f"Reaction: {emoji}\n"
                f"Message: {msg.link if msg.chat.type == 'supergroup' else '🔗 N/A'}"
            )

            await client.send_message(
                chat_id=OWNER_ID,
                text=alert_msg,
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("⚠️ Ban User", callback_data=f"ban_{user.id}")
                ]])
            )

        await callback.answer(f"You reacted with {emoji}")

    except Exception as e:
        print(f"Reaction error: {e}")
        await callback.answer("❌ Error processing reaction")

# ===== BAN HANDLER =====
@app.on_callback_query(filters.regex(r"^ban_"))
async def ban_handler(client: Client, callback: CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        await callback.answer("❌ Only owner can ban users", show_alert=True)
        return

    user_id = int(callback.data.split("_")[1])
    await ban_user(user_id)

    await callback.message.edit_text(
        f"✅ User {user_id} has been banned from reacting",
        reply_markup=None
    )
    await callback.answer("User banned")

# ===== ADMIN COMMANDS =====
@app.on_message(filters.command("haters") & filters.user(OWNER_ID))
async def show_haters(client: Client, message: Message):
    c.execute('''SELECT user_id, username, first_name, reactions
                 FROM haters
                 WHERE reactions > 0
                 ORDER BY reactions DESC LIMIT 100''')
    haters = c.fetchall()

    if not haters:
        await message.reply("No haters detected yet!")
        return

    report = "🔥 TOP 100 HATERS 🔥\n\n"
    for idx, (uid, uname, fname, count) in enumerate(haters, 1):
        report += f"{idx}. {fname or uname or uid} - {count} reactions\nID: `{uid}`\n\n"

    for i in range(0, len(report), 4096):
        await message.reply(
            report[i:i+4096],
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📤 Export Data", callback_data="export_haters")]]) if i+4096 >= len(report) else None
        )

@app.on_callback_query(filters.regex(r"^export_"))
async def export_data(client: Client, callback: CallbackQuery):
    c.execute('''SELECT * FROM haters ORDER BY reactions DESC''')
    haters = c.fetchall()

    if not haters:
        await callback.answer("No data to export", show_alert=True)
        return

    csv_content = "User ID,Username,First Name,Last Name,Reactions,Is Banned\n"
    for h in haters:
        csv_content += f"{h[0]},{h[1] or ''},{h[2] or ''},{h[3] or ''},{h[4]},{'Yes' if h[5] else 'No'}\n"

    await callback.message.reply_document(
        document=("haters_list.csv", csv_content),
        caption="📊 Full hater list export"
    )
    await callback.answer()

# ===== START BOT =====
print("""
███████╗██╗░░██╗███████╗██████╗░███████╗██████╗░
██╔════╝╚██╗██╔╝██╔════╝██╔══██╗██╔════╝██╔══██╗
█████╗░░░╚███╔╝░█████╗░░██████╔╝█████╗░░██████╔╝
██╔══╝░░░██╔██╗░██╔══╝░░██╔══██╗██╔══╝░░██╔══██╗
███████╗██╔╝╚██╗███████╗██║░░██║███████╗██║░░██║
╚══════╝╚═╝░░╚═╝╚══════╝╚═╝░░╚═╝╚══════╝╚═╝░░╚═╝
HATER CAPTURE BOT v2.0 | By Dark Don
""")

app.run()