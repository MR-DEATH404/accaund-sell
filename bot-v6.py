import base64
import hashlib
import hmac
import logging
import random
import sqlite3
import string
import struct
import time
from datetime import datetime
from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonCommands,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ==========================================
# ১. কনফিগারেশন (টোকেন ও এডমিন আইডি যুক্ত করা হয়েছে)
# ==========================================
BOT_TOKEN = "9016422567:AAHhM90CCZeYlqP8lIaPPRtM7MGowN6SveQ"
ADMIN_IDS = [5644709171]  # একাধিক এডমিন থাকলে কমা দিয়ে লিখুন: [5644709171, 987654321]
DB_PATH = "bot_data.db"
USD_RATE = 133.0  # 1 USD = 133 BDT

# Logging সেটআপ
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ==========================================
# ২. ডেটাবেস ও ইউটিলিটি হেল্পার
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            balance REAL DEFAULT 0.0,
            referred_by INTEGER,
            refer_count INTEGER DEFAULT 0,
            refer_bonus_paid INTEGER DEFAULT 0,
            is_verified INTEGER DEFAULT 0,
            lang TEXT DEFAULT 'bn',
            joined_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS payment_methods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS account_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            platform TEXT,
            task_type TEXT DEFAULT 'normal',
            account_username TEXT,
            account_password TEXT,
            two_fa_key TEXT DEFAULT '',
            two_fa_code TEXT DEFAULT '',
            cookies_data TEXT DEFAULT '',
            reward REAL DEFAULT 0.0,
            status TEXT DEFAULT 'pending',
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            method TEXT,
            account_number TEXT,
            amount REAL,
            status TEXT DEFAULT 'pending',
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            description TEXT DEFAULT '',
            stock INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS product_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            product_id INTEGER,
            product_name TEXT,
            price REAL,
            status TEXT DEFAULT 'pending',
            delivery_note TEXT DEFAULT '',
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sub_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL,
            title TEXT NOT NULL,
            rate_bdt REAL NOT NULL,
            rate_usd REAL DEFAULT 0.0,
            task_mode TEXT DEFAULT 'auto_2fa_cook',
            tutorial_link TEXT DEFAULT 'https://t.me/AdminSupport',
            is_active INTEGER DEFAULT 1
        )
    """)

    # পুরনো DB থাকলে নতুন কলাম সেফলি যোগ করা
    for alter_sql in [
        "ALTER TABLE account_submissions ADD COLUMN task_type TEXT DEFAULT 'normal'",
        "ALTER TABLE account_submissions ADD COLUMN two_fa_key TEXT DEFAULT ''",
        "ALTER TABLE account_submissions ADD COLUMN two_fa_code TEXT DEFAULT ''",
        "ALTER TABLE account_submissions ADD COLUMN cookies_data TEXT DEFAULT ''",
        "ALTER TABLE account_submissions ADD COLUMN reward REAL DEFAULT 0.0",
    ]:
        try:
            cur.execute(alter_sql)
        except sqlite3.OperationalError:
            pass

    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("refer_bonus", "5.0"))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("refer_lock", "1"))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("support_contact", "@AdminSupport"))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("tutorial_url", "https://t.me/AdminSupport"))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("channel_url", "https://t.me/AdminSupport"))

    for method in ["বিকাশ", "নগদ"]:
        cur.execute("INSERT OR IGNORE INTO payment_methods (name) VALUES (?)", (method,))

    # ডিফল্ট সাব-টাস্ক সিড
    cur.execute("SELECT COUNT(*) FROM sub_tasks")
    if cur.fetchone()[0] == 0:
        default_subtasks = [
            ("Twitter", "Twitter 2FA+Cook", 5.70, 0.043, "auto_2fa_cook", "https://t.me/AdminSupport"),
            ("Gmail", "Gmail Fresh Account", 8.00, 0.065, "normal", "https://t.me/AdminSupport"),
            ("Instagram", "Instagram 2FA+Cook", 6.50, 0.052, "auto_2fa_cook", "https://t.me/AdminSupport"),
        ]
        cur.executemany(
            """
            INSERT INTO sub_tasks (platform, title, rate_bdt, rate_usd, task_mode, tutorial_link)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            default_subtasks,
        )

    conn.commit()
    conn.close()


def generate_random_username(platform: str) -> str:
    """বট থেকে অটো ইউজারনেম জেনারেট করবে (যেমন: jamesceie70)।"""
    first_parts = [
        "james", "alex", "david", "nurmomin", "lucas", "noah",
        "liam", "ethan", "mason", "logan", "ryan", "aris", "farhan",
    ]
    mid_parts = ["ceie", "khan", "pro", "dev", "bd", "max", "star", "zone", "hub"]
    num = random.randint(10, 99)
    return f"{random.choice(first_parts)}{random.choice(mid_parts)}{num}"


def generate_random_password() -> str:
    """বট থেকে অটো শক্তিশালী পাসওয়ার্ড জেনারেট করবে (যেমন: Nurmomin@29)।"""
    words = ["Nurmomin", "Future", "Master", "Secure", "Hunter", "Alpha", "Tiger", "Power"]
    symbols = ["@", "#", "$", "&"]
    num = random.randint(10, 99)
    return f"{random.choice(words)}{random.choice(symbols)}{num}"


