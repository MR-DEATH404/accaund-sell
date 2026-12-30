import sqlite3
import logging
from io import BytesIO
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# লগিং কনফিগারেশন
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# ==================== কনফিগারেশন ====================
BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"  # এখানে আপনার বট টোকেন বসান
ADMIN_IDS = [123456789]            # এখানে আপনার টেলিগ্রাম User ID বসান (এক বা একাধিক)
DB_FILE = "bot_accounts.db"


# ==================== ডাটাবেস সেটআপ ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # পেন্ডিং অ্যাকাউন্ট টেবিল
    c.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            user_name TEXT,
            username TEXT,
            task_type TEXT,
            account_data TEXT,
            status TEXT DEFAULT 'pending' -- pending, approved, rejected
        )
    """)
    conn.commit()
    conn.close()


# ডেমো ডেটা যুক্ত করার ফাংশন (টেস্ট করার জন্য)
def seed_demo_data():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM accounts")
    if c.fetchone()[0] == 0:
        demo_accounts = [
            (8976034368, "Kamrul", "kamrul122397", "Twitter 2FA+Cook", "user1:pass1:2fa_code_1:cookie_data_1", "pending"),
            (8976034368, "Kamrul", "kamrul122397", "Twitter 2FA+Cook", "user2:pass2:2fa_code_2:cookie_data_2", "pending"),
            (8976034368, "Kamrul", "kamrul122397", "Twitter 2FA+Cook", "user3:pass3:2fa_code_3:cookie_data_3", "pending"),
        ]
        c.executemany("""
            INSERT INTO accounts (user_id, user_name, username, task_type, account_data, status)
            VALUES (?, ?, ?, ?, ?, ?)
        """, demo_accounts)
        conn.commit()
    conn.close()


# ==================== হেল্পার ফাংশন ====================
def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def get_pending_users():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        SELECT user_id, user_name, username, task_type, COUNT(*) as total
        FROM accounts
        WHERE status = 'pending'
        GROUP BY user_id, task_type
    """)
    rows = c.fetchall()
    conn.close()
    return rows


def get_user_pending_accounts(user_id: int, task_type: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        SELECT id, user_name, username, task_type, account_data, status
        FROM accounts
        WHERE user_id = ? AND task_type = ? AND status = 'pending'
        ORDER BY id ASC
    """, (user_id, task_type))
    rows = c.fetchall()
    conn.close()
    return rows


def update_account_status(acc_id: int, new_status: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE accounts SET status = ? WHERE id = ?", (new_status, acc_id))
    conn.commit()
    conn.close()


def update_all_user_accounts(user_id: int, task_type: str, new_status: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        UPDATE accounts
        SET status = ?
        WHERE user_id = ? AND task_type = ? AND status = 'pending'
    """, (new_status, user_id, task_type))
    affected = c.rowcount
    conn.commit()
    conn.close()
    return affected


# ==================== কিবোর্ড ও মেসেজ জেনারেটর ====================
def build_user_panel_text_and_kb(user_id: int, task_type: str):
    accounts = get_user_pending_accounts(user_id, task_type)
    if not accounts:
        return None, None

    user_name = accounts[0][1]
    username = accounts[0][2]
    total = len(accounts)

    text = (
        f"👤 **ইউজার:** {user_name} (@{username})
"
        f"🆔 **User ID:** `{user_id}`
"
        f"📌 **কাজ:** {task_type}
"
        f"⏳ **মোট পেন্ডিং:** {total} টি

"
        f"👇 নিচে থেকে ফাইল ডাউনলোড, একটি করে রিভিউ, মাল্টি-সিলেক্ট অথবা একসাথে অ্যাপ্রুভ/রিজেক্ট করুন:"
    )

    keyboard = [
        [InlineKeyboardButton("📥 Download File (শুধু এই ইউজার)", callback_data=f"dl|{user_id}|{task_type}")],
        [
            InlineKeyboardButton("🔍 একটি করে দেখুন", callback_data=f"rev|{user_id}|{task_type}|0"),
            InlineKeyboardButton("☑️ সিলেক্ট করে রিজেক্ট", callback_data=f"sel|{user_id}|{task_type}|0"),
        ],
        [
            InlineKeyboardButton("✅ Approve ALL", callback_data=f"app_all|{user_id}|{task_type}"),
            InlineKeyboardButton("❌ Reject ALL (Report)", callback_data=f"rej_all|{user_id}|{task_type}"),
        ],
        [InlineKeyboardButton("⬅️ Back", callback_data="admin_pending_list")],
    ]
    return text, InlineKeyboardMarkup(keyboard)


