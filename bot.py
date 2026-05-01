import os
import random
import sqlite3
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# Configuration
BOT_TOKEN = "8718546642:AAHXDL--T6xej5GneKvW_D7m5v6IS7hiljc"

# Admin IDs
ADMIN_IDS = [8089143014]

# Database setup
conn = sqlite3.connect('telegram_bot.db', check_same_thread=False)
cursor = conn.cursor()

# Tables with banned column
cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        telegram_id INTEGER PRIMARY KEY,
        phone_number TEXT,
        is_verified INTEGER DEFAULT 0,
        is_banned INTEGER DEFAULT 0,
        ban_reason TEXT,
        banned_at TEXT,
        otp_code TEXT,
        otp_expiry TEXT,
        reg_date TEXT,
        username TEXT,
        first_name TEXT,
        last_name TEXT,
        attempts_left INTEGER DEFAULT 3
    )
''')
conn.commit()

# Broadcast state tracking
BROADCAST_STATES = {}

# ============== HELPER FUNCTIONS ==============

def get_total_users():
    cursor.execute("SELECT COUNT(*) FROM users")
    return cursor.fetchone()[0]

def get_verified_users_count():
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_verified = 1")
    return cursor.fetchone()[0]

def get_banned_users_count():
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
    return cursor.fetchone()[0]

def generate_otp():
    return f"{random.randint(100000, 999999)}"

# ============== BAN FUNCTIONS ==============

async def ban_user(update: Update, context: ContextTypes.DEFAULT_TYPE, target_id, reason="No reason provided"):
    """Ban a user"""
    # Get user details
    cursor.execute("SELECT first_name, is_banned FROM users WHERE telegram_id = ?", (target_id,))
    result = cursor.fetchone()
    
    if not result:
        return False, "User not found!"
    
    if result[1] == 1:
        return False, "User is already banned!"
    
    # Ban the user
    cursor.execute('''
        UPDATE users 
        SET is_banned = 1, ban_reason = ?, banned_at = ?, is_verified = 0
        WHERE telegram_id = ?
    ''', (reason, datetime.now().isoformat(), target_id))
    conn.commit()
    
    # Send ban notification to user
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"🚫 *You have been BANNED!*\n\n"
                 f"Reason: {reason}\n"
                 f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                 f"Contact admin for more information.\n"
                 f"Use /start to try again if ban is lifted.",
            parse_mode='Markdown'
        )
    except:
        pass
    
    return True, f"User {result[0]} has been banned!"

async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE, target_id):
    """Unban a user"""
    cursor.execute("SELECT first_name, is_banned FROM users WHERE telegram_id = ?", (target_id,))
    result = cursor.fetchone()
    
    if not result:
        return False, "User not found!"
    
    if result[1] == 0:
        return False, "User is not banned!"
    
    # Unban the user
    cursor.execute('''
        UPDATE users 
        SET is_banned = 0, ban_reason = NULL, banned_at = NULL, 
            attempts_left = 3, otp_code = NULL, otp_expiry = NULL
        WHERE telegram_id = ?
    ''', (target_id,))
    conn.commit()
    
    # Send unban notification to user
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"✅ *You have been UNBANNED!*\n\n"
                 f"You can now verify again.\n"
                 f"Please use /start to begin verification.",
            parse_mode='Markdown'
        )
    except:
        pass
    
    return True, f"User {result[0]} has been unbanned!"

async def reset_user_verification(update: Update, context: ContextTypes.DEFAULT_TYPE, target_id):
    """Reset user verification (make them verify again)"""
    cursor.execute("SELECT first_name, is_verified FROM users WHERE telegram_id = ?", (target_id,))
    result = cursor.fetchone()
    
    if not result:
        return False, "User not found!"
    
    # Reset verification
    cursor.execute('''
        UPDATE users 
        SET is_verified = 0, attempts_left = 3, otp_code = NULL, otp_expiry = NULL
        WHERE telegram_id = ?
    ''', (target_id,))
    conn.commit()
    
    # Send reset notification to user
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"🔄 *Verification Reset!*\n\n"
                 f"Your verification has been reset by admin.\n"
                 f"Please use /start to verify again.",
            parse_mode='Markdown'
        )
    except:
        pass
    
    return True, f"Verification reset for {result[0]}! User must verify again."

# ============== BROADCAST FUNCTIONS ==============

async def broadcast_send(update: Update, context: ContextTypes.DEFAULT_TYPE, message_content, media_type='text', media_file=None, caption=None):
    """Send broadcast to all verified users"""
    user_id = update.effective_user.id
    
    cursor.execute("SELECT telegram_id FROM users WHERE is_verified = 1 AND is_banned = 0")
    users = cursor.fetchall()
    
    if not users:
        await update.message.reply_text("❌ No verified users found!")
        return
    
    total_users = len(users)
    success_count = 0
    fail_count = 0
    
    progress_msg = await update.message.reply_text(
        f"📢 *Broadcast Started*\n\nTotal verified users: {total_users}\nSending...",
        parse_mode='Markdown'
    )
    
    for i, (tg_id,) in enumerate(users, 1):
        try:
            if media_type == 'text':
                await context.bot.send_message(chat_id=tg_id, text=message_content, parse_mode='Markdown')
            elif media_type == 'photo':
                await context.bot.send_photo(chat_id=tg_id, photo=media_file, caption=caption, parse_mode='Markdown')
            elif media_type == 'video':
                await context.bot.send_video(chat_id=tg_id, video=media_file, caption=caption, parse_mode='Markdown')
            elif media_type == 'document':
                await context.bot.send_document(chat_id=tg_id, document=media_file, caption=caption, parse_mode='Markdown')
            
            success_count += 1
            
            if i % 10 == 0 or i == total_users:
                await progress_msg.edit_text(
                    f"📢 *Broadcast Progress*\n\nProgress: {i}/{total_users}\n✅ Success: {success_count}\n❌ Failed: {fail_count}",
                    parse_mode='Markdown'
                )
        except Exception as e:
            fail_count += 1
    
    await update.message.reply_text(
        f"✅ *Broadcast Completed!*\n\n📊 Total: {total_users}\n✅ Success: {success_count}\n❌ Failed: {fail_count}",
        parse_mode='Markdown'
    )
    
    if user_id in BROADCAST_STATES:
        del BROADCAST_STATES[user_id]

async def broadcast_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start broadcast process"""
    user_id = update.effective_user.id
    
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access denied!")
        return
    
    BROADCAST_STATES[user_id] = True
    
    await update.message.reply_text(
        "📢 *Broadcast Message*\n\nSend me the message you want to broadcast to ALL verified users.\n\n"
        "• Text message\n• Photo with caption\n• Video with caption\n• Document with caption\n\n"
        "Type /cancel to abort.",
        parse_mode='Markdown'
    )

async def handle_broadcast_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming broadcast message from admin"""
    user_id = update.effective_user.id
    
    if user_id not in BROADCAST_STATES:
        return
    
    if update.message.text and update.message.text.startswith('/cancel'):
        del BROADCAST_STATES[user_id]
        await update.message.reply_text("❌ Broadcast cancelled!")
        return
    
    if update.message.text:
        await broadcast_send(update, context, update.message.text, 'text')
    elif update.message.photo:
        photo_file = update.message.photo[-1].file_id
        caption = update.message.caption or ""
        await broadcast_send(update, context, None, 'photo', photo_file, caption)
    elif update.message.video:
        video_file = update.message.video.file_id
        caption = update.message.caption or ""
        await broadcast_send(update, context, None, 'video', video_file, caption)
    elif update.message.document:
        document_file = update.message.document.file_id
        caption = update.message.caption or ""
        await broadcast_send(update, context, None, 'document', document_file, caption)
    else:
        await update.message.reply_text("❌ Unsupported message type!")

# ============== ADMIN PANEL FUNCTIONS ==============

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ ඔබට මෙම command එක භාවිතා කිරීමේ අවසර නැත!")
        return
    
    cursor.execute("SELECT COUNT(*) FROM users")
    total = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_verified = 1")
    verified = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
    banned = cursor.fetchone()[0]
    
    keyboard = [
        [InlineKeyboardButton("📊 Total Users", callback_data='admin_total')],
        [InlineKeyboardButton("✅ Verified Users", callback_data='admin_verified')],
        [InlineKeyboardButton("🚫 Banned Users", callback_data='admin_banned')],
        [InlineKeyboardButton("📋 All Users", callback_data='admin_list')],
        [InlineKeyboardButton("📢 Broadcast", callback_data='admin_broadcast')],
        [InlineKeyboardButton("📤 Export Data", callback_data='admin_export')]
    ]
    
    await update.message.reply_text(
        f"👑 *Admin Panel*\n\n"
        f"📊 Total: {total}\n"
        f"✅ Verified: {verified}\n"
        f"🚫 Banned: {banned}\n"
        f"❌ Unverified: {total - verified - banned}",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def admin_panel_callback(query, context):
    total = get_total_users()
    verified = get_verified_users_count()
    banned = get_banned_users_count()
    
    keyboard = [
        [InlineKeyboardButton("📊 Total Users", callback_data='admin_total')],
        [InlineKeyboardButton("✅ Verified Users", callback_data='admin_verified')],
        [InlineKeyboardButton("🚫 Banned Users", callback_data='admin_banned')],
        [InlineKeyboardButton("📋 All Users", callback_data='admin_list')],
        [InlineKeyboardButton("📢 Broadcast", callback_data='admin_broadcast')],
        [InlineKeyboardButton("📤 Export Data", callback_data='admin_export')]
    ]
    
    await query.edit_message_text(
        f"👑 *Admin Panel*\n\n📊 Total: {total}\n✅ Verified: {verified}\n🚫 Banned: {banned}",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def list_users_callback(query, context):
    page = context.user_data.get('admin_page', 0)
    users_per_page = 10
    
    cursor.execute("SELECT telegram_id, first_name, phone_number, is_verified, is_banned, reg_date FROM users ORDER BY reg_date DESC")
    users = cursor.fetchall()
    
    if not users:
        await query.edit_message_text("No users found.")
        return
    
    total_pages = (len(users) + users_per_page - 1) // users_per_page
    start_idx = page * users_per_page
    end_idx = min(start_idx + users_per_page, len(users))
    
    msg = f"📋 *User List* (Page {page + 1}/{total_pages})\n\n"
    for u in users[start_idx:end_idx]:
        tg_id, name, phone, verified, banned, reg_date = u
        if banned:
            status = "🚫 BANNED"
        elif verified:
            status = "✅ VERIFIED"
        else:
            status = "❌ PENDING"
        msg += f"{status}\n• {name or 'User'} - {phone}\n🆔 `{tg_id}`\n\n"
    
    keyboard = []
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("◀️ Prev", callback_data='admin_prev_page'))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton("Next ▶️", callback_data='admin_next_page'))
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    keyboard.append([InlineKeyboardButton("🔙 Back", callback_data='admin_back')])
    
    await query.edit_message_text(msg, parse_mode='Markdown', reply_markup=InlineKeyboardMarkup(keyboard))

async def export_users_callback(query, context):
    cursor.execute("SELECT telegram_id, phone_number, is_verified, is_banned, reg_date, first_name FROM users")
    users = cursor.fetchall()
    
    import csv, io
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Telegram ID', 'Phone', 'Verified', 'Banned', 'Date', 'Name'])
    
    for u in users:
        writer.writerow([u[0], u[1], 'Yes' if u[2] else 'No', 'Yes' if u[3] else 'No', u[4], u[5] or ''])
    
    output.seek(0)
    await query.message.reply_document(
        document=output.getvalue().encode('utf-8'),
        filename=f'users_{datetime.now().strftime("%Y%m%d")}.csv'
    )

# ============== USER DETAILS WITH BAN OPTIONS ==============

async def user_details_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Get user details (admin command)"""
    user_id = update.effective_user.id
    
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access denied!")
        return
    
    try:
        parts = update.message.text.split()
        if len(parts) != 2:
            await update.message.reply_text("Usage: `/user 123456789`", parse_mode='Markdown')
            return
        target_id = int(parts[1])
    except:
        await update.message.reply_text("❌ Invalid Telegram ID!")
        return
    
    cursor.execute('''
        SELECT telegram_id, phone_number, is_verified, is_banned, ban_reason, reg_date, 
               username, first_name, last_name
        FROM users WHERE telegram_id = ?
    ''', (target_id,))
    result = cursor.fetchone()
    
    if not result:
        await update.message.reply_text(f"❌ User `{target_id}` not found.", parse_mode='Markdown')
        return
    
    tg_id, phone, verified, banned, ban_reason, reg_date, username, first_name, last_name = result
    
    if banned:
        status = "🚫 BANNED"
        extra = f"• Ban Reason: {ban_reason}\n"
    elif verified:
        status = "✅ VERIFIED"
        extra = ""
    else:
        status = "❌ PENDING"
        extra = ""
    
    message = f"""
👤 *User Details*

📝 *Information:*
• Name: {first_name or 'N/A'} {last_name or ''}
• Username: @{username if username else 'None'}
• Telegram ID: `{tg_id}`

📞 *Contact:*
• Phone: `{phone if phone else 'Not provided'}`

🔐 *Status:*
• Status: {status}
{extra}• Registered: {reg_date[:19] if reg_date else 'Unknown'}

📊 *Account Status:* {'Banned - Cannot use bot' if banned else 'Active'}
"""
    
    keyboard = []
    if banned:
        keyboard.append([InlineKeyboardButton("✅ Unban User", callback_data=f'unban_{tg_id}')])
    else:
        keyboard.append([InlineKeyboardButton("🚫 Ban User", callback_data=f'ban_{tg_id}')])
        if verified:
            keyboard.append([InlineKeyboardButton("🔄 Reset Verification", callback_data=f'reset_{tg_id}')])
    keyboard.append([InlineKeyboardButton("🔙 Back to Admin", callback_data='admin_back')])
    
    await update.message.reply_text(message, parse_mode='Markdown', reply_markup=InlineKeyboardMarkup(keyboard))

# ============== CALLBACK HANDLER ==============

async def admin_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    
    if user_id not in ADMIN_IDS:
        await query.answer("Access denied!", show_alert=True)
        return
    
    await query.answer()
    
    # Ban user callback
    if query.data.startswith('ban_'):
        target_id = int(query.data.split('_')[1])
        
        # Ask for reason
        context.user_data['ban_target'] = target_id
        await query.edit_message_text(
            f"🚫 *Ban User*\n\n"
            f"Send the reason for banning this user.\n"
            f"Type /cancel to abort.",
            parse_mode='Markdown'
        )
        return
    
    # Unban user callback
    elif query.data.startswith('unban_'):
        target_id = int(query.data.split('_')[1])
        success, msg = await unban_user(update, context, target_id)
        await query.edit_message_text(f"{'✅' if success else '❌'} {msg}", parse_mode='Markdown')
        return
    
    # Reset verification callback
    elif query.data.startswith('reset_'):
        target_id = int(query.data.split('_')[1])
        success, msg = await reset_user_verification(update, context, target_id)
        await query.edit_message_text(f"{'✅' if success else '❌'} {msg}", parse_mode='Markdown')
        return
    
    # Total users
    elif query.data == 'admin_total':
        cursor.execute("SELECT first_name, phone_number, is_verified, is_banned FROM users")
        users = cursor.fetchall()
        msg = f"📊 *All Users ({len(users)}):*\n\n"
        for u in users[:20]:
            status = "🚫" if u[3] else ("✅" if u[2] else "❌")
            msg += f"{status} {u[0] or 'User'} - {u[1]}\n"
        await query.edit_message_text(msg, parse_mode='Markdown')
    
    # Verified users
    elif query.data == 'admin_verified':
        cursor.execute("SELECT first_name, phone_number FROM users WHERE is_verified = 1 AND is_banned = 0")
        users = cursor.fetchall()
        msg = f"✅ *Verified Users ({len(users)}):*\n\n"
        for u in users[:20]:
            msg += f"• {u[0] or 'User'} - {u[1]}\n"
        await query.edit_message_text(msg, parse_mode='Markdown')
    
    # Banned users
    elif query.data == 'admin_banned':
        cursor.execute("SELECT first_name, phone_number, ban_reason FROM users WHERE is_banned = 1")
        users = cursor.fetchall()
        msg = f"🚫 *Banned Users ({len(users)}):*\n\n"
        for u in users[:20]:
            msg += f"• {u[0] or 'User'} - {u[1]}\n  Reason: {u[2]}\n\n"
        await query.edit_message_text(msg, parse_mode='Markdown')
    
    # Broadcast
    elif query.data == 'admin_broadcast':
        cursor.execute("SELECT COUNT(*) FROM users WHERE is_verified = 1 AND is_banned = 0")
        count = cursor.fetchone()[0]
        
        if count == 0:
            await query.edit_message_text("❌ No verified users to broadcast!")
            return
        
        keyboard = [
            [InlineKeyboardButton("✅ Yes, Send", callback_data='broadcast_confirm')],
            [InlineKeyboardButton("❌ Cancel", callback_data='broadcast_cancel')]
        ]
        await query.edit_message_text(
            f"📢 *Broadcast to {count} verified users*\n\nDo you want to continue?",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    elif query.data == 'broadcast_confirm':
        BROADCAST_STATES[user_id] = True
        await query.edit_message_text(
            "📢 *Send your broadcast message*\n\n"
            "Send text, photo, video or document.\nType /cancel to abort.",
            parse_mode='Markdown'
        )
    
    elif query.data == 'broadcast_cancel':
        await query.edit_message_text("❌ Broadcast cancelled!")
    
    elif query.data == 'admin_list':
        context.user_data['admin_page'] = 0
        await list_users_callback(query, context)
    
    elif query.data == 'admin_export':
        await export_users_callback(query, context)
    
    elif query.data == 'admin_back':
        await admin_panel_callback(query, context)
    
    elif query.data == 'admin_next_page':
        context.user_data['admin_page'] = context.user_data.get('admin_page', 0) + 1
        await list_users_callback(query, context)
    
    elif query.data == 'admin_prev_page':
        context.user_data['admin_page'] = max(0, context.user_data.get('admin_page', 0) - 1)
        await list_users_callback(query, context)

# ============== TEXT HANDLER FOR BAN REASON ==============

async def handle_ban_reason(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle ban reason from admin"""
    user_id = update.effective_user.id
    
    if user_id not in ADMIN_IDS:
        return
    
    if 'ban_target' not in context.user_data:
        return
    
    if update.message.text and update.message.text.startswith('/cancel'):
        del context.user_data['ban_target']
        await update.message.reply_text("❌ Ban cancelled!")
        return
    
    target_id = context.user_data['ban_target']
    reason = update.message.text
    
    success, msg = await ban_user(update, context, target_id, reason)
    await update.message.reply_text(f"{'✅' if success else '❌'} {msg}", parse_mode='Markdown')
    del context.user_data['ban_target']

# ============== USER FUNCTIONS ==============

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user = update.effective_user
    
    # Check if user is banned
    cursor.execute("SELECT is_banned, ban_reason FROM users WHERE telegram_id = ?", (user_id,))
    banned_check = cursor.fetchone()
    
    if banned_check and banned_check[0] == 1:
        await update.message.reply_text(
            f"🚫 *You are BANNED from using this bot!*\n\n"
            f"Reason: {banned_check[1]}\n\n"
            f"Contact admin for more information.",
            parse_mode='Markdown'
        )
        return
    
    # Save or update user info
    cursor.execute('''
        INSERT OR IGNORE INTO users (telegram_id, username, first_name, last_name, reg_date)
        VALUES (?, ?, ?, ?, ?)
    ''', (user_id, user.username, user.first_name, user.last_name, datetime.now().isoformat()))
    conn.commit()
    
    cursor.execute("SELECT is_verified FROM users WHERE telegram_id = ?", (user_id,))
    result = cursor.fetchone()
    
    if result and result[0] == 1:
        await update.message.reply_text("✅ ඔබ දැනටමත් verify වී ඇත!")
        return
    
    contact_button = KeyboardButton("📱 Share My Contact", request_contact=True)
    keyboard = [[contact_button]]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    
    await update.message.reply_text(
        "🌟 *Welcome to Verification Bot* 🌟\n\nකරුණාකර පහත බොත්තම ඔබා ඔබගේ දුරකථන අංකය share කරන්න.",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def contact_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    # Check if banned
    cursor.execute("SELECT is_banned FROM users WHERE telegram_id = ?", (user_id,))
    banned = cursor.fetchone()
    if banned and banned[0] == 1:
        await update.message.reply_text("🚫 You are banned! Cannot verify.")
        return
    
    contact = update.message.contact
    
    if not contact:
        await update.message.reply_text("❌ කරුණාකර 'Share My Contact' button එක භාවිතා කරන්න.")
        return
    
    phone_number = contact.phone_number
    if not phone_number.startswith('+'):
        phone_number = '+' + phone_number
    
    otp = generate_otp()
    expiry_time = (datetime.now() + timedelta(minutes=5)).isoformat()
    
    cursor.execute('''
        UPDATE users 
        SET phone_number = ?, otp_code = ?, otp_expiry = ?, attempts_left = 3
        WHERE telegram_id = ?
    ''', (phone_number, otp, expiry_time, user_id))
    conn.commit()
    
    remove_keyboard = ReplyKeyboardMarkup([[]], resize_keyboard=True)
    
    await update.message.reply_text(
        f"🔐 *Verification Code Sent!*\n\n📞 Phone: `{phone_number}`\n🔑 OTP: `{otp}`\n\n⚠️ Valid for 5 minutes\n✅ `/verify {otp}`",
        parse_mode='Markdown',
        reply_markup=remove_keyboard
    )

async def verify_otp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    # Check if banned
    cursor.execute("SELECT is_banned FROM users WHERE telegram_id = ?", (user_id,))
    banned = cursor.fetchone()
    if banned and banned[0] == 1:
        await update.message.reply_text("🚫 You are banned! Cannot verify.")
        return
    
    try:
        parts = update.message.text.split()
        if len(parts) != 2:
            await update.message.reply_text("❌ Use: `/verify 123456`", parse_mode='Markdown')
            return
        entered_otp = parts[1].strip()
    except:
        await update.message.reply_text("❌ Invalid format!", parse_mode='Markdown')
        return
    
    cursor.execute('SELECT otp_code, otp_expiry, attempts_left, is_verified FROM users WHERE telegram_id = ?', (user_id,))
    result = cursor.fetchone()
    
    if not result or result[3] == 1:
        await update.message.reply_text("❌ Already verified or not registered!")
        return
    
    otp_code, otp_expiry, attempts_left, _ = result
    
    if attempts_left <= 0:
        await update.message.reply_text("❌ Too many attempts! Please /start")
        return
    
    if datetime.now() > datetime.fromisoformat(otp_expiry):
        await update.message.reply_text("❌ OTP expired! Please /start")
        return
    
    if entered_otp == otp_code:
        cursor.execute('UPDATE users SET is_verified = 1 WHERE telegram_id = ?', (user_id,))
        conn.commit()
        await update.message.reply_text("✅ *Verification Successful!* ✅", parse_mode='Markdown')
        
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(admin_id, f"🎉 New user verified!\nUser: {update.effective_user.first_name}\nID: `{user_id}`", parse_mode='Markdown')
            except:
                pass
    else:
        attempts_left -= 1
        cursor.execute('UPDATE users SET attempts_left = ? WHERE telegram_id = ?', (attempts_left, user_id))
        conn.commit()
        await update.message.reply_text(f"❌ Invalid OTP! {attempts_left} attempts remaining.")

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    cursor.execute('SELECT phone_number, is_verified, is_banned, ban_reason FROM users WHERE telegram_id = ?', (user_id,))
    result = cursor.fetchone()
    
    if not result:
        await update.message.reply_text("❌ Not registered! Use /start")
        return
    
    phone, verified, banned, ban_reason = result
    
    if banned:
        status = "🚫 BANNED"
        extra = f"\nReason: {ban_reason}"
    elif verified:
        status = "✅ Verified"
        extra = ""
    else:
        status = "❌ Not Verified"
        extra = ""
    
    await update.message.reply_text(
        f"👤 *Your Profile*\n\n📞 Phone: `{phone if phone else 'Not provided'}`\n✅ Status: {status}{extra}",
        parse_mode='Markdown'
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Help Guide*\n\n"
        "*User Commands:*\n"
        "/start - Start verification\n"
        "/verify [code] - Verify OTP\n"
        "/profile - View profile\n"
        "/help - Show help\n\n"
        "*Admin Commands:*\n"
        "/admin - Admin panel\n"
        "/user [id] - User details (ban/unban/reset)\n"
        "/broadcast - Broadcast to users\n\n"
        "*Admin Features:*\n"
        "• Ban/Unban users\n"
        "• Reset verification\n"
        "• Broadcast messages\n"
        "• Export user data",
        parse_mode='Markdown'
    )

# ============== MAIN ==============

def main():
    application = Application.builder().token(BOT_TOKEN).build()
    
    # User commands
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("verify", verify_otp))
    application.add_handler(CommandHandler("profile", profile))
    application.add_handler(CommandHandler("help", help_command))
    
    # Admin commands
    application.add_handler(CommandHandler("admin", admin_panel))
    application.add_handler(CommandHandler("user", user_details_command))
    application.add_handler(CommandHandler("broadcast", broadcast_start))
    
    # Handlers
    application.add_handler(MessageHandler(filters.CONTACT, contact_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_ban_reason))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_broadcast_message))
    application.add_handler(MessageHandler(filters.PHOTO, handle_broadcast_message))
    application.add_handler(MessageHandler(filters.VIDEO, handle_broadcast_message))
    application.add_handler(MessageHandler(filters.ATTACHMENT, handle_broadcast_message))
    
    application.add_handler(CallbackQueryHandler(admin_callback_handler))
    
    print("✅ Bot started with Ban/Unban System!")
    application.run_polling()

if __name__ == '__main__':
    main()