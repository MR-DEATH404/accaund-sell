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
    first_parts = [
        "james", "alex", "david", "nurmomin", "lucas", "noah",
        "liam", "ethan", "mason", "logan", "ryan", "aris", "farhan",
    ]
    mid_parts = ["ceie", "khan", "pro", "dev", "bd", "max", "star", "zone", "hub"]
    num = random.randint(10, 99)
    return f"{random.choice(first_parts)}{random.choice(mid_parts)}{num}"


def generate_random_password() -> str:
    words = ["Nurmomin", "Future", "Master", "Secure", "Hunter", "Alpha", "Tiger", "Power"]
    symbols = ["@", "#", "$", "&"]
    num = random.randint(10, 99)
    return f"{random.choice(words)}{random.choice(symbols)}{num}"


def generate_6digit_2fa_code() -> str:
    return "".join(random.choices(string.digits, k=6))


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
    commands = [BotCommand("start", "বট শুরু করুন ও প্রধান মেনু দেখুন")]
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
    channel_url = get_setting("channel_url", "https://t.me/AdminSupport")
    channel_markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 অফিসিয়াল চ্যানেল" if lang != "en" else "📢 Official Channel", url=channel_url)]
    ])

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

    await update.message.reply_text(welcome_text, parse_mode="Markdown", reply_markup=channel_markup)
    await update.message.reply_text("🏢 **প্রধান মেনু:**", parse_mode="Markdown", reply_markup=main_keyboard(user.id))