# ==================== কমান্ড হ্যান্ডলার ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if is_admin(user_id):
        keyboard = [[InlineKeyboardButton("📋 পেন্ডিং রিপোর্ট দেখুন", callback_data="admin_pending_list")]]
        await update.message.reply_text(
            "স্বাগতম অ্যাডমিন! নিচের বাটনে ক্লিক করে পেন্ডিং অ্যাকাউন্টগুলো ম্যানেজ করুন।",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    else:
        await update.message.reply_text("স্বাগতম! আপনি একজন সাধারণ ইউজার।")


async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("আপনার এই কমান্ড ব্যবহারের অনুমতি নেই।")
        return

    await show_pending_list(update, context, is_command=True)


async def show_pending_list(update: Update, context: ContextTypes.DEFAULT_TYPE, is_command=False):
    pending_users = get_pending_users()
    if not pending_users:
        msg = "🎉 বর্তমানে কোনো পেন্ডিং অ্যাকাউন্ট নেই!"
        if is_command:
            await update.message.reply_text(msg)
        else:
            await update.callback_query.edit_message_text(msg)
        return

    keyboard = []
    for uid, uname, uhandle, ttype, count in pending_users:
        btn_text = f"👤 {uname} ({ttype}) - {count}টি"
        keyboard.append([InlineKeyboardButton(btn_text, callback_data=f"open|{uid}|{ttype}")])

    msg = "📋 **পেন্ডিং ইউজার লিস্ট:**
যার অ্যাকাউন্ট দেখতে চান তার ওপর ক্লিক করুন:"
    if is_command:
        await update.message.reply_text(msg, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await update.callback_query.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# ==================== কলব্যাক হ্যান্ডলার ====================
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        await query.answer("অনুমতি নেই!", show_alert=True)
        return

    data = query.data
    parts = data.split("|")
    action = parts[0]

    # ১. পেন্ডিং ইউজার লিস্টে ফিরে যাওয়া
    if action == "admin_pending_list":
        await show_pending_list(update, context, is_command=False)
        return

    # ২. নির্দিষ্ট ইউজারের প্যানেল ওপেন করা
    elif action == "open":
        user_id = int(parts[1])
        task_type = parts[2]
        # মাল্টি-সিলেক্ট সেশন রিসেট করা
        context.user_data.pop(f"sel_{user_id}_{task_type}", None)

        text, kb = build_user_panel_text_and_kb(user_id, task_type)
        if not text:
            await query.edit_message_text(
                "✅ এই ইউজারের সব পেন্ডিং অ্যাকাউন্টের কাজ শেষ!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to List", callback_data="admin_pending_list")]]),
            )
            return
        await query.edit_message_text(text, reply_markup=kb, parse_mode="Markdown")

    # ৩. ফাইল ডাউনলোড
    elif action == "dl":
        user_id = int(parts[1])
        task_type = parts[2]
        accounts = get_user_pending_accounts(user_id, task_type)
        if not accounts:
            await query.answer("কোনো পেন্ডিং অ্যাকাউন্ট নেই!", show_alert=True)
            return

        file_lines = [acc[4] for acc in accounts]
        file_content = "
".join(file_lines).encode("utf-8")
        bio = BytesIO(file_content)
        bio.name = f"{user_id}_{task_type.replace(' ', '_')}.txt"

        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=bio,
            caption=f"📥 User ID: `{user_id}`