def generate_totp_code(secret: str, period: int = 30, digits: int = 6) -> str:
    """Base32 2FA Secret Key থেকে আসল TOTP ৬ সংখ্যার কোড জেনারেট করে।"""
    cleaned = "".join(secret.upper().split())
    padding = "=" * ((8 - len(cleaned) % 8) % 8)
    try:
        key = base64.b32decode(cleaned + padding, casefold=True)
        counter = int(time.time()) // period
        msg = struct.pack(">Q", counter)
        digest = hmac.new(key, msg, hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        val = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
        return str(val).zfill(digits)
    except Exception:
        return generate_6digit_2fa_code()


def generate_6digit_2fa_code() -> str:
    """৬ সংখ্যার 2FA ভেরিফিকেশন কোড জেনারেট করবে।"""
    return "".join(random.choices(string.digits, k=6))


def get_setting(key: str, default: str) -> str:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else default


def set_setting(key: str, value: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()


def get_refer_bonus() -> float:
    return float(get_setting("refer_bonus", "5.0"))


def set_refer_bonus(amount: float):
    set_setting("refer_bonus", str(amount))


def is_refer_lock_enabled() -> bool:
    return get_setting("refer_lock", "1") == "1"


def set_refer_lock(enabled: bool):
    set_setting("refer_lock", "1" if enabled else "0")


def get_payment_methods() -> list[str]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT name FROM payment_methods ORDER BY id ASC")
    rows = [r[0] for r in cur.fetchall()]
    conn.close()
    return rows


def add_payment_method(name: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO payment_methods (name) VALUES (?)", (name.strip(),))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_sub_tasks(platform: str | None = None) -> list[tuple]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    if platform:
        cur.execute(
            "SELECT id, platform, title, rate_bdt, rate_usd, task_mode, tutorial_link FROM sub_tasks WHERE is_active = 1 AND platform = ? ORDER BY id ASC",
            (platform,),
        )
    else:
        cur.execute(
            "SELECT id, platform, title, rate_bdt, rate_usd, task_mode, tutorial_link FROM sub_tasks WHERE is_active = 1 ORDER BY id ASC"
        )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_distinct_platforms() -> list[str]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT platform FROM sub_tasks WHERE is_active = 1 ORDER BY id ASC")
    rows = [r[0] for r in cur.fetchall()]
    conn.close()
    return rows


def get_active_products() -> list[tuple]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, name, price, description, stock FROM products WHERE is_active = 1 ORDER BY id ASC")
    rows = cur.fetchall()
    conn.close()
    return rows


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def get_user_lang(user_id: int) -> str:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row and row[0] else "bn"


def set_user_lang(user_id: int, lang: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, user_id))
    conn.commit()
    conn.close()


def styled_btn(text: str, style: str | None = None) -> KeyboardButton:
    """Bot API 9.4+ রঙিন বাটন সাপোর্ট (fallback সহ)।"""
    try:
        if style:
            return KeyboardButton(text=text, style=style)
        return KeyboardButton(text=text)
    except TypeError:
        return KeyboardButton(text=text)


async def try_release_refer_bonus(user_id: int, context: ContextTypes.DEFAULT_TYPE):
    """ইউজারের অ্যাকাউন্ট Approve/Verify হলে লক করা রেফার বোনাস রিলিজ করবে।"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT referred_by, refer_bonus_paid FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return

    referrer_id, bonus_paid = row
    if referrer_id and bonus_paid == 0:
        bonus_amount = get_refer_bonus()
        cur.execute("SELECT user_id FROM users WHERE user_id = ?", (referrer_id,))
        if cur.fetchone():
            cur.execute(
                """
                UPDATE users
                SET balance = balance + ?, refer_count = refer_count + 1
                WHERE user_id = ?
                """,
                (bonus_amount, referrer_id),
            )
            cur.execute(
                "UPDATE users SET refer_bonus_paid = 1, is_verified = 1 WHERE user_id = ?",
                (user_id,),
            )
            conn.commit()
            conn.close()
            try:
                await context.bot.send_message(
                    chat_id=referrer_id,
                    text=(
                        f"🎉 অভিনন্দন! আপনার রেফার করা ইউজার (`{user_id}`) ভেরিফাই হয়েছে।\n"
                        f"লক করা *{bonus_amount:.2f} টাকা* রেফার বোনাস আপনার ব্যালেন্সে যোগ করা হয়েছে!"
                    ),
                    parse_mode="Markdown",
                )
            except Exception:
                pass
            return
    conn.close()


# ==========================================
# ৩. Reply Keyboard বাটন লেআউট
# ==========================================
def main_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    lang = get_user_lang(user_id)
    if lang == "en":
        rows = [
            [styled_btn("💰 Balance", "primary"), styled_btn("📋 Tasks", "danger")],
            [styled_btn("💼 Withdraw", "success"), styled_btn("🛟 Support", "primary")],
            [styled_btn("👥 My Referrals", "primary"), styled_btn("🆕 I am New", "success")],
            [styled_btn("🆕 Buy Proxy", "success"), styled_btn("🌍 Change Language", "danger")],
        ]
        if is_admin(user_id):
            rows.append([styled_btn("🛠 Admin Dashboard", "primary")])
    else:
        rows = [
            [styled_btn("💰 ব্যালেন্স", "primary"), styled_btn("📋 কাজ", "danger")],
            [styled_btn("💼 উত্তোলন", "success"), styled_btn("🛟 সাপোর্ট", "primary")],
            [styled_btn("👥 আমার রেফারেল", "primary"), styled_btn("🆕 আমি নতুন", "success")],
            [styled_btn("🆕 প্রক্সি কিনুন", "success"), styled_btn("🌍 ভাষা পরিবর্তন", "danger")],
        ]
        if is_admin(user_id):
            rows.append([styled_btn("🛠 Admin Dashboard", "primary")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def platform_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    lang = get_user_lang(user_id)
    icon_map = {
        "Gmail": "📧",
        "Instagram": "📸",
        "Twitter": "𝕏",
        "Facebook": "📘",
        "TikTok": "🎵",
    }
    platforms = get_distinct_platforms()
    rows = []
    for p in platforms:
        ico = icon_map.get(p, "🔹")
        label = f"{ico} {p} Task" if lang == "en" else f"{ico} {p} কাজ"
        rows.append([styled_btn(label, "primary")])
    rows.append([styled_btn("❌ Cancel" if lang == "en" else "❌ বাতিল", "danger")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def subtask_keyboard(platform: str, user_id: int) -> ReplyKeyboardMarkup:
    lang = get_user_lang(user_id)
    tasks = get_sub_tasks(platform)
    rows = []
    for _, _, title, rate_bdt, rate_usd, _, _ in tasks:
        if rate_usd > 0:
            btn_text = f"{title} ({rate_bdt:.2f} ৳) | (${rate_usd:.3f})"
        else:
            btn_text = f"{title} ({rate_bdt:.2f} ৳)"
        rows.append([styled_btn(btn_text, "success")])
    rows.append([styled_btn("⬅️ Back" if lang == "en" else "⬅️ ফিরে যান", "danger")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def two_fa_set_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    """ধাপ ১: 2FA Set, কিভাবে কাজ করব, ফিরে যান বাটন।"""
    lang = get_user_lang(user_id)
    if lang == "en":
        rows = [
            [styled_btn("🔐 2FA Set", "success")],
            [styled_btn("▶️ How to Work", "primary")],
            [styled_btn("⬅️ Go Back", "danger")],
        ]
    else:
        rows = [
            [styled_btn("🔐 2FA Set", "success")],
            [styled_btn("▶️ কিভাবে কাজ করব", "primary")],
            [styled_btn("⬅️ ফিরে যান", "danger")],
        ]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def after_2fa_code_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    """ধাপ ২: 2FA কোড জেনারেট হওয়ার পর কুকিজ সেট ও সাবমিট বাটন।"""
    lang = get_user_lang(user_id)
    if lang == "en":
        rows = [
            [styled_btn("🍪 Set Account Cookies", "primary")],
            [styled_btn("✅ Submit Account", "success")],
            [styled_btn("🔄 Regenerate Code", "primary")],
            [styled_btn("❌ Cancel", "danger")],
        ]
    else:
        rows = [
            [styled_btn("🍪 একাউন্ট কুকিজ বসান", "primary")],
            [styled_btn("✅ সাবমিট করুন", "success")],
            [styled_btn("🔄 নতুন কোড জেনারেট", "primary")],
            [styled_btn("❌ বাতিল", "danger")],
        ]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def products_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    lang = get_user_lang(user_id)
    rows = []
    for pid, name, price, _, stock in get_active_products():
        if stock > 0:
            rows.append([styled_btn(f"🛒 #{pid} {name} - {price:.0f}৳", "success")])
    rows.append([styled_btn("❌ Cancel" if lang == "en" else "❌ বাতিল", "danger")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def withdraw_method_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    lang = get_user_lang(user_id)
    methods = get_payment_methods()
    rows = []
    for i in range(0, len(methods), 2):
        rows.append([styled_btn(m, "primary") for m in methods[i : i + 2]])
    rows.append([styled_btn("❌ Cancel" if lang == "en" else "❌ বাতিল", "danger")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def admin_keyboard() -> ReplyKeyboardMarkup:
    lock_label = "🔓 রেফার লক: চালু" if is_refer_lock_enabled() else "🔒 রেফার লক: বন্ধ"
    return ReplyKeyboardMarkup(
        [
            [styled_btn("➕ সাব-টাস্ক যোগ করুন", "success"), styled_btn("📋 সাব-টাস্ক তালিকা", "primary")],
            [styled_btn("➕ প্রোডাক্ট যোগ করুন", "success"), styled_btn("📦 প্রোডাক্ট তালিকা / মুছুন", "primary")],
            [styled_btn("🛍 পেন্ডিং অর্ডার", "primary"), styled_btn("⚙️ রেফার বোনাস সেট", "primary")],
            [styled_btn("➕ পেমেন্ট মেথড যোগ", "success"), styled_btn("📋 পেন্ডিং অ্যাকাউন্ট", "primary")],
            [styled_btn("💳 পেন্ডিং উইথড্র", "primary"), styled_btn("✅ অ্যাকাউন্ট Approve/Reject", "success")],
            [styled_btn("🧾 উইথড্র Approve/Reject", "success"), styled_btn(lock_label, "primary")],
            [styled_btn("💵 ইউজার ব্যালেন্স সেট", "primary"), styled_btn("📊 বট স্ট্যাটাস", "primary")],
            [styled_btn("❌ বাতিল", "danger")],
        ],
        resize_keyboard=True,
    )


# ==========================================
# ৪. Menu Button ও /start সেটআপ
# ==========================================
async def post_init(application: Application):
    commands = [
        BotCommand("start", "বট শুরু করুন ও প্রধান মেনু দেখুন"),
    ]
    await application.bot.set_my_commands(commands)
    await application.bot.set_chat_menu_button(menu_button=MenuButtonCommands())


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    context.user_data.clear()

    referrer_id = None
    if context.args:
        try:
            cand = int(context.args[0])
            if cand != user.id:
                referrer_id = cand
        except ValueError:
            referrer_id = None

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id FROM users WHERE user_id = ?", (user.id,))
    exists = cur.fetchone()

    bonus_awarded = False
    bonus_locked = False
    bonus_amount = get_refer_bonus()
    lock_enabled = is_refer_lock_enabled()

    if not exists:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            """
            INSERT INTO users (user_id, username, full_name, balance, referred_by, refer_count, refer_bonus_paid, is_verified, lang, joined_at)
            VALUES (?, ?, ?, 0.0, ?, 0, 0, 0, 'bn', ?)
            """,
            (user.id, user.username or "", user.full_name or "", referrer_id, now),
        )
        if referrer_id is not None:
            cur.execute("SELECT user_id FROM users WHERE user_id = ?", (referrer_id,))
            if cur.fetchone():
                if not lock_enabled:
                    cur.execute(
                        "UPDATE users SET balance = balance + ?, refer_count = refer_count + 1 WHERE user_id = ?",
                        (bonus_amount, referrer_id),
                    )
                    cur.execute("UPDATE users SET refer_bonus_paid = 1 WHERE user_id = ?", (user.id,))
                    bonus_awarded = True
                else:
                    bonus_locked = True
    conn.commit()
    conn.close()

    if bonus_awarded and referrer_id:
        try:
            await context.bot.send_message(
                chat_id=referrer_id,
                text=f"🎉 অভিনন্দন! আপনার রেফারে নতুন ইউজার যুক্ত হয়েছে। আপনি *{bonus_amount:.2f} টাকা* বোনাস পেয়েছেন!",
                parse_mode="Markdown",
            )
        except Exception:
            pass
    elif bonus_locked and referrer_id:
        try:
            await context.bot.send_message(
                chat_id=referrer_id,
                text=(
                    f"👤 আপনার রেফারে নতুন ইউজার যুক্ত হয়েছে।\n"
                    f"🔒 রেফার বোনাস লক চালু আছে—ইউজার অন্তত ১টি অ্যাকাউন্ট Approve/Verify করলে "
                    f"আপনি *{bonus_amount:.2f} টাকা* বোনাস পাবেন।"
                ),
                parse_mode="Markdown",
            )
        except Exception:
            pass

    lang = get_user_lang(user.id)
    if lang == "en":
        welcome_text = (
            f"🏢 Welcome to the Main Menu, {user.first_name}! 👋\n\n"
            "Complete tasks, buy proxies, and earn via referrals.\n"
            f"Current referral bonus: *{bonus_amount:.2f} BDT* per referral."
        )
    else:
        welcome_text = (
            f"🏢 আপনাকে প্রধান মেনুতে ফিরিয়ে আনা হয়েছে!\n"
            f"স্বাগতম, {user.first_name}! 👋\n\n"
            "এখানে কাজ সম্পন্ন করে, প্রক্সি কিনে এবং রেফার করে আয় করতে পারবেন।\n"
            f"বর্তমান রেফার বোনাস: *{bonus_amount:.2f} টাকা* প্রতি রেফারে।"
        )
    channel_url = get_setting("channel_url", "https://t.me/AdminSupport")
    channel_markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 অফিসিয়াল চ্যানেল" if lang != "en" else "📢 Official Channel", url=channel_url)]
    ])
    await update.message.reply_text(welcome_text, parse_mode="Markdown", reply_markup=channel_markup)
    await update.message.reply_text("🏢 **প্রধান মেনু:**", parse_mode="Markdown", reply_markup=main_keyboard(user.id))


# ==========================================
# ৫. এডমিন কমান্ডসমূহ (Approve / Reject / View Cookies / Deliver)
# ==========================================
async def approve_acc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/approve_acc ID`", parse_mode="Markdown")
        return
    await process_account_decision(update, context, context.args[0], "approved")


async def reject_acc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/reject_acc ID`", parse_mode="Markdown")
        return
    await process_account_decision(update, context, context.args[0], "rejected")


async def view_acc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """সাবমিশনের সম্পূর্ণ তথ্য ও কুকিজ দেখার কমান্ড: /view_acc ID"""
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/view_acc ID`", parse_mode="Markdown")
        return
    try:
        sub_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ সঠিক সাবমিশন ID দিন।")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT user_id, platform, account_username, account_password, two_fa_key, two_fa_code, cookies_data, reward, status
        FROM account_submissions WHERE id = ?
        """,
        (sub_id,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        await update.message.reply_text(f"❌ সাবমিশন #{sub_id} পাওয়া যায়নি।")
        return

    uid, plat, u_acc, p_acc, key2fa, code2fa, cookies, rew, st = row
    await update.message.reply_text(
        f"📄 **সাবমিশন #{sub_id} বিস্তারিত:**\n"
        f"👤 ইউজার: `{uid}`\n"
        f"📌 টাস্ক: {plat} ({rew:.2f}৳) | স্ট্যাটাস: `{st}`\n"
        f"🆔 Username: `{u_acc}`\n"
        f"🛡 Password: `{p_acc}`\n"
        f"🔑 2FA Key: `{key2fa or 'N/A'}`\n"
        f"🔢 2FA Code: `{code2fa or 'N/A'}`\n"
        f"🍪 **Cookies:**\n`{cookies or 'দেওয়া হয়নি'}`",
        parse_mode="Markdown",
    )


async def process_account_decision(update: Update, context: ContextTypes.DEFAULT_TYPE, sub_id_str: str, decision: str):
    try:
        sub_id = int(sub_id_str)
    except ValueError:
        await update.message.reply_text("❌ সঠিক অ্যাকাউন্ট সাবমিশন ID দিন।")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id, platform, reward, status FROM account_submissions WHERE id = ?", (sub_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        await update.message.reply_text(f"❌ সাবমিশন #{sub_id} পাওয়া যায়নি।")
        return

    user_id, platform, reward, current_status = row
    if current_status != "pending":
        conn.close()
        await update.message.reply_text(f"⚠️ সাবমিশন #{sub_id} আগে থেকেই `{current_status}` অবস্থায় আছে।", parse_mode="Markdown")
        return

    cur.execute("UPDATE account_submissions SET status = ? WHERE id = ?", (decision, sub_id))
    if decision == "approved" and reward > 0:
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, user_id))
    conn.commit()
    conn.close()

    if decision == "approved":
        await try_release_refer_bonus(user_id, context)
        status_bn = "✅ Approved"
        user_msg = (
            f"🎉 আপনার *{platform}* অ্যাকাউন্ট (#{sub_id}) **Approve** করা হয়েছে!\n"
            f"💰 আপনার ব্যালেন্সে *{reward:.2f} টাকা* যোগ করা হয়েছে।"
        )
    else:
        status_bn = "❌ Rejected"
        user_msg = f"দুঃখিত, আপনার *{platform}* অ্যাকাউন্ট (#{sub_id}) **Reject** করা হয়েছে।"

    await update.message.reply_text(f"সাবমিশন #{sub_id} আপডেট হয়েছে: {status_bn}", reply_markup=admin_keyboard())
    try:
        await context.bot.send_message(chat_id=user_id, text=user_msg, parse_mode="Markdown")
    except Exception:
        pass


async def approve_wd_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/approve_wd ID`", parse_mode="Markdown")
        return
    await process_withdraw_decision(update, context, context.args[0], "approved")


async def reject_wd_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/reject_wd ID`", parse_mode="Markdown")
        return
    await process_withdraw_decision(update, context, context.args[0], "rejected")


async def process_withdraw_decision(update: Update, context: ContextTypes.DEFAULT_TYPE, wd_id_str: str, decision: str):
    try:
        wd_id = int(wd_id_str)
    except ValueError:
        await update.message.reply_text("❌ সঠিক উইথড্র ID দিন।")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id, method, account_number, amount, status FROM withdrawals WHERE id = ?", (wd_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        await update.message.reply_text(f"❌ উইথড্র #{wd_id} পাওয়া যায়নি।")
        return

    user_id, method, number, amount, current_status = row
    if current_status != "pending":
        conn.close()
        await update.message.reply_text(f"⚠️ উইথড্র #{wd_id} আগে থেকেই `{current_status}` অবস্থায় আছে।", parse_mode="Markdown")
        return

    cur.execute("UPDATE withdrawals SET status = ? WHERE id = ?", (decision, wd_id))
    if decision == "rejected":
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

    if decision == "approved":
        status_bn = "✅ Approved"
        user_msg = (
            f"✅ Payout Completed!\n"
            f"User: `{user_id}`\n"
            f"Amount: {amount:.2f} BDT\n"
            f"Method: {method}\n"
            f"Account: `{number}`"
        )
    else:
        status_bn = "❌ Rejected (ব্যালেন্স রিফান্ড হয়েছে)"
        user_msg = f"❌ আপনার উইথড্র রিকোয়েস্ট (#{wd_id}) **Reject** করা হয়েছে। {amount:.2f} টাকা ব্যালেন্সে ফেরত দেওয়া হয়েছে।"

    await update.message.reply_text(f"উইথড্র #{wd_id} আপডেট হয়েছে: {status_bn}", reply_markup=admin_keyboard())
    try:
        await context.bot.send_message(chat_id=user_id, text=user_msg, parse_mode="Markdown")
    except Exception:
        pass


async def del_prod_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/del_prod ID`", parse_mode="Markdown")
        return
    try:
        pid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ সঠিক প্রোডাক্ট ID দিন।")
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM products WHERE id = ?", (pid,))
    deleted = cur.rowcount
    conn.commit()
    conn.close()
    await update.message.reply_text(
        f"🗑 প্রোডাক্ট #{pid} ডিলিট হয়েছে।" if deleted else f"❌ প্রোডাক্ট #{pid} পাওয়া যায়নি।",
        reply_markup=admin_keyboard(),
    )


async def del_task_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/del_task ID`", parse_mode="Markdown")
        return
    try:
        tid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ সঠিক টাস্ক ID দিন।")
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM sub_tasks WHERE id = ?", (tid,))
    deleted = cur.rowcount
    conn.commit()
    conn.close()
    await update.message.reply_text(
        f"🗑 সাব-টাস্ক #{tid} ডিলিট হয়েছে।" if deleted else f"❌ সাব-টাস্ক #{tid} পাওয়া যায়নি।",
        reply_markup=admin_keyboard(),
    )


async def deliver_order_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 2:
        await update.message.reply_text(
            "ব্যবহার: `/deliver ORDER_ID ডেলিভারি_তথ্য`\nউদাহরণ: `/deliver 1 IP:PORT:USER:PASS`",
            parse_mode="Markdown",
        )
        return
    try:
        oid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ সঠিক অর্ডার ID দিন।")
        return
    delivery_data = " ".join(context.args[1:])
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id, product_name, status FROM product_orders WHERE id = ?", (oid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        await update.message.reply_text(f"❌ অর্ডার #{oid} পাওয়া যায়নি।")
        return
    uid, pname, st = row
    if st != "pending":
        conn.close()
        await update.message.reply_text(f"⚠️ অর্ডার #{oid} আগে থেকেই `{st}` অবস্থায় আছে।", parse_mode="Markdown")
        return
    cur.execute("UPDATE product_orders SET status = 'delivered', delivery_note = ? WHERE id = ?", (delivery_data, oid))
    conn.commit()
    conn.close()

    await update.message.reply_text(f"✅ অর্ডার #{oid} ডেলিভার করা হয়েছে।", reply_markup=admin_keyboard())
    try:
        await context.bot.send_message(
            chat_id=uid,
            text=(
                f"🎉 আপনার অর্ডার **#{oid}** ({pname}) ডেলিভার হয়েছে!\n\n"
                f"📦 ডেলিভারি তথ্য:\n`{delivery_data}`"
            ),
            parse_mode="Markdown",
        )
    except Exception:
        pass


async def cancel_order_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/cancel_order ORDER_ID`", parse_mode="Markdown")
        return
    try:
        oid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ সঠিক অর্ডার ID দিন।")
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id, product_id, product_name, price, status FROM product_orders WHERE id = ?", (oid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        await update.message.reply_text(f"❌ অর্ডার #{oid} পাওয়া যায়নি।")
        return
    uid, pid, pname, price, st = row
    if st != "pending":
        conn.close()
        await update.message.reply_text(f"⚠️ অর্ডার #{oid} আগে থেকেই `{st}` অবস্থায় আছে।", parse_mode="Markdown")
        return
    cur.execute("UPDATE product_orders SET status = 'cancelled' WHERE id = ?", (oid,))
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (price, uid))
    cur.execute("UPDATE products SET stock = stock + 1 WHERE id = ?", (pid,))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"❌ অর্ডার #{oid} বাতিল ও {price:.2f}৳ রিফান্ড করা হয়েছে।", reply_markup=admin_keyboard())
    try:
        await context.bot.send_message(
            chat_id=uid,
            text=f"❌ আপনার অর্ডার #{oid} ({pname}) বাতিল করা হয়েছে। {price:.2f} টাকা ব্যালেন্সে রিফান্ড হয়েছে।",
        )
    except Exception:
        pass


async def edit_task_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """সাব-টাস্কের রেট এডিট: /edit_task ID BDT_RATE USD_RATE"""
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 2:
        await update.message.reply_text(
            "ব্যবহার: `/edit_task ID নতুন_রেট_BDT [নতুন_রেট_USD]`\nউদাহরণ: `/edit_task 1 6.50 0.050`",
            parse_mode="Markdown",
        )
        return
    try:
        tid = int(context.args[0])
        rate_bdt = float(context.args[1])
        rate_usd = float(context.args[2]) if len(context.args) >= 3 else 0.0
    except ValueError:
        await update.message.reply_text("❌ সঠিক সংখ্যা দিন।")
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "UPDATE sub_tasks SET rate_bdt = ?, rate_usd = ? WHERE id = ?",
        (rate_bdt, rate_usd, tid),
    )
    updated = cur.rowcount
    conn.commit()
    conn.close()
    await update.message.reply_text(
        f"✅ সাব-টাস্ক `#{tid}` আপডেট হয়েছে: *{rate_bdt:.2f}৳* (`${rate_usd:.3f}`)"
        if updated else f"❌ সাব-টাস্ক #{tid} পাওয়া যায়নি।",
        parse_mode="Markdown",
        reply_markup=admin_keyboard(),
    )


