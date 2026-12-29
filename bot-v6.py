import base64
import hashlib
import hmac
import io
import logging
import os
import random
import sqlite3
import string
import struct
import time
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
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
# ১. কনফিগারেশন
# ==========================================
BOT_TOKEN = "9016422567:AAHhM90CCZeYlqP8lIaPPRtM7MGowN6SveQ"
ADMIN_IDS = [5644709171]  # একাধিক এডমিন থাকলে কমা দিয়ে লিখুন: [5644709171, 987654321]
DB_PATH = "bot_data.db"
USD_RATE = 133.0  # 1 USD = 133 BDT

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
            is_banned INTEGER DEFAULT 0,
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

    # পুরনো DB সেফলি আপডেট করা
    for alter_sql in [
        "ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0",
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

    defaults = [
        ("refer_bonus", "5.0"),
        ("refer_lock", "1"),
        ("support_contact", "@AdminSupport"),
        ("tutorial_url", "https://t.me/AdminSupport"),
        ("channel_url", "https://t.me/AdminSupport"),
        ("proof_channel", ""),
        ("maintenance_mode", "0"),
        ("min_withdraw", "50.0"),
    ]
    for k, v in defaults:
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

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


def generate_pending_excel() -> tuple[io.BytesIO | None, int]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT id, user_id, platform, task_type, account_username, account_password,
               two_fa_key, two_fa_code, cookies_data, reward, status, created_at
        FROM account_submissions
        WHERE status = 'pending'
        ORDER BY id ASC
        """
    ).fetchall()
    conn.close()

    if not rows:
        return None, 0

    wb = Workbook()
    ws = wb.active
    ws.title = "Pending Accounts"

    headers = [
        "Submission ID", "User ID", "Platform/Task", "Task Type",
        "Username", "Password", "2FA Key", "2FA Code",
        "Cookies", "Reward (BDT)", "Status", "Submitted At",
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for r in rows:
        ws.append(list(r))

    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val_str = str(cell.value or "")
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = min(max_len + 3, 45)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer, len(rows)


def is_duplicate_submission(two_fa_key: str = "", cookies_data: str = "") -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    if two_fa_key:
        cur.execute("SELECT id FROM account_submissions WHERE two_fa_key = ?", (two_fa_key,))
        if cur.fetchone():
            conn.close()
            return True
    if cookies_data:
        cur.execute("SELECT id FROM account_submissions WHERE cookies_data = ?", (cookies_data,))
        if cur.fetchone():
            conn.close()
            return True
    conn.close()
    return False


def is_user_banned(user_id: int) -> bool:
    if is_admin(user_id):
        return False
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return bool(row and row[0] == 1)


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


def generate_totp_code(secret: str, period: int = 30, digits: int = 6) -> str:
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


def get_min_withdraw() -> float:
    return float(get_setting("min_withdraw", "50.0"))


def is_maintenance() -> bool:
    return get_setting("maintenance_mode", "0") == "1"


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
    if style:
        return KeyboardButton(text=text, api_kwargs={"style": style})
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
            [styled_btn("📜 My History", "primary"), styled_btn("🏆 Leaderboard", "success")],
            [styled_btn("🆕 Buy Proxy", "success"), styled_btn("🌍 Change Language", "danger")],
        ]
        if is_admin(user_id):
            rows.append([styled_btn("🛠 Admin Dashboard", "primary")])
    else:
        rows = [
            [styled_btn("💰 ব্যালেন্স", "primary"), styled_btn("📋 কাজ", "danger")],
            [styled_btn("💼 উত্তোলন", "success"), styled_btn("🛟 সাপোর্ট", "primary")],
            [styled_btn("👥 আমার রেফারেল", "primary"), styled_btn("🆕 আমি নতুন", "success")],
            [styled_btn("📜 আমার হিস্টোরি", "primary"), styled_btn("🏆 লিডারবোর্ড", "success")],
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
    maint_label = "🛠 মেইনটেন্যান্স: চালু" if is_maintenance() else "🟢 মেইনটেন্যান্স: বন্ধ"
    return ReplyKeyboardMarkup(
        [
            [styled_btn("📥 পেন্ডিং Excel (.xlsx)", "success"), styled_btn("📦 বাল্ক Approve/Reject", "success")],
            [styled_btn("✏️ প্রাইজ এডিট", "primary"), styled_btn("🛟 সাপোর্ট এডিট", "primary")],
            [styled_btn("📢 ব্রডকাস্ট", "primary"), styled_btn("🚫 ইউজার ব্যান/আনব্যান", "danger")],
            [styled_btn("💾 ডেটাবেস ব্যাকআপ", "success"), styled_btn(maint_label, "danger")],
            [styled_btn("➕ সাব-টাস্ক যোগ করুন", "success"), styled_btn("📋 সাব-টাস্ক তালিকা", "primary")],
            [styled_btn("➕ প্রোডাক্ট যোগ করুন", "success"), styled_btn("📦 প্রোডাক্ট তালিকা / মুছুন", "primary")],
            [styled_btn("🛍 পেন্ডিং অর্ডার", "primary"), styled_btn("💵 মিনিমাম উইথড্র সেট", "primary")],
            [styled_btn("⚙️ রেফার বোনাস সেট", "primary"), styled_btn("➕ পেমেন্ট মেথড যোগ", "success")],
            [styled_btn("📋 পেন্ডিং অ্যাকাউন্ট", "primary"), styled_btn("💳 পেন্ডিং উইথড্র", "primary")],
            [styled_btn("✅ অ্যাকাউন্ট Approve/Reject", "success"), styled_btn("🧾 উইথড্র Approve/Reject", "success")],
            [styled_btn(lock_label, "primary"), styled_btn("💵 ইউজার ব্যালেন্স সেট", "primary")],
            [styled_btn("📊 বট স্ট্যাটাস", "primary"), styled_btn("❌ বাতিল", "danger")],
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
    if is_user_banned(user.id):
        await update.message.reply_text("🚫 আপনি অ্যাডমিন কর্তৃক ব্যানড আছেন।")
        return
    if is_maintenance() and not is_admin(user.id):
        await update.message.reply_text("🛠 বটে আপডেটের কাজ চলছে। অনুগ্রহ করে কিছুক্ষণ পর আবার চেষ্টা করুন।")
        return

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
            INSERT INTO users (user_id, username, full_name, balance, referred_by, refer_count, refer_bonus_paid, is_verified, is_banned, lang, joined_at)
            VALUES (?, ?, ?, 0.0, ?, 0, 0, 0, 0, 'bn', ?)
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
                    f"🔒 রেফার বোনাস লক চালু আছে—ইউজার অন্তত ১টি অ্যাকাউন্ট Approve করলে "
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
# ৫. অ্যাডমিন ইনলাইন বাটন ও কমান্ডসমূহ
# ==========================================
async def admin_inline_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data:
        return
    if query.data.startswith("copy_2fa:"):
        await query.answer()
        code_val = query.data.replace("copy_2fa:", "", 1)
        await query.message.reply_text(f"`{code_val}`", parse_mode="Markdown")
        return

    if not is_admin(query.from_user.id):
        await query.answer("⛔ শুধু অ্যাডমিন!", show_alert=True)
        return

    await query.answer()
    action, item_id = query.data.split(":", 1)

    if action == "app_acc":
        await process_account_decision_silent(query.message, context, item_id, "approved")
    elif action == "rej_acc":
        await process_account_decision_silent(query.message, context, item_id, "rejected")
    elif action == "app_wd":
        await process_withdraw_decision_silent(query.message, context, item_id, "approved")
    elif action == "rej_wd":
        await process_withdraw_decision_silent(query.message, context, item_id, "rejected")


async def process_account_decision_silent(message_obj, context: ContextTypes.DEFAULT_TYPE, sub_id_str: str, decision: str):
    try:
        sub_id = int(sub_id_str)
    except ValueError:
        await message_obj.reply_text("❌ সঠিক ID দিন।")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id, platform, reward, status FROM account_submissions WHERE id = ?", (sub_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        await message_obj.reply_text(f"❌ সাবমিশন #{sub_id} পাওয়া যায়নি।")
        return

    user_id, platform, reward, current_status = row
    if current_status != "pending":
        conn.close()
        await message_obj.reply_text(f"⚠️ সাবমিশন #{sub_id} আগে থেকেই `{current_status}`।", parse_mode="Markdown")
        return

    cur.execute("UPDATE account_submissions SET status = ? WHERE id = ?", (decision, sub_id))
    if decision == "approved" and reward > 0:
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, user_id))
    conn.commit()
    conn.close()

    if decision == "approved":
        await try_release_refer_bonus(user_id, context)
        status_bn = "✅ Approved"
        user_msg = f"🎉 আপনার *{platform}* অ্যাকাউন্ট (#{sub_id}) **Approve** হয়েছে!\n💰 *{reward:.2f} টাকা* ব্যালেন্সে যোগ হয়েছে।"
    else:
        status_bn = "❌ Rejected"
        user_msg = f"দুঃখিত, আপনার *{platform}* অ্যাকাউন্ট (#{sub_id}) **Reject** করা হয়েছে।"

    await message_obj.reply_text(f"সাবমিশন #{sub_id}: {status_bn}")
    try:
        await context.bot.send_message(chat_id=user_id, text=user_msg, parse_mode="Markdown")
    except Exception:
        pass


async def process_withdraw_decision_silent(message_obj, context: ContextTypes.DEFAULT_TYPE, wd_id_str: str, decision: str):
    try:
        wd_id = int(wd_id_str)
    except ValueError:
        await message_obj.reply_text("❌ সঠিক উইথড্র ID দিন।")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id, method, account_number, amount, status FROM withdrawals WHERE id = ?", (wd_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        await message_obj.reply_text(f"❌ উইথড্র #{wd_id} পাওয়া যায়নি।")
        return

    user_id, method, number, amount, current_status = row
    if current_status != "pending":
        conn.close()
        await message_obj.reply_text(f"⚠️ উইথড্র #{wd_id} আগে থেকেই `{current_status}`।", parse_mode="Markdown")
        return

    cur.execute("UPDATE withdrawals SET status = ? WHERE id = ?", (decision, wd_id))
    if decision == "rejected":
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

    if decision == "approved":
        status_bn = "✅ Approved"
        user_msg = (
            f"✅ Payout Completed!\nUser: `{user_id}`\n"
            f"Amount: {amount:.2f} BDT\nMethod: {method}\nAccount: `{number}`"
        )
        # পেমেন্ট প্রুফ চ্যানেলে অটো পোস্ট
        proof_ch = get_setting("proof_channel", "").strip()
        if proof_ch:
            masked_num = number[:3] + "****" + number[-2:] if len(number) >= 5 else "***"
            try:
                await context.bot.send_message(
                    chat_id=proof_ch,
                    text=(
                        f"✅ **নতুন পেমেন্ট সফল!**\n"
                        f"━━━━━━━━━━━━━━━━━━━━\n"
                        f"💰 পরিমাণ: *{amount:.2f} BDT*\n"
                        f"💳 মেথড: *{method}*\n"
                        f"📱 নম্বর: `{masked_num}`\n"
                        f"🆔 অর্ডার: `#{wd_id}`"
                    ),
                    parse_mode="Markdown",
                )
            except Exception:
                pass
    else:
        status_bn = "❌ Rejected (রিফান্ড হয়েছে)"
        user_msg = f"❌ আপনার উইথড্র (#{wd_id}) **Reject** হয়েছে। {amount:.2f}৳ ব্যালেন্সে ফেরত দেওয়া হয়েছে।"

    await message_obj.reply_text(f"উইথড্র #{wd_id}: {status_bn}")
    try:
        await context.bot.send_message(chat_id=user_id, text=user_msg, parse_mode="Markdown")
    except Exception:
        pass


async def export_pending_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    excel_buf, count = generate_pending_excel()
    if not excel_buf:
        await update.message.reply_text("⚠️ বর্তমানে কোনো পেন্ডিং অ্যাকাউন্ট নেই।", reply_markup=admin_keyboard())
        return
    filename = f"pending_accounts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    await update.message.reply_document(
        document=excel_buf,
        filename=filename,
        caption=f"📥 মোট **{count} টি** পেন্ডিং অ্যাকাউন্ট এক্সপোর্ট করা হয়েছে।",
        parse_mode="Markdown",
        reply_markup=admin_keyboard(),
    )


async def set_proof_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: `/set_proof_channel @YourProofChannel`", parse_mode="Markdown")
        return
    set_setting("proof_channel", context.args[0].strip())
    await update.message.reply_text(f"✅ পেমেন্ট প্রুফ চ্যানেল সেট হয়েছে: {context.args[0].strip()}", reply_markup=admin_keyboard())


async def approve_acc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_admin(update.effective_user.id) and context.args:
        await process_account_decision_silent(update.message, context, context.args[0], "approved")


async def reject_acc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_admin(update.effective_user.id) and context.args:
        await process_account_decision_silent(update.message, context, context.args[0], "rejected")


async def approve_wd_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_admin(update.effective_user.id) and context.args:
        await process_withdraw_decision_silent(update.message, context, context.args[0], "approved")


async def reject_wd_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_admin(update.effective_user.id) and context.args:
        await process_withdraw_decision_silent(update.message, context, context.args[0], "rejected")


async def view_acc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id) or not context.args:
        return
    try:
        sub_id = int(context.args[0])
    except ValueError:
        return
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT user_id, platform, account_username, account_password, two_fa_key, two_fa_code, cookies_data, reward, status FROM account_submissions WHERE id = ?",
        (sub_id,),
    ).fetchone()
    conn.close()
    if not row:
        await update.message.reply_text(f"❌ সাবমিশন #{sub_id} পাওয়া যায়নি।")
        return
    uid, plat, u_acc, p_acc, key2fa, code2fa, cookies, rew, st = row
    await update.message.reply_text(
        f"📄 **সাবমিশন #{sub_id}:**\n👤 ইউজার: `{uid}`\n📌 টাস্ক: {plat} ({rew:.2f}৳) | `{st}`\n"
        f"🆔 User: `{u_acc}`\n🛡 Pass: `{p_acc}`\n🔑 2FA: `{key2fa or 'N/A'}`\n🔢 Code: `{code2fa or 'N/A'}`\n"
        f"🍪 **Cookies:**\n`{cookies or 'দেওয়া হয়নি'}`",
        parse_mode="Markdown",
    )


async def del_prod_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id) or not context.args:
        return
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM products WHERE id = ?", (int(context.args[0]),))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"🗑 প্রোডাক্ট #{context.args[0]} ডিলিট হয়েছে।", reply_markup=admin_keyboard())


async def del_task_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id) or not context.args:
        return
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM sub_tasks WHERE id = ?", (int(context.args[0]),))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"🗑 সাব-টাস্ক #{context.args[0]} ডিলিট হয়েছে।", reply_markup=admin_keyboard())


async def deliver_order_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id) or len(context.args) < 2:
        return
    oid = int(context.args[0])
    delivery_data = " ".join(context.args[1:])
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT user_id, product_name, status FROM product_orders WHERE id = ?", (oid,)).fetchone()
    if not row or row[2] != "pending":
        conn.close()
        return
    conn.execute("UPDATE product_orders SET status = 'delivered', delivery_note = ? WHERE id = ?", (delivery_data, oid))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ অর্ডার #{oid} ডেলিভার হয়েছে।", reply_markup=admin_keyboard())
    try:
        await context.bot.send_message(
            chat_id=row[0],
            text=f"🎉 অর্ডার **#{oid}** ({row[1]}) ডেলিভার হয়েছে!\n📦 `{delivery_data}`",
            parse_mode="Markdown",
        )
    except Exception:
        pass


async def cancel_order_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id) or not context.args:
        return
    oid = int(context.args[0])
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT user_id, product_id, product_name, price, status FROM product_orders WHERE id = ?", (oid,)).fetchone()
    if not row or row[4] != "pending":
        conn.close()
        return
    conn.execute("UPDATE product_orders SET status = 'cancelled' WHERE id = ?", (oid,))
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (row[3], row[0]))
    conn.execute("UPDATE products SET stock = stock + 1 WHERE id = ?", (row[1],))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"❌ অর্ডার #{oid} বাতিল ও রিফান্ড হয়েছে।", reply_markup=admin_keyboard())


async def set_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_admin(update.effective_user.id) and context.args:
        set_setting("channel_url", context.args[0].strip())
        await update.message.reply_text(f"✅ চ্যানেল লিংক আপডেট: {context.args[0].strip()}", reply_markup=admin_keyboard())


async def set_support_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_admin(update.effective_user.id) and context.args:
        set_setting("support_contact", context.args[0].strip())
        await update.message.reply_text(f"✅ সাপোর্ট আপডেট: {context.args[0].strip()}", reply_markup=admin_keyboard())


# ==========================================
# ৬. মূল মেসেজ ও স্টেট হ্যান্ডলার
# ==========================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user = update.effective_user
    if is_user_banned(user.id):
        await update.message.reply_text("🚫 আপনি অ্যাডমিন কর্তৃক ব্যানড আছেন।")
        return
    if is_maintenance() and not is_admin(user.id):
        await update.message.reply_text("🛠 বটে আপডেটের কাজ চলছে। অনুগ্রহ করে কিছুক্ষণ পর চেষ্টা করুন।")
        return

    text = update.message.text.strip()
    state = context.user_data.get("state")

    if text in ["❌ বাতিল", "❌ Cancel"]:
        context.user_data.clear()
        await update.message.reply_text("🏢 আপনাকে প্রধান মেনুতে ফিরিয়ে আনা হয়েছে!", reply_markup=main_keyboard(user.id))
        return

    if text in ["⬅️ ফিরে যান", "⬅️ Go Back", "⬅️ Back"]:
        context.user_data.clear()
        await update.message.reply_text("🖍 **যেকোনো একটি কাজ সিলেক্ট করুন** 🔻", parse_mode="Markdown", reply_markup=platform_keyboard(user.id))
        return

    # ---------- ১) 2FA ও কুকিজ ফ্লো (ডুপ্লিকেট চেকার সহ) ----------
    if text in ["🔐 2FA Set", "2FA Set"]:
        if state not in ["awaiting_2fa_set_click", "awaiting_2fa_submit"]:
            await update.message.reply_text("⚠️ আগে 📋 কাজ থেকে একটি টাস্ক সিলেক্ট করুন।", reply_markup=main_keyboard(user.id))
            return
        context.user_data["state"] = "awaiting_2fa_key_input"
        await update.message.reply_text(
            "☑️ **2FA Key টি দিন:** ⤵️\n_(যেমন: `JBSWY3DPEHPK3PXP`)_",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup([[styled_btn("⬅️ ফিরে যান", "danger")]], resize_keyboard=True),
        )
        return

    if state == "awaiting_2fa_key_input":
        two_fa_key = text.replace(" ", "").upper()
        if len(two_fa_key) < 6:
            await update.message.reply_text("❌ সঠিক 2FA Secret Key দিন।")
            return
        if is_duplicate_submission(two_fa_key=two_fa_key):
            await update.message.reply_text("⚠️ এই **2FA Key** আগে একবার জমা দেওয়া হয়েছে! নতুন 2FA Key দিন।", parse_mode="Markdown")
            return

        generated_code = generate_totp_code(two_fa_key)
        context.user_data["two_fa_key"] = two_fa_key
        context.user_data["two_fa_code"] = generated_code
        context.user_data["state"] = "awaiting_cookies_input"

        platform_name = context.user_data.get("task_platform", "Account")
        copy_markup = InlineKeyboardMarkup([[InlineKeyboardButton(f"📋 {generated_code}", callback_data=f"copy_2fa:{generated_code}")]])
        await update.message.reply_text("☑️ **2FA ঠিক আছে! নিচের বাটনে চাপ দিয়ে কোডটি কপি করুন:**", parse_mode="Markdown", reply_markup=copy_markup)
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
        if is_duplicate_submission(cookies_data=text):
            await update.message.reply_text("⚠️ এই **Cookies** আগে একবার জমা দেওয়া হয়েছে! নতুন কুকিজ দিন।", parse_mode="Markdown")
            return

        platform = context.user_data.get("task_title", "Twitter 2FA+Cook")
        acc_user = context.user_data.get("gen_username", "")
        acc_pass = context.user_data.get("gen_password", "")
        two_fa_key = context.user_data.get("two_fa_key", "")
        two_fa_code = context.user_data.get("two_fa_code", "")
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
            (user.id, platform, acc_user, acc_pass, two_fa_key, two_fa_code, text, reward, now),
        )
        sub_id = cur.lastrowid
        conn.commit()
        conn.close()

        context.user_data.clear()
        await update.message.reply_text(
            f"✅ **আপনার কাজ সফলভাবে জমা হয়েছে!**\n🆔 সাবমিশন: `#{sub_id}`\n📌 কাজ: *{platform}*\n💰 সম্ভাব্য আয়: *{reward:.2f} ৳*",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )

        inline_adm = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"app_acc:{sub_id}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"rej_acc:{sub_id}"),
            ]
        ])
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"📥 **নতুন 2FA+Cookies সাবমিশন (#{sub_id})**\n"
                        f"ইউজার: `{user.id}` (@{user.username or 'N/A'})\n"
                        f"টাস্ক: {platform} ({reward:.2f}৳)\n"
                        f"User: `{acc_user}` | Pass: `{acc_pass}`\n"
                        f"2FA: `{two_fa_key}` | দেখতে: `/view_acc {sub_id}`"
                    ),
                    parse_mode="Markdown",
                    reply_markup=inline_adm,
                )
            except Exception:
                pass
        return

    if text in ["▶️ কিভাবে কাজ করব", "▶️ How to Work"]:
        tut_url = context.user_data.get("tutorial_link") or get_setting("tutorial_url", "https://t.me/AdminSupport")
        await update.message.reply_text(f"📖 ভিডিও টিউটোরিয়াল / গাইড: {tut_url}")
        return

    if state == "awaiting_normal_username":
        context.user_data["normal_username"] = text
        context.user_data["state"] = "awaiting_normal_password"
        await update.message.reply_text("এখন অ্যাকাউন্টের **Password** দিন:", parse_mode="Markdown")
        return

    if state == "awaiting_normal_password":
        platform = context.user_data.get("task_title", "Account")
        acc_user = context.user_data.get("normal_username", "")
        reward = float(context.user_data.get("task_rate_bdt", 0.0))
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO account_submissions (user_id, platform, task_type, account_username, account_password, reward, status, created_at) VALUES (?, ?, 'normal', ?, ?, ?, 'pending', ?)",
            (user.id, platform, acc_user, text, reward, now),
        )
        sub_id = cur.lastrowid
        conn.commit()
        conn.close()

        context.user_data.clear()
        await update.message.reply_text(f"⏳ অ্যাডমিন প্যানেলে পাঠানো হয়েছে! (*{platform}* #{sub_id})", parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        inline_adm = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Approve", callback_data=f"app_acc:{sub_id}"), InlineKeyboardButton("❌ Reject", callback_data=f"rej_acc:{sub_id}")]
        ])
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=f"📥 নতুন সাবমিশন (#{sub_id})\nইউজার: `{user.id}`\nটাস্ক: {platform} ({reward:.2f}৳)\nUser: `{acc_user}` | Pass: `{text}`",
                    parse_mode="Markdown",
                    reply_markup=inline_adm,
                )
            except Exception:
                pass
        return

    # ---------- ২) উইথড্র স্টেটসমূহ ----------
    if state == "awaiting_withdraw_number":
        context.user_data["wd_number"] = text
        context.user_data["state"] = "awaiting_withdraw_amount"
        min_wd = get_min_withdraw()
        await update.message.reply_text(f"কত টাকা উত্তোলন করতে চান? (সর্বনিম্ন: *{min_wd:.0f} টাকা*)", parse_mode="Markdown")
        return

    if state == "awaiting_withdraw_amount":
        try:
            amount = float(text)
        except ValueError:
            await update.message.reply_text("❌ সঠিক সংখ্যা লিখুন।")
            return
        min_wd = get_min_withdraw()
        if amount < min_wd:
            await update.message.reply_text(f"❌ সর্বনিম্ন উইথড্র লিমিট *{min_wd:.0f} টাকা*।", parse_mode="Markdown")
            return

        method = context.user_data.get("wd_method")
        number = context.user_data.get("wd_number")
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        bal = float((cur.execute("SELECT balance FROM users WHERE user_id = ?", (user.id,)).fetchone() or [0.0])[0])
        if amount > bal:
            conn.close()
            await update.message.reply_text(f"❌ পর্যাপ্ত ব্যালেন্স নেই। বর্তমান: {bal:.2f}৳")
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user.id))
        cur.execute("INSERT INTO withdrawals (user_id, method, account_number, amount, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)", (user.id, method, number, amount, now))
        wd_id = cur.lastrowid
        conn.commit()
        conn.close()

        context.user_data.clear()
        await update.message.reply_text(f"⏳ উইথড্র রিকোয়েস্ট (#{wd_id}) পাঠানো হয়েছে!\n{method}: `{number}` | {amount:.2f}৳", parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        inline_wd = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Approve", callback_data=f"app_wd:{wd_id}"), InlineKeyboardButton("❌ Reject", callback_data=f"rej_wd:{wd_id}")]
        ])
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=f"💳 নতুন উইথড্র (#{wd_id})\nইউজার: `{user.id}`\n{method}: `{number}` | {amount:.2f}৳",
                    parse_mode="Markdown",
                    reply_markup=inline_wd,
                )
            except Exception:
                pass
        return

    # ---------- ৩) Admin স্টেটসমূহ ----------
    if is_admin(user.id):
        if state == "admin_broadcast":
            conn = sqlite3.connect(DB_PATH)
            users_list = [r[0] for r in conn.execute("SELECT user_id FROM users").fetchall()]
            conn.close()
            sent = 0
            for uid in users_list:
                try:
                    await context.bot.send_message(chat_id=uid, text=f"📢 **নোটিশ:**\n\n{text}", parse_mode="Markdown")
                    sent += 1
                except Exception:
                    pass
            context.user_data.clear()
            await update.message.reply_text(f"✅ মোট **{sent} জন** ইউজারকে ব্রডকাস্ট পাঠানো হয়েছে!", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if state == "admin_bulk_acc":
            parts = text.split(maxsplit=1)
            if len(parts) != 2 or parts[0].lower() not in ["approve", "reject"]:
                await update.message.reply_text("❌ ফরম্যাট: `approve 1,2,3` অথবা `reject 4,5`", parse_mode="Markdown")
                return
            decision = "approved" if parts[0].lower() == "approve" else "rejected"
            ids = [x.strip() for x in parts[1].replace(" ", ",").split(",") if x.strip().isdigit()]
            context.user_data.clear()
            for sid in ids:
                await process_account_decision_silent(update.message, context, sid, decision)
            await update.message.reply_text(f"✅ বাল্ক প্রসেস সম্পন্ন ({len(ids)} টি ID)।", reply_markup=admin_keyboard())
            return

        if state == "admin_ban_user":
            parts = text.split()
            if len(parts) != 2 or parts[0].lower() not in ["ban", "unban"]:
                await update.message.reply_text("❌ ফরম্যাট: `ban USER_ID` বা `unban USER_ID`", parse_mode="Markdown")
                return
            ban_val = 1 if parts[0].lower() == "ban" else 0
            conn = sqlite3.connect(DB_PATH)
            conn.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (ban_val, int(parts[1])))
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text(f"✅ ইউজার `{parts[1]}` {'ব্যান' if ban_val else 'আনব্যান'} করা হয়েছে।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if state == "admin_set_min_wd":
            try:
                val = float(text)
                set_setting("min_withdraw", str(val))
                context.user_data.clear()
                await update.message.reply_text(f"✅ মিনিমাম উইথড্র *{val:.2f} টাকা* সেট হয়েছে।", parse_mode="Markdown", reply_markup=admin_keyboard())
            except ValueError:
                await update.message.reply_text("❌ সঠিক সংখ্যা লিখুন।")
            return

        if state == "admin_edit_task_price":
            parts = text.split()
            if len(parts) < 2:
                await update.message.reply_text("❌ ফরম্যাট: `TASK_ID BDT_RATE USD_RATE`", parse_mode="Markdown")
                return
            try:
                tid, rate_bdt = int(parts[0]), float(parts[1])
                rate_usd = float(parts[2]) if len(parts) >= 3 else 0.0
            except ValueError:
                await update.message.reply_text("❌ সঠিক সংখ্যা দিন।")
                return
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute("UPDATE sub_tasks SET rate_bdt = ?, rate_usd = ? WHERE id = ?", (rate_bdt, rate_usd, tid))
            updated = cur.rowcount
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text(f"✅ টাস্ক #{tid} আপডেট: *{rate_bdt:.2f}৳* (`${rate_usd:.3f}`)" if updated else "❌ ID পাওয়া যায়নি।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if state == "admin_edit_support":
            set_setting("support_contact", text.strip())
            context.user_data.clear()
            await update.message.reply_text(f"✅ সাপোর্ট আপডেট হয়েছে: `{text.strip()}`", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if state == "admin_add_subtask_platform":
            context.user_data["st_platform"] = text
            context.user_data["state"] = "admin_add_subtask_title"
            await update.message.reply_text("📝 সাব-টাস্কের **নাম** লিখুন:", parse_mode="Markdown")
            return

        if state == "admin_add_subtask_title":
            context.user_data["st_title"] = text
            context.user_data["state"] = "admin_add_subtask_rate_bdt"
            await update.message.reply_text("💰 রেট **(টাকায়)** লিখুন:", parse_mode="Markdown")
            return

        if state == "admin_add_subtask_rate_bdt":
            context.user_data["st_rate_bdt"] = float(text)
            context.user_data["state"] = "admin_add_subtask_rate_usd"
            await update.message.reply_text("💵 রেট **(USD ডলারে)** লিখুন (না থাকলে `0`):", parse_mode="Markdown")
            return

        if state == "admin_add_subtask_rate_usd":
            context.user_data["st_rate_usd"] = float(text)
            context.user_data["state"] = "admin_add_subtask_mode"
            await update.message.reply_text("⚙️ মোড: `1` = অটো 2FA+Cook | `2` = ম্যানুয়াল", parse_mode="Markdown")
            return

        if state == "admin_add_subtask_mode":
            mode = "auto_2fa_cook" if text.strip() == "1" else "normal"
            conn = sqlite3.connect(DB_PATH)
            conn.execute("INSERT INTO sub_tasks (platform, title, rate_bdt, rate_usd, task_mode) VALUES (?, ?, ?, ?, ?)",
                         (context.user_data["st_platform"], context.user_data["st_title"], context.user_data["st_rate_bdt"], context.user_data["st_rate_usd"], mode))
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text("✅ নতুন সাব-টাস্ক যোগ হয়েছে!", reply_markup=admin_keyboard())
            return

        if state == "admin_add_prod_name":
            context.user_data["prod_name"] = text
            context.user_data["state"] = "admin_add_prod_price"
            await update.message.reply_text("💰 দাম (টাকায়) লিখুন:")
            return

        if state == "admin_add_prod_price":
            context.user_data["prod_price"] = float(text)
            context.user_data["state"] = "admin_add_prod_stock"
            await update.message.reply_text("📦 স্টক সংখ্যা লিখুন:")
            return

        if state == "admin_add_prod_stock":
            context.user_data["prod_stock"] = int(text)
            context.user_data["state"] = "admin_add_prod_desc"
            await update.message.reply_text("📝 বিবরণ লিখুন (না থাকলে `না`):", parse_mode="Markdown")
            return

        if state == "admin_add_prod_desc":
            desc = "" if text in ["না", "no", "-"] else text
            conn = sqlite3.connect(DB_PATH)
            conn.execute("INSERT INTO products (name, price, description, stock, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                         (context.user_data["prod_name"], context.user_data["prod_price"], desc, context.user_data["prod_stock"], datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text("✅ প্রোডাক্ট যোগ হয়েছে!", reply_markup=admin_keyboard())
            return

        if state == "admin_set_bonus":
            set_refer_bonus(float(text))
            context.user_data.clear()
            await update.message.reply_text(f"✅ রেফার বোনাস {text}৳ হয়েছে।", reply_markup=admin_keyboard())
            return

        if state == "admin_add_method":
            msg = f"✅ মেথড *{text}* যোগ হয়েছে।" if add_payment_method(text) else "⚠️ আগে থেকেই আছে।"
            context.user_data.clear()
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if state == "admin_set_user_balance":
            p = text.split()
            conn = sqlite3.connect(DB_PATH)
            conn.execute("UPDATE users SET balance = ? WHERE user_id = ?", (float(p[1]), int(p[0])))
            conn.commit()
            conn.close()
            context.user_data.clear()
            await update.message.reply_text("✅ ব্যালেন্স আপডেট হয়েছে।", reply_markup=admin_keyboard())
            return

        if state == "admin_acc_decision":
            p = text.split()
            context.user_data.clear()
            await process_account_decision_silent(update.message, context, p[1], "approved" if p[0].lower() == "approve" else "rejected")
            return

        if state == "admin_wd_decision":
            p = text.split()
            context.user_data.clear()
            await process_withdraw_decision_silent(update.message, context, p[1], "approved" if p[0].lower() == "approve" else "rejected")
            return

    # ---------- ৪) ইউজার মূল বাটনসমূহ ----------
    if text in ["📜 আমার হিস্টোরি", "📜 My History"]:
        conn = sqlite3.connect(DB_PATH)
        subs = conn.execute("SELECT id, platform, reward, status FROM account_submissions WHERE user_id = ? ORDER BY id DESC LIMIT 5", (user.id,)).fetchall()
        wds = conn.execute("SELECT id, method, amount, status FROM withdrawals WHERE user_id = ? ORDER BY id DESC LIMIT 5", (user.id,)).fetchall()
        conn.close()
        msg = "📜 **আপনার শেষ ৫টি কাজ:**\n"
        msg += "\n".join([f"• `#{s[0]}` {s[1]} ({s[2]:.2f}৳) — `{s[3]}`" for s in subs]) if subs else "কোনো কাজ নেই।"
        msg += "\n\n💳 **শেষ ৫টি উইথড্র:**\n"
        msg += "\n".join([f"• `#{w[0]}` {w[1]} ({w[2]:.2f}৳) — `{w[3]}`" for w in wds]) if wds else "কোনো উইথড্র নেই।"
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        return

    if text in ["🏆 লিডারবোর্ড", "🏆 Leaderboard"]:
        conn = sqlite3.connect(DB_PATH)
        top_refs = conn.execute("SELECT full_name, refer_count FROM users ORDER BY refer_count DESC LIMIT 5").fetchall()
        top_bal = conn.execute("SELECT full_name, balance FROM users ORDER BY balance DESC LIMIT 5").fetchall()
        conn.close()
        msg = "🏆 **টপ ৫ রেফারার:**\n"
        for i, r in enumerate(top_refs, 1):
            msg += f"{i}. {r[0]} — *{r[1]} জন*\n"
        msg += "\n💰 **টপ ৫ আর্নার:**\n"
        for i, b in enumerate(top_bal, 1):
            msg += f"{i}. {b[0]} — *{b[1]:.2f}৳*\n"
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        return

    if text in ["📋 কাজ", "📋 Tasks"]:
        await update.message.reply_text("🖍 **যেকোনো একটি কাজ সিলেক্ট করুন** 🔻", parse_mode="Markdown", reply_markup=platform_keyboard(user.id))
        return

    for plat in get_distinct_platforms():
        if text.endswith(f"{plat} কাজ") or text.endswith(f"{plat} Task"):
            await update.message.reply_text(f"🟩 **নিচের {plat} কাজটি সিলেক্ট করুন** ⬇️", parse_mode="Markdown", reply_markup=subtask_keyboard(plat, user.id))
            return

    for _, plat, title, rate_bdt, rate_usd, mode, tut_link in get_sub_tasks():
        if text in [f"{title} ({rate_bdt:.2f} ৳) | (${rate_usd:.3f})", f"{title} ({rate_bdt:.2f} ৳)"]:
            context.user_data.update({"task_platform": plat, "task_title": title, "task_rate_bdt": rate_bdt, "tutorial_link": tut_link})
            if mode in ["auto_2fa", "auto_2fa_cook"]:
                gu, gp = generate_random_username(plat), generate_random_password()
                context.user_data.update({"gen_username": gu, "gen_password": gp, "state": "awaiting_2fa_set_click"})
                await update.message.reply_text(
                    f"**{title} কাজ**\n━━━━━━━━━━━━━━━━━━━━\n👤 **Username:** `{gu}`\n🛡 **Password:** `{gp}`\n━━━━━━━━━━━━━━━━━━━━\n🟩 অ্যাকাউন্ট খুলে 2FA চালু করুন, এরপর নিচের **2FA Set** বাটনে ক্লিক করুন 🔻",
                    parse_mode="Markdown",
                    reply_markup=two_fa_set_keyboard(user.id),
                )
            else:
                context.user_data["state"] = "awaiting_normal_username"
                await update.message.reply_text(f"*{title}* ({rate_bdt:.2f} ৳)\nঅ্যাকাউন্টের **Username / Email** লিখুন:", parse_mode="Markdown")
            return

    if text in ["🆕 প্রক্সি কিনুন", "🆕 Buy Proxy"]:
        prods = [p for p in get_active_products() if p[4] > 0]
        if not prods:
            await update.message.reply_text("📦 বর্তমানে কোনো প্রক্সি/প্রোডাক্ট স্টকে নেই।", reply_markup=main_keyboard(user.id))
            return
        await update.message.reply_text("🛒 **প্রক্সি/প্রোডাক্ট সিলেক্ট করুন:**", parse_mode="Markdown", reply_markup=products_keyboard(user.id))
        return

    if text.startswith("🛒 #"):
        pid = int(text.split()[1].replace("#", ""))
        conn = sqlite3.connect(DB_PATH)
        prow = conn.execute("SELECT name, price, stock FROM products WHERE id = ? AND is_active = 1", (pid,)).fetchone()
        ubal = float((conn.execute("SELECT balance FROM users WHERE user_id = ?", (user.id,)).fetchone() or [0.0])[0])
        if not prow or prow[2] <= 0 or ubal < prow[1]:
            conn.close()
            await update.message.reply_text("❌ স্টক আউট অথবা পর্যাপ্ত ব্যালেন্স নেই।", reply_markup=main_keyboard(user.id))
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (prow[1], user.id))
        conn.execute("UPDATE products SET stock = stock - 1 WHERE id = ?", (pid,))
        conn.execute("INSERT INTO product_orders (user_id, product_id, product_name, price, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)",
                     (user.id, pid, prow[0], prow[1], datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        oid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ অর্ডার সফল! ID: `#{oid}`", parse_mode="Markdown", reply_markup=main_keyboard(user.id))
        return

    if text in ["💰 ব্যালেন্স", "💰 Balance"]:
        conn = sqlite3.connect(DB_PATH)
        bal, ref_cnt = conn.execute("SELECT balance, refer_count FROM users WHERE user_id = ?", (user.id,)).fetchone() or (0.0, 0)
        pending_wd = float(conn.execute("SELECT COALESCE(SUM(amount), 0.0) FROM withdrawals WHERE user_id = ? AND status = 'pending'", (user.id,)).fetchone()[0] or 0.0)
        inc, comp = conn.execute("SELECT COALESCE(SUM(reward), 0.0), COUNT(*) FROM account_submissions WHERE user_id = ? AND status = 'approved'", (user.id,)).fetchone()
        rev = int(conn.execute("SELECT COUNT(*) FROM account_submissions WHERE user_id = ? AND status = 'pending'", (user.id,)).fetchone()[0])
        conn.close()
        await update.message.reply_text(
            f"💰 **আপনার অ্যাকাউন্ট ব্যালেন্স:**\n━━━━━━━━━━━━━━━━━━━━\n"
            f"💵 ব্যালেন্স: *{bal:.2f} BDT* (`${bal/USD_RATE:.3f}`)\n"
            f"⏳ পেন্ডিং উইথড্র: *{pending_wd:.2f} BDT*\n"
            f"💲 মোট ইনকাম: *{inc:.2f} BDT*\n"
            f"✅ সম্পন্ন কাজ: *{comp} টি* | ⏳ রিভিউতে: *{rev} টি*\n👥 রেফারেল: *{ref_cnt} জন*",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )
        return

    if text in ["💼 উত্তোলন", "💼 Withdraw"]:
        await update.message.reply_text("উত্তোলন মেথড সিলেক্ট করুন:", reply_markup=withdraw_method_keyboard(user.id))
        return

    if text in get_payment_methods():
        context.user_data.update({"wd_method": text, "state": "awaiting_withdraw_number"})
        await update.message.reply_text(f"আপনার *{text}* নম্বর লিখুন:", parse_mode="Markdown")
        return

    if text in ["🛟 সাপোর্ট", "🛟 Support"]:
        await update.message.reply_text(f"🛟 সাপোর্ট: {get_setting('support_contact', '@AdminSupport')}", reply_markup=main_keyboard(user.id))
        return

    if text in ["👥 আমার রেফারেল", "👥 My Referrals"]:
        bot_username = (await context.bot.get_me()).username
        await update.message.reply_text(
            f"👥 রেফারেল লিংক:\n`https://t.me/{bot_username}?start={user.id}`\nপ্রতি রেফারে *{get_refer_bonus():.2f}৳*",
            parse_mode="Markdown",
            reply_markup=main_keyboard(user.id),
        )
        return

    if text in ["🆕 আমি নতুন", "🆕 I am New"]:
        await update.message.reply_text("🆕 📋 কাজ থেকে টাস্ক সিলেক্ট করে অ্যাকাউন্ট খুলে 2FA ও কুকিজ সাবমিট করুন। এরপর 💼 উত্তোলন থেকে টাকা নিন।", reply_markup=main_keyboard(user.id))
        return

    if text in ["🌍 ভাষা পরিবর্তন", "🌍 Change Language"]:
        nl = "en" if get_user_lang(user.id) == "bn" else "bn"
        set_user_lang(user.id, nl)
        await update.message.reply_text("🌍 Language updated!", reply_markup=main_keyboard(user.id))
        return

    # ---------- ৫) Admin Dashboard বাটনসমূহ ----------
    if text == "🛠 Admin Dashboard" and is_admin(user.id):
        await update.message.reply_text("🛠 **Admin Dashboard**", parse_mode="Markdown", reply_markup=admin_keyboard())
        return

    if is_admin(user.id):
        if text == "📥 পেন্ডিং Excel (.xlsx)":
            excel_buf, count = generate_pending_excel()
            if not excel_buf:
                await update.message.reply_text("⚠️ কোনো পেন্ডিং অ্যাকাউন্ট নেই।", reply_markup=admin_keyboard())
                return
            await update.message.reply_document(document=excel_buf, filename=f"pending_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx", caption=f"📥 মোট **{count} টি** পেন্ডিং অ্যাকাউন্ট।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "📦 বাল্ক Approve/Reject":
            context.user_data["state"] = "admin_bulk_acc"
            await update.message.reply_text("একসাথে অনেকগুলো আইডি অ্যাপ্রুভ/রিজেক্ট করতে লিখুন:\n`approve 1,2,3` অথবা `reject 4,5`", parse_mode="Markdown")
            return

        if text == "📢 ব্রডকাস্ট":
            context.user_data["state"] = "admin_broadcast"
            await update.message.reply_text("📢 সব ইউজারকে যে নোটিশ পাঠাতে চান সেটি লিখুন:")
            return

        if text == "🚫 ইউজার ব্যান/আনব্যান":
            context.user_data["state"] = "admin_ban_user"
            await update.message.reply_text("লিখুন: `ban USER_ID` অথবা `unban USER_ID`", parse_mode="Markdown")
            return

        if text == "💾 ডেটাবেস ব্যাকআপ":
            if os.path.exists(DB_PATH):
                with open(DB_PATH, "rb") as f:
                    await update.message.reply_document(document=f, filename=f"backup_{datetime.now().strftime('%Y%m%d_%H%M')}.db", caption="💾 ডেটাবেস ব্যাকআপ ফাইল।", reply_markup=admin_keyboard())
            return

        if text in ["🛠 মেইনটেন্যান্স: চালু", "🟢 মেইনটেন্যান্স: বন্ধ"]:
            ns = not is_maintenance()
            set_setting("maintenance_mode", "1" if ns else "0")
            await update.message.reply_text(f"✅ মেইনটেন্যান্স মোড এখন *{'চালু' if ns else 'বন্ধ'}*।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "💵 মিনিমাম উইথড্র সেট":
            context.user_data["state"] = "admin_set_min_wd"
            await update.message.reply_text(f"বর্তমান মিনিমাম উইথড্র: *{get_min_withdraw():.0f}৳*\nনতুন পরিমাণ লিখুন:", parse_mode="Markdown")
            return

        if text == "✏️ প্রাইজ এডিট":
            tasks = get_sub_tasks()
            msg = "✏️ **প্রাইজ তালিকা:**\n" + "\n".join([f"• ID `#{t[0]}` | {t[2]} — {t[3]:.2f}৳ (${t[4]:.3f})" for t in tasks])
            msg += "\n\nলিখুন: `ID নতুন_BDT নতুন_USD`"
            context.user_data["state"] = "admin_edit_task_price"
            await update.message.reply_text(msg, parse_mode="Markdown")
            return

        if text == "🛟 সাপোর্ট এডিট":
            context.user_data["state"] = "admin_edit_support"
            await update.message.reply_text(f"বর্তমান সাপোর্ট: `{get_setting('support_contact', '@AdminSupport')}`\nনতুন `@Username` লিখুন:", parse_mode="Markdown")
            return

        if text == "➕ সাব-টাস্ক যোগ করুন":
            context.user_data["state"] = "admin_add_subtask_platform"
            await update.message.reply_text("📂 প্ল্যাটফর্মের নাম লিখুন (`Twitter`, `Gmail`):", parse_mode="Markdown")
            return

        if text == "📋 সাব-টাস্ক তালিকা":
            tasks = get_sub_tasks()
            await update.message.reply_text("\n".join([f"`#{t[0]}` [{t[1]}] {t[2]} — {t[3]:.2f}৳ (`/del_task {t[0]}`)" for t in tasks]) or "নেই", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "➕ প্রোডাক্ট যোগ করুন":
            context.user_data["state"] = "admin_add_prod_name"
            await update.message.reply_text("🆕 প্রোডাক্টের নাম লিখুন:")
            return

        if text == "📦 প্রোডাক্ট তালিকা / মুছুন":
            prods = get_active_products()
            await update.message.reply_text("\n".join([f"`#{p[0]}` {p[1]} | {p[2]:.2f}৳ | স্টক: {p[4]} (`/del_prod {p[0]}`)" for p in prods]) or "নেই", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "🛍 পেন্ডিং অর্ডার":
            conn = sqlite3.connect(DB_PATH)
            rows = conn.execute("SELECT id, user_id, product_name, price FROM product_orders WHERE status = 'pending' LIMIT 10").fetchall()
            conn.close()
            await update.message.reply_text("\n".join([f"`#{r[0]}` User `{r[1]}` {r[2]} ({r[3]:.2f}৳) `/deliver {r[0]} তথ্য`" for r in rows]) or "পেন্ডিং অর্ডার নেই।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "⚙️ রেফার বোনাস সেট":
            context.user_data["state"] = "admin_set_bonus"
            await update.message.reply_text(f"বর্তমান বোনাস: {get_refer_bonus():.2f}৳\nনতুন বোনাস লিখুন:")
            return

        if text in ["🔓 রেফার লক: চালু", "🔒 রেফার লক: বন্ধ"]:
            ns = not is_refer_lock_enabled()
            set_refer_lock(ns)
            await update.message.reply_text(f"✅ রেফার লক *{'চালু' if ns else 'বন্ধ'}*।", parse_mode="Markdown", reply_markup=admin_keyboard())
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
            rows = conn.execute("SELECT id, user_id, platform, account_username FROM account_submissions WHERE status = 'pending' ORDER BY id DESC LIMIT 10").fetchall()
            conn.close()
            await update.message.reply_text("\n".join([f"`#{r[0]}` {r[2]} | `{r[1]}` | `{r[3]}` (`/view_acc {r[0]}`)" for r in rows]) or "পেন্ডিং নেই।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "💳 পেন্ডিং উইথড্র":
            conn = sqlite3.connect(DB_PATH)
            rows = conn.execute("SELECT id, user_id, method, account_number, amount FROM withdrawals WHERE status = 'pending' ORDER BY id DESC LIMIT 10").fetchall()
            conn.close()
            await update.message.reply_text("\n".join([f"`#{r[0]}` `{r[1]}` {r[2]} `{r[3]}` {r[4]:.2f}৳" for r in rows]) or "পেন্ডিং নেই।", parse_mode="Markdown", reply_markup=admin_keyboard())
            return

        if text == "📊 বট স্ট্যাটাস":
            conn = sqlite3.connect(DB_PATH)
            tu = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            ts = conn.execute("SELECT COUNT(*) FROM account_submissions").fetchone()[0]
            pw = conn.execute("SELECT COUNT(*) FROM withdrawals WHERE status = 'pending'").fetchone()[0]
            conn.close()
            await update.message.reply_text(f"📊 ইউজার: {tu} | সাবমিশন: {ts} | পেন্ডিং উইথড্র: {pw} | মিনিমাম উইথড্র: {get_min_withdraw():.0f}৳", reply_markup=admin_keyboard())
            return

    await update.message.reply_text("নিচের বাটন ব্যবহার করুন অথবা /start চাপুন।", reply_markup=main_keyboard(user.id))


# ==========================================
# ৭. অ্যাপ্লিকেশন রান
# ==========================================
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("export_pending", export_pending_cmd))
    app.add_handler(CommandHandler("set_proof_channel", set_proof_channel_cmd))
    app.add_handler(CommandHandler("approve_acc", approve_acc_cmd))
    app.add_handler(CommandHandler("reject_acc", reject_acc_cmd))
    app.add_handler(CommandHandler("view_acc", view_acc_cmd))
    app.add_handler(CommandHandler("approve_wd", approve_wd_cmd))
    app.add_handler(CommandHandler("reject_wd", reject_wd_cmd))
    app.add_handler(CommandHandler("del_prod", del_prod_cmd))
    app.add_handler(CommandHandler("del_task", del_task_cmd))
    app.add_handler(CommandHandler("deliver", deliver_order_cmd))
    app.add_handler(CommandHandler("cancel_order", cancel_order_cmd))
    app.add_handler(CommandHandler("set_channel", set_channel_cmd))
    app.add_handler(CommandHandler("set_support", set_support_cmd))
    app.add_handler(CallbackQueryHandler(admin_inline_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