কাজ: {task_type}
মোট: {len(accounts)} টি অ্যাকাউন্ট",
            parse_mode="Markdown",
        )

    # ৪. একটি একটি করে রিভিউ (One-by-One)
    elif action == "rev":
        user_id = int(parts[1])
        task_type = parts[2]
        index = int(parts[3])

        accounts = get_user_pending_accounts(user_id, task_type)
        if not accounts:
            await query.edit_message_text(
                "✅ এই ইউজারের সব অ্যাকাউন্ট রিভিউ করা শেষ হয়েছে!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to List", callback_data="admin_pending_list")]]),
            )
            return

        if index >= len(accounts):
            index = len(accounts) - 1
        if index < 0:
            index = 0

        acc_id, uname, uhandle, ttype, acc_data, _ = accounts[index]
        total = len(accounts)

        text = (
            f"🔍 **একটি একটি করে রিভিউ ({index + 1}/{total})**
"
            f"👤 ইউজার: {uname} (@{uhandle})
"
            f"🆔 অ্যাকাউন্ট ID: `{acc_id}`
"
            f"📌 কাজ: {ttype}

"
            f"📄 **অ্যাকাউন্ট ডিটেইলস:**
"
            f"`{acc_data}`"
        )

        nav_row = []
        if index > 0:
            nav_row.append(InlineKeyboardButton("⬅️ আগেরটি", callback_data=f"rev|{user_id}|{task_type}|{index - 1}"))
        if index < total - 1:
            nav_row.append(InlineKeyboardButton("পরেরটি ➡️", callback_data=f"rev|{user_id}|{task_type}|{index + 1}"))

        keyboard = [
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"act_one|{user_id}|{task_type}|{acc_id}|approved|{index}"),
                InlineKeyboardButton("❌ Reject (Report)", callback_data=f"act_one|{user_id}|{task_type}|{acc_id}|rejected|{index}"),
            ]
        ]
        if nav_row:
            keyboard.append(nav_row)
        keyboard.append([InlineKeyboardButton("🔙 ইউজার প্যানেলে ফিরুন", callback_data=f"open|{user_id}|{task_type}")])

        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    # ৫. একটি অ্যাকাউন্ট অ্যাপ্রুভ/রিজেক্ট করা
    elif action == "act_one":
        user_id = int(parts[1])
        task_type = parts[2]
        acc_id = int(parts[3])
        new_status = parts[4]
        index = int(parts[5])

        update_account_status(acc_id, new_status)
        status_msg = "✅ Approved!" if new_status == "approved" else "❌ Rejected (Reported)!"
        await query.answer(f"অ্যাকাউন্ট ID {acc_id}: {status_msg}", show_alert=False)

        # ইউজারকে নোটিফিকেশন পাঠাতে পারেন (ঐচ্ছিক)
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=f"আপনার একটি অ্যাকাউন্ট (ID: `{acc_id}`, {task_type}) **{new_status.upper()}** করা হয়েছে।",
                parse_mode="Markdown",
            )
        except Exception:
            pass

        # পরবর্তী অ্যাকাউন্ট দেখানো
        accounts = get_user_pending_accounts(user_id, task_type)
        if not accounts:
            await query.edit_message_text(
                "✅ এই ইউজারের সব পেন্ডিং অ্যাকাউন্ট রিভিউ সম্পন্ন হয়েছে!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to List", callback_data="admin_pending_list")]]),
            )
            return

        if index >= len(accounts):
            index = len(accounts) - 1

        acc_id_next, uname, uhandle, ttype, acc_data, _ = accounts[index]
        total = len(accounts)

        text = (
            f"🔍 **একটি একটি করে রিভিউ ({index + 1}/{total})**
"
            f"👤 ইউজার: {uname} (@{uhandle})
"
            f"🆔 অ্যাকাউন্ট ID: `{acc_id_next}`
"
            f"📌 কাজ: {ttype}

"
            f"📄 **অ্যাকাউন্ট ডিটেইলস:**
"
            f"`{acc_data}`"
        )

        nav_row = []
        if index > 0:
            nav_row.append(InlineKeyboardButton("⬅️ আগেরটি", callback_data=f"rev|{user_id}|{task_type}|{index - 1}"))
        if index < total - 1:
            nav_row.append(InlineKeyboardButton("পরেরটি ➡️", callback_data=f"rev|{user_id}|{task_type}|{index + 1}"))

        keyboard = [
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"act_one|{user_id}|{task_type}|{acc_id_next}|approved|{index}"),
                InlineKeyboardButton("❌ Reject (Report)", callback_data=f"act_one|{user_id}|{task_type}|{acc_id_next}|rejected|{index}"),
            ]
        ]
        if nav_row:
            keyboard.append(nav_row)
        keyboard.append([InlineKeyboardButton("🔙 ইউজার প্যানেলে ফিরুন", callback_data=f"open|{user_id}|{task_type}")])

        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    # ৬. মাল্টি-সিলেক্ট (চেকবক্স) সিস্টেম
    elif action == "sel":
        user_id = int(parts[1])
        task_type = parts[2]
        toggle_acc_id = int(parts[3])  # 0 হলে শুধু লিস্ট দেখাবে, নাহলে টগল করবে

        sel_key = f"sel_{user_id}_{task_type}"
        selected_ids = context.user_data.get(sel_key, set())

        if toggle_acc_id != 0:
            if toggle_acc_id in selected_ids:
                selected_ids.remove(toggle_acc_id)
            else:
                selected_ids.add(toggle_acc_id)
            context.user_data[sel_key] = selected_ids

        accounts = get_user_pending_accounts(user_id, task_type)
        if not accounts:
            await query.edit_message_text(
                "✅ কোনো পেন্ডিং অ্যাকাউন্ট বাকি নেই!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to List", callback_data="admin_pending_list")]]),
            )
            return

        text = (
            f"☑️ **সিলেক্ট করে রিজেক্ট / অ্যাপ্রুভ**
"
            f"ইউজার ID: `{user_id}` | কাজ: {task_type}

"
            f"যে অ্যাকাউন্টগুলো **Reject (Report)** করতে চান সেগুলোর ওপর ক্লিক করে `❌` সিলেক্ট করুন। "
            f"তারপর নিচের **Submit** বাটনে ক্লিক করুন।
"
            f"*(সিলেক্ট করা: {len(selected_ids)} টি)*"
        )

        keyboard = []
        for idx, (acc_id, _, _, _, acc_data, _) in enumerate(accounts, start=1):
            is_selected = acc_id in selected_ids
            icon = "❌" if is_selected else "⬜"
            short_data = acc_data[:20] + "..." if len(acc_data) > 20 else acc_data
            keyboard.append([
                InlineKeyboardButton(
                    f"{icon} Acc {idx}: {short_data}",
                    callback_data=f"sel|{user_id}|{task_type}|{acc_id}"
                )
            ])

        keyboard.append([
            InlineKeyboardButton("🚀 Submit (সিলেক্ট=Reject, বাকি=Approve)", callback_data=f"sub_sel|{user_id}|{task_type}")
        ])
        keyboard.append([InlineKeyboardButton("🔙 ইউজার প্যানেলে ফিরুন", callback_data=f"open|{user_id}|{task_type}")])

        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    # ৭. মাল্টি-সিলেক্ট সাবমিট করা
    elif action == "sub_sel":
        user_id = int(parts[1])
        task_type = parts[2]
        sel_key = f"sel_{user_id}_{task_type}"
        selected_ids = context.user_data.get(sel_key, set())

        accounts = get_user_pending_accounts(user_id, task_type)
        app_count = 0
        rej_count = 0

        for acc_id, _, _, _, _, _ in accounts:
            if acc_id in selected_ids:
                update_account_status(acc_id, "rejected")
                rej_count += 1
            else:
                update_account_status(acc_id, "approved")
                app_count += 1

        context.user_data.pop(sel_key, None)

        summary = (
            f"✅ **সাবমিট সম্পন্ন হয়েছে!**

"
            f"👤 User ID: `{user_id}`
"
            f"📌 কাজ: {task_type}
"
            f"✔️ Approved: {app_count} টি
"
            f"❌ Rejected (Report): {rej_count} টি"
        )
        await query.edit_message_text(
            summary,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to List", callback_data="admin_pending_list")]]),
            parse_mode="Markdown",
        )

        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"📊 **আপনার কাজের রিপোর্ট ({task_type}):**
"
                    f"✅ Approved: {app_count} টি
"
                    f"❌ Rejected: {rej_count} টি"
                ),
                parse_mode="Markdown",
            )
        except Exception:
            pass

    # ৮. Approve ALL
    elif action == "app_all":
        user_id = int(parts[1])
        task_type = parts[2]
        count = update_all_user_accounts(user_id, task_type, "approved")
        await query.edit_message_text(
            f"✅ মোট {count} টি অ্যাকাউন্ট একসাথে **Approved** করা হয়েছে!",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to List", callback_data="admin_pending_list")]]),
            parse_mode="Markdown",
        )

    # ৯. Reject ALL
    elif action == "rej_all":
        user_id = int(parts[1])
        task_type = parts[2]
        count = update_all_user_accounts(user_id, task_type, "rejected")
        await query.edit_message_text(
            f"❌ মোট {count} টি অ্যাকাউন্ট একসাথে **Rejected (Reported)** করা হয়েছে!",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to List", callback_data="admin_pending_list")]]),
            parse_mode="Markdown",
        )


# ==================== মেইন ফাংশন ====================
def main():
    init_db()
    seed_demo_data()  # টেস্ট করার জন্য ৩টি ডেমো অ্যাকাউন্ট যুক্ত করবে

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