async def edit_prod_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """প্রোডাক্টের দাম ও স্টক এডিট: /edit_prod ID PRICE STOCK"""
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 3:
        await update.message.reply_text(
            "ব্যবহার: `/edit_prod ID নতুন_দাম নতুন_স্টক`\nউদাহরণ: `/edit_prod 1 120 15`",
            parse_mode="Markdown",
        )
        return
    try:
        pid = int(context.args[0])
        price = float(context.args[1])
        stock = int(context.args[2])
    except ValueError:
        await update.message.reply_text("❌ সঠিক সংখ্যা দিন।")
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "UPDATE products SET price = ?, stock = ? WHERE id = ?",
        (price, stock, pid),
    )
    updated = cur.rowcount
    conn.commit()
    conn.close()
    await update.message.reply_text(
        f"✅ প্রোডাক্ট `#{pid}` আপডেট হয়েছে: দাম *{price:.2f}৳*, স্টক *{stock} টি*"
        if updated else f"❌ প্রোডাক্ট #{pid} পাওয়া যায়নি।",
        parse_mode="Markdown",
        reply_markup=admin_keyboard(),
    )


async def set_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """অফিসিয়াল চ্যানেল লিংক আপডেট: /set_channel URL"""
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/set_channel https://t.me/YourChannel`", parse_mode="Markdown")
        return
    set_setting("channel_url", context.args[0].strip())
    await update.message.reply_text(
        f"✅ অফিসিয়াল চ্যানেল লিংক আপডেট হয়েছে: {context.args[0].strip()}",
        reply_markup=admin_keyboard(),
    )