# ==========================================
# ৫. এডমিন কমান্ডসমূহ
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
            text=f"🎉 আপনার অর্ডার **#{oid}** ({pname}) ডেলিভার হয়েছে!\n\n📦 ডেলিভারি তথ্য:\n`{delivery_data}`",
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

    if text in ["❌ বাতিল", "❌ Cancel"]:
        context.user_data.clear()
        await update.message.reply_text("🏢 আপনাকে প্রধান মেনুতে ফিরিয়ে আনা হয়েছে!", reply_markup=main_keyboard(user.id))
        return

    if text in ["⬅️ ফিরে যান", "⬅️ Go Back", "⬅️ Back"]:
        context.user_data.clear()
        await update.message.reply_text(
            "🖍 **যেকোনো একটি কাজ সিলেক্ট করুন** 🔻",
            parse_mode="Markdown",
            reply_markup=platform_keyboard(user.id),
        )
        return

    # ---------- ১) 2FA Set -> কোড ও কপি বাটন -> কুকিজ -> সাবমিট ----------
    if text in ["🔐 2FA Set", "2FA Set"]:
        if state not in ["awaiting_2fa_set_click", "awaiting_2fa_submit"]:
            await update.message.reply_text("⚠️ আগে 📋 কাজ থেকে একটি টাস্ক সিলেক্ট করুন।", reply_markup=main_keyboard(user.id))
            return
        context.user_data["state"] = "awaiting_2fa_key_input"
        await update.message.reply_text(
            "☑️ **2FA Key টি দিন:** ⤵️\n_(যেমন: `7GBTPTDE6WEC65YH`)_",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup([[styled_btn("❌ বাতিল", "danger")]], resize_keyboard=True),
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
            reply_markup=ReplyKeyboardMarkup([[styled_btn("❌ বাতিল", "danger")]], resize_keyboard=True),
        )
        return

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
            f"⚠️ গুরুত্বপূর্ণ: রিপোর্ট আসার আগে অ্যাকাউন্টের পাসওয়ার্ড / 2FA পরিবর্তন করবেন না।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )

        cook_preview = (cookies_data[:80] + "...") if len(cookies_data) > 80 else cookies_data
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"📥 নতুন 2FA+Cookies সাবমিশন (#{sub_id})\n"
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
            f"১. বট থেকে দেওয়া Username ও Password দিয়ে অ্যাকাউন্ট খুলুন।\n"
            f"২. 2FA চালু করে 🔐 2FA Set বাটনে 2FA Key দিন।\n"
            f"৩. কোড কপি করে অ্যাকাউন্টের কুকিজ পেস্ট করুন।\n\n"
            f"🎥 গাইড: {tut_url}",
            parse_mode="Markdown",
        )
        return

    # নরমাল সাবমিশন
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
        return

    # ---------- ২) উইথড্র ----------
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
        return

    # ---------- ৩) Admin স্টেটসমূহ ----------
    if is_admin(user.id):
        if state == "admin_add_subtask_platform":
            context.user_data["st_platform"] = text
            context.user_data["state"] = "admin_add_subtask_title"
            await update.message.reply_text("📝 সাব-টাস্কের **নাম** লিখুন:", parse_mode="Markdown")
            return
        if state == "admin_add_subtask_title":
            context.user_data["st_title"] = text
            context.user_data["state"] = "admin_add_subtask_rate_bdt"
            await update.message.reply_text("💰 কাজের **রেট (টাকায়)** লিখুন:", parse_mode="Markdown")
            return
        if state == "admin_add_subtask_rate_bdt":
            context.user_data["st_rate_bdt"] = float(text)
            context.user_data["state"] = "admin_add_subtask_rate_usd"
            await update.message.reply_text("💵 কাজের **রেট (USD)** লিখুন:", parse_mode="Markdown")
            return
        if state == "admin_add_subtask_rate_usd":
            context.user_data["st_rate_usd"] = float(text)
            context.user_data["state"] = "admin_add_subtask_mode"
            await update.message.reply_text("⚙️ মোড লিখুন (`1` = auto_2fa_cook, `2` = normal):", parse_mode="Markdown")
            return
        if state == "admin_add_subtask_mode":
            mode = "auto_2fa_cook" if text.strip() == "1" else "normal"
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO sub_tasks (platform, title, rate_bdt, rate_usd, task_mode) VALUES (?, ?, ?, ?, ?)",
                (
                    context.user_data.get("st_platform", "Twitter"),
                    context.user_data.get("st_title", "New Task"),
                    context.user_data.get("st_rate_bdt", 0.0),
                    context.user_data.get("st_rate_usd", 0.0),
                    mode,
                ),
            )
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text("✅ সাব-টাস্ক যোগ হয়েছে!", reply_markup=admin_keyboard())
            return

        if state == "admin_set_bonus":
            set_refer_bonus(float(text))
            context.user_data.clear()
            await update.message.reply_text("✅ রেফার বোনাস আপডেট হয়েছে।", reply_markup=admin_keyboard())
            return
        if state == "admin_add_method":
            add_payment_method(text)
            context.user_data.clear()
            await update.message.reply_text("✅ পেমেন্ট মেথড যোগ হয়েছে।", reply_markup=admin_keyboard())
            return
        if state == "admin_set_user_balance":
            uid_s, bal_s = text.split()
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute("UPDATE users SET balance = ? WHERE user_id = ?", (float(bal_s), int(uid_s)))
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text("✅ ব্যালেন্স আপডেট হয়েছে।", reply_markup=admin_keyboard())
            return
        if state == "admin_acc_decision":
            act, sid = text.split()
            context.user_data.clear()
            await process_account_decision(update, context, sid, "approved" if act.lower() == "approve" else "rejected")
            return
        if state == "admin_wd_decision":
            act, wid = text.split()
            context.user_data.clear()
            await process_withdraw_decision(update, context, wid, "approved" if act.lower() == "approve" else "rejected")
            return

    # ---------- ৪) মূল মেনু বাটন ----------
    if text in ["📋 কাজ", "📋 Tasks"]:
        await update.message.reply_text(
            "🖍 **যেকোনো একটি কাজ সিলেক্ট করুন** 🔻",
            parse_mode="Markdown",
            reply_markup=platform_keyboard(user.id),
        )
        return

    for plat in get_distinct_platforms():
        if text.endswith(f"{plat} কাজ") or text.endswith(f"{plat} Task"):
            await update.message.reply_text(
                f"🟩 **নিচের কাজটি সিলেক্ট করুন** ⬇️",
                parse_mode="Markdown",
                reply_markup=subtask_keyboard(plat, user.id),
            )
            return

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

                await update.message.reply_text(
                    f"🔹 **{title} কাজ**\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"👤 **Username:** `{gen_user}`\n"
                    f"🛡 **Password:** `{gen_pass}`\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"✅ উপরের তথ্য দিয়ে {plat} অ্যাকাউন্ট খুলে 2FA চালু করুন।\n"
                    f"🟩 এরপর নিচের **2FA Set** বাটনে ক্লিক করুন 🔻",
                    parse_mode="Markdown",
                    reply_markup=two_fa_set_keyboard(user.id),
                )
            else:
                context.user_data["state"] = "awaiting_normal_username"
                await update.message.reply_text("অ্যাকাউন্টের **Username / Email** লিখুন:", parse_mode="Markdown")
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
        await update.message.reply_text(f"আপনার *{text}* নম্বর লিখুন:", parse_mode="Markdown")
        return

    if text in ["🛟 সাপোর্ট", "🛟 Support"]:
        await update.message.reply_text(f"🛟 সাপোর্ট: {get_setting('support_contact', '@AdminSupport')}", reply_markup=main_keyboard(user.id))
        return

    if text in ["👥 আমার রেফারেল", "👥 My Referrals"]:
        bot_username = (await context.bot.get_me()).username
        ref_link = f"https://t.me/{bot_username}?start={user.id}"
        await update.message.reply_text(f"👥 রেফারেল লিংক:\n`{ref_link}`", parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        return

    if text in ["🆕 আমি নতুন", "🆕 I am New"]:
        await update.message.reply_text("🆕 কাজ সিলেক্ট করে 2FA Key দিন → কোড কপি করুন → কুকিজ পেস্ট করুন।", reply_markup=main_keyboard(user.id))
        return

    if text in ["🌍 ভাষা পরিবর্তন", "🌍 Change Language"]:
        new_lang = "en" if get_user_lang(user.id) == "bn" else "bn"
        set_user_lang(user.id, new_lang)
        await update.message.reply_text("🌍 Language updated.", reply_markup=main_keyboard(user.id))
        return

    if text == "🛠 Admin Dashboard" and is_admin(user.id):
        await update.message.reply_text("🛠 **Admin Dashboard**", parse_mode="Markdown", reply_markup=admin_keyboard())
        return

    await update.message.reply_text("নিচের বাটন ব্যবহার করুন অথবা /start চাপুন।", reply_markup=main_keyboard(user.id))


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
    app.add_handler(CallbackQueryHandler(copy_2fa_callback, pattern=r"^copy_2fa:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