async def set_support_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """সাপোর্ট কন্টাক্ট আপডেট: /set_support @Username"""
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/set_support @YourSupport`", parse_mode="Markdown")
        return
    set_setting("support_contact", context.args[0].strip())
    await update.message.reply_text(
        f"✅ সাপোর্ট কন্টাক্ট আপডেট হয়েছে: {context.args[0].strip()}",
        reply_markup=admin_keyboard(),
    )


async def copy_2fa_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return
    await query.answer()
    code_val = query.data.replace("copy_2fa:", "", 1) if query.data else ""
    if code_val:
        await query.message.reply_text(f"`{code_val}`", parse_mode="Markdown")


# ==========================================
# ৬. মূল মেসেজ ও স্টেট হ্যান্ডলার
# ==========================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user = update.effective_user
    text = update.message.text.strip()
    state = context.user_data.get("state")

    # বাতিল / ফিরে যান বাটন
    if text in ["❌ বাতিল", "❌ Cancel"]:
        context.user_data.clear()
        await update.message.reply_text(
            "🏢 আপনাকে প্রধান মেনুতে ফিরিয়ে আনা হয়েছে!",
            reply_markup=main_keyboard(user.id),
        )
        return

    if text in ["⬅️ ফিরে যান", "⬅️ Go Back", "⬅️ Back"]:
        context.user_data.clear()
        await update.message.reply_text(
            "🖍 **যেকোনো একটি কাজ সিলেক্ট করুন** 🔻",
            parse_mode="Markdown",
            reply_markup=platform_keyboard(user.id),
        )
        return

    # ---------- ১) 2FA Set -> কোড জেনারেট -> একাউন্ট কুকিজ -> সাবমিট ফ্লো ----------
    if text in ["🔐 2FA Set", "2FA Set"]:
        if state not in ["awaiting_2fa_set_click", "awaiting_2fa_submit"]:
            await update.message.reply_text("⚠️ আগে 📋 কাজ থেকে একটি টাস্ক সিলেক্ট করুন।", reply_markup=main_keyboard(user.id))
            return
        context.user_data["state"] = "awaiting_2fa_key_input"
        await update.message.reply_text(
            "☑️ **2FA Key টি দিন:** ⤵️\n"
            "_(যেমন: `JBSWY3DPEHPK3PXP`)_",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup(
                [[styled_btn("⬅️ ফিরে যান", "danger")]],
                resize_keyboard=True,
            ),
        )
        return

    if state == "awaiting_2fa_key_input":
        two_fa_key = text.replace(" ", "").upper()
        if len(two_fa_key) < 6:
            await update.message.reply_text("❌ সঠিক 2FA Secret Key দিন (কমপক্ষে ৬ অক্ষরের হতে হবে)।")
            return

        generated_code = generate_totp_code(two_fa_key)
        context.user_data["two_fa_key"] = two_fa_key
        context.user_data["two_fa_code"] = generated_code
        context.user_data["state"] = "awaiting_cookies_input"

        platform_name = context.user_data.get("task_platform", "Account")
        copy_markup = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"📋 {generated_code}", callback_data=f"copy_2fa:{generated_code}")]
        ])
        await update.message.reply_text(
            "☑️ **2FA ঠিক আছে! নিচের বাটনে চাপ দিয়ে কোডটি কপি করুন:**",
            parse_mode="Markdown",
            reply_markup=copy_markup,
        )
        await update.message.reply_text(
            f"☑️ **নিচে আপনার {platform_name} অ্যাকাউন্টের কুকিজ পেস্ট করুন** ⤵️",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup(
                [[styled_btn("❌ বাতিল", "danger")]],
                resize_keyboard=True,
            ),
        )
        return

    # একাউন্ট কুকিজ অপশন বাটন
    if text in ["🍪 একাউন্ট কুকিজ বসান", "🍪 Set Account Cookies"]:
        if state != "awaiting_2fa_submit":
            await update.message.reply_text("⚠️ আগে 2FA Key সেট করুন।")
            return
        context.user_data["state"] = "awaiting_cookies_input"
        await update.message.reply_text(
            "🍪 **একাউন্টের Cookies (কুকিজ) পেস্ট করুন:**\n"
            "_(Cookie-Editor থেকে কপি করা JSON বা কুকি টেক্সট এখানে পাঠান)_",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup(
                [[styled_btn("⬅️ ফিরে যান", "danger")]],
                resize_keyboard=True,
            ),
        )
        return

    # ইউজার কুকিজ পেস্ট করলে সেভ করে সাবমিট বাটন দেখানো
    if state == "awaiting_cookies_input":
        if len(text) < 5:
            await update.message.reply_text("❌ সঠিক একাউন্ট কুকিজ দিন।")
            return

        platform = context.user_data.get("task_title", "Twitter 2FA+Cook")
        acc_user = context.user_data.get("gen_username", "")
        acc_pass = context.user_data.get("gen_password", "")
        two_fa_key = context.user_data.get("two_fa_key", "")
        two_fa_code = context.user_data.get("two_fa_code", "")
        cookies_data = text
        reward = float(context.user_data.get("task_rate_bdt", 0.0))
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO account_submissions
            (user_id, platform, task_type, account_username, account_password, two_fa_key, two_fa_code, cookies_data, reward, status, created_at)
            VALUES (?, ?, 'auto_2fa_cook', ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (user.id, platform, acc_user, acc_pass, two_fa_key, two_fa_code, cookies_data, reward, now),
        )
        sub_id = cur.lastrowid
        conn.commit()
        conn.close()

        context.user_data.clear()
        await update.message.reply_text(
            f"✅ **আপনার কাজ সফলভাবে জমা হয়েছে!**\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🆔 সাবমিশন ID: `#{sub_id}`\n"
            f"📌 কাজ: *{platform}*\n"
            f"👤 Username: `{acc_user}`\n"
            f"🔑 2FA Key: `{two_fa_key}`\n"
            f"🔢 2FA Code: `{two_fa_code}`\n"
            f"🍪 Cookies: ✅ যুক্ত হয়েছে\n"
            f"💰 সম্ভাব্য আয়: *{reward:.2f} ৳*\n\n"
            f"⚠️ *গুরুত্বপূর্ণ:* রিপোর্ট আসার আগে অ্যাকাউন্টের পাসওয়ার্ড / 2FA পরিবর্তন করবেন না।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )

        cook_preview = (cookies_data[:80] + "...") if len(cookies_data) > 80 else cookies_data
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"📥 **নতুন 2FA+Cookies সাবমিশন (#{sub_id})**\n"
                        f"━━━━━━━━━━━━━━━━━━━━\n"
                        f"ইউজার: `{user.id}` (@{user.username or 'N/A'})\n"
                        f"টাস্ক: {platform} ({reward:.2f}৳)\n"
                        f"Username: `{acc_user}`\n"
                        f"Password: `{acc_pass}`\n"
                        f"2FA Key: `{two_fa_key}`\n"
                        f"2FA Code: `{two_fa_code}`\n"
                        f"Cookies: `{cook_preview}`\n\n"
                        f"সম্পূর্ণ দেখতে: `/view_acc {sub_id}`\n"
                        f"`/approve_acc {sub_id}` | `/reject_acc {sub_id}`"
                    ),
                    parse_mode="Markdown",
                )
            except Exception:
                pass
        return

    if text in ["🔄 নতুন কোড জেনারেট", "🔄 Regenerate Code"]:
        if state == "awaiting_2fa_submit" and context.user_data.get("two_fa_key"):
            new_code = generate_6digit_2fa_code()
            context.user_data["two_fa_code"] = new_code
            await update.message.reply_text(
                f"🔄 **নতুন 2FA কোড জেনারেট হয়েছে:** `{new_code}`\n"
                f"কুকিজ বসাতে বা সাবমিট করতে নিচের বাটন ব্যবহার করুন 🔻",
                parse_mode="Markdown",
                reply_markup=after_2fa_code_keyboard(user.id),
            )
            return

    if text in ["✅ সাবমিট করুন", "✅ Submit Account"]:
        if state != "awaiting_2fa_submit":
            await update.message.reply_text("⚠️ সাবমিট করার মতো কোনো সক্রিয় কাজ নেই।", reply_markup=main_keyboard(user.id))
            return

        platform = context.user_data.get("task_title", "Twitter 2FA+Cook")
        acc_user = context.user_data.get("gen_username", "")
        acc_pass = context.user_data.get("gen_password", "")
        two_fa_key = context.user_data.get("two_fa_key", "")
        two_fa_code = context.user_data.get("two_fa_code", "")
        cookies_data = context.user_data.get("cookies_data", "")
        reward = float(context.user_data.get("task_rate_bdt", 0.0))
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO account_submissions
            (user_id, platform, task_type, account_username, account_password, two_fa_key, two_fa_code, cookies_data, reward, status, created_at)
            VALUES (?, ?, 'auto_2fa_cook', ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (user.id, platform, acc_user, acc_pass, two_fa_key, two_fa_code, cookies_data, reward, now),
        )
        sub_id = cur.lastrowid
        conn.commit()
        conn.close()

        cook_label = "✅ যুক্ত হয়েছে" if cookies_data else "⚠️ দেওয়া হয়নি"
        context.user_data.clear()
        await update.message.reply_text(
            f"✅ **সাবমিট সম্পন্ন হয়েছে!**\n\n"
            f"🆔 সাবমিশন ID: `#{sub_id}`\n"
            f"📌 কাজ: *{platform}*\n"
            f"👤 Username: `{acc_user}`\n"
            f"🔑 2FA Key: `{two_fa_key}`\n"
            f"🍪 Cookies: {cook_label}\n"
            f"💰 সম্ভাব্য আয়: *{reward:.2f} ৳*\n\n"
            f"⏳ অ্যাডমিন প্যানেলে এটি পাঠানো হয়েছে! ভেরিফাই হলে ব্যালেন্স যোগ হবে।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )

        cook_preview = (cookies_data[:80] + "...") if len(cookies_data) > 80 else (cookies_data or "N/A")
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"📥 **নতুন 2FA+Cookies সাবমিশন (#{sub_id})**\n"
                        f"ইউজার: `{user.id}` (@{user.username or 'N/A'})\n"
                        f"টাস্ক: {platform} ({reward:.2f}৳)\n"
                        f"Username: `{acc_user}`\n"
                        f"Password: `{acc_pass}`\n"
                        f"2FA Key: `{two_fa_key}`\n"
                        f"2FA Code: `{two_fa_code}`\n"
                        f"Cookies: `{cook_preview}`\n\n"
                        f"সম্পূর্ণ দেখতে: `/view_acc {sub_id}`\n"
                        f"`/approve_acc {sub_id}` | `/reject_acc {sub_id}`"
                    ),
                    parse_mode="Markdown",
                )
            except Exception:
                pass
        return

    if text in ["▶️ কিভাবে কাজ করব", "▶️ How to Work"]:
        tut_url = context.user_data.get("tutorial_link") or get_setting("tutorial_url", "https://t.me/AdminSupport")
        await update.message.reply_text(
            f"📖 **কিভাবে কাজ করবেন:**\n\n"
            f"১. বট থেকে দেওয়া **Username** ও **Password** কপি করে অ্যাকাউন্ট খুলুন।\n"
            f"২. অ্যাকাউন্টের Security সেটিংস থেকে **2FA (Authenticator App)** চালু করুন।\n"
            f"৩. নিচের **🔐 2FA Set** বাটনে ক্লিক করে আপনার 2FA Secret Key দিন।\n"
            f"৪. বট 2FA কোড জেনারেট করে দিলে **🍪 একাউন্ট কুকিজ বসান** বাটনে কুকিজ দিন এবং **✅ সাবমিট করুন** বাটনে চাপুন।\n\n"
            f"🎥 ভিডিও টিউটোরিয়াল / গাইড: {tut_url}",
            parse_mode="Markdown",
        )
        return

    # নরমাল (ম্যানুয়াল) অ্যাকাউন্ট সাবমিশন ফ্লো
    if state == "awaiting_normal_username":
        context.user_data["normal_username"] = text
        context.user_data["state"] = "awaiting_normal_password"
        await update.message.reply_text("এখন অ্যাকাউন্টের **Password** দিন:", parse_mode="Markdown")
        return

    if state == "awaiting_normal_password":
        platform = context.user_data.get("task_title", "Account")
        acc_user = context.user_data.get("normal_username", "")
        acc_pass = text
        reward = float(context.user_data.get("task_rate_bdt", 0.0))
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO account_submissions
            (user_id, platform, task_type, account_username, account_password, reward, status, created_at)
            VALUES (?, ?, 'normal', ?, ?, ?, 'pending', ?)
            """,
            (user.id, platform, acc_user, acc_pass, reward, now),
        )
        sub_id = cur.lastrowid
        conn.commit()
        conn.close()

        context.user_data.clear()
        await update.message.reply_text(
            f"⏳ অ্যাডমিন প্যানেলে এটি পাঠানো হয়েছে!\n*{platform}* অ্যাকাউন্ট (#{sub_id}) সাবমিট হয়েছে।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"📥 নতুন অ্যাকাউন্ট সাবমিশন (#{sub_id})\n"
                        f"ইউজার: `{user.id}` (@{user.username or 'N/A'})\n"
                        f"টাস্ক: {platform} ({reward:.2f}৳)\n"
                        f"ইউজারনেম: `{acc_user}`\n"
                        f"পাসওয়ার্ড: `{acc_pass}`\n\n"
                        f"`/approve_acc {sub_id}` | `/reject_acc {sub_id}`"
                    ),
                    parse_mode="Markdown",
                )
            except Exception:
                pass
        return

    # ---------- ২) উইথড্র স্টেটসমূহ ----------
    if state == "awaiting_withdraw_number":
        method = context.user_data.get("wd_method")
        context.user_data["wd_number"] = text
        context.user_data["state"] = "awaiting_withdraw_amount"
        await update.message.reply_text(f"{method} অ্যাকাউন্টে কত টাকা উত্তোলন করতে চান? (সংখ্যা লিখুন)")
        return

    if state == "awaiting_withdraw_amount":
        try:
            amount = float(text)
            if amount <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("❌ সঠিক পরিমাণ টাকা লিখুন (যেমন: 50)।")
            return

        method = context.user_data.get("wd_method")
        number = context.user_data.get("wd_number")

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT balance FROM users WHERE user_id = ?", (user.id,))
        row = cur.fetchone()
        balance = float(row[0]) if row else 0.0

        if amount > balance:
            conn.close()
            await update.message.reply_text(f"❌ পর্যাপ্ত ব্যালেন্স নেই। বর্তমান ব্যালেন্স: {balance:.2f} টাকা।")
            return

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user.id))
        cur.execute(
            """
            INSERT INTO withdrawals (user_id, method, account_number, amount, status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (user.id, method, number, amount, now),
        )
        wd_id = cur.lastrowid
        conn.commit()
        conn.close()

        context.user_data.clear()
        await update.message.reply_text(
            f"⏳ অ্যাডমিন প্যানেলে এটি পাঠানো হয়েছে! (#{wd_id})\n"
            f"মেথড: {method}\nনম্বর: `{number}`\nপরিমাণ: {amount:.2f} টাকা",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"💳 নতুন উত্তোলন রিকোয়েস্ট (#{wd_id})\n"
                        f"ইউজার: `{user.id}` (@{user.username or 'N/A'})\n"
                        f"মেথড: {method}\nনম্বর: `{number}`\nপরিমাণ: {amount:.2f} টাকা\n\n"
                        f"`/approve_wd {wd_id}` | `/reject_wd {wd_id}`"
                    ),
                    parse_mode="Markdown",
                )
            except Exception:
                pass
        return

    # ---------- ৩) Admin স্টেটসমূহ ----------
    if is_admin(user.id):
        if state == "admin_add_subtask_platform":
            context.user_data["st_platform"] = text
            context.user_data["state"] = "admin_add_subtask_title"
            await update.message.reply_text("📝 সাব-টাস্কের **নাম** লিখুন (যেমন: `Twitter 2FA+Cook`):", parse_mode="Markdown")
            return

        if state == "admin_add_subtask_title":
            context.user_data["st_title"] = text
            context.user_data["state"] = "admin_add_subtask_rate_bdt"
            await update.message.reply_text("💰 কাজের **রেট (টাকায়)** লিখুন (যেমন: `5.70`):", parse_mode="Markdown")
            return

        if state == "admin_add_subtask_rate_bdt":
            try:
                rate_bdt = float(text)
            except ValueError:
                await update.message.reply_text("❌ সঠিক সংখ্যা লিখুন (যেমন: `5.70`)।", parse_mode="Markdown")
                return
            context.user_data["st_rate_bdt"] = rate_bdt
            context.user_data["state"] = "admin_add_subtask_rate_usd"
            await update.message.reply_text("💵 কাজের **রেট (USD ডলারে)** লিখুন (যেমন: `0.043` বা না থাকলে `0`):", parse_mode="Markdown")
            return

        if state == "admin_add_subtask_rate_usd":
            try:
                rate_usd = float(text)
            except ValueError:
                await update.message.reply_text("❌ সঠিক সংখ্যা লিখুন (যেমন: `0.043`)।", parse_mode="Markdown")
                return
            context.user_data["st_rate_usd"] = rate_usd
            context.user_data["state"] = "admin_add_subtask_mode"
            await update.message.reply_text(
                "⚙️ টাস্ক টাইপ লিখুন:\n"
                "`1` = বট থেকে অটো ইউজারনেম/পাসওয়ার্ড + 2FA Set + Cookies\n"
                "`2` = ইউজার নিজে ইউজারনেম/পাসওয়ার্ড দেবে",
                parse_mode="Markdown",
            )
            return

        if state == "admin_add_subtask_mode":
            mode = "auto_2fa_cook" if text.strip() == "1" else "normal"
            plat = context.user_data.get("st_platform", "Twitter")
            title = context.user_data.get("st_title", "New Task")
            rbdt = context.user_data.get("st_rate_bdt", 0.0)
            rusd = context.user_data.get("st_rate_usd", 0.0)

            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO sub_tasks (platform, title, rate_bdt, rate_usd, task_mode)
                VALUES (?, ?, ?, ?, ?)
                """,
                (plat, title, rbdt, rusd, mode),
            )
            tid = cur.lastrowid
            conn.commit()
            conn.close()

            context.user_data.clear()
            await update.message.reply_text(
                f"✅ **নতুন সাব-টাস্ক যোগ হয়েছে!**\n"
                f"ID: `#{tid}`\nক্যাটাগরি: {plat}\nনাম: {title}\nরেট: {rbdt:.2f} ৳ (${rusd:.3f})\nমোড: `{mode}`",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return

        if state == "admin_add_prod_name":
            context.user_data["prod_name"] = text
            context.user_data["state"] = "admin_add_prod_price"
            await update.message.reply_text("💰 প্রোডাক্টের **দাম (টাকায়)** লিখুন (যেমন: `100`):", parse_mode="Markdown")
            return

        if state == "admin_add_prod_price":
            try:
                price = float(text)
                if price < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text("❌ সঠিক সংখ্যায় দাম লিখুন (যেমন: `150`)।", parse_mode="Markdown")
                return
            context.user_data["prod_price"] = price
            context.user_data["state"] = "admin_add_prod_stock"
            await update.message.reply_text("📦 **স্টক সংখ্যা** লিখুন (যেমন: `10`):", parse_mode="Markdown")
            return

        if state == "admin_add_prod_stock":
            try:
                stock = int(text)
                if stock < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text("❌ সঠিক পূর্ণসংখ্যা লিখুন (যেমন: `10`)।", parse_mode="Markdown")
                return
            context.user_data["prod_stock"] = stock
            context.user_data["state"] = "admin_add_prod_desc"
            await update.message.reply_text("📝 প্রোডাক্টের **সংক্ষিপ্ত বিবরণ** লিখুন (না থাকলে `না` লিখুন):", parse_mode="Markdown")
            return

        if state == "admin_add_prod_desc":
            desc = "" if text in ["না", "no", "NO", "-"] else text
            pname = context.user_data.get("prod_name", "Product")
            pprice = context.user_data.get("prod_price", 0.0)
            pstock = context.user_data.get("prod_stock", 0)
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO products (name, price, description, stock, is_active, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (pname, pprice, desc, pstock, now),
            )
            pid = cur.lastrowid
            conn.commit()
            conn.close()

            context.user_data.clear()
            await update.message.reply_text(
                f"✅ **প্রোডাক্ট সফলভাবে যোগ হয়েছে!**\n"
                f"ID: `#{pid}`\nনাম: {pname}\nদাম: {pprice:.2f} টাকা\nস্টক: {pstock} টি\nবিবরণ: {desc or 'নেই'}",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return

        if state == "admin_set_bonus":
            try:
                val = float(text)
                if val < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text("❌ সঠিক সংখ্যা লিখুন।")
                return
            set_refer_bonus(val)
            context.user_data.clear()
            await update.message.reply_text(f"✅ রেফার বোনাস *{val:.2f} টাকা* হয়েছে।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if state == "admin_add_method":
            msg = f"✅ নতুন পেমেন্ট মেথড *{text}* যোগ হয়েছে।" if add_payment_method(text) else "⚠️ আগে থেকেই আছে।"
            context.user_data.clear()
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if state == "admin_set_user_balance":
            parts = text.split()
            if len(parts) != 2:
                await update.message.reply_text("❌ ফরম্যাট: `USER_ID AMOUNT`", parse_mode="Markdown")
                return
            try:
                target_id = int(parts[0])
                new_bal = float(parts[1])
            except ValueError:
                await update.message.reply_text("❌ সঠিক ID ও ব্যালেন্স দিন।")
                return
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_bal, target_id))
            updated = cur.rowcount
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text(
                f"✅ ইউজার `{target_id}` ব্যালেন্স *{new_bal:.2f} টাকা*।" if updated else "❌ ID পাওয়া যায়নি।",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return

        if state == "admin_acc_decision":
            parts = text.split()
            if len(parts) != 2 or parts[0].lower() not in ["approve", "reject"]:
                await update.message.reply_text("❌ লিখুন: `approve ID` বা `reject ID`", parse_mode="Markdown")
                return
            context.user_data.clear()
            await process_account_decision(update, context, parts[1], "approved" if parts[0].lower() == "approve" else "rejected")
            return

        if state == "admin_wd_decision":
            parts = text.split()
            if len(parts) != 2 or parts[0].lower() not in ["approve", "reject"]:
                await update.message.reply_text("❌ লিখুন: `approve ID` বা `reject ID`", parse_mode="Markdown")
                return
            context.user_data.clear()
            await process_withdraw_decision(update, context, parts[1], "approved" if parts[0].lower() == "approve" else "rejected")
            return

    # ---------- ৪) মূল Reply Keyboard বাটন হ্যান্ডলিং ----------
    if text in ["📋 কাজ", "📋 Tasks"]:
        await update.message.reply_text(
            "🖍 **যেকোনো একটি কাজ সিলেক্ট করুন** 🔻",
            parse_mode="Markdown",
            reply_markup=platform_keyboard(user.id),
        )
        return

    # প্ল্যাটফর্ম বাটন সিলেক্ট
    for plat in get_distinct_platforms():
        if text.endswith(f"{plat} কাজ") or text.endswith(f"{plat} Task"):
            platform_bn = {"Twitter": "টুইটার কাজ", "Gmail": "জিমেইল কাজ", "Instagram": "ইনস্টাগ্রাম কাজ"}.get(plat, f"{plat} কাজ")
            icon = {"Twitter": "𝕏", "Gmail": "📧", "Instagram": "📸"}.get(plat, "🔹")
            await update.message.reply_text(
                f"{icon} **{platform_bn}**\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🟩 **নিচের কাজটি সিলেক্ট করুন** ⬇️",
                parse_mode="Markdown",
                reply_markup=subtask_keyboard(plat, user.id),
            )
            return

    # সাব-টাস্ক বাটন সিলেক্ট
    for _, plat, title, rate_bdt, rate_usd, mode, tut_link in get_sub_tasks():
        expected_usd = f"{title} ({rate_bdt:.2f} ৳) | (${rate_usd:.3f})"
        expected_bdt = f"{title} ({rate_bdt:.2f} ৳)"
        if text in [expected_usd, expected_bdt]:
            context.user_data["task_platform"] = plat
            context.user_data["task_title"] = title
            context.user_data["task_rate_bdt"] = rate_bdt
            context.user_data["tutorial_link"] = tut_link

            if mode in ["auto_2fa", "auto_2fa_cook"]:
                gen_user = generate_random_username(plat)
                gen_pass = generate_random_password()
                context.user_data["gen_username"] = gen_user
                context.user_data["gen_password"] = gen_pass
                context.user_data["state"] = "awaiting_2fa_set_click"

                icon = {"Twitter": "𝕏", "Gmail": "📧", "Instagram": "📸"}.get(plat, "🔹")
                await update.message.reply_text(
                    f"{icon} **{title} কাজ**\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n\n"
                    f"👤 **Username:** `{gen_user}`\n"
                    f"🛡 **Password:** `{gen_pass}`\n\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"✅ **উপরের ইউজারনেম ও পাসওয়ার্ড দিয়ে {plat} অ্যাকাউন্ট খুলুন, তারপর 2FA (Authenticator অ্যাপ) চালু করুন।**\n\n"
                    f"🟩 **এরপর নিচের 2FA Set বাটনে ক্লিক করুন** 🔻",
                    parse_mode="Markdown",
                    reply_markup=two_fa_set_keyboard(user.id),
                )
            else:
                context.user_data["state"] = "awaiting_normal_username"
                await update.message.reply_text(
                    f"আপনি *{title}* ({rate_bdt:.2f} ৳) সিলেক্ট করেছেন।\nঅ্যাকাউন্টের **Username / Email** লিখুন:",
                    parse_mode="Markdown",
                )
            return

    # প্রোডাক্ট / প্রক্সি লিস্ট
    if text in ["🆕 প্রক্সি কিনুন", "🆕 Buy Proxy", "🌐 প্রক্সি / প্রোডাক্ট কিনুন", "🌐 Buy Proxy / Products"]:
        products = [p for p in get_active_products() if p[4] > 0]
        if not products:
            await update.message.reply_text(
                "📦 বর্তমানে কোনো প্রক্সি/প্রোডাক্ট স্টকে নেই। পরে আবার চেষ্টা করুন।",
                reply_markup=main_keyboard(user.id),
            )
            return
        msg = "🛒 **উপলব্ধ প্রক্সি ও প্রোডাক্ট তালিকা:**\n\n"
        for pid, name, price, desc, stock in products:
            msg += f"• **#{pid} {name}** — *{price:.2f}৳* (স্টক: {stock})\n"
            if desc:
                msg += f"  _{desc}_\n"
        msg += "\nকিনতে নিচের বাটনে ক্লিক করুন:"
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=products_keyboard(user.id))
        return

    # প্রোডাক্ট কেনার বাটন
    if text.startswith("🛒 #"):
        try:
            pid = int(text.split()[1].replace("#", ""))
        except (IndexError, ValueError):
            await update.message.reply_text("❌ সঠিক প্রোডাক্ট নির্বাচন করুন।")
            return

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT name, price, stock FROM products WHERE id = ? AND is_active = 1", (pid,))
        prow = cur.fetchone()
        if not prow or prow[2] <= 0:
            conn.close()
            await update.message.reply_text("❌ দুঃখিত, এই প্রোডাক্টটি স্টক আউট হয়ে গেছে।", reply_markup=main_keyboard(user.id))
            return
        pname, pprice, pstock = prow
        cur.execute("SELECT balance FROM users WHERE user_id = ?", (user.id,))
        urow = cur.fetchone()
        ubal = float(urow[0]) if urow else 0.0
        if ubal < pprice:
            conn.close()
            await update.message.reply_text(
                f"❌ পর্যাপ্ত ব্যালেন্স নেই!\nপ্রোডাক্টের দাম: *{pprice:.2f}৳*\nআপনার ব্যালেন্স: *{ubal:.2f}৳*",
                parse_mode="Markdown",
                reply_markup=main_keyboard(user.id),
            )
            return

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (pprice, user.id))
        cur.execute("UPDATE products SET stock = stock - 1 WHERE id = ?", (pid,))
        cur.execute(
            """
            INSERT INTO product_orders (user_id, product_id, product_name, price, status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (user.id, pid, pname, pprice, now),
        )
        oid = cur.lastrowid
        conn.commit()
        conn.close()

        await update.message.reply_text(
            f"✅ **অর্ডার সফল হয়েছে!**\nঅর্ডার ID: `#{oid}`\nপ্রোডাক্ট: {pname}\nকাটা হয়েছে: {pprice:.2f}৳\n\nএডমিন দ্রুত ডেলিভারি করে দেবেন।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"🛍 **নতুন প্রোডাক্ট অর্ডার (#{oid})**\n"
                        f"ইউজার: `{user.id}` (@{user.username or 'N/A'})\n"
                        f"প্রোডাক্ট: {pname} (`#{pid}`)\nমূল্য: {pprice:.2f}৳\n\n"
                        f"ডেলিভার করতে: `/deliver {oid} তথ্য`\nবাতিল/রিফান্ড: `/cancel_order {oid}`"
                    ),
                    parse_mode="Markdown",
                )
            except Exception:
                pass
        return

    if text in ["💰 ব্যালেন্স", "💰 Balance"]:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT balance, refer_count FROM users WHERE user_id = ?", (user.id,))
        row = cur.fetchone()
        bal = float(row[0]) if row else 0.0
        ref_cnt = int(row[1]) if row else 0

        cur.execute("SELECT COALESCE(SUM(amount), 0.0) FROM withdrawals WHERE user_id = ? AND status = 'pending'", (user.id,))
        pending_wd = float(cur.fetchone()[0] or 0.0)

        cur.execute("SELECT COALESCE(SUM(reward), 0.0), COUNT(*) FROM account_submissions WHERE user_id = ? AND status = 'approved'", (user.id,))
        inc_row = cur.fetchone()
        total_income = float(inc_row[0] or 0.0)
        completed_tasks = int(inc_row[1] or 0)

        cur.execute("SELECT COUNT(*) FROM account_submissions WHERE user_id = ? AND status = 'pending'", (user.id,))
        review_count = int(cur.fetchone()[0] or 0)
        conn.close()

        bal_usd = bal / USD_RATE
        pending_wd_usd = pending_wd / USD_RATE
        total_inc_usd = total_income / USD_RATE

        lang = get_user_lang(user.id)
        if lang == "en":
            bal_msg = (
                f"💰 **Your Account Balance:**\n"
                f"━━━━━━━━━━━━━━━━━━━━\n\n"
                f"💵 Balance: *{bal:.2f} BDT* (`${bal_usd:.3f}`)\n"
                f"⏳ Pending Withdraw: *{pending_wd:.2f} BDT* (`${pending_wd_usd:.3f}`)\n"
                f"💲 Total Income: *{total_income:.2f} BDT* (`${total_inc_usd:.3f}`)\n\n"
                f"✅ Completed Tasks: *{completed_tasks}*\n"
                f"⏳ In Review: *{review_count}*\n"
                f"👥 Referrals: *{ref_cnt}*"
            )
        else:
            bal_msg = (
                f"💰 **আপনার অ্যাকাউন্ট ব্যালেন্স:**\n"
                f"━━━━━━━━━━━━━━━━━━━━\n\n"
                f"💵 ব্যালেন্স: *{bal:.2f} BDT* (`${bal_usd:.3f}`)\n"
                f"⏳ পেন্ডিং উইথড্র: *{pending_wd:.2f} BDT* (`${pending_wd_usd:.3f}`)\n"
                f"💲 মোট ইনকাম: *{total_income:.2f} BDT* (`${total_inc_usd:.3f}`)\n\n"
                f"✅ সম্পন্ন কাজ: *{completed_tasks} টি*\n"
                f"⏳ রিভিউতে আছে: *{review_count} টি*\n"
                f"👥 মোট রেফারেল: *{ref_cnt} জন*"
            )
        await update.message.reply_text(bal_msg, parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        return

    if text in ["💼 উত্তোলন", "💼 Withdraw"]:
        await update.message.reply_text("উত্তোলন মেথড সিলেক্ট করুন:", reply_markup=withdraw_method_keyboard(user.id))
        return

    if text in get_payment_methods():
        context.user_data["wd_method"] = text
        context.user_data["state"] = "awaiting_withdraw_number"
        await update.message.reply_text(f"আপনার *{text}* নম্বর/অ্যাকাউন্ট লিখুন:", parse_mode="Markdown")
        return

    if text in ["🛟 সাপোর্ট", "🛟 Support"]:
        support = get_setting("support_contact", "@AdminSupport")
        await update.message.reply_text(f"🛟 সাপোর্টের জন্য যোগাযোগ করুন: {support}", reply_markup=main_keyboard(user.id))
        return

    if text in ["👥 আমার রেফারেল", "👥 My Referrals"]:
        bot_username = (await context.bot.get_me()).username
        ref_link = f"https://t.me/{bot_username}?start={user.id}"
        bonus = get_refer_bonus()
        lock_msg = (
            "\n🔒 রেফার বোনাস আনলক করতে ইউজারের ১টি অ্যাকাউন্ট Approve হতে হবে।"
            if is_refer_lock_enabled()
            else "\n✅ রেফারের সাথে সাথেই বোনাস যোগ হবে।"
        )
        await update.message.reply_text(
            f"👥 আপনার রেফারেল লিংক:\n`{ref_link}`\n\nপ্রতি রেফারে *{bonus:.2f} টাকা*।{lock_msg}",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )
        return

    if text in ["🆕 আমি নতুন", "🆕 I am New"]:
        await update.message.reply_text(
            "🆕 **নতুনদের গাইড:**\n"
            "1. 📋 কাজ থেকে Twitter / Gmail / Instagram সিলেক্ট করুন।\n"
            "2. বট থেকে দেওয়া Username ও Password দিয়ে অ্যাকাউন্ট খুলে 2FA চালু করুন।\n"
            "3. 🔐 2FA Set বাটনে 2FA Key বসালে 2FA কোড জেনারেট হবে।\n"
            "4. এরপর 🍪 একাউন্ট কুকিজ বসান বাটনে কুকিজ দিয়ে ✅ সাবমিট করুন।\n"
            "5. 💼 উত্তোলন থেকে বিকাশ/নগদে টাকা নিন।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )
        return

    if text in ["🌍 ভাষা পরিবর্তন", "🌍 Change Language"]:
        current = get_user_lang(user.id)
        new_lang = "en" if current == "bn" else "bn"
        set_user_lang(user.id, new_lang)
        msg = "🌍 Language switched to **English**." if new_lang == "en" else "🌍 ভাষা **বাংলা** করা হয়েছে।"
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        return

    # ---------- ৫) Admin Dashboard বাটনসমূহ ----------
    if text == "🛠 Admin Dashboard":
        if not is_admin(user.id):
            await update.message.reply_text("⛔ শুধুমাত্র এডমিন এই মেনু ব্যবহার করতে পারবেন।")
            return
        await update.message.reply_text("🛠 **Admin Dashboard**", parse_mode="Markdown", reply_markup=admin_keyboard())
        return

    if is_admin(user.id):
        if text == "➕ সাব-টাস্ক যোগ করুন":
            context.user_data["state"] = "admin_add_subtask_platform"
            await update.message.reply_text(
                "📂 প্ল্যাটফর্ম ক্যাটাগরির নাম লিখুন (যেমন: `Twitter`, `Gmail`, `Instagram`):",
                parse_mode="Markdown",
            )
            return

        if text == "📋 সাব-টাস্ক তালিকা":
            tasks = get_sub_tasks()
            if not tasks:
                await update.message.reply_text("কোনো সাব-টাস্ক নেই।", reply_markup=admin_keyboard())
                return
            msg = "📋 **সব সাব-টাস্ক:**\n\n"
            for tid, plat, title, rbdt, rusd, mode, _ in tasks:
                msg += f"• `#{tid}` [{plat}] {title} — {rbdt:.2f}৳ (${rusd:.3f}) | `{mode}`\n  মুছতে: `/del_task {tid}`\n"
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "➕ প্রোডাক্ট যোগ করুন":
            context.user_data["state"] = "admin_add_prod_name"
            await update.message.reply_text("🆕 নতুন প্রোডাক্টের **নাম** লিখুন (যেমন: `USA Residential Proxy`):", parse_mode="Markdown")
            return

        if text == "📦 প্রোডাক্ট তালিকা / মুছুন":
            prods = get_active_products()
            if not prods:
                await update.message.reply_text("কোনো প্রোডাক্ট যোগ করা হয়নি।", reply_markup=admin_keyboard())
                return
            msg = "📦 **সব প্রোডাক্ট:**\n\n"
            for pid, name, price, desc, stock in prods:
                msg += f"• `#{pid}` {name} | {price:.2f}৳ | স্টক: {stock}\n  মুছতে: `/del_prod {pid}`\n"
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "🛍 পেন্ডিং অর্ডার":
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT id, user_id, product_name, price FROM product_orders WHERE status = 'pending' ORDER BY id DESC LIMIT 10"
            ).fetchall()
            conn.close()
            if not rows:
                await update.message.reply_text("কোনো পেন্ডিং অর্ডার নেই।", reply_markup=admin_keyboard())
                return
            msg = "🛍 **পেন্ডিং অর্ডারসমূহ:**\n\n"
            for r in rows:
                msg += f"#{r[0]} | User `{r[1]}` | {r[2]} ({r[3]:.2f}৳)\n  `/deliver {r[0]} তথ্য` | `/cancel_order {r[0]}`\n"
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "⚙️ রেফার বোনাস সেট":
            context.user_data["state"] = "admin_set_bonus"
            await update.message.reply_text(f"বর্তমান বোনাস: *{get_refer_bonus():.2f} টাকা*\nনতুন বোনাস লিখুন:", parse_mode="Markdown")
            return

        if text in ["🔓 রেফার লক: চালু", "🔒 রেফার লক: বন্ধ"]:
            new_state = not is_refer_lock_enabled()
            set_refer_lock(new_state)
            await update.message.reply_text(f"✅ রেফার লক এখন *{'চালু' if new_state else 'বন্ধ'}*।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "➕ পেমেন্ট মেথড যোগ":
            context.user_data["state"] = "admin_add_method"
            await update.message.reply_text("নতুন পেমেন্ট মেথডের নাম লিখুন:")
            return

        if text == "💵 ইউজার ব্যালেন্স সেট":
            context.user_data["state"] = "admin_set_user_balance"
            await update.message.reply_text("ফরম্যাট: `USER_ID NEW_BALANCE`", parse_mode="Markdown")
            return

        if text == "✅ অ্যাকাউন্ট Approve/Reject":
            context.user_data["state"] = "admin_acc_decision"
            await update.message.reply_text("লিখুন: `approve ID` বা `reject ID`", parse_mode="Markdown")
            return

        if text == "🧾 উইথড্র Approve/Reject":
            context.user_data["state"] = "admin_wd_decision"
            await update.message.reply_text("লিখুন: `approve ID` বা `reject ID`", parse_mode="Markdown")
            return

        if text == "📋 পেন্ডিং অ্যাকাউন্ট":
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT id, user_id, platform, account_username, two_fa_key, cookies_data FROM account_submissions WHERE status = 'pending' ORDER BY id DESC LIMIT 10"
            ).fetchall()
            conn.close()
            if not rows:
                await update.message.reply_text("কোনো পেন্ডিং অ্যাকাউন্ট নেই।", reply_markup=admin_keyboard())
                return
            lines = []
            for r in rows:
                cook_icon = "✅" if r[5] else "❌"
                lines.append(
                    f"#{r[0]} | {r[2]} | `{r[1]}` | `{r[3]}` | 2FA: `{r[4] or 'N/A'}` | Cook: {cook_icon} (`/view_acc {r[0]}`)"
                )
            msg = "\n".join(lines)
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "💳 পেন্ডিং উইথড্র":
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT id, user_id, method, account_number, amount FROM withdrawals WHERE status = 'pending' ORDER BY id DESC LIMIT 10"
            ).fetchall()
            conn.close()
            if not rows:
                await update.message.reply_text("কোনো পেন্ডিং উইথড্র নেই।", reply_markup=admin_keyboard())
                return
            msg = "\n".join([f"#{r[0]} | `{r[1]}` | {r[2]} | `{r[3]}` | {r[4]:.2f} টাকা" for r in rows])
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "📊 বট স্ট্যাটাস":
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            total_users = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            total_subs = cur.execute("SELECT COUNT(*) FROM account_submissions").fetchone()[0]
            pending_wd = cur.execute("SELECT COUNT(*) FROM withdrawals WHERE status = 'pending'").fetchone()[0]
            total_prods = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            pending_orders = cur.execute("SELECT COUNT(*) FROM product_orders WHERE status = 'pending'").fetchone()[0]
            conn.close()
            await update.message.reply_text(
                f"📊 ইউজার: {total_users} | সাবমিশন: {total_subs} | পেন্ডিং উইথড্র: {pending_wd} | প্রোডাক্ট: {total_prods} | পেন্ডিং অর্ডার: {pending_orders} | বোনাস: {get_refer_bonus():.2f}৳",
                reply_markup=admin_keyboard(),
            )
            return

    await update.message.reply_text("নিচের Reply Keyboard বাটন ব্যবহার করুন অথবা /start চাপুন।", reply_markup=main_keyboard(user.id))


# ==========================================
# ৭. অ্যাপ্লিকেশন রান
# ==========================================
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("approve_acc", approve_acc_cmd))
    app.add_handler(CommandHandler("reject_acc", reject_acc_cmd))
    app.add_handler(CommandHandler("view_acc", view_acc_cmd))
    app.add_handler(CommandHandler("approve_wd", approve_wd_cmd))
    app.add_handler(CommandHandler("reject_wd", reject_wd_cmd))
    app.add_handler(CommandHandler("del_prod", del_prod_cmd))
    app.add_handler(CommandHandler("del_task", del_task_cmd))
    app.add_handler(CommandHandler("deliver", deliver_order_cmd))
    app.add_handler(CommandHandler("cancel_order", cancel_order_cmd))
    app.add_handler(CommandHandler("edit_task", edit_task_cmd))
    app.add_handler(CommandHandler("edit_prod", edit_prod_cmd))
    app.add_handler(CommandHandler("set_channel", set_channel_cmd))
    app.add_handler(CommandHandler("set_support", set_support_cmd))
    app.add_handler(CallbackQueryHandler(copy_2fa_callback, pattern=r"^copy_2fa:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
