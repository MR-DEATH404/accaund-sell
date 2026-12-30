#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ==========================================
# Install requirements before running:
# pip install requests   (pyotp and openpyxl are optional)
# ==========================================

import requests
import time
import json
import os
try:
    import pyotp
except ImportError:
    import hmac, hashlib, base64, struct

    class _TOTP:
        def __init__(self, key):
            k = str(key).replace(" ", "").upper()
            self.key = base64.b32decode(k + "=" * (-len(k) % 8))

        def at(self, for_time, counter_offset=0):
            counter = int(for_time) // 30 + counter_offset
            h = hmac.new(self.key, struct.pack(">Q", counter), hashlib.sha1).digest()
            o = h[-1] & 15
            return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** 6).zfill(6)

        def now(self):
            return self.at(time.time())

    class pyotp:
        TOTP = _TOTP

import uuid
import csv
import random
import io
import re
import html
import urllib.parse
from datetime import datetime, timezone, timedelta
try:
    import openpyxl
except Exception:
    openpyxl = None

# ==========================================
# Configuration
# ==========================================
# নিরাপত্তা সতর্কতা: @BotFather থেকে নতুন টোকেন নিয়ে Environment Variable "TOKEN" এ সেভ করুন
TOKEN = os.environ.get("TOKEN", "9016422567:AAHhM90CCZeYlqP8lIaPPRtM7MGowN6SveQ")  # <-- আপনার বট টোকেন
ADMIN_ID = int(os.environ.get("ADMIN_ID", 5644709171))                            # <-- আপনার অ্যাডমিন আইডি

BASE_URL = f"https://api.telegram.org/bot{TOKEN}"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "database.json")
DB_BACKUP = os.path.join(BASE_DIR, "database_backup.json")
BACKUP_CHANNEL_ID = os.environ.get("BACKUP_CHANNEL_ID", "")  # ঐচ্ছিক: প্রাইভেট ব্যাকআপ চ্যানেলের ID (-100...)। খালি থাকলে ADMIN_ID তে সেভ হবে।
LAST_CLOUD_FILE_ID = os.path.join(BASE_DIR, "last_backup_id.txt")
_last_cloud_push = 0

tg_session = requests.Session()

# Premium Emojis
_PEM_BASE = {
  "ok": '<tg-emoji emoji-id="6336942465328616971">✅</tg-emoji>',
  "no": '<tg-emoji emoji-id="6052869226677410910">❌</tg-emoji>',
  "smile": '<tg-emoji emoji-id="5866400713260666880">😊</tg-emoji>',
  "rocket2": '<tg-emoji emoji-id="6140754445215999889">🚀</tg-emoji>',
  "party": '<tg-emoji emoji-id="5461151367559141950">🎉</tg-emoji>',
  "warn": '<tg-emoji emoji-id="6314510813214284503">⚠️</tg-emoji>',
  "admin": '<tg-emoji emoji-id="6053063247530039664">⚙️</tg-emoji>',
  "user": '<tg-emoji emoji-id="5352861489541714456">👤</tg-emoji>',
  "money": '<tg-emoji emoji-id="6111799373434197692">💸</tg-emoji>',
  "gift": '<tg-emoji emoji-id="6109561463544747928">🎁</tg-emoji>',
  "msg": '<tg-emoji emoji-id="5337302974806922068">💬</tg-emoji>',
  "cookie": '<tg-emoji emoji-id="6314402846326397461">🍪</tg-emoji>',
  "rocket": '<tg-emoji emoji-id="5352597830089347330">🚀</tg-emoji>',
  "target": '<tg-emoji emoji-id="6109432142079466939">🎯</tg-emoji>',
  "pin": '<tg-emoji emoji-id="6111410240807245099">📌</tg-emoji>',
  "hi": '<tg-emoji emoji-id="5353027129250453493">👋</tg-emoji>',
  "add": '<tg-emoji emoji-id="6312260233171312151">➕</tg-emoji>',
  "rem": '<tg-emoji emoji-id="6188343249791358585">➖</tg-emoji>',
  "view": '<tg-emoji emoji-id="6188447235244562676">👀</tg-emoji>',
  "key": '<tg-emoji emoji-id="5429405838345265327">🔐</tg-emoji>',
  "ref": '<tg-emoji emoji-id="5420396762189831222">🎁</tg-emoji>',
  "congrat": '<tg-emoji emoji-id="6314304203812510367">🎉</tg-emoji>',
  "wait": '<tg-emoji emoji-id="6206118633370818254">⏳</tg-emoji>',
  "bal": '<tg-emoji emoji-id="6312104703815590263">💰</tg-emoji>',
  "wd": '<tg-emoji emoji-id="6053104294532487625">💸</tg-emoji>',
  "pw": '<tg-emoji emoji-id="5429405838345265327">🔐</tg-emoji>',
  "ctl": '<tg-emoji emoji-id="5408854183610688918">📊</tg-emoji>',
  "jd": '<tg-emoji emoji-id="6235375710073000908">📅</tg-emoji>',
  "tut": '<tg-emoji emoji-id="5278611117130653414">▶️</tg-emoji>',
  "earn": '<tg-emoji emoji-id="6186175669991379791">🤑</tg-emoji>',
  "bell": '<tg-emoji emoji-id="6260082445018731350">🔔</tg-emoji>',
  "crown": '<tg-emoji emoji-id="6183661284467152997">👑</tg-emoji>',
  "gear": '<tg-emoji emoji-id="6053063247530039664">⚙️</tg-emoji>',
  "group": '<tg-emoji emoji-id="6233527959307688784">👥</tg-emoji>',
  "check": '<tg-emoji emoji-id="6336942465328616971">✅</tg-emoji>',
  "join": '<tg-emoji emoji-id="5352597830089347330">➡️</tg-emoji>',
  "ig": '<tg-emoji emoji-id="5281024850096301559">📸</tg-emoji>',
  "fb": '<tg-emoji emoji-id="6235748783817234507">📘</tg-emoji>',
  "tw": '<tg-emoji emoji-id="5281024850096301559">✖️</tg-emoji>',
  "ban": '<tg-emoji emoji-id="6120639807698767375">🚫</tg-emoji>',
  "lang": '🌐'
}

class _PemDict(dict):
    def __getitem__(self, k):
        if k in ("ig", "fb", "tw"):
            return em_tag(k)
        return dict.__getitem__(self, k)

PEM = _PemDict(_PEM_BASE)

# Databases
users = {}
submissions = []
withdrawals = []
rates = {"ig_2fa": 3.00, "fb_cookies": 4.50, "tw_2fa_cook": 5.70}
admin_settings = {
    "supportUrl": "",
    "wd": {},
    "newUserGuide": {"type": "text", "text": "কীভাবে কাজ করবেন তা জানতে আমাদের গাইড পড়ুন।"},
    "igGuide": {"type": "text", "text": "Instagram এর কাজ করার নিয়ম এখানে থাকবে।"},
    "fbGuide": {"type": "text", "text": "Facebook এর কাজ করার নিয়ম এখানে থাকবে।"},
    "twGuide": {"type": "text", "text": "Twitter এর কাজ করার নিয়ম এখানে থাকবে।"},
    "referralTasksRequired": 5,
    "referralBonusAmount": 10.0,
    "refFixOn": True,
    "refPctOn": False,
    "refPct": 10.0,
    "join_channels": [],
    "support_links": [],
    "buttons": {},
    "passwords": {},
    "maintenance": False,
    "daily_bonus": 1.0,
    "daily_bonus_on": True,
    "daily_task_limit": 0,
    "proof_channel": "",
    "proxy_price": 10.0,
    "proxy_stock": [],
    "promo_codes": {},
    "promo_on": True,
    "last_backup": 0,
    "custom_tasks": []
}
bot_username = "EasyIncomeX_bot"
bot_id = None

user_states = {}
user_current_task = {}
user_temp_data = {}

def push_cloud_backup(force=False):
    global _last_cloud_push
    now = time.time()
    if not force and (now - _last_cloud_push < 1800):
        return
    if not os.path.exists(DB_FILE):
        return
    target = BACKUP_CHANNEL_ID if BACKUP_CHANNEL_ID else ADMIN_ID
    try:
        with open(DB_FILE, "rb") as f:
            res = tg_session.post(
                f"{BASE_URL}/sendDocument",
                data={"chat_id": target, "caption": f"AUTO_BACKUP_{int(now)}"},
                files={"document": ("database.json", f)},
                timeout=60
            ).json()
        if res.get("ok"):
            fid = res["result"]["document"]["file_id"]
            with open(LAST_CLOUD_FILE_ID, "w", encoding="utf-8") as lf:
                lf.write(fid)
            _last_cloud_push = now
    except Exception as e:
        print("Cloud backup error:", e)

def try_restore_from_cloud():
    if os.path.exists(LAST_CLOUD_FILE_ID):
        try:
            with open(LAST_CLOUD_FILE_ID, "r", encoding="utf-8") as lf:
                fid = lf.read().strip()
            if fid:
                raw = get_file_bytes(fid)
                if raw:
                    json.loads(raw.decode("utf-8"))
                    with open(DB_FILE, "wb") as f:
                        f.write(raw)
                    with open(DB_BACKUP, "wb") as f:
                        f.write(raw)
                    print("AUTO-RESTORED from Telegram Cloud Backup!")
                    return True
        except Exception as e:
            print("Cloud restore failed:", e)
    return False

def load_db():
    global users, submissions, withdrawals, rates, admin_settings
    for attempt in range(2):
        for path in (DB_FILE, DB_BACKUP):
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    users = {int(k): v for k, v in data.get("users", {}).items()}
                    submissions = data.get("submissions", [])
                    withdrawals = data.get("withdrawals", [])
                    rates.update(data.get("rates", {}))
                    if "tw_2fa_cook" not in rates: rates["tw_2fa_cook"] = 5.70
                    loaded_as = data.get("admin_settings", {})
                    for k, v in loaded_as.items():
                        admin_settings[k] = v
                    for k, dv in [("admins", []), ("join_channels", []), ("support_links", []),
                                  ("wd", {}), ("buttons", {}), ("passwords", {}),
                                  ("proxy_stock", []), ("promo_codes", {}), ("promo_on", True),
                                  ("custom_tasks", [])]:
                        if k not in admin_settings: admin_settings[k] = dv
                    if path == DB_BACKUP:
                        save_db()
                    print(f"DB loaded from {path} | Users: {len(users)} | Submissions: {len(submissions)}")
                    return
                except Exception as e:
                    print(f"Failed loading {path}:", e)
        if attempt == 0 and try_restore_from_cloud():
            continue
        break
    print("No existing DB found, starting fresh.")

def save_db():
    data = {
        "users": {str(k): v for k, v in users.items()},
        "submissions": submissions,
        "withdrawals": withdrawals,
        "rates": rates,
        "admin_settings": admin_settings
    }
    tmp_file = DB_FILE + ".tmp"
    try:
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_file, DB_FILE)
        bak_tmp = DB_BACKUP + ".tmp"
        with open(bak_tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        os.replace(bak_tmp, DB_BACKUP)
        push_cloud_backup()
    except Exception as e:
        print("save_db error:", e)

def get_lang(chat_id):
    return users.get(chat_id, {}).get("lang", "bn")

def is_admin(chat_id):
    if str(chat_id) == str(ADMIN_ID): return True
    return int(chat_id) in admin_settings.get("admins", [])

def _items(key, default):
    out = []
    for i, it in enumerate(admin_settings.get(key) or []):
        if isinstance(it, str): it = {"name": f"{default} {i + 1}", "v": it}
        out.append(it)
    admin_settings[key] = out
    return out

def join_channel_items(): return _items("join_channels", "Channel")
def support_items(): return _items("support_links", "Support")

def check_force_sub(chat_id):
    chans = [x["v"] for x in join_channel_items()]
    if not chans or is_admin(chat_id): return True
    for channel in chans:
        res = api_call("getChatMember", {"chat_id": channel, "user_id": chat_id})
        if not res.get("ok"): return False
        if res["result"].get("status") not in ["member", "administrator", "creator"]: return False
    return True

def ask_force_sub(chat_id):
    kb = [[{"text": x["name"], "url": f"https://t.me/{x['v'].replace('@', '')}", "icon_custom_emoji_id": "5352597830089347330"}] for x in join_channel_items()]
    kb.append([{"text": "✅ Joined", "callback_data": "check_sub", "icon_custom_emoji_id": "6336942465328616971"}])
    send_message(chat_id, f"{PEM['warn']} <b>Must Join Channel!</b>\nYou must join our channel to use this bot.", reply_markup={"inline_keyboard": kb})

def join_date(u):
    ts = (u or {}).get("joinedAt")
    if not ts: return "N/A"
    return datetime.fromtimestamp(ts, timezone(timedelta(hours=6))).strftime("%d-%m-%Y")

def init_user(chat_id, username, first_name, referrer_id=None):
    if chat_id not in users:
        ref = int(referrer_id) if (referrer_id and referrer_id.isdigit() and int(referrer_id) != chat_id) else None
        users[chat_id] = {
            "id": chat_id, "username": username, "first_name": first_name,
            "balance": 0.0, "totalEarned": 0.0, "joinedAt": time.time(),
            "referredBy": ref, "referralBonusPaid": False, "lang": "bn",
            "last_bonus": 0, "strikes": 0, "banned": False
        }
        save_db()
        uname = f"@{username}" if username else "N/A"
        for a in admin_ids():
            send_message(a, (
                f"🆕 <b>নতুন ইউজার জয়েন করেছে!</b>\n"
                f"👤 নাম: {html.escape(str(first_name or 'User'))}\n"
                f"🆔 UID: <code>{chat_id}</code>\n"
                f"🔗 ইউজারনেম: {uname}\n"
                f"👥 মোট ইউজার: <b>{len(users)} জন</b>"
            ), auto=False)
    else:
        updated = False
        if users[chat_id].get("username") != username: users[chat_id]["username"] = username; updated = True
        if users[chat_id].get("first_name") != first_name: users[chat_id]["first_name"] = first_name; updated = True
        if updated: save_db()

# --- API Methods ---
def api_call(method, payload=None):
    url = f"{BASE_URL}/{method}"
    try:
        res = tg_session.post(url, json=payload, timeout=60) if payload is not None else tg_session.get(url, timeout=60)
        return res.json()
    except Exception:
        return {}

_EMO_MAP = None
_TAG_RE = re.compile(r'(<tg-emoji[^>]*>.*?</tg-emoji>)', re.S)

def premiumize(text):
    global _EMO_MAP
    if _EMO_MAP is None:
        _EMO_MAP = {}
        for v in _PEM_BASE.values():
            m_ = re.search(r'emoji-id="(\d+)">(.+?)</tg-emoji>', v)
            if m_: _EMO_MAP.setdefault(m_.group(2), m_.group(1))
    parts = _TAG_RE.split(text)
    for i in range(0, len(parts), 2):
        for ch, eid in _EMO_MAP.items():
            if ch in parts[i]:
                parts[i] = parts[i].replace(ch, f'<tg-emoji emoji-id="{eid}">{ch}</tg-emoji>')
    return "".join(parts)

def prep_text(text, auto=True):
    text = premiumize(text or "")
    if auto:
        out = []
        for ln in text.split("\n"):
            vis = re.sub(r"<[^>]+>", "", ln).strip()
            if (len(vis) > 2 and "<tg-emoji" not in ln and not set(vis) <= set("─━-=_ ")
                    and not ln.lstrip().startswith(("<code>", "<pre>", "http"))):
                ln = PEM["pin"] + " " + re.sub(r"^(\s*)[•\-]\s+", r"\1", ln)
            out.append(ln)
        text = "\n".join(out)
    return text

def send_message(chat_id, text, reply_markup=None, parse_mode="HTML", auto=True):
    if parse_mode == "HTML": text = prep_text(text, auto)
    payload = {"chat_id": chat_id, "text": text, "parse_mode": parse_mode, "disable_web_page_preview": True}
    if reply_markup: payload["reply_markup"] = reply_markup
    return api_call("sendMessage", payload)

def send_document(chat_id, document_path):
    try:
        with open(document_path, "rb") as f:
            return tg_session.post(f"{BASE_URL}/sendDocument", data={"chat_id": chat_id}, files={"document": f}, timeout=60).json()
    except Exception: return {}

def download_file(file_id, save_path):
    res = api_call("getFile", {"file_id": file_id})
    if res.get("ok"):
        try:
            r = tg_session.get(f"https://api.telegram.org/file/bot{TOKEN}/{res['result'].get('file_path')}", timeout=60)
            if r.status_code == 200:
                with open(save_path, "wb") as f: f.write(r.content)
                return True
        except Exception: pass
    return False

def get_file_bytes(file_id):
    res = api_call("getFile", {"file_id": file_id})
    if res.get("ok"):
        try:
            r = tg_session.get(f"https://api.telegram.org/file/bot{TOKEN}/{res['result'].get('file_path')}", timeout=60)
            if r.status_code == 200: return r.content
        except Exception: pass
    return None

def send_document_bytes(chat_id, data, filename, caption=""):
    try:
        return tg_session.post(f"{BASE_URL}/sendDocument", data={"chat_id": chat_id, "caption": caption},
                               files={"document": (filename, data)}, timeout=60).json()
    except Exception: return {}

def edit_message(chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
    if message_id is None: return send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
    if parse_mode == "HTML": text = prep_text(text)
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": parse_mode, "disable_web_page_preview": True}
    if reply_markup: payload["reply_markup"] = reply_markup
    return api_call("editMessageText", payload)

def delete_message(chat_id, message_id):
    if message_id is None: return {}
    return api_call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

def answer_callback(callback_id, text="", show_alert=False):
    if callback_id is None: return
    api_call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text, "show_alert": show_alert})

# --- Buttons with Emojis ---
BTN_DEF = {
    'balance':     ("💰 ব্যালেন্স", "6312104703815590263", "primary"),
    'work':        ("💼 কাজ", "5197269100878907942", "danger"),
    'work_inline': ("💼 কাজ", "5197269100878907942", "danger"),
    'withdraw':    ("💸 উত্তোলন", "6053104294532487625", "success"),
    'support':     ("💬 সাপোর্ট", "5337302974806922068", "primary"),
    'referrals':   ("👥 আমার রেফারেল", "5420396762189831222", "primary"),
    'newuser':     ("🆕 আমি নতুন", "6314426086394436542", "success"),
    'bonus':       ("🎁 ডেইলি বোনাস", "6109561463544747928", "success"),
    'leaderboard': ("🏆 লিডারবোর্ড", "6183661284467152997", "primary"),
    'promo':       ("🎟 প্রোমো কোড", "5420396762189831222", "success"),
    'proxy':       ("🛒 প্রক্সি কিনুন", "6109561463544747928", "primary"),
    'lang':        ("🌐 ভাষা পরিবর্তন", "5408854183610688918", "danger"),
    'admin_panel': ("⚙️ Admin Panel", "6053063247530039664", "danger"),
    'ig_task':     ("📸 Instagram 2FA", "5281024850096301559", "success"),
    'fb_task':     ("📘 Facebook Cookies", "6235748783817234507", "success"),
    'tw_task':     ("✖️ Twitter 2FA+Cook", "5281024850096301559", "primary"),
    'set2fa':      ("🔐 2FA Set", "5429405838345265327", "success"),
    'send_uid':    ("🆔 Send UID", "5353001161878182134", "success"),
    'howto':       ("▶️ Task Tutorial", "5278611117130653414", "primary"),
    'done':        ("✅ Account Done", "6336942465328616971", "success"),
    'cancel':      ("❌ বাতিল", "6052869226677410910", "danger"),
    'back':        ("🔙 পিছনে", "6109360506319935223", "primary"),
}

BTN_EN = {
    'balance': "💰 Balance", 'work': "💼 Work", 'withdraw': "💸 Withdraw", 'support': "💬 Support",
    'referrals': "👥 My Referrals", 'newuser': "🆕 New User", 'bonus': "🎁 Daily Bonus",
    'leaderboard': "🏆 Leaderboard", 'promo': "🎟 Promo Code", 'proxy': "🛒 Buy Proxy",
    'lang': "🌐 Change Language", 'cancel': "❌ Cancel", 'back': "🔙 Back"
}

STYLE_NAMES = {"primary": "Blue", "success": "Green", "danger": "Red", "default": "Default (grey)"}
MAIN_KEYS = ("balance", "work", "withdraw", "support", "referrals", "newuser", "bonus", "leaderboard", "promo", "proxy", "lang")
TOGGLE_KEYS = MAIN_KEYS + ("work_inline", "fb_task", "ig_task", "tw_task", "howto")

def btn_on(key): return key not in TOGGLE_KEYS or (admin_settings.get("buttons") or {}).get(key, {}).get("on", True) is not False
def btn_over(key): return (admin_settings.get("buttons") or {}).get(key, {})
def btn_label(key): return btn_over(key).get("text") or BTN_DEF[key][0]

EM_DEF = {
    'em_fb': ("Facebook emoji", "6235748783817234507", "📘"),
    'em_ig': ("Instagram emoji", "5281024850096301559", "📸"),
    'em_tw': ("Twitter emoji", "5281024850096301559", "✖️"),
}

def em_premium(name): o = btn_over("em_" + name); return o["emoji"] if "emoji" in o else EM_DEF["em_" + name][1]
def em_tag(name): pr = em_premium(name); return f'<tg-emoji emoji-id="{pr}">{EM_DEF["em_" + name][2]}</tg-emoji>' if pr else ""
def btn_emoji(key):
    o = btn_over(key)
    if "emoji" in o: return o["emoji"]
    if key in ("fb_task", "ig_task", "tw_task"): return em_premium(key.split("_")[0])
    return BTN_DEF[key][1]
def btn_style(key): o = btn_over(key); return o["style"] if "style" in o else BTN_DEF[key][2]

def B(key, suffix="", chat_id=None):
    lbl = btn_label(key)
    if chat_id and get_lang(chat_id) == "en" and key in BTN_EN: lbl = BTN_EN[key]
    d = {"text": lbl + suffix}
    e, s_ = btn_emoji(key), btn_style(key)
    if e: d["icon_custom_emoji_id"] = e
    if s_ and s_ != "default": d["style"] = s_
    return d

def _nrm(t): return re.sub(r"^[^\w\u0980-\u09FF]+", "", (t or "").strip())

def is_btn(text, key, suffix=""):
    opts = [_nrm(btn_label(key) + suffix), _nrm(BTN_DEF[key][0] + suffix)]
    if key in BTN_EN: opts.append(_nrm(BTN_EN[key] + suffix))
    return _nrm(text) in opts

LEGACY_TASK = {"fb_task": ("FB Cookies", "Facebook"), "ig_task": ("Instagram",), "tw_task": ("Twitter",)}
def is_task(text, key):
    n = _nrm(text)
    for lab in (btn_label(key), BTN_DEF[key][0]) + LEGACY_TASK.get(key, ()):
        if n.startswith(_nrm(lab) + " ("): return True
    return False

def ig_suffix(): return f" (৳{rates['ig_2fa']:.2f})"
def fb_suffix(): return f" (৳{rates['fb_cookies']:.2f})"
def tw_suffix(): return f" ({rates.get('tw_2fa_cook', 5.70):.2f} ৳)"

# --- Keyboards ---
ADMIN_MODE = {}

def getMainMenu(chat_id=None):
    if chat_id is not None and chat_id in ADMIN_MODE and is_admin(chat_id):
        return getAdminReplyMenu(chat_id)
    
    flat = []
    for k in MAIN_KEYS:
        if not btn_on(k):
            continue
        if k == "bonus" and not admin_settings.get("daily_bonus_on", True):
            continue
        if k == "promo" and not admin_settings.get("promo_on", True):
            continue
        flat.append(B(k, chat_id=chat_id))
        
    kb = [flat[i:i + 2] for i in range(0, len(flat), 2)]
    if chat_id is not None and is_admin(chat_id):
        kb.append([B("admin_panel")])
    return {"keyboard": kb, "resize_keyboard": True}

def getWorkMenu():
    kb = []
    if btn_on("tw_task"): kb.append([B("tw_task", tw_suffix())])
    if btn_on("fb_task"): kb.append([B("fb_task", fb_suffix())])
    if btn_on("ig_task"): kb.append([B("ig_task", ig_suffix())])
    for ct in admin_settings.get("custom_tasks", []):
        if ct.get("on", True):
            kb.append([{"text": f"{ct['name']} (৳{float(ct.get('rate', 0)):.2f})"}])
    kb.append([B("back")])
    return {"keyboard": kb, "resize_keyboard": True}

def guide_set(key):
    g_ = (admin_settings.get(key) or {})
    if g_.get("type") == "text":
        t_ = (g_.get("text") or "").strip()
        return bool(t_) and "এখানে থাকবে" not in t_ and not t_.endswith("থাকবে।")
    return bool(g_)

def getIgActionMenu(): return {"keyboard": [[B("set2fa")], [B("cancel")] + ([B("howto")] if btn_on("howto") and guide_set("igGuide") else [])], "resize_keyboard": True}
def getTwActionMenu(): return {"keyboard": [[B("set2fa")], [B("cancel")] + ([B("howto")] if btn_on("howto") and guide_set("twGuide") else [])], "resize_keyboard": True}
def getFbActionMenu(): return {"keyboard": [[B("send_uid")], [B("cancel")] + ([B("howto")] if btn_on("howto") and guide_set("fbGuide") else [])], "resize_keyboard": True}
def getDoneMenu(): return {"keyboard": [[B("done")], [B("cancel")]], "resize_keyboard": True}
def getCancelMenu(): return {"keyboard": [[B("cancel")]], "resize_keyboard": True}

def ib(text, cb, icon=None, style="primary"):
    d = {"text": text, "callback_data": cb}
    if icon:
        d["icon_custom_emoji_id"] = icon
    return d

def ab(text, icon, style="primary"):
    return {"text": text, "icon_custom_emoji_id": icon, "style": style}

ADMIN_LABELS = {
    "📊 Status": "admin_users", "🔍 User Search / Ban": "admin_usersearch", "📢 Broadcast": "admin_broadcast",
    "🎛 Control Panel": "admin_cp", "💰 Set Rates": "admin_set_rates", "🛠 Manage Tasks": "admin_tasks", "💬 Support Link": "admin_support",
    "📢 Join Channel": "admin_channel", "💸 Withdraw Methods": "admin_withdraw_methods", "⏳ Pending Withdraw": "admin_pending_wd",
    "▶️ Tutorial Settings": "__tutorial", "🔐 Password Settings": "admin_password", "🎁 Referral Settings": "admin_ref_settings",
    "🎨 Customize": "admin_customize", "🎁 Bonus & Limits": "admin_bonus_limits", "🎟 Promo Codes": "admin_promo",
    "🛒 Proxy Stock": "admin_proxy", "🔧 Maintenance": "admin_maint", "📢 Proof Channel": "admin_proof",
    "📥 Download DB": "admin_download_db", "📤 Upload DB": "admin_upload_db", "👑 Manage Admins": "owner_manage_admins",
    "FB New User Video": "admin_set_nu_fb", "IG New User Video": "admin_set_nu_ig",
    "FB Work Video": "admin_set_fb_guide", "IG Work Video": "admin_set_ig_guide", "TW Work Video": "admin_set_tw_guide",
    "🔙 Back to Admin": "__home", "🏠 Main Menu": "__main",
}

def getAdminReplyMenu(chat_id):
    if ADMIN_MODE.get(chat_id) == "tut":
        return {"keyboard": [[ab("FB New User Video", em_premium("fb")), ab("IG New User Video", em_premium("ig"))],
                             [ab("FB Work Video", em_premium("fb"), "success"), ab("IG Work Video", em_premium("ig"), "success")],
                             [ab("TW Work Video", em_premium("tw"), "primary")],
                             [ab("🔙 Back to Admin", "6109360506319935223", "danger")]], "resize_keyboard": True}
    kb = [
        [ab("📊 Status", "5352861489541714456"), ab("🔍 User Search / Ban", "5353032893096567467", "danger")],
        [ab("📢 Broadcast", "5337302974806922068", "success"), ab("🔧 Maintenance", "6053063247530039664", "danger")],
        [ab("🎛 Control Panel", "5408854183610688918", "success"), ab("💰 Set Rates", "5420155432272438703")],
        [ab("🛠 Manage Tasks", "6053063247530039664", "primary")],
        [ab("🎁 Bonus & Limits", "6109561463544747928", "success"), ab("🎟 Promo Codes", "5420396762189831222")],
        [ab("🛒 Proxy Stock", "6109561463544747928"), ab("📢 Proof Channel", "6260265754222924781")],
        [ab("💬 Support Link", "5337302974806922068"), ab("📢 Join Channel", "6260265754222924781")],
        [ab("⏳ Pending Withdraw", "6206118633370818254", "success"), ab("💸 Withdraw Methods", "6111799373434197692")],
        [ab("▶️ Tutorial Settings", "5353027129250453493", "success"), ab("🔐 Password Settings", "5429405838345265327", "success")],
        [ab("🎁 Referral Settings", "6053063247530039664", "success"), ab("🎨 Customize", "6053063247530039664", "success")],
        [ab("📥 Download DB", "5352721946054268944"), ab("📤 Upload DB", "5352721946054268944")],
    ]
    if str(chat_id) == str(ADMIN_ID): kb.append([ab("👑 Manage Admins", "6053063247530039664", "danger")])
    kb.append([ab("🏠 Main Menu", "6109360506319935223", "danger")])
    return {"keyboard": kb, "resize_keyboard": True}

def admin_dispatch(chat_id, text):
    if not is_admin(chat_id): return False
    act = ADMIN_LABELS.get((text or "").strip())
    if not act: return False
    user_states[chat_id] = "main"
    if act == "__main":
        ADMIN_MODE.pop(chat_id, None)
        send_message(chat_id, "Main menu", reply_markup=getMainMenu(chat_id))
    elif act == "__home":
        ADMIN_MODE[chat_id] = "home"
        send_message(chat_id, (
            f"{PEM['admin']} <b>Admin Panel</b>\n"
            f"🆔 আপনার Admin ID: <code>{chat_id}</code>\n"
            f"👥 মোট ইউজার: <b>{len(users)} জন</b>"
        ), reply_markup=getAdminReplyMenu(chat_id), auto=False)
    elif act == "__tutorial":
        ADMIN_MODE[chat_id] = "tut"
        send_message(chat_id, f"{PEM['view']} <b>Tutorial Settings</b>", reply_markup=getAdminReplyMenu(chat_id))
    else:
        if chat_id not in ADMIN_MODE: ADMIN_MODE[chat_id] = "home"
        _handle_callback({"id": None, "data": act, "message": {"chat": {"id": chat_id}, "message_id": None}})
    return True

# ---- Control Panel ----
CP = {"fb": ("Facebook Cookies", "FB Cookies"), "ig": ("Instagram 2FA", "Instagram 2FA"), "tw": ("Twitter 2FA+Cook", "Twitter 2FA+Cook")}

def _u_label(uid):
    u = users.get(uid, {})
    uname = u.get("username")
    fname = str(u.get("first_name") or "User").strip()
    return (f"@{uname}" if uname else "No Username"), fname

def cp_home_kb():
    return {"inline_keyboard": [
        [ib("✖️ Twitter 2FA+Cook", "cp:tw", em_premium("tw"))],
        [ib("📘 Facebook Cookies", "cp:fb", em_premium("fb")), ib("📸 Instagram 2FA", "cp:ig", em_premium("ig"))],
        [ib("🔙 Back", "admin_back", "6109360506319935223")]]}

def cp_kb(p):
    return {"inline_keyboard": [
        [ib("📥 Download Pending (All)", f"cp_dl:{p}", "5352721946054268944")],
        [ib("👤 Pending by User (আলাদা ফাইল ও রিপোর্ট)", f"cp_u:{p}", "5352861489541714456")],
        [ib("🔙 Back", "admin_cp", "6109360506319935223")]]}

def sub_ident(s):
    if s.get("platform") == "FB Cookies": return str(s.get("uid") or "")
    return str(s.get("accUsername") or s.get("userSubmission", "")).strip()

def pending_subs(p): return [s for s in submissions if s.get("status") == "pending" and s.get("platform") == CP[p][1]]

def build_pending_sheet(p, subs, file_prefix=None):
    if p == "fb":
        head = ["Telegram Username", "User Name", "User ID", "UID", "Password", "Cookies"]
    elif p == "tw":
        head = ["Telegram Username", "User Name", "User ID", "Username", "Password", "2FA Key", "Cookies"]
    else:
        head = ["Telegram Username", "User Name", "User ID", "Username", "Password", "2FA Key"]

    subs_sorted = sorted(subs, key=lambda x: str(x.get("userId", "")))
    rows = []
    for s_ in subs_sorted:
        uid = s_.get("userId")
        tg_un, tg_fn = _u_label(uid)
        if p == "fb":
            rows.append([tg_un, tg_fn, uid, sub_ident(s_), s_.get("password", TASK_PASS), s_.get("cookies", "")])
        elif p == "tw":
            rows.append([tg_un, tg_fn, uid, sub_ident(s_), s_.get("password", TASK_PASS), s_.get("key", ""), s_.get("cookies", "")])
        else:
            rows.append([tg_un, tg_fn, uid, sub_ident(s_), s_.get("password", TASK_PASS), s_.get("key", "")])

    name = file_prefix or f"{CP[p][0]}_Pending"
    if openpyxl:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = name[:31]
        ws.append(head)
        for r in rows:
            ws.append(r)
        bio = io.BytesIO()
        wb.save(bio)
        return bio.getvalue(), name + ".xlsx"
    bio = io.StringIO()
    w = csv.writer(bio)
    w.writerow(head)
    w.writerows(rows)
    return ("\ufeff" + bio.getvalue()).encode("utf-8"), name + ".csv"

def build_result_sheet(p, action, done):
    ok = action == "accept"
    head = ["Telegram Username", "User Name", "User ID", "UID" if p == "fb" else "Username", "Status", "Reward (BDT)"]
    rows = []
    for i, u, r in done:
        tg_un, tg_fn = _u_label(u)
        rows.append([tg_un, tg_fn, u, i, "Approved" if ok else "Rejected", f"{r:g}" if ok else "-"])
    name = f"{CP[p][0]}_{'Approved' if ok else 'Rejected'}_Report"
    if openpyxl:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = ("Approved" if ok else "Rejected")
        ws.append(head)
        for r in rows:
            ws.append(r)
        bio = io.BytesIO()
        wb.save(bio)
        return bio.getvalue(), name + ".xlsx"
    bio = io.StringIO()
    w = csv.writer(bio)
    w.writerow(head)
    w.writerows(rows)
    return ("\ufeff" + bio.getvalue()).encode("utf-8"), name + ".csv"

def sheet_rows(data, filename=""):
    name = (filename or "").lower(); rows = []
    if name.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        for ws in wb.worksheets:
            for r in ws.iter_rows(values_only=True):
                row = [str(int(c) if isinstance(c, float) and c.is_integer() else c).strip() for c in r if c is not None and str(c).strip()]
                if row: rows.append(row)
        wb.close(); return rows
    text = data.decode("utf-8-sig", errors="ignore")
    for ln in text.replace("\r", "").split("\n"):
        cells = [c.strip() for c in re.split(r"[,;\t]", ln) if c.strip()]
        if cells: rows.append(cells)
    return rows

def sheet_tokens(rows):
    toks = set()
    for row in rows:
        for cell in row:
            c = str(cell).strip().lower()
            if c:
                toks.add(c)
                for part in re.split(r'[\s,;|:/\\"\'()\[\]{}<>=]+', c):
                    if part:
                        toks.add(part)
    return toks

def apply_review(p, action, matched, reason=""):
    ok = action == "accept"; name, em = TASK_NAME[p], PEM[p]; done, totals, pct_list = [], {}, []
    for s_ in matched:
        ident, uid = sub_ident(s_), s_["userId"]
        if ok:
            s_["status"] = "approved"
            if uid in users:
                users[uid]["balance"] += s_["reward"]; users[uid]["totalEarned"] += s_["reward"]
            done.append((ident, uid, s_["reward"]))
            rid = (users.get(uid) or {}).get("referredBy")
            if admin_settings.get("refPctOn") and rid in users:
                pct_list.append((rid, round(s_["reward"] * float(admin_settings.get("refPct", 0)) / 100.0, 2), name, ident))
            usd_val = f"${(s_['reward'] / 133.0):.3f}"
            short_name = "Twitter 2FA" if p == "tw" else name
            cur_bal = users.get(uid, {}).get("balance", 0.0)
            send_message(uid, (
                f"{PEM['party']} আপনার একটি {em} {short_name} কাজ (<code>{ident}</code>) <b>অ্যাপ্রুভ</b> হয়েছে!\n"
                f"{PEM['bal']} যুক্ত হয়েছে: <b>{s_['reward']:.2f} ৳ ({usd_val})</b>\n"
                f"💼 নতুন ব্যালেন্স: <b>{cur_bal:.2f} ৳</b>"
            ), auto=False)
        else:
            s_["status"] = "rejected"
            if reason:
                s_["reject_reason"] = reason
            done.append((ident, uid, 0))
            short_name = "Twitter 2FA" if p == "tw" else name
            reason_txt = f"\n📝 কারণ: <b>{html.escape(reason)}</b>" if reason else ""
            send_message(uid, (
                f"{PEM['no']} আপনার একটি {em} {short_name} কাজ (<code>{ident}</code>) <b>রিজেক্ট</b> করা হয়েছে।{reason_txt}\n"
                f"কোনো ভুল মনে হলে সাপোর্টে জানান।"
            ), auto=False)
        totals[uid] = totals.get(uid, 0) + 1; time.sleep(0.03)
    save_db()
    for uid, n in totals.items():
        if ok: ref_try_pay(uid)
        send_message(uid, f"{PEM['ok'] if ok else PEM['no']} Total {'Approved' if ok else 'Rejected'}: <b>{n} টি</b>", auto=False)
    for rid, amt, tname, ident in pct_list:
        if amt > 0 and rid in users:
            users[rid]["balance"] += amt; users[rid]["totalEarned"] += amt; users[rid]["refEarned"] = users[rid].get("refEarned", 0) + amt
            send_message(rid, f"{PEM['congrat']} আপনার রেফার করা ইউজারের {tname} কাজ অ্যাপ্রুভ হওয়ায় আপনি {amt:g}৳ কমিশন পেয়েছেন।", auto=False)
    save_db(); return done

def ref_try_pay(uid):
    u = users.get(uid)
    if not u or not u.get("referredBy") or u.get("referralBonusPaid") or not admin_settings.get("refFixOn", True): return
    need = int(admin_settings.get("referralTasksRequired", 5))
    if need > 0 and len([x for x in submissions if x["userId"] == uid and x["status"] == "approved"]) < need: return
    if need == 0 and not check_force_sub(uid): return
    rid = u["referredBy"]
    if rid not in users or rid == uid: return
    u["referralBonusPaid"] = True
    bonus = float(admin_settings.get("referralBonusAmount", 10.0))
    users[rid]["balance"] += bonus; users[rid]["totalEarned"] += bonus; users[rid]["refEarned"] = users[rid].get("refEarned", 0) + bonus
    save_db()
    send_message(rid, f"{PEM['congrat']} আপনার রেফার লিংক থেকে নতুন ইউজার জয়েন হওয়ায় আপনি {bonus:g}৳ বোনাস পেয়েছেন।", auto=False)

def run_review(chat_id, p, action, rows):
    toks = sheet_tokens(rows); pend = pending_subs(p)
    matched = [s for s in pend if (sub_ident(s) and sub_ident(s).lower() in toks) or s["id"].lower() in toks]
    done = apply_review(p, action, matched); ok = action == "accept"
    user_states[chat_id] = "main"
    send_message(chat_id, f"{PEM['ok'] if ok else PEM['no']} <b>{CP[p][0]} {'Approved' if ok else 'Rejected'}: {len(done)}</b>\nStill pending: {len(pend) - len(matched)}", reply_markup=getMainMenu(chat_id))
    if done:
        data, fname = build_result_sheet(p, action, done)
        send_document_bytes(chat_id, data, fname, f"{CP[p][0]} report — {len(done)}")

def norm_support(t):
    t = (t or "").strip()
    if not t:
        return None
    if t.startswith("@"):
        u = t[1:].strip()
        return f"https://t.me/{u}" if re.fullmatch(r"[A-Za-z0-9_]{3,64}", u) else None
    if t.startswith(("t.me/", "telegram.me/")):
        return "https://" + t
    if re.match(r"https?://\S+$", t):
        return t
    if re.fullmatch(r"[A-Za-z0-9_]{3,64}", t):
        return f"https://t.me/{t}"
    return None

def norm_channel(t):
    m = re.fullmatch(r"(?:https?://)?(?:t\.me/|telegram\.me/)?@?([A-Za-z][A-Za-z0-9_]{3,31})/?", (t or "").strip())
    return "@" + m.group(1) if m else None

KIND = {"ch": ("Join Channels", "➕ Add Channel", "admin_channel", "join_channels"),
        "sp": ("Support Links", "➕ Add Support", "admin_support", "support_links")}

def link_menu(kind):
    title, addlabel, menucb, key = KIND[kind]
    items = join_channel_items() if kind == "ch" else support_items()
    rows = [[ib(addlabel, f"{kind}_add", "6312260233171312151")]]
    for i, it in enumerate(items): rows.append([ib(it["name"], f"{kind}_i:{i}", "5352597830089347330")])
    rows.append([ib("🔙 Back", "admin_back", "6109360506319935223")])
    return f"{PEM['gear']} <b>{title}</b>", {"inline_keyboard": rows}

def link_detail(kind, idx):
    title, addlabel, menucb, key = KIND[kind]
    items = join_channel_items() if kind == "ch" else support_items()
    if idx >= len(items): return link_menu(kind)
    return f"{PEM['gear']} <b>{html.escape(items[idx]['name'])}</b>\n<code>{html.escape(items[idx]['v'])}</code>", {
        "inline_keyboard": [
            [ib("✏️ Edit Name", f"{kind}_n:{idx}"), ib("🔗 Edit Link", f"{kind}_e:{idx}")],
            [ib("🗑 Delete", f"{kind}_d:{idx}")],
            [ib("🔙 Back", menucb)]]}

def cz_list_kb():
    rows, cur = [], []
    for k in BTN_DEF:
        cur.append(ib(btn_label(k) + ("" if btn_on(k) else " (OFF)"), f"czs:{k}", btn_emoji(k) or None))
        if len(cur) == 2: rows.append(cur); cur = []
    if cur: rows.append(cur)
    rows.append([ib("🔙 Back", "admin_back", "6109360506319935223")])
    return {"inline_keyboard": rows}

def cz_detail(k):
    on = btn_on(k)
    txt = f"{PEM['gear']} <b>{html.escape(btn_label(k))}</b>\nColor: <b>{STYLE_NAMES.get(btn_style(k))}</b>\nStatus: <b>{'ON' if on else 'OFF'}</b>"
    kb = {"inline_keyboard": [
        [ib("✏️ Rename", f"czn:{k}"), ib("😀 Emoji", f"cze:{k}")],
        [ib("🎨 Color", f"czc:{k}"), ib("♻️ Reset", f"czr:{k}")]]}
    if k in TOGGLE_KEYS: kb["inline_keyboard"].append([ib("🔴 Turn OFF" if on else "🟢 Turn ON", f"czt:{k}")])
    kb["inline_keyboard"].append([ib("🔙 Back", "admin_customize")])
    return txt, kb

def cz_save(k, **kw):
    admin_settings.setdefault("buttons", {}).setdefault(k, {}).update(kw); save_db()

# ==============================================================================
# WITHDRAW & AUTO PAYMENT PROOF
# ==============================================================================
WD_M = {"bkash": ("bKash", "bKash", "bd"), "nagad": ("Nagad", "Nagad", "bd"), "rocket": ("Rocket", "Rocket", "rocket"),
        "binance": ("Binance", "Binance", "any"), "upay": ("Upay", "Upay", "bd")}
WD_PROMPT = {"bkash": "আপনার বিকাশ নাম্বার দেন।", "nagad": "আপনার নগদ নাম্বার দেন।",
             "rocket": "আপনার রকেট ১২ ডিজিটের নাম্বার দেন।", "binance": "আপনার Binance Pay ID / USDT অ্যাড্রেস দেন।",
             "upay": "আপনার উপায় নাম্বার দেন।"}
WD_EMOJI = {"bkash": "6237975191784266396", "nagad": "6235336389647407554", "rocket": "6235655011796261649",
            "binance": "6237610939902858402", "upay": "6205972007482300169"}
WD_LABEL_RE = re.compile(r"^[^\w]*(" + "|".join([v[0] for v in WD_M.values()]) + r")\s*->")

def wd_cfg(m): return (admin_settings.get("wd") or {}).get(m, {})
def wd_emoji(m): return str(wd_cfg(m).get("emoji") or WD_EMOJI.get(m) or "6111799373434197692")
def wd_em(m): return f'<tg-emoji emoji-id="{wd_emoji(m)}">💸</tg-emoji>'
def wd_on(m): return wd_cfg(m).get("on", True) is not False
def wd_min(m):
    try: return float(wd_cfg(m).get("min", 50))
    except: return 50.0
def wd_charge_raw(m): return str(wd_cfg(m).get("charge", "0")).strip() or "0"
def wd_charge_calc(m, amount):
    raw = wd_charge_raw(m)
    return round(amount * float(raw[:-1]) / 100.0 if raw.endswith("%") else float(raw), 2)
def wd_method_from_text(text):
    m_ = WD_LABEL_RE.match((text or "").strip())
    if not m_: return None
    for k, v in WD_M.items():
        if v[0] == m_.group(1): return k
    return None

def wd_menu_kb():
    rows = [[{"text": f"{v[0]} -> Min: {wd_min(k):g}৳ (Fee: {wd_charge_raw(k)})", "icon_custom_emoji_id": wd_emoji(k), "style": "primary" if i % 2 == 0 else "success"}]
            for i, (k, v) in enumerate(WD_M.items()) if wd_on(k)]
    if not rows: return None
    rows.append([B("back")]); return {"keyboard": rows, "resize_keyboard": True}

def wd_show_menu(chat_id):
    kb = wd_menu_kb()
    if not kb: send_message(chat_id, f"{PEM['warn']} বর্তমানে সকল উইথড্র মাধ্যম বন্ধ আছে।", reply_markup=getMainMenu(chat_id)); return
    send_message(chat_id, f"{PEM['view']} <b>টাকা তোলার মাধ্যম সিলেক্ট করুন:</b>", reply_markup=kb)

def wd_select(chat_id, m):
    if users[chat_id]["balance"] < wd_min(m):
        send_message(chat_id, f"{PEM['no']} পর্যাপ্ত ব্যালেন্স নেই। মিনিমাম উইথড্র {wd_min(m):g}৳", reply_markup=getMainMenu(chat_id)); return
    send_message(chat_id, f"{wd_em(m)} কত টাকা উইথড্র করতে চান এমাউন্ট দেন:", reply_markup=getCancelMenu())
    user_states[chat_id] = f"wd_amount:{m}"

def wd_state(chat_id, state, text):
    if state.startswith("wd_amount:"):
        m = state.split(":")[1]
        try: amount = float(bn2en(text)); assert amount > 0
        except: send_message(chat_id, f"{PEM['warn']} সঠিক টাকার পরিমাণ লিখুন।", reply_markup=getCancelMenu()); return True
        if amount > users[chat_id]["balance"]:
            send_message(chat_id, f"{PEM['no']} পর্যাপ্ত ব্যালেন্স নেই।", reply_markup=getMainMenu(chat_id)); user_states[chat_id] = "main"; return True
        if amount < wd_min(m):
            send_message(chat_id, f"{PEM['no']} সর্বনিম্ন {wd_min(m):g}৳ উইথড্র করতে হবে।", reply_markup=getMainMenu(chat_id)); user_states[chat_id] = "main"; return True
        send_message(chat_id, f"{wd_em(m)} " + WD_PROMPT[m], reply_markup=getCancelMenu())
        user_states[chat_id] = f"wd_number:{m}:{amount}"; return True
    if state.startswith("wd_number:"):
        _, m, amt = state.split(":"); amount = float(amt); acc = text.strip()
        charge = wd_charge_calc(m, amount)
        users[chat_id]["balance"] -= amount
        users[chat_id]["pendingWithdraw"] = users[chat_id].get("pendingWithdraw", 0) + amount
        w = {"id": uuid.uuid4().hex[:13], "userId": chat_id, "method": m, "account": acc, "amount": amount,
             "charge": charge, "net": round(amount - charge, 2), "status": "pending", "time": time.strftime("%Y-%m-%d %H:%M:%S"), "notif": []}
        withdrawals.append(w); save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['wait']} <b>উইথড্র রিকোয়েস্ট পেন্ডিং!</b>\nমেথড: {WD_M[m][0]}\nএমাউন্ট: ৳{amount:g}\nপাবেন: ৳{w['net']:g}", reply_markup=getMainMenu(chat_id))
        for a in admin_ids():
            res = send_message(a, wd_details(w), reply_markup=wd_kb(w))
            try: w["notif"].append([a, res["result"]["message_id"]])
            except: pass
        save_db(); return True
    return False

def wd_details(w, status="pending"):
    u = users.get(w["userId"], {}); nm = html.escape(str(u.get("first_name") or "User"))
    return (f"{PEM['wait']} <b>Withdraw Request ({status.upper()})</b>\n────────────────\n"
            f"{PEM['user']} User: {nm} (<code>{w['userId']}</code>)\n"
            f"{wd_em(w['method'])} {WD_M[w['method']][1]}: <code>{html.escape(w['account'])}</code>\n"
            f"{PEM['wd']} Amount: <b>৳{w['amount']:g}</b> | Payable: <b>৳{w['net']:g}</b>\nDate: {w['time']}")

def wd_pending_list():
    pend = [w for w in withdrawals if w["status"] == "pending"]
    if not pend: return f"{PEM['ok']} No pending withdraw requests.", None
    rows = [[ib(f"{WD_M[w['method']][1]} ৳{w['amount']:g} • {w['userId']}", f"wv:{w['id']}", wd_emoji(w["method"]))] for w in pend[:50]]
    return f"{PEM['wait']} <b>Pending Withdraw ({len(pend)})</b>", {"inline_keyboard": rows}

def wd_kb(w, back=False):
    rows = [[ib("✅ Approve", f"wa:{w['id']}", "6336942465328616971"), ib("❌ Reject", f"wr:{w['id']}", "6052869226677410910")]]
    if back: rows.append([ib("🔙 Back", "admin_pending_wd")])
    return {"inline_keyboard": rows}

def wd_process(w, ok):
    uid = w["userId"]; w["status"] = "approved" if ok else "rejected"; u = users.get(uid)
    if u:
        u["pendingWithdraw"] = max(0.0, u.get("pendingWithdraw", 0) - w["amount"])
        if ok: u["totalWithdrawn"] = u.get("totalWithdrawn", 0) + w["amount"]
        else: u["balance"] += w["amount"]
    save_db()
    if ok:
        send_message(uid, f"{PEM['ok']} <b>পেমেন্ট সফল হয়েছে!</b>\nআপনার {w['amount']:g}৳ ({WD_M[w['method']][0]}) পেমেন্ট পাঠানো হয়েছে।")
        pch = admin_settings.get("proof_channel", "")
        if pch:
            masked_name = (str((u or {}).get("first_name") or "User")[:3] + "***")
            proof = (f"✅ <b>PAYMENT SUCCESSFUL</b>\n━━━━━━━━━━━━━━━━\n"
                     f"👤 ইউজার: <b>{html.escape(masked_name)}</b>\n"
                     f"💳 মেথড: <b>{WD_M[w['method']][0]}</b>\n"
                     f"💰 এমাউন্ট: <b>৳{w['amount']:g}</b>\n"
                     f"🤖 বট: @{bot_username}\n━━━━━━━━━━━━━━━━")
            send_message(pch, proof)
    else:
        send_message(uid, f"{PEM['no']} আপনার {w['amount']:g}৳ উত্তোলনের অনুরোধ প্রত্যাখ্যান করা হয়েছে এবং ব্যালেন্স ফেরত দেওয়া হয়েছে।")
    for chat, mid in w.get("notif", []): edit_message(chat, mid, wd_details(w, w["status"]))

def wd_admin_list():
    rows = [[ib(f"{v[1]} — {'ON' if wd_on(k) else 'OFF'}", f"wm:{k}", wd_emoji(k))] for k, v in WD_M.items()]
    rows.append([ib("🔙 Back", "admin_back")])
    return f"{PEM['view']} <b>Withdraw Methods</b>", {"inline_keyboard": rows}

def wd_admin_detail(k):
    name = wd_cfg(k).get("name") or (WD_M[k][1] if k in WD_M else k)
    t = f"{PEM['gear']} <b>{html.escape(name)}</b>\nStatus: <b>{'ON' if wd_on(k) else 'OFF'}</b>\nMin: <b>{wd_min(k):g}৳</b>\nCharge: <b>{wd_charge_raw(k)}</b>"
    return t, {"inline_keyboard": [
        [ib("🔴 Turn OFF" if wd_on(k) else "🟢 Turn ON", f"wmt:{k}"), ib("✏️ Edit Name", f"wmn:{k}")],
        [ib("Set Min", f"wmm:{k}"), ib("Set Charge", f"wmc:{k}")],
        [ib("🗑 Delete", f"wmd:{k}"), ib("🔙 Back", "admin_withdraw_methods")]]}

# ---- User Search & MANUAL BAN System ----
def is_banned(uid): return (not is_admin(uid)) and bool(users.get(uid, {}).get("banned"))

def add_strike(uid):
    return

def usr_find(q):
    q = bn2en(q)
    if re.fullmatch(r"\d{3,15}", q) and int(q) in users: return int(q)
    name = q.lstrip("@").lower()
    for uid, u in users.items():
        if str(u.get("username") or "").lower() == name: return uid
    return None

def usr_info(uid):
    u = users.get(uid, {})
    banned = bool(u.get("banned", False))
    cnt = lambda st: len([x for x in submissions if x["userId"] == uid and x["status"] == st])
    t = (f"{PEM['user']} <b>ইউজার তথ্য (ID: <code>{uid}</code>)</b>\n━━━━━━━━━━━━━━━━\n"
         f"👤 নাম: {html.escape(str(u.get('first_name') or 'N/A'))}\n"
         f"💰 ব্যালেন্স: <b>{u.get('balance', 0):g} ৳</b>\n"
         f"🤑 মোট আয়: <b>{u.get('totalEarned', 0):g} ৳</b>\n"
         f"✅ সম্পন্ন: {cnt('approved')} | ⏳ পেন্ডিং: {cnt('pending')}\n"
         f"🚫 স্ট্যাটাস: <b>{'ব্যানড (BANNED)' if banned else 'সক্রিয় (ACTIVE)'}</b>")
    rows = [
        [ib("➕ Add Balance", f"ub_add:{uid}"), ib("➖ Cut Balance", f"ub_sub:{uid}")]
    ]
    if str(uid) != str(ADMIN_ID):
        rows.append([ib("✅ Unban User" if banned else "🚫 Ban User", f"ub_ban:{uid}")])
    return t, {"inline_keyboard": rows}

def tasks_admin_panel():
    t = "🛠 <b>কাজ ম্যানেজমেন্ট (Manage Tasks)</b>\n━━━━━━━━━━━━━━━━\n"
    t += "এখান থেকে যেকোনো কাজের <b>নাম পরিবর্তন (Edit Name)</b> এবং <b>Unlimited নতুন কাজ যোগ</b> করতে পারবেন:\n\n"
    rows = [[ib("➕ নতুন কাজ যোগ করুন (Add Task)", "task_add", "6312260233171312151")]]
    for k, label in (("tw_task", "Twitter"), ("fb_task", "Facebook"), ("ig_task", "Instagram")):
        st = "ON" if btn_on(k) else "OFF"
        rows.append([ib(f"✏️ {btn_label(k)} ({st})", f"czs:{k}")])
    for i, ct in enumerate(admin_settings.get("custom_tasks", [])):
        st = "ON" if ct.get("on", True) else "OFF"
        rows.append([ib(f"📌 {ct['name']} (৳{float(ct.get('rate', 0)):g}) [{st}]", f"ct_v:{i}")])
    rows.append([ib("🔙 Back", "admin_back", "6109360506319935223")])
    return t, {"inline_keyboard": rows}

def ct_detail_panel(idx):
    cts = admin_settings.get("custom_tasks", [])
    if idx >= len(cts):
        return tasks_admin_panel()
    ct = cts[idx]
    on = ct.get("on", True)
    t = (f"📌 <b>{html.escape(ct['name'])}</b>\n"
         f"━━━━━━━━━━━━━━━━\n"
         f"💰 রেট: <b>৳{float(ct.get('rate', 0)):.2f}</b>\n"
         f"📝 নির্দেশনা: {html.escape(ct.get('desc', ''))}\n"
         f"🔘 স্ট্যাটাস: <b>{'ON' if on else 'OFF'}</b>")
    kb = {"inline_keyboard": [
        [ib("✏️ নাম পরিবর্তন", f"ct_n:{idx}"), ib("💰 রেট পরিবর্তন", f"ct_r:{idx}")],
        [ib("📝 নির্দেশনা পরিবর্তন", f"ct_d:{idx}")],
        [ib("🔴 Turn OFF" if on else "🟢 Turn ON", f"ct_t:{idx}"), ib("🗑 Delete", f"ct_del:{idx}")],
        [ib("🔙 Back", "admin_tasks")]
    ]}
    return t, kb

def find_custom_task_by_text(text):
    t = (text or "").strip()
    for i, ct in enumerate(admin_settings.get("custom_tasks", [])):
        if ct.get("on", True) and t == f"{ct['name']} (৳{float(ct.get('rate', 0)):.2f})":
            return i, ct
    return None, None

# --- Task helpers ---
TASK_PASS = "Razikul@30"
_U_FIRST = ['rahim', 'karim', 'sajal', 'arif', 'tanvir', 'shakil', 'rony', 'rifat', 'tamim', 'hasan', 'anik', 'joy', 'fahim', 'rubel', 'sumon', 'nabil', 'sakib']
_U_LAST = ['khan', 'ahmed', 'ali', 'islam', 'miah', 'sarker', 'hasan', 'rana']
TASK_NAME = {"fb": "Facebook Cookies", "ig": "Instagram 2FA", "tw": "Twitter 2FA+Cook"}

def default_password():
    return f"Razikul@{datetime.now(timezone(timedelta(hours=6))).strftime('%d')}"

def task_password(k): return (admin_settings.get("passwords") or {}).get(k) or default_password()

def pw_panel():
    t = f"{PEM['key']} <b>Password Settings</b>\n\n"
    for k, label in (("tw", "Twitter"), ("ig", "Instagram"), ("fb", "Facebook")):
        t += f"• <b>{label}:</b> <code>{html.escape(task_password(k))}</code>\n"
    return t, {"inline_keyboard": [
        [ib("Twitter Password", "pw_set:tw"), ib("IG Password", "pw_set:ig")],
        [ib("FB Password", "pw_set:fb"), ib("Set All Same", "pw_set:both")],
        [ib("Reset Default", "pw_reset"), ib("🔙 Back", "admin_back")]]}

def gen_username(): return f"{random.choice(_U_FIRST)}_{random.choice(_U_LAST)}{random.randint(10, 999)}"
def gen_fb_name(): return random.choice(_U_FIRST).capitalize(), random.choice(_U_LAST).capitalize()
def bn2en(t): return str(t or "").translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")).strip()

def valid_2fa(key):
    key = str(key or "").replace(" ", "").strip()
    return len(key) in (16, 24, 32) and re.fullmatch(r"[A-Za-z2-7]+", key) is not None

def totp_codes(key):
    try: t = pyotp.TOTP(key); return t.now(), t.at(int(time.time()) + 30)
    except: return None, None

def validate_fb_cookies(raw, uid):
    if "c_user=" in raw and "xs=" in raw and str(uid) in raw: return raw.strip()
    return False

def admin_ids(): return [ADMIN_ID] + [a for a in admin_settings.get("admins", []) if a != ADMIN_ID]

def today_user_tasks(uid):
    tz = timezone(timedelta(hours=6)); today = datetime.now(tz).date()
    return len([x for x in submissions if x["userId"] == uid and datetime.fromtimestamp(x.get("submittedAt", 0), tz).date() == today])

def start_task(chat_id, k):
    lim = int(admin_settings.get("daily_task_limit", 0))
    if lim > 0 and today_user_tasks(chat_id) >= lim:
        send_message(chat_id, f"{PEM['warn']} আপনার আজকের কাজের লিমিট ({lim} টি) শেষ! আগামীকাল আবার কাজ করুন।", reply_markup=getMainMenu(chat_id))
        return

    if k == "tw":
        price = rates.get("tw_2fa_cook", 5.70)
        un = gen_username()
        pw = html.escape(task_password("tw"))
        txt = (
            f"🐦 <b>Twitter 2FA+Cook কাজ</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"👤 Username: <code>{un}</code>\n"
            f"🔑 Password: <code>{pw}</code>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🧾 উপরের ইউজারনেম ও পাসওয়ার্ড দিয়ে Twitter (X) অ্যাকাউন্ট খুলুন, তারপর 2FA (Authenticator অ্যাপ) চালু করুন।\n\n"
            f"👇 এরপর নিচের <b>{btn_label('set2fa')}</b> বাটনে ক্লিক করুন 👋"
        )
        task = {"k": "tw", "platform": "Twitter 2FA+Cook", "providedDetails": f"Username: {un}", "reward": price, "accUsername": un, "password": task_password("tw")}
        kb = getTwActionMenu()

    elif k == "fb":
        price = rates["fb_cookies"]
        fn, ln = gen_fb_name()
        pw = html.escape(task_password("fb"))
        txt = (
            f"📘 <b>Facebook Cookies কাজ</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"👤 First Name: <code>{fn}</code>\n"
            f"👤 Last Name: <code>{ln}</code>\n"
            f"🔑 Password: <code>{pw}</code>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🧾 উপরের নাম ও পাসওয়ার্ড দিয়ে Facebook অ্যাকাউন্ট খুলুন, তারপর প্রোফাইল লিংক থেকে UID সংগ্রহ করুন।\n\n"
            f"👇 এরপর নিচের <b>{btn_label('send_uid')}</b> বাটনে ক্লিক করুন 👋"
        )
        task = {"k": "fb", "platform": "FB Cookies", "providedDetails": f"{fn} {ln}", "reward": price, "password": task_password("fb")}
        kb = getFbActionMenu()

    else:
        price = rates["ig_2fa"]
        un = gen_username()
        pw = html.escape(task_password("ig"))
        txt = (
            f"📸 <b>Instagram 2FA কাজ</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"👤 Username: <code>{un}</code>\n"
            f"🔑 Password: <code>{pw}</code>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🧾 উপরের ইউজারনেম ও পাসওয়ার্ড দিয়ে Instagram অ্যাকাউন্ট খুলুন, তারপর 2FA (Authenticator অ্যাপ) চালু করুন।\n\n"
            f"👇 এরপর নিচের <b>{btn_label('set2fa')}</b> বাটনে ক্লিক করুন 👋"
        )
        task = {"k": "ig", "platform": "Instagram 2FA", "providedDetails": f"Username: {un}", "reward": price, "accUsername": un, "password": task_password("ig")}
        kb = getIgActionMenu()

    res = send_message(chat_id, txt, reply_markup=kb, auto=False)
    try: task["msg_id"] = res["result"]["message_id"]
    except: pass
    user_current_task[chat_id] = task
    user_states[chat_id] = "main"

def submit_task(chat_id, username):
    task = user_current_task.get(chat_id); k = (task or {}).get("k")
    if not task or k not in ("fb", "ig", "tw"): return
    rec = {"id": str(uuid.uuid4())[:8], "userId": chat_id, "username": username, "platform": task["platform"],
           "providedDetails": task["providedDetails"], "password": task.get("password", ""), "status": "pending",
           "reward": task["reward"], "submittedAt": time.time()}
    if k == "fb": rec["uid"], rec["cookies"] = task["uid"], task["cookies"]
    elif k == "tw": rec["accUsername"], rec["key"], rec["cookies"] = task["accUsername"], task["key"], task["cookies"]
    else: rec["accUsername"], rec["key"] = task["accUsername"], task["key"]
    submissions.append(rec); user_current_task.pop(chat_id, None); user_states[chat_id] = "main"; save_db()
    if task.get("msg_id"): delete_message(chat_id, task["msg_id"])
    send_message(chat_id, f"{PEM['wait']} <b>Pending</b>\nকাজটি সফলভাবে জমা হয়েছে এবং রিভিউতে রয়েছে।", reply_markup=getMainMenu(chat_id))

def send_guide(chat_id, guide):
    gtype = guide.get("type", "text")
    if gtype == "text": send_message(chat_id, guide.get("text", ""), auto=False); return
    method = {"photo": "sendPhoto", "video": "sendVideo", "audio": "sendAudio", "voice": "sendVoice", "document": "sendDocument"}.get(gtype)
    if method: api_call(method, {"chat_id": chat_id, gtype: guide.get("fileId", ""), "caption": guide.get("caption", ""), "parse_mode": "HTML"})

# --- Message Handler ---
def admin_manage_panel():
    adms = admin_settings.get("admins", [])
    t = f"{PEM['crown']} <b>Manage Admins</b>\n━━━━━━━━━━━━━━━━\n"
    t += f"👑 Main Admin: <code>{ADMIN_ID}</code>\n\n"
    if adms:
        t += "<b>অ্যাড করা সাব-অ্যাডমিনরা:</b>\n"
        for i, a in enumerate(adms, 1):
            t += f"{i}. <code>{a}</code>\n"
    else:
        t += "বর্তমানে কোনো সাব-অ্যাডমিন অ্যাড করা নেই।"
    rows = [[ib("➕ Add Admin", "adm_add", "6312260233171312151")]]
    for a in adms:
        rows.append([ib(f"🗑 Remove {a}", f"adm_rem:{a}", "6052869226677410910")])
    rows.append([ib("🔙 Back", "admin_back", "6109360506319935223")])
    return t, {"inline_keyboard": rows}

def _handle_message(msg):
    chat_id = msg.get("chat", {}).get("id")
    if not chat_id: return
    text = msg.get("text", "")
    username = msg.get("from", {}).get("username", "")
    first_name = msg.get("from", {}).get("first_name", "")
    ref = text.split()[1] if text.startswith("/start ") and len(text.split()) > 1 else None

    init_user(chat_id, username, first_name, ref)
    state = user_states.get(chat_id, "main")

    if is_banned(chat_id):
        send_message(chat_id, f"{PEM['ban']} <b>আপনাকে বট থেকে ব্যান করা হয়েছে!</b>"); return

    if admin_settings.get("maintenance") and not is_admin(chat_id):
        send_message(chat_id, "🔧 <b>বটে বর্তমানে আপডেট/মেইনটেন্যান্স কাজ চলছে!</b>\nদয়া করে কিছুক্ষণ পর আবার চেষ্টা করুন।"); return

    if text.startswith("/start"):
        user_states[chat_id] = "main"; ADMIN_MODE.pop(chat_id, None)
        if not check_force_sub(chat_id): ask_force_sub(chat_id); return
        ref_try_pay(chat_id)
        send_message(chat_id, f"{PEM['smile']} <b>স্বাগতম {html.escape(str(first_name or 'User'))}!</b>\nনিচের বাটনগুলো থেকে আপনার প্রয়োজনীয় অপশন নির্বাচন করুন।", reply_markup=getMainMenu(chat_id))
        return

    if not check_force_sub(chat_id): ask_force_sub(chat_id); return
    if admin_dispatch(chat_id, text): return

    if is_btn(text, "cancel"):
        user_current_task.pop(chat_id, None); user_states[chat_id] = "main"
        send_message(chat_id, "আপনাকে প্রধান মেনুতে ফিরিয়ে আনা হয়েছে!", reply_markup=getMainMenu(chat_id)); return

    if state == "admin_awaiting_db" and "document" in msg:
        data = get_file_bytes(msg["document"]["file_id"])
        if data:
            try:
                json.loads(data.decode("utf-8"))
                with open(DB_FILE, "wb") as f:
                    f.write(data)
                with open(DB_BACKUP, "wb") as f:
                    f.write(data)
                load_db()
                user_states[chat_id] = "main"
                send_message(chat_id, f"{PEM['ok']} <b>Database সফলভাবে রিস্টোর হয়েছে!</b>\nমোট ইউজার: <b>{len(users)} জন</b>\nমোট কাজ: <b>{len(submissions)} টি</b>", reply_markup=getMainMenu(chat_id), auto=False)
                return
            except Exception as e:
                send_message(chat_id, f"{PEM['no']} ভুল বা নষ্ট JSON ফাইল: {e}", reply_markup=getCancelMenu())
                return
        send_message(chat_id, f"{PEM['no']} ফাইল ডাউনলোড করা যায়নি।", reply_markup=getCancelMenu())
        return

    if state.startswith("admin_link_add:"):
        kind = state.split(":")[1]
        key = KIND[kind][3]
        if kind == "sp":
            url = norm_support(text)
            if not url:
                send_message(chat_id, "❌ সঠিক লিংক বা ইউজারনেম দিন! যেমন: <code>@MySupport</code>, <code>MySupport</code> বা <code>https://t.me/MySupport</code>", reply_markup=getCancelMenu()); return
            items = support_items()
            items.append({"name": f"Support {len(items) + 1}", "v": url})
            admin_settings[key] = items
        else:
            ch = norm_channel(text)
            if not ch:
                send_message(chat_id, "❌ সঠিক চ্যানেল @username দিন! যেমন: <code>@MyChannel</code>", reply_markup=getCancelMenu()); return
            admin_settings.setdefault(key, []).append({"name": f"Channel {len(join_channel_items()) + 1}", "v": ch})
        save_db(); user_states[chat_id] = "main"
        t, kb = link_menu(kind)
        send_message(chat_id, f"{PEM['ok']} সফলভাবে যোগ করা হয়েছে!\n\n" + t, reply_markup=kb, auto=False); return

    elif state.startswith("admin_link_name:"):
        _, kind, idx = state.split(":"); idx = int(idx)
        key = KIND[kind][3]
        items = join_channel_items() if kind == "ch" else support_items()
        if idx < len(items):
            items[idx]["name"] = text.strip()
            save_db()
        user_states[chat_id] = "main"
        t, kb = link_detail(kind, idx)
        send_message(chat_id, f"{PEM['ok']} নাম আপডেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False); return

    elif state.startswith("admin_link_edit:"):
        _, kind, idx = state.split(":"); idx = int(idx)
        items = join_channel_items() if kind == "ch" else support_items()
        val = norm_support(text) if kind == "sp" else norm_channel(text)
        if not val:
            send_message(chat_id, "❌ সঠিক লিংক বা @username দিন!", reply_markup=getCancelMenu()); return
        if idx < len(items):
            items[idx]["v"] = val
            save_db()
        user_states[chat_id] = "main"
        t, kb = link_detail(kind, idx)
        send_message(chat_id, f"{PEM['ok']} লিংক আপডেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False); return

    if state == "awaiting_promo":
        if not admin_settings.get("promo_on", True):
            send_message(chat_id, f"{PEM['warn']} প্রোমো কোড সিস্টেমটি বর্তমানে বন্ধ আছে।", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"; return
        code = text.strip().upper()
        promos = admin_settings.get("promo_codes", {})
        if code not in promos:
            send_message(chat_id, f"{PEM['no']} ভুল বা মেয়াদোত্তীর্ণ প্রোমো কোড!", reply_markup=getMainMenu(chat_id))
        else:
            p = promos[code]
            used_ids = [int(x) for x in p.get("used", [])]
            if int(chat_id) in used_ids:
                send_message(chat_id, f"{PEM['warn']} আপনি এই কোডটি আগেই ব্যবহার করেছেন! একই কোড দ্বিতীয়বার ব্যবহার করা যাবে না।", reply_markup=getMainMenu(chat_id))
            elif len(used_ids) >= int(p["limit"]):
                send_message(chat_id, f"{PEM['no']} এই প্রোমো কোডের লিমিট শেষ!", reply_markup=getMainMenu(chat_id))
            else:
                p.setdefault("used", []).append(int(chat_id))
                users[chat_id]["balance"] += p["amount"]
                users[chat_id]["totalEarned"] += p["amount"]
                save_db()
                send_message(chat_id, f"{PEM['party']} অভিনন্দন! প্রোমো কোড থেকে আপনি <b>৳{p['amount']:g}</b> বোনাস পেয়েছেন!", reply_markup=getMainMenu(chat_id))
        user_states[chat_id] = "main"; return

    elif state == "admin_awaiting_promo_create":
        parts = text.strip().split()
        if len(parts) != 3:
            send_message(chat_id, "সঠিক ফরম্যাটে দিন: <code>CODE AMOUNT LIMIT</code>\nযেমন: <code>EID2026 5 20</code>", reply_markup=getCancelMenu()); return
        code, amt, lim = parts[0].upper(), float(parts[1]), int(parts[2])
        admin_settings.setdefault("promo_codes", {})[code] = {"amount": amt, "limit": lim, "used": []}
        save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} প্রোমো কোড <code>{code}</code> (৳{amt:g}, লিমিট: {lim}) তৈরি হয়েছে!", reply_markup=getMainMenu(chat_id)); return

    elif state == "admin_awaiting_proxy_add":
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        admin_settings.setdefault("proxy_stock", []).extend(lines); save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} {len(lines)} টি প্রক্সি স্টকে যুক্ত করা হয়েছে!", reply_markup=getMainMenu(chat_id)); return

    elif state == "admin_awaiting_proxy_price":
        admin_settings["proxy_price"] = float(bn2en(text)); save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} প্রক্সির দাম ৳{admin_settings['proxy_price']:g} সেট করা হয়েছে!", reply_markup=getMainMenu(chat_id)); return

    elif state == "admin_awaiting_bonus_amt":
        admin_settings["daily_bonus"] = float(bn2en(text)); save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} ডেইলি বোনাস ৳{admin_settings['daily_bonus']:g} সেট করা হয়েছে!", reply_markup=getMainMenu(chat_id)); return

    elif state == "admin_awaiting_task_limit":
        admin_settings["daily_task_limit"] = int(bn2en(text)); save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} ডেইলি টাস্ক লিমিট {admin_settings['daily_task_limit']} সেট করা হয়েছে!", reply_markup=getMainMenu(chat_id)); return

    elif state == "admin_awaiting_proof_ch":
        admin_settings["proof_channel"] = norm_channel(text) or ""; save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} পেমেন্ট প্রুফ চ্যানেল: {admin_settings['proof_channel']}", reply_markup=getMainMenu(chat_id)); return

    elif state == "admin_awaiting_add_admin":
        if str(chat_id) != str(ADMIN_ID):
            user_states[chat_id] = "main"
            return
        aid_str = bn2en(text).strip()
        if not aid_str.isdigit():
            send_message(chat_id, "❌ সঠিক Telegram User ID (শুধু সংখ্যা) দিন!", reply_markup=getCancelMenu()); return
        aid = int(aid_str)
        if str(aid) == str(ADMIN_ID):
            send_message(chat_id, "⚠️ আপনি নিজেই মেইন অ্যাডমিন!", reply_markup=getCancelMenu()); return
        adms = admin_settings.setdefault("admins", [])
        if aid in adms:
            send_message(chat_id, "⚠️ এই আইডিটি আগেই অ্যাডমিন হিসেবে আছে!", reply_markup=getMainMenu(chat_id))
        else:
            adms.append(aid)
            save_db()
            send_message(chat_id, f"{PEM['ok']} <code>{aid}</code> সফলভাবে অ্যাডমিন হিসেবে যুক্ত করা হয়েছে!", reply_markup=getMainMenu(chat_id))
            send_message(aid, f"{PEM['crown']} <b>অভিনন্দন!</b> আপনাকে বটের অ্যাডমিন (Sub-Admin) করা হয়েছে।", reply_markup=getMainMenu(aid), auto=False)
        user_states[chat_id] = "main"
        t, kb = admin_manage_panel()
        send_message(chat_id, t, reply_markup=kb, auto=False)
        return

    elif state == "admin_ct_add_name":
        name = text.strip()
        if not name:
            send_message(chat_id, "❌ সঠিক নাম লিখুন!", reply_markup=getCancelMenu()); return
        user_temp_data[chat_id] = {"name": name}
        user_states[chat_id] = "admin_ct_add_rate"
        send_message(chat_id, f"💰 <b>{html.escape(name)}</b> কাজের রেট (টাকায়) লিখুন (যেমন: <code>5</code> বা <code>3.50</code>):", reply_markup=getCancelMenu(), auto=False)
        return

    elif state == "admin_ct_add_rate":
        try:
            rate = float(bn2en(text))
            assert rate >= 0
        except:
            send_message(chat_id, "❌ সঠিক সংখ্যা (রেট) লিখুন!", reply_markup=getCancelMenu()); return
        user_temp_data.setdefault(chat_id, {})["rate"] = rate
        user_states[chat_id] = "admin_ct_add_desc"
        send_message(chat_id, "📝 কাজটি কীভাবে করতে হবে তার সংক্ষিপ্ত নির্দেশনা লিখুন:", reply_markup=getCancelMenu(), auto=False)
        return

    elif state == "admin_ct_add_desc":
        desc = text.strip()
        data = user_temp_data.pop(chat_id, {})
        ct = {"id": uuid.uuid4().hex[:8], "name": data.get("name", "New Task"), "rate": data.get("rate", 0.0), "desc": desc, "on": True}
        admin_settings.setdefault("custom_tasks", []).append(ct)
        save_db()
        user_states[chat_id] = "main"
        t, kb = tasks_admin_panel()
        send_message(chat_id, f"{PEM['ok']} নতুন কাজ <b>{html.escape(ct['name'])}</b> সফলভাবে যোগ হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_ct_edit_name:"):
        idx = int(state.split(":")[1])
        cts = admin_settings.get("custom_tasks", [])
        if idx < len(cts) and text.strip():
            cts[idx]["name"] = text.strip()
            save_db()
        user_states[chat_id] = "main"
        t, kb = ct_detail_panel(idx)
        send_message(chat_id, f"{PEM['ok']} কাজের নাম পরিবর্তন হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_ct_edit_rate:"):
        idx = int(state.split(":")[1])
        try:
            rate = float(bn2en(text))
            assert rate >= 0
        except:
            send_message(chat_id, "❌ সঠিক সংখ্যা (রেট) লিখুন!", reply_markup=getCancelMenu()); return
        cts = admin_settings.get("custom_tasks", [])
        if idx < len(cts):
            cts[idx]["rate"] = rate
            save_db()
        user_states[chat_id] = "main"
        t, kb = ct_detail_panel(idx)
        send_message(chat_id, f"{PEM['ok']} কাজের রেট পরিবর্তন হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_ct_edit_desc:"):
        idx = int(state.split(":")[1])
        cts = admin_settings.get("custom_tasks", [])
        if idx < len(cts) and text.strip():
            cts[idx]["desc"] = text.strip()
            save_db()
        user_states[chat_id] = "main"
        t, kb = ct_detail_panel(idx)
        send_message(chat_id, f"{PEM['ok']} কাজের নির্দেশনা পরিবর্তন হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state == "awaiting_custom_task_proof":
        task = user_current_task.get(chat_id)
        if not task:
            user_states[chat_id] = "main"
            return
        proof = text.strip()
        if len(proof) < 2:
            send_message(chat_id, "❌ সঠিক প্রুফ বা তথ্য লিখে পাঠান!", reply_markup=getCancelMenu()); return
        rec = {
            "id": str(uuid.uuid4())[:8],
            "userId": chat_id,
            "username": username,
            "platform": task["platform"],
            "providedDetails": proof,
            "password": "",
            "status": "pending",
            "reward": task["reward"],
            "submittedAt": time.time(),
            "userSubmission": proof
        }
        submissions.append(rec)
        user_current_task.pop(chat_id, None)
        user_states[chat_id] = "main"
        save_db()
        send_message(chat_id, f"{PEM['wait']} <b>Pending</b>\nআপনার <b>{html.escape(task['platform'])}</b> কাজটি সফলভাবে জমা হয়েছে এবং রিভিউতে রয়েছে।", reply_markup=getMainMenu(chat_id), auto=False)
        for a in admin_ids():
            send_message(a, f"🆕 <b>নতুন কাস্টম কাজ জমা পড়েছে!</b>\n📌 কাজ: <b>{html.escape(task['platform'])}</b>\n👤 ইউজার: <code>{chat_id}</code>\n💰 রেট: ৳{task['reward']:g}\n📝 প্রুফ: <code>{html.escape(proof)}</code>", auto=False)
        return

    elif state.startswith("admin_cz_rename:"):
        k = state.split(":", 1)[1]
        new_name = text.strip()
        if not new_name:
            send_message(chat_id, "❌ সঠিক নাম লিখুন!", reply_markup=getCancelMenu()); return
        cz_save(k, text=new_name)
        user_states[chat_id] = "main"
        t, kb = cz_detail(k)
        send_message(chat_id, f"{PEM['ok']} বাটনের নাম আপডেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_wd_name:"):
        k = state.split(":")[1]
        new_name = text.strip()
        if not new_name:
            send_message(chat_id, "❌ সঠিক নাম লিখুন!", reply_markup=getCancelMenu()); return
        admin_settings.setdefault("wd", {}).setdefault(k, {})["name"] = new_name
        if k in WD_M:
            _, _, typ = WD_M[k]
            WD_M[k] = (new_name, new_name, typ)
        save_db(); user_states[chat_id] = "main"
        t, kb = wd_admin_detail(k)
        send_message(chat_id, f"{PEM['ok']} নাম আপডেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_wd_min:"):
        k = state.split(":")[1]
        try:
            mn = float(bn2en(text))
            assert mn >= 0
        except:
            send_message(chat_id, "❌ সঠিক সংখ্যা লিখুন!", reply_markup=getCancelMenu()); return
        admin_settings.setdefault("wd", {}).setdefault(k, {})["min"] = mn
        save_db(); user_states[chat_id] = "main"
        t, kb = wd_admin_detail(k)
        send_message(chat_id, f"{PEM['ok']} মিনিমাম ব্যালেন্স <b>{mn:g}৳</b> সেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_wd_charge:"):
        k = state.split(":")[1]
        ch = bn2en(text).strip()
        raw_num = ch[:-1] if ch.endswith("%") else ch
        try:
            float(raw_num)
        except:
            send_message(chat_id, "❌ সঠিক চার্জ লিখুন (যেমন: <code>5</code> বা <code>2%</code>)!", reply_markup=getCancelMenu()); return
        admin_settings.setdefault("wd", {}).setdefault(k, {})["charge"] = ch
        save_db(); user_states[chat_id] = "main"
        t, kb = wd_admin_detail(k)
        send_message(chat_id, f"{PEM['ok']} চার্জ <b>{ch}</b> সেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_cz_emoji:"):
        k = state.split(":", 1)[1]
        eid = text.strip()
        if eid.lower() in ("none", "off", "0", "remove"):
            cz_save(k, emoji="")
        elif eid.isdigit() and len(eid) >= 10:
            cz_save(k, emoji=eid)
        else:
            send_message(chat_id, "❌ সঠিক Custom Emoji ID (শুধু সংখ্যা) দিন অথবা <code>none</code> লিখুন!", reply_markup=getCancelMenu()); return
        user_states[chat_id] = "main"
        t, kb = cz_detail(k)
        send_message(chat_id, f"{PEM['ok']} ইমোজি আপডেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state.startswith("admin_awaiting_pw:"):
        target = state.split(":")[1]
        new_pw = text.strip()
        if not new_pw:
            send_message(chat_id, "❌ সঠিক পাসওয়ার্ড লিখুন!", reply_markup=getCancelMenu()); return
        pw_dict = admin_settings.setdefault("passwords", {})
        if target == "both":
            pw_dict["tw"] = new_pw
            pw_dict["ig"] = new_pw
            pw_dict["fb"] = new_pw
        else:
            pw_dict[target] = new_pw
        save_db()
        user_states[chat_id] = "main"
        t, kb = pw_panel()
        send_message(chat_id, f"{PEM['ok']} পাসওয়ার্ড সফলভাবে আপডেট হয়েছে!\n\n" + t, reply_markup=kb, auto=False)
        return

    elif state == "admin_awaiting_broadcast":
        cnt = 0
        for uid in list(users.keys()):
            if api_call("copyMessage", {"chat_id": uid, "from_chat_id": chat_id, "message_id": msg.get("message_id")}).get("ok"): cnt += 1
            time.sleep(0.03)
        send_message(chat_id, f"{PEM['ok']} Broadcast sent to {cnt} users.", reply_markup=getMainMenu(chat_id))
        user_states[chat_id] = "main"; return

    elif state.startswith("admin_awaiting_rate_"):
        ptype = state.split("_")[3]
        new_rate = float(text)
        if ptype == "ig": rates["ig_2fa"] = new_rate
        elif ptype == "fb": rates["fb_cookies"] = new_rate
        elif ptype == "tw": rates["tw_2fa_cook"] = new_rate
        save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} Rate updated to ৳{new_rate:.2f}.", reply_markup=getMainMenu(chat_id)); return

    elif state == "admin_awaiting_usersearch":
        uid = usr_find(text)
        if uid is None: send_message(chat_id, f"{PEM['no']} কোনো ইউজার পাওয়া যায়নি।", reply_markup=getCancelMenu()); return
        user_states[chat_id] = "main"; t, kb = usr_info(uid); send_message(chat_id, t, reply_markup=kb); return

    elif state.startswith("admin_ub_amt:"):
        _, op, uid = state.split(":"); uid = int(uid); amt = float(bn2en(text))
        if op == "add": users[uid]["balance"] += amt; send_message(uid, f"{PEM['bal']} অ্যাডমিন ৳{amt:g} যোগ করেছেন।")
        else: users[uid]["balance"] = max(0.0, users[uid]["balance"] - amt); send_message(uid, f"{PEM['warn']} অ্যাডমিন ৳{amt:g} কেটে নিয়েছেন।")
        save_db(); user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} সম্পন্ন!", reply_markup=getMainMenu(chat_id)); return

    elif state.startswith("admin_rj_all_reason:"):
        p = state.split(":")[1]
        reason = "" if text.strip().lower() == "skip" else text.strip()
        pend = pending_subs(p)
        done = apply_review(p, "reject", pend, reason=reason)
        user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['no']} <b>{CP[p][0]} — সব রিজেক্ট সম্পন্ন: {len(done)} টি!</b>", reply_markup=getMainMenu(chat_id), auto=False)
        if done:
            d, f = build_result_sheet(p, "reject", done)
            send_document_bytes(chat_id, d, f, f"{CP[p][0]}_ALL_Rejected_{len(done)}")
        return

    elif state.startswith("admin_rj_user_reason:"):
        _, p, uid_str = state.split(":")
        uid = int(uid_str)
        reason = "" if text.strip().lower() == "skip" else text.strip()
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        done = apply_review(p, "reject", u_subs, reason=reason)
        user_states[chat_id] = "main"
        tg_un, tg_fn = _u_label(uid)
        send_message(chat_id, f"{PEM['no']} <b>{html.escape(tg_fn)} ({tg_un})</b> এর <b>{len(done)} টি</b> কাজ রিজেক্ট/রিপোর্ট করা হয়েছে!", reply_markup=getMainMenu(chat_id), auto=False)
        if done:
            d, f = build_result_sheet(p, "reject", done)
            send_document_bytes(chat_id, d, f, f"{CP[p][0]}_Rejected_{uid}")
        return

    elif state.startswith("admin_awaiting_cp:"):
        act, p = state.split(":")[1], state.split(":")[2]
        data = get_file_bytes(msg["document"]["file_id"]) if "document" in msg else None
        rows = sheet_rows(data, msg["document"].get("file_name", "")) if data else [[ln.strip()] for ln in text.splitlines() if ln.strip()]
        run_review(chat_id, p, act, rows); return

    elif state.startswith("wd_"):
        if wd_state(chat_id, state, text): return

    elif state == "awaiting_ig_2fa":
        task = user_current_task.get(chat_id)
        if not task or not valid_2fa(text):
            send_message(chat_id, f"{PEM['no']} 2FA Key সঠিক নয়!", reply_markup=getCancelMenu()); return
        key = text.replace(" ", "").strip().upper()
        if any(x.get("key") == key and x.get("status") == "pending" for x in submissions):
            send_message(chat_id, f"{PEM['no']} এই 2FA Key টি ইতিমধ্যে পেন্ডিং আছে!", reply_markup=getCancelMenu()); return
        task["key"] = key
        if task.get("k") == "tw":
            live, nxt = totp_codes(key)
            copy_kb = {"inline_keyboard": [[{"text": f"📋 {live}", "copy_text": {"text": str(live)}}]]}
            send_message(chat_id, f"{PEM['ok']} <b>2FA ঠিক আছে! নিচের বাটনে চাপ দিয়ে কোডটি কপি করুন:</b>", reply_markup=copy_kb, auto=False)
            send_message(chat_id, f"{PEM['ok']} <b>নিচে আপনার Twitter অ্যাকাউন্টের কুকিজ পেস্ট করুন ⬇</b>", reply_markup=getCancelMenu(), auto=False)
            user_states[chat_id] = "awaiting_tw_cookies"; return
        live, nxt = totp_codes(key)
        send_message(chat_id, f"{PEM['key']} কোড ১: <code>{live}</code>\nকোড ২: <code>{nxt}</code>\n\nসাবমিট করতে <b>{btn_label('done')}</b> বাটনে চাপ দিন।", reply_markup=getDoneMenu())
        user_states[chat_id] = "awaiting_confirm"; return

    elif state == "awaiting_tw_cookies":
        task = user_current_task.get(chat_id)
        if len(text.strip()) < 20:
            send_message(chat_id, f"{PEM['no']} সঠিক টুইটার কুকিজ দিন!", reply_markup=getCancelMenu()); return
        task["cookies"] = text.strip()
        send_message(chat_id, f"{PEM['ok']} কুকিজ রেকর্ড হয়েছে! সাবমিট করতে <b>{btn_label('done')}</b> চাপুন।", reply_markup=getDoneMenu())
        user_states[chat_id] = "awaiting_confirm"; return

    elif state == "awaiting_fb_uid":
        task = user_current_task.get(chat_id); uid = bn2en(text)
        if not uid.isdigit() or not (9 <= len(uid) <= 16):
            send_message(chat_id, f"{PEM['no']} সঠিক UID দিন!", reply_markup=getCancelMenu()); return
        task["uid"] = uid; send_message(chat_id, f"{PEM['cookie']} আপনার Facebook <b>Cookies</b> পাঠান:", reply_markup=getCancelMenu())
        user_states[chat_id] = "awaiting_fb_cookies"; return

    elif state == "awaiting_fb_cookies":
        task = user_current_task.get(chat_id)
        if validate_fb_cookies(text, task["uid"]) is False:
            send_message(chat_id, f"{PEM['no']} সঠিক কুকিজ দিন!", reply_markup=getCancelMenu()); return
        task["cookies"] = text.strip()
        send_message(chat_id, f"{PEM['ok']} কুকিজ রেকর্ড হয়েছে! সাবমিট করতে <b>{btn_label('done')}</b> চাপুন।", reply_markup=getDoneMenu())
        user_states[chat_id] = "awaiting_confirm"; return

    elif state == "awaiting_confirm":
        if is_btn(text, "done"): submit_task(chat_id, username)
        return

    # Main Menu Handlers
    if is_btn(text, "bonus"):
        if not admin_settings.get("daily_bonus_on", True):
            send_message(chat_id, f"{PEM['warn']} ডেইলি বোনাস বর্তমানে বন্ধ আছে।", reply_markup=getMainMenu(chat_id)); return
        now = time.time(); last = users[chat_id].get("last_bonus", 0)
        if now - last < 86400:
            rem_h = int((86400 - (now - last)) // 3600)
            send_message(chat_id, f"{PEM['wait']} আপনি আজকের বোনাস নিয়ে ফেলেছেন! {rem_h} ঘণ্টা পর আবার চেষ্টা করুন।", reply_markup=getMainMenu(chat_id))
        else:
            amt = float(admin_settings.get("daily_bonus", 1.0))
            users[chat_id]["last_bonus"] = now; users[chat_id]["balance"] += amt; users[chat_id]["totalEarned"] += amt
            save_db()
            send_message(chat_id, f"{PEM['party']} অভিনন্দন! আপনি <b>৳{amt:g}</b> ডেইলি বোনাস পেয়েছেন!", reply_markup=getMainMenu(chat_id))
    elif is_btn(text, "leaderboard"):
        top = sorted(users.values(), key=lambda x: x.get("totalEarned", 0), reverse=True)[:10]
        msg_l = "🏆 <b>টপ ১০ আর্নার লিডারবোর্ড</b>\n━━━━━━━━━━━━━━━━\n"
        for i, u in enumerate(top, 1):
            nm = html.escape(str(u.get("first_name") or "User"))
            msg_l += f"<b>{i}.</b> {nm} — <b>৳{u.get('totalEarned', 0):.2f}</b>\n"
        send_message(chat_id, msg_l, reply_markup=getMainMenu(chat_id))
    elif is_btn(text, "promo"):
        if not admin_settings.get("promo_on", True):
            send_message(chat_id, f"{PEM['warn']} প্রোমো কোড সিস্টেমটি বর্তমানে বন্ধ আছে।", reply_markup=getMainMenu(chat_id)); return
        send_message(chat_id, "🎟 আপনার <b>প্রোমো কোডটি</b> লিখে পাঠান:", reply_markup=getCancelMenu())
        user_states[chat_id] = "awaiting_promo"
    elif is_btn(text, "proxy"):
        stock = admin_settings.get("proxy_stock", [])
        price = float(admin_settings.get("proxy_price", 10.0))
        kb = {"inline_keyboard": [[ib(f"🛒 প্রক্সি কিনুন (৳{price:g})", "buy_proxy")]]}
        send_message(chat_id, f"🛒 <b>অটো প্রক্সি শপ</b>\n━━━━━━━━━━━━━━━━\nদাম: <b>৳{price:g}</b>\nস্টকে আছে: <b>{len(stock)} টি</b>", reply_markup=kb)
    elif is_btn(text, "lang"):
        kb = {"inline_keyboard": [[ib("🇧🇩 বাংলা (Bangla)", "setlang:bn"), ib("🇺🇸 English", "setlang:en")]]}
        send_message(chat_id, "🌐 <b>ভাষা নির্বাচন করুন / Select Language:</b>", reply_markup=kb)
    elif is_btn(text, "work"):
        send_message(chat_id, "✏️ <b>যেকোনো একটি কাজ সিলেক্ট করুন:</b>", reply_markup=getWorkMenu())
    elif is_btn(text, "balance"):
        u = users[chat_id]
        cnt = lambda st: len([x for x in submissions if x["userId"] == chat_id and x["status"] == st])
        wd_p = sum(w["amount"] for w in withdrawals if w["userId"] == chat_id and w["status"] == "pending")
        usd = lambda x: f"${(x / 133.0):.3f}"
        txt = (f"🛍 <b>আপনার অ্যাকাউন্ট ব্যালেন্স:</b>\n────────────────\n"
               f"{PEM['bal']} ব্যালেন্স: <b>{u['balance']:.2f} BDT ({usd(u['balance'])})</b>\n"
               f"⏳ পেন্ডিং উইথড্র: <b>{wd_p:.2f} BDT ({usd(wd_p)})</b>\n"
               f"{PEM['earn']} মোট ইনকাম: <b>{u['totalEarned']:.2f} BDT ({usd(u['totalEarned'])})</b>\n\n"
               f"{PEM['ok']} সম্পন্ন কাজ: <b>{cnt('approved')} টি</b>\n"
               f"{PEM['wait']} রিভিউতে আছে: <b>{cnt('pending')} টি</b>")
        wb = B("work_inline", chat_id=chat_id); wb["callback_data"] = "bal_work"
        hb = ib("📜 আমার কাজের হিস্ট্রি", "my_history", "5408854183610688918")
        send_message(chat_id, txt, reply_markup={"inline_keyboard": [[wb], [hb]]})
    elif is_btn(text, "withdraw"): wd_show_menu(chat_id)
    elif wd_method_from_text(text): wd_select(chat_id, wd_method_from_text(text))
    elif is_btn(text, "referrals"):
        tot = len([u for u in users.values() if u.get("referredBy") == chat_id])
        link = f"https://t.me/{bot_username}?start={chat_id}"
        send_message(chat_id, f"{PEM['ref']} <b>রেফারেল সিস্টেম</b>\nমোট রেফার: <b>{tot}</b>\nআয়: <b>{users[chat_id].get('refEarned', 0):g}৳</b>\nলিংক:\n{link}")
    elif is_btn(text, "support"):
        items = support_items()
        if not items and admin_settings.get("supportUrl"):
            items = [{"name": "Support", "v": admin_settings["supportUrl"]}]
        if items:
            rows = [[{"text": x["name"], "url": x["v"]}] for x in items]
            send_message(chat_id, f"{PEM['msg']} সাপোর্টে যোগাযোগ করতে নিচের বাটনে ক্লিক করুন:", reply_markup={"inline_keyboard": rows}, auto=False)
        else:
            send_message(chat_id, f"{PEM['warn']} বর্তমানে কোনো সাপোর্ট লিংক যুক্ত করা নেই। দয়া করে পরে চেষ্টা করুন।", reply_markup=getMainMenu(chat_id))
    elif is_btn(text, "newuser"):
        rows = []
        if admin_settings.get("newUserFb"): rows.append([ib("Facebook Video", "nu:fb")])
        if admin_settings.get("newUserIg"): rows.append([ib("Instagram Video", "nu:ig")])
        send_message(chat_id, "▶️ <b>টিউটোরিয়াল ভিডিও নির্বাচন করুন:</b>", reply_markup={"inline_keyboard": rows} if rows else None)
    elif is_btn(text, "admin_panel") and is_admin(chat_id):
        ADMIN_MODE[chat_id] = "home"
        send_message(chat_id, (
            f"{PEM['admin']} <b>Admin Panel</b>\n"
            f"🆔 আপনার Admin ID: <code>{chat_id}</code>\n"
            f"👥 মোট ইউজার: <b>{len(users)} জন</b>"
        ), reply_markup=getAdminReplyMenu(chat_id), auto=False)
    elif is_task(text, "tw_task"): start_task(chat_id, "tw")
    elif is_task(text, "ig_task"): start_task(chat_id, "ig")
    elif is_task(text, "fb_task"): start_task(chat_id, "fb")
    elif find_custom_task_by_text(text)[1] is not None:
        _, ct = find_custom_task_by_text(text)
        lim = int(admin_settings.get("daily_task_limit", 0))
        if lim > 0 and today_user_tasks(chat_id) >= lim:
            send_message(chat_id, f"{PEM['warn']} আপনার আজকের কাজের লিমিট ({lim} টি) শেষ! আগামীকাল আবার কাজ করুন।", reply_markup=getMainMenu(chat_id))
            return
        user_current_task[chat_id] = {"k": "custom", "platform": ct["name"], "reward": float(ct.get("rate", 0))}
        user_states[chat_id] = "awaiting_custom_task_proof"
        txt = (
            f"📌 <b>{html.escape(ct['name'])}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 রেট: <b>৳{float(ct.get('rate', 0)):.2f}</b>\n\n"
            f"📝 নির্দেশনা:\n{html.escape(ct.get('desc', ''))}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"কাজটি সম্পন্ন করে আপনার <b>প্রুফ / ইউজারনেম / আইডি</b> লিখে নিচে পাঠান:"
        )
        send_message(chat_id, txt, reply_markup=getCancelMenu(), auto=False)
    elif is_btn(text, "set2fa"):
        send_message(chat_id, f"{PEM['key']} <b>2FA Key টি দিন:</b>", reply_markup=getCancelMenu())
        user_states[chat_id] = "awaiting_ig_2fa"
    elif is_btn(text, "send_uid"):
        send_message(chat_id, f"{PEM['user']} <b>UID</b> টি লিখে পাঠান:", reply_markup=getCancelMenu())
        user_states[chat_id] = "awaiting_fb_uid"
    elif is_btn(text, "back"): send_message(chat_id, "Main menu", reply_markup=getMainMenu(chat_id))

# --- Callback Handler ---
def _handle_callback(call):
    chat_id = call.get("message", {}).get("chat", {}).get("id")
    msg_id = call.get("message", {}).get("message_id")
    data = call.get("data", "")
    if not chat_id: return
    if is_banned(chat_id): answer_callback(call["id"], "You are banned!", show_alert=True); return

    if data == "buy_proxy":
        stock = admin_settings.get("proxy_stock", [])
        price = float(admin_settings.get("proxy_price", 10.0))
        if not stock: answer_callback(call["id"], "স্টকে প্রক্সি নেই!", show_alert=True); return
        if users[chat_id]["balance"] < price: answer_callback(call["id"], f"পর্যাপ্ত ব্যালেন্স নেই! (দাম: ৳{price:g})", show_alert=True); return
        users[chat_id]["balance"] -= price
        px = stock.pop(0); save_db()
        send_message(chat_id, f"✅ <b>প্রক্সি কেনা সফল হয়েছে!</b>\n\n🔑 আপনার প্রক্সি:\n<code>{html.escape(px)}</code>")
        answer_callback(call["id"], "সফল!"); return

    if data.startswith("setlang:"):
        users[chat_id]["lang"] = data.split(":")[1]; save_db(); delete_message(chat_id, msg_id)
        send_message(chat_id, "✅ ভাষা পরিবর্তন করা হয়েছে!" if users[chat_id]["lang"] == "bn" else "✅ Language updated!", reply_markup=getMainMenu(chat_id))
        answer_callback(call["id"]); return

    if data == "bal_work":
        send_message(chat_id, "✏️ <b>যেকোনো একটি কাজ সিলেক্ট করুন:</b>", reply_markup=getWorkMenu()); answer_callback(call["id"]); return

    if data == "my_history":
        u_subs = [x for x in submissions if x["userId"] == chat_id][-15:]
        if not u_subs:
            send_message(chat_id, "📜 আপনার এখনো কোনো কাজের হিস্ট্রি নেই।", reply_markup=getMainMenu(chat_id))
            answer_callback(call["id"]); return
        msg_h = "📜 <b>আপনার সর্বশেষ কাজের হিস্ট্রি (সর্বোচ্চ ১৫টি):</b>\n━━━━━━━━━━━━━━━━\n"
        for s_ in reversed(u_subs):
            st = s_.get("status", "pending")
            ico = "✅" if st == "approved" else ("❌" if st == "rejected" else "⏳")
            ident = html.escape(sub_ident(s_) or s_.get("id", ""))
            plat = html.escape(s_.get("platform", ""))
            r_txt = f" — <i>{html.escape(s_['reject_reason'])}</i>" if st == "rejected" and s_.get("reject_reason") else ""
            msg_h += f"{ico} <b>{plat}</b> | <code>{ident}</code> | ৳{s_.get('reward', 0):g}{r_txt}\n"
        send_message(chat_id, msg_h, auto=False)
        answer_callback(call["id"]); return
    if data == "check_sub":
        if check_force_sub(chat_id): delete_message(chat_id, msg_id); send_message(chat_id, "✅ Verified!", reply_markup=getMainMenu(chat_id))
        else: answer_callback(call["id"], "Join first!", show_alert=True)
        return
    if data in ("nu:fb", "nu:ig"):
        g = admin_settings.get("newUserFb" if data == "nu:fb" else "newUserIg")
        if g: send_guide(chat_id, g)
        answer_callback(call["id"]); return

    if not is_admin(chat_id): answer_callback(call["id"], "Not authorized.", show_alert=True); return

    if data in ("admin_support", "admin_channel"):
        kind = "sp" if data == "admin_support" else "ch"
        t, kb = link_menu(kind)
        if msg_id: edit_message(chat_id, msg_id, t, reply_markup=kb)
        else: send_message(chat_id, t, reply_markup=kb, auto=False)
        answer_callback(call["id"])

    elif data in ("sp_add", "ch_add"):
        kind = "sp" if data == "sp_add" else "ch"
        user_states[chat_id] = f"admin_link_add:{kind}"
        prompt = "সাপোর্ট লিংক বা @username পাঠান (যেমন: <code>@MySupport</code> বা <code>https://t.me/MySupport</code>):" if kind == "sp" else "চ্যানেলের @username পাঠান (যেমন: <code>@MyChannel</code>):"
        send_message(chat_id, prompt, reply_markup=getCancelMenu(), auto=False)
        answer_callback(call["id"])

    elif data.startswith(("sp_i:", "ch_i:")):
        kind, idx = data.split("_i:"); idx = int(idx)
        t, kb = link_detail(kind, idx)
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"])

    elif data.startswith(("sp_n:", "ch_n:")):
        kind, idx = data.split("_n:")
        user_states[chat_id] = f"admin_link_name:{kind}:{idx}"
        send_message(chat_id, "নতুন নাম লিখুন:", reply_markup=getCancelMenu())
        answer_callback(call["id"])

    elif data.startswith(("sp_e:", "ch_e:")):
        kind, idx = data.split("_e:")
        user_states[chat_id] = f"admin_link_edit:{kind}:{idx}"
        send_message(chat_id, "নতুন লিংক বা @username লিখুন:", reply_markup=getCancelMenu())
        answer_callback(call["id"])

    elif data.startswith(("sp_d:", "ch_d:")):
        kind, idx = data.split("_d:"); idx = int(idx)
        items = join_channel_items() if kind == "ch" else support_items()
        if idx < len(items):
            items.pop(idx)
            save_db()
        t, kb = link_menu(kind)
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], "ডিলিট করা হয়েছে!", show_alert=True)

    elif data == "admin_maint":
        admin_settings["maintenance"] = not admin_settings.get("maintenance", False); save_db()
        st = "ON (বট সাময়িকভাবে বন্ধ)" if admin_settings["maintenance"] else "OFF (বট চালু আছে)"
        kb = {"inline_keyboard": [[ib("🟢 বট চালু করুন (OFF)" if admin_settings["maintenance"] else "🔴 মেইনটেন্যান্স চালু করুন (ON)", "admin_maint")]]}
        if msg_id: edit_message(chat_id, msg_id, f"🔧 <b>মেইনটেন্যান্স মোড এখন: {st}</b>", reply_markup=kb)
        else: send_message(chat_id, f"🔧 <b>মেইনটেন্যান্স মোড এখন: {st}</b>", reply_markup=kb)
        answer_callback(call["id"], "Updated!")

    elif data in ("admin_bonus_limits", "tog_db"):
        if data == "tog_db":
            admin_settings["daily_bonus_on"] = not admin_settings.get("daily_bonus_on", True)
            save_db()
        on = admin_settings.get("daily_bonus_on", True)
        kb = {"inline_keyboard": [
            [ib("💰 ডেইলি বোনাস সেট", "set_db_amt")],
            [ib("🚦 ডেইলি টাস্ক লিমিট সেট", "set_dt_lim")],
            [ib(f"ডেইলি বোনাস: {'🟢 ON (দেখাবে)' if on else '🔴 OFF (লুকানো)'}", "tog_db")]
        ]}
        txt = f"🎁 <b>ডেইলি বোনাস:</b> {'ON (হোম পেজে দেখাবে)' if on else 'OFF (হোম পেজ থেকে লুকানো)'} (৳{admin_settings.get('daily_bonus', 1)})\n🚦 <b>টাস্ক লিমিট:</b> {admin_settings.get('daily_task_limit', 0)} (0 = আনলিমিটেড)"
        if data == "tog_db" and msg_id:
            edit_message(chat_id, msg_id, txt, reply_markup=kb)
        else:
            send_message(chat_id, txt, reply_markup=kb)
        answer_callback(call["id"], "Updated!" if data == "tog_db" else "")

    elif data == "set_db_amt":
        send_message(chat_id, "ডেইলি বোনাসের পরিমাণ লিখুন:", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_bonus_amt"; answer_callback(call["id"])

    elif data == "set_dt_lim":
        send_message(chat_id, "একজন ইউজার দিনে সর্বোচ্চ কয়টি কাজ করতে পারবে লিখুন (0 দিলে আনলিমিটেড):", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_task_limit"; answer_callback(call["id"])

    elif data in ("admin_promo", "tog_promo"):
        if data == "tog_promo":
            admin_settings["promo_on"] = not admin_settings.get("promo_on", True)
            save_db()
        on = admin_settings.get("promo_on", True)
        cnt = len(admin_settings.get("promo_codes", {}))
        kb = {"inline_keyboard": [
            [ib("➕ নতুন প্রোমো কোড তৈরি", "promo_create")],
            [ib(f"প্রোমো কোড: {'🟢 ON (দেখাবে)' if on else '🔴 OFF (লুকানো)'}", "tog_promo")]
        ]}
        txt = f"🎟 <b>প্রোমো কোড সিস্টেম:</b> {'ON (হোম পেজে দেখাবে)' if on else 'OFF (হোম পেজ থেকে লুকানো)'}\nমোট তৈরি করা কোড: <b>{cnt} টি</b>"
        if data == "tog_promo" and msg_id:
            edit_message(chat_id, msg_id, txt, reply_markup=kb)
        else:
            send_message(chat_id, txt, reply_markup=kb)
        answer_callback(call["id"], "Updated!" if data == "tog_promo" else "")

    elif data == "promo_create":
        send_message(chat_id, "নতুন প্রোমো কোড তৈরি করতে পাঠান:\n<code>CODE AMOUNT LIMIT</code>\nযেমন: <code>EID2026 5 20</code>", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_promo_create"; answer_callback(call["id"])

    elif data == "admin_proxy":
        kb = [[ib("➕ প্রক্সি স্টক যোগ", "px_add")], [ib("💰 প্রক্সির দাম সেট", "px_price")]]
        send_message(chat_id, f"🛒 স্টক: {len(admin_settings.get('proxy_stock', []))} টি\nদাম: ৳{admin_settings.get('proxy_price', 10)}", reply_markup={"inline_keyboard": kb})
        answer_callback(call["id"])
    elif data == "px_add": send_message(chat_id, "প্রতি লাইনে একটি করে প্রক্সি লিখে পাঠান:", reply_markup=getCancelMenu()); user_states[chat_id] = "admin_awaiting_proxy_add"; answer_callback(call["id"])
    elif data == "px_price": send_message(chat_id, "একটি প্রক্সির দাম লিখুন:", reply_markup=getCancelMenu()); user_states[chat_id] = "admin_awaiting_proxy_price"; answer_callback(call["id"])
    elif data == "admin_proof":
        send_message(chat_id, "পেমেন্ট প্রুফ চ্যানেলের @username পাঠান:", reply_markup=getCancelMenu()); user_states[chat_id] = "admin_awaiting_proof_ch"; answer_callback(call["id"])

    elif data == "admin_usersearch":
        send_message(chat_id, "ইউজারের ID বা @username পাঠান:", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_usersearch"; answer_callback(call["id"])
    elif data.startswith(("ub_add:", "ub_sub:", "ub_ban:")):
        op, uid_str = data.split(":", 1)
        uid = int(uid_str)
        if uid not in users:
            answer_callback(call["id"], "ইউজার পাওয়া যায়নি!", show_alert=True)
            return
        if op == "ub_ban":
            if str(uid) == str(ADMIN_ID):
                answer_callback(call["id"], "মেইন অ্যাডমিনকে ব্যান করা যাবে না!", show_alert=True)
                return
            current_ban = bool(users[uid].get("banned", False))
            users[uid]["banned"] = not current_ban
            save_db()
            if users[uid]["banned"]:
                send_message(uid, f"{PEM['ban']} <b>আপনাকে বট থেকে ব্যান করা হয়েছে!</b>")
                answer_callback(call["id"], "ইউজারকে ব্যান করা হয়েছে!", show_alert=True)
            else:
                users[uid]["strikes"] = 0
                save_db()
                send_message(uid, f"{PEM['ok']} <b>আপনাকে আনব্যান করা হয়েছে! এখন আবার কাজ করতে পারবেন।</b>")
                answer_callback(call["id"], "ইউজারকে আনব্যান করা হয়েছে!", show_alert=True)
            t, kb = usr_info(uid)
            res = edit_message(chat_id, msg_id, t, reply_markup=kb)
            if not res.get("ok"):
                send_message(chat_id, t, reply_markup=kb)
        else:
            mode = "add" if op == "ub_add" else "sub"
            send_message(chat_id, "টাকার পরিমাণ লিখুন:", reply_markup=getCancelMenu())
            user_states[chat_id] = f"admin_ub_amt:{mode}:{uid}"
            answer_callback(call["id"])

    elif data == "admin_users":
        total_bal = sum(u.get("balance", 0) for u in users.values())
        header = (
            f"📊 <b>বটের মোট স্ট্যাটাস</b>\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"🆔 আপনার Admin ID: <code>{chat_id}</code>\n"
            f"👥 মোট ইউজার: <b>{len(users)} জন</b>\n"
            f"📝 মোট কাজ: <b>{len(submissions)} টি</b>\n"
            f"💰 মোট ব্যালেন্স: <b>৳{total_bal:.2f}</b>\n\n"
            f"<b>📋 সব ইউজারের UID তালিকা:</b>\n"
        )
        lines = []
        for i, (uid, u) in enumerate(users.items(), 1):
            nm = html.escape(str(u.get("first_name") or "User"))
            st = "🚫" if u.get("banned") else "✅"
            lines.append(f"{i}. {st} {nm} — <code>{uid}</code> (৳{u.get('balance', 0):g})")

        if not lines:
            send_message(chat_id, header + "কোনো ইউজার নেই।", auto=False)
        else:
            chunk = header
            for ln in lines:
                if len(chunk) + len(ln) > 3800:
                    send_message(chat_id, chunk, auto=False)
                    chunk = ""
                chunk += ln + "\n"
            if chunk:
                send_message(chat_id, chunk, auto=False)
        answer_callback(call["id"])

    elif data == "admin_broadcast": send_message(chat_id, "মেসেজ লিখুন:"); user_states[chat_id] = "admin_awaiting_broadcast"; answer_callback(call["id"])
    elif data == "admin_cp": edit_message(chat_id, msg_id, "🎛 <b>Control Panel</b>", reply_markup=cp_home_kb()); answer_callback(call["id"])
    elif data.startswith("cp:"): p = data.split(":")[1]; edit_message(chat_id, msg_id, f"<b>{CP[p][0]}</b>\nPending: {len(pending_subs(p))}", reply_markup=cp_kb(p)); answer_callback(call["id"])
    elif data.startswith("cp_dl:"):
        p = data.split(":")[1]; subs = pending_subs(p)
        if not subs: answer_callback(call["id"], "No pending!", show_alert=True); return
        d, f = build_pending_sheet(p, subs); send_document_bytes(chat_id, d, f, f"{CP[p][0]} pending"); answer_callback(call["id"])

    elif data.startswith("cp_u:"):
        p = data.split(":")[1]
        pend = pending_subs(p)
        if not pend:
            answer_callback(call["id"], "কোনো পেন্ডিং কাজ নেই!", show_alert=True)
            return
        counts = {}
        for s_ in pend:
            uid = s_["userId"]
            counts[uid] = counts.get(uid, 0) + 1
        rows = []
        for uid, cnt in counts.items():
            tg_un, tg_fn = _u_label(uid)
            label = f"{tg_fn} ({tg_un}) — {cnt} টি" if tg_un != "No Username" else f"{tg_fn} [{uid}] — {cnt} টি"
            rows.append([ib(label[:60], f"cp_udl:{p}:{uid}", "5352861489541714456")])
        rows.append([ib("🔙 Back", f"cp:{p}", "6109360506319935223")])
        edit_message(chat_id, msg_id, f"👤 <b>{CP[p][0]} — ইউজার অনুযায়ী পেন্ডিং ফাইল:</b>\nযেকোনো ইউজারের নামে চাপ দিয়ে তার ফাইল ডাউনলোড, অ্যাপ্রুভ অথবা রিপোর্ট (রিজেক্ট) করুন:", reply_markup={"inline_keyboard": rows})
        answer_callback(call["id"])

    elif data.startswith("cp_udl:"):
        _, p, uid_str = data.split(":")
        uid = int(uid_str)
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        if not u_subs:
            answer_callback(call["id"], "এই ইউজারের আর কোনো পেন্ডিং কাজ নেই!", show_alert=True)
            return
        tg_un, tg_fn = _u_label(uid)
        kb = {"inline_keyboard": [
            [ib("📥 Download File (শুধু এই ইউজার)", f"cp_ufile:{p}:{uid}", "5352721946054268944")],
            [
                ib("🔍 একটি করে দেখুন", f"cp_urev:{p}:{uid}:0", "6188447235244562676"),
                ib("☑️ সিলেক্ট করে রিজেক্ট", f"cp_usel:{p}:{uid}:0", "6336942465328616971"),
            ],
            [ib("✅ Approve ALL", f"cp_uap:{p}:{uid}", "6336942465328616971"), ib("❌ Reject ALL (Report)", f"cp_urj:{p}:{uid}", "6052869226677410910")],
            [ib("🔙 Back", f"cp_u:{p}", "6109360506319935223")]
        ]}
        txt = (
            f"👤 <b>ইউজার:</b> {html.escape(tg_fn)} ({tg_un})\n"
            f"🆔 <b>User ID:</b> <code>{uid}</code>\n"
            f"📌 <b>কাজ:</b> {CP[p][0]}\n"
            f"⏳ <b>মোট পেন্ডিং:</b> {len(u_subs)} টি\n\n"
            f"নিচে থেকে ফাইল ডাউনলোড, অ্যাপ্রুভ অথবা রিপোর্ট (রিজেক্ট) করুন:"
        )
        edit_message(chat_id, msg_id, txt, reply_markup=kb)
        answer_callback(call["id"])

    elif data.startswith("cp_ufile:"):
        _, p, uid_str = data.split(":")
        uid = int(uid_str)
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        if not u_subs:
            answer_callback(call["id"], "এই ইউজারের কোনো পেন্ডিং কাজ নেই!", show_alert=True)
            return
        tg_un, tg_fn = _u_label(uid)
        safe_name = re.sub(r"[^A-Za-z0-9_]", "", tg_un if tg_un != "No Username" else str(uid))
        d, f = build_pending_sheet(p, u_subs, file_prefix=f"{CP[p][0]}_{safe_name}_Pending")
        send_document_bytes(chat_id, d, f, f"👤 {tg_fn} ({tg_un}) | ID: {uid} | মোট: {len(u_subs)} টি")
        answer_callback(call["id"], "ফাইল পাঠানো হয়েছে!")

    elif data.startswith("cp_uap:"):
        _, p, uid_str = data.split(":")
        uid = int(uid_str)
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        if not u_subs:
            answer_callback(call["id"], "এই ইউজারের কোনো পেন্ডিং কাজ নেই!", show_alert=True)
            return
        done = apply_review(p, "accept", u_subs)
        tg_un, tg_fn = _u_label(uid)
        send_message(chat_id, f"{PEM['ok']} <b>{html.escape(tg_fn)} ({tg_un})</b> এর <b>{len(done)} টি</b> {CP[p][0]} কাজ অ্যাপ্রুভ করা হয়েছে!", auto=False)
        if done:
            d, f = build_result_sheet(p, "accept", done)
            send_document_bytes(chat_id, d, f, f"{CP[p][0]}_Approved_{uid}")
        edit_message(chat_id, msg_id, f"✅ অ্যাপ্রুভ সম্পন্ন ({len(done)} টি)।", reply_markup={"inline_keyboard": [[ib("🔙 Back", f"cp_u:{p}")]]})
        answer_callback(call["id"], "অ্যাপ্রুভ সফল!")

    elif data.startswith("cp_urj:"):
        _, p, uid_str = data.split(":")
        uid = int(uid_str)
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        if not u_subs:
            answer_callback(call["id"], "এই ইউজারের কোনো পেন্ডিং কাজ নেই!", show_alert=True)
            return
        tg_un, tg_fn = _u_label(uid)
        user_states[chat_id] = f"admin_rj_user_reason:{p}:{uid}"
        send_message(chat_id, f"📝 <b>{html.escape(tg_fn)} ({tg_un})</b> এর <b>{len(u_subs)} টি</b> কাজ রিজেক্ট/রিপোর্ট করার <b>কারণ</b> লিখে পাঠান (কারণ না দিতে চাইলে <code>skip</code> লিখুন):", reply_markup=getCancelMenu(), auto=False)
        answer_callback(call["id"])

    elif data.startswith("cp_urev:"):
        _, p, uid_str, idx_str = data.split(":")
        uid, idx = int(uid_str), int(idx_str)
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        if not u_subs:
            edit_message(chat_id, msg_id, "✅ এই ইউজারের সব পেন্ডিং অ্যাকাউন্ট রিভিউ শেষ হয়েছে!", reply_markup={"inline_keyboard": [[ib("🔙 Back", f"cp_u:{p}")]]})
            answer_callback(call["id"]); return

        draft_key = f"draft_{p}_{uid}"
        drafts = user_temp_data.setdefault(chat_id, {}).setdefault(draft_key, {})

        idx = max(0, min(idx, len(u_subs) - 1))
        s_ = u_subs[idx]
        ident = sub_ident(s_)
        pw = s_.get("password", "")
        if p == "tw":
            extra = f"\n🔐 2FA: <code>{html.escape(s_.get('key', ''))}</code>\n🍪 Cookies: <code>{html.escape(str(s_.get('cookies', ''))[:3500])}</code>"
        elif p == "fb":
            extra = f"\n🍪 Cookies: <code>{html.escape(str(s_.get('cookies', ''))[:3500])}</code>"
        else:
            extra = f"\n🔐 2FA: <code>{html.escape(s_.get('key', ''))}</code>"

        cur_mark = drafts.get(s_["id"])
        if cur_mark == "accept":
            mark_txt = "✅ মার্ক করা: <b>Approve</b> (এখনো Pending)"
        elif cur_mark == "reject":
            mark_txt = "❌ মার্ক করা: <b>Reject</b> (এখনো Pending)"
        else:
            mark_txt = "⏳ স্ট্যাটাস: <b>Pending (মার্ক করা হয়নি)</b>"

        app_cnt = sum(1 for v in drafts.values() if v == "accept")
        rej_cnt = sum(1 for v in drafts.values() if v == "reject")

        txt = (
            f"🔍 <b>একটি একটি করে রিভিউ ({idx + 1}/{len(u_subs)})</b>\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"🆔 ID: <code>{s_['id']}</code>\n"
            f"👤 {'UID' if p == 'fb' else 'Username'}: <code>{html.escape(ident)}</code>\n"
            f"🔑 Password: <code>{html.escape(pw)}</code>{extra}\n\n"
            f"{mark_txt}\n"
            f"<i>মোট মার্ক: ✅ {app_cnt} টি | ❌ {rej_cnt} টি</i>"
        )
        rows = [[
            ib("✅ Approve মার্ক", f"cp_uact:{p}:{uid}:{s_['id']}:accept:{idx}", "6336942465328616971"),
            ib("❌ Reject মার্ক", f"cp_uact:{p}:{uid}:{s_['id']}:reject:{idx}", "6052869226677410910"),
        ]]
        nav = []
        if idx > 0:
            nav.append(ib("⬅️ আগেরটি", f"cp_urev:{p}:{uid}:{idx - 1}"))
        if idx < len(u_subs) - 1:
            nav.append(ib("পরেরটি ➡️", f"cp_urev:{p}:{uid}:{idx + 1}"))
        if nav:
            rows.append(nav)
        if drafts:
            rows.append([ib(f"🚀 Final Submit (✅{app_cnt} | ❌{rej_cnt})", f"cp_ufin:{p}:{uid}")])
        rows.append([ib("🔙 ইউজার প্যানেলে ফিরুন", f"cp_udl:{p}:{uid}")])
        edit_message(chat_id, msg_id, txt, reply_markup={"inline_keyboard": rows})
        answer_callback(call["id"])

    elif data.startswith("cp_uact:"):
        _, p, uid_str, sid, act, idx_str = data.split(":")
        uid, idx = int(uid_str), int(idx_str)
        draft_key = f"draft_{p}_{uid}"
        drafts = user_temp_data.setdefault(chat_id, {}).setdefault(draft_key, {})
        if drafts.get(sid) == act:
            drafts.pop(sid, None)
            answer_callback(call["id"], "মার্ক সরানো হয়েছে (Pending আছে)!")
        else:
            drafts[sid] = act
            answer_callback(call["id"], "✅ Approve মার্ক!" if act == "accept" else "❌ Reject মার্ক!")
        call["data"] = f"cp_urev:{p}:{uid}:{idx}"
        _handle_callback(call)
        return

    elif data.startswith("cp_ufin:"):
        _, p, uid_str = data.split(":")
        uid = int(uid_str)
        draft_key = f"draft_{p}_{uid}"
        drafts = user_temp_data.get(chat_id, {}).pop(draft_key, {})
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        app_list = [s_ for s_ in u_subs if drafts.get(s_["id"]) == "accept"]
        rej_list = [s_ for s_ in u_subs if drafts.get(s_["id"]) == "reject"]
        if app_list:
            apply_review(p, "accept", app_list)
        if rej_list:
            apply_review(p, "reject", rej_list)
        rem = len(u_subs) - len(app_list) - len(rej_list)
        txt = (
            f"✅ <b>Final Submit সম্পন্ন!</b>\n\n"
            f"✔️ Approved: <b>{len(app_list)} টি</b>\n"
            f"❌ Rejected: <b>{len(rej_list)} টি</b>\n"
            f"⏳ এখনো Pending: <b>{rem} টি</b>"
        )
        edit_message(chat_id, msg_id, txt, reply_markup={"inline_keyboard": [[ib("🔙 Back", f"cp_u:{p}")]]})
        answer_callback(call["id"], "সম্পন্ন!")

    elif data.startswith("cp_usel:"):
        _, p, uid_str, toggle_sid = data.split(":")
        uid = int(uid_str)
        key_sel = f"sel_{p}_{uid}"
        sel_set = user_temp_data.setdefault(chat_id, {}).setdefault(key_sel, set())
        if toggle_sid != "0":
            if toggle_sid in sel_set:
                sel_set.remove(toggle_sid)
            else:
                sel_set.add(toggle_sid)
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        if not u_subs:
            edit_message(chat_id, msg_id, "✅ কোনো পেন্ডিং অ্যাকাউন্ট বাকি নেই!", reply_markup={"inline_keyboard": [[ib("🔙 Back", f"cp_u:{p}")]]})
            answer_callback(call["id"]); return
        rows = []
        for i, s_ in enumerate(u_subs, 1):
            ico = "❌" if s_["id"] in sel_set else "⬜"
            short_id = sub_ident(s_)[:22]
            rows.append([ib(f"{ico} Acc {i}: {short_id}", f"cp_usel:{p}:{uid}:{s_['id']}")])
        rows.append([ib("🚀 Submit (সিলেক্ট=Reject, বাকি=Approve)", f"cp_usub:{p}:{uid}")])
        rows.append([ib("🔙 ইউজার প্যানেলে ফিরুন", f"cp_udl:{p}:{uid}")])
        txt = (
            f"☑️ <b>সিলেক্ট করে রিজেক্ট / অ্যাপ্রুভ</b>\n"
            f"যেগুলো <b>Reject (Report)</b> করতে চান সেগুলোতে ক্লিক করে ❌ করুন।\n"
            f"<i>সিলেক্ট করা: {len(sel_set)} টি</i>"
        )
        edit_message(chat_id, msg_id, txt, reply_markup={"inline_keyboard": rows})
        answer_callback(call["id"])

    elif data.startswith("cp_usub:"):
        _, p, uid_str = data.split(":")
        uid = int(uid_str)
        key_sel = f"sel_{p}_{uid}"
        sel_set = user_temp_data.get(chat_id, {}).pop(key_sel, set())
        u_subs = [s_ for s_ in pending_subs(p) if s_["userId"] == uid]
        rej_list = [s_ for s_ in u_subs if s_["id"] in sel_set]
        app_list = [s_ for s_ in u_subs if s_["id"] not in sel_set]
        if app_list:
            apply_review(p, "accept", app_list)
        if rej_list:
            apply_review(p, "reject", rej_list)
        txt = f"✅ <b>সাবমিট সম্পন্ন!</b>\n\n✔️ Approved: <b>{len(app_list)} টি</b>\n❌ Rejected: <b>{len(rej_list)} টি</b>"
        edit_message(chat_id, msg_id, txt, reply_markup={"inline_keyboard": [[ib("🔙 Back", f"cp_u:{p}")]]})
        answer_callback(call["id"], "সম্পন্ন!")

    elif data.startswith("cp_ap_all:"):
        p = data.split(":")[1]
        pend = pending_subs(p)
        if not pend:
            answer_callback(call["id"], "কোনো পেন্ডিং কাজ নেই!", show_alert=True); return
        done = apply_review(p, "accept", pend)
        send_message(chat_id, f"{PEM['ok']} <b>{CP[p][0]} — সব অ্যাপ্রুভ সম্পন্ন: {len(done)} টি!</b>", reply_markup=getMainMenu(chat_id), auto=False)
        if done:
            d, f = build_result_sheet(p, "accept", done)
            send_document_bytes(chat_id, d, f, f"{CP[p][0]}_ALL_Approved_{len(done)}")
        answer_callback(call["id"], "Done!")

    elif data.startswith("cp_rj_all:"):
        p = data.split(":")[1]
        pend = pending_subs(p)
        if not pend:
            answer_callback(call["id"], "কোনো পেন্ডিং কাজ নেই!", show_alert=True); return
        user_states[chat_id] = f"admin_rj_all_reason:{p}"
        send_message(chat_id, f"📝 <b>{CP[p][0]}</b> এর সবগুলো ({len(pend)} টি) কাজ রিজেক্ট করার <b>কারণ</b> লিখে পাঠান (কারণ না দিতে চাইলে <code>skip</code> লিখুন):", reply_markup=getCancelMenu(), auto=False)
        answer_callback(call["id"])

    elif data.startswith(("cp_ap:", "cp_rj:")):
        p = data.split(":")[1]; act = "accept" if data.startswith("cp_ap") else "reject"
        user_states[chat_id] = f"admin_awaiting_cp:{act}:{p}"; send_message(chat_id, "ফাইল বা আইডি পাঠান:", reply_markup=getCancelMenu()); answer_callback(call["id"])
    elif data == "admin_set_rates":
        kb = [[ib(f"Twitter (৳{rates.get('tw_2fa_cook', 5.70):.2f})", "rate_tw")], [ib(f"Instagram (৳{rates['ig_2fa']:.2f})", "rate_ig")], [ib(f"Facebook (৳{rates['fb_cookies']:.2f})", "rate_fb")]]
        send_message(chat_id, "রেট পরিবর্তনের জন্য সিলেক্ট করুন:", reply_markup={"inline_keyboard": kb}); answer_callback(call["id"])
    elif data in ("rate_ig", "rate_fb", "rate_tw"):
        k = data.split("_")[1]; send_message(chat_id, f"নতুন রেট লিখুন ({k.upper()}):"); user_states[chat_id] = f"admin_awaiting_rate_{k}"; answer_callback(call["id"])
    elif data == "admin_tasks":
        t, kb = tasks_admin_panel()
        if msg_id: edit_message(chat_id, msg_id, t, reply_markup=kb)
        else: send_message(chat_id, t, reply_markup=kb, auto=False)
        answer_callback(call["id"])
    elif data == "task_add":
        user_states[chat_id] = "admin_ct_add_name"
        send_message(chat_id, "➕ <b>নতুন কাজের নাম লিখুন</b> (যেমন: <code>TikTok Account</code> বা <code>Gmail Create</code>):", reply_markup=getCancelMenu(), auto=False)
        answer_callback(call["id"])
    elif data.startswith("ct_v:"):
        idx = int(data.split(":")[1])
        t, kb = ct_detail_panel(idx)
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"])
    elif data.startswith("ct_n:"):
        idx = int(data.split(":")[1])
        user_states[chat_id] = f"admin_ct_edit_name:{idx}"
        send_message(chat_id, "✏️ কাজটির নতুন নাম লিখুন:", reply_markup=getCancelMenu())
        answer_callback(call["id"])
    elif data.startswith("ct_r:"):
        idx = int(data.split(":")[1])
        user_states[chat_id] = f"admin_ct_edit_rate:{idx}"
        send_message(chat_id, "💰 কাজটির নতুন রেট (টাকায়) লিখুন:", reply_markup=getCancelMenu())
        answer_callback(call["id"])
    elif data.startswith("ct_d:"):
        idx = int(data.split(":")[1])
        user_states[chat_id] = f"admin_ct_edit_desc:{idx}"
        send_message(chat_id, "📝 কাজটির নতুন নির্দেশনা লিখুন:", reply_markup=getCancelMenu())
        answer_callback(call["id"])
    elif data.startswith("ct_t:"):
        idx = int(data.split(":")[1])
        cts = admin_settings.get("custom_tasks", [])
        if idx < len(cts):
            cts[idx]["on"] = not cts[idx].get("on", True)
            save_db()
        t, kb = ct_detail_panel(idx)
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], "আপডেট হয়েছে!")
    elif data.startswith("ct_del:"):
        idx = int(data.split(":")[1])
        cts = admin_settings.get("custom_tasks", [])
        if idx < len(cts):
            cts.pop(idx)
            save_db()
        t, kb = tasks_admin_panel()
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], "কাজটি ডিলিট করা হয়েছে!", show_alert=True)
    elif data == "admin_customize": edit_message(chat_id, msg_id, "🎨 <b>Customize</b>", reply_markup=cz_list_kb()); answer_callback(call["id"])
    elif data.startswith("czs:"): t, kb = cz_detail(data[4:]); edit_message(chat_id, msg_id, t, reply_markup=kb); answer_callback(call["id"])
    elif data.startswith("czt:"): cz_save(data[4:], on=not btn_on(data[4:])); t, kb = cz_detail(data[4:]); edit_message(chat_id, msg_id, t, reply_markup=kb); answer_callback(call["id"])
    elif data.startswith("czn:"):
        k = data[4:]
        user_states[chat_id] = f"admin_cz_rename:{k}"
        send_message(chat_id, f"✏️ <b>{html.escape(btn_label(k))}</b> বাটনের নতুন নাম লিখে পাঠান:", reply_markup=getCancelMenu(), auto=False)
        answer_callback(call["id"])
    elif data.startswith("cze:"):
        k = data[4:]
        user_states[chat_id] = f"admin_cz_emoji:{k}"
        send_message(chat_id, f"😀 <b>{html.escape(btn_label(k))}</b> বাটনের নতুন <b>Custom Emoji ID</b> লিখে পাঠান (ইমোজি বাদ দিতে <code>none</code> লিখুন):", reply_markup=getCancelMenu(), auto=False)
        answer_callback(call["id"])
    elif data.startswith("czc:"):
        k = data[4:]
        rows = [
            [ib("🔵 Blue (Primary)", f"czsc:{k}:primary"), ib("🟢 Green (Success)", f"czsc:{k}:success")],
            [ib("🔴 Red (Danger)", f"czsc:{k}:danger"), ib("⚪ Default (Grey)", f"czsc:{k}:default")],
            [ib("🔙 Back", f"czs:{k}")]
        ]
        edit_message(chat_id, msg_id, f"🎨 <b>{html.escape(btn_label(k))}</b> বাটনের কালার সিলেক্ট করুন:", reply_markup={"inline_keyboard": rows})
        answer_callback(call["id"])
    elif data.startswith("czsc:"):
        _, k, st_col = data.split(":")
        cz_save(k, style=st_col)
        t, kb = cz_detail(k)
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], f"কালার আপডেট: {STYLE_NAMES.get(st_col, st_col)}!", show_alert=True)
    elif data.startswith("czr:"):
        k = data[4:]
        admin_settings.setdefault("buttons", {}).pop(k, None)
        save_db()
        t, kb = cz_detail(k)
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], "ডিফল্ট অবস্থায় রিসেট করা হয়েছে!", show_alert=True)
    elif data == "admin_withdraw_methods": t, kb = wd_admin_list(); edit_message(chat_id, msg_id, t, reply_markup=kb); answer_callback(call["id"])
    elif data.startswith(("wm:", "wmt:")):
        k = data.split(":")[1]
        if data.startswith("wmt:"): admin_settings.setdefault("wd", {}).setdefault(k, {})["on"] = not wd_on(k); save_db()
        t, kb = wd_admin_detail(k); edit_message(chat_id, msg_id, t, reply_markup=kb); answer_callback(call["id"])
    elif data.startswith("wmn:"):
        k = data.split(":")[1]
        user_states[chat_id] = f"admin_wd_name:{k}"
        send_message(chat_id, f"✏️ <b>{k.upper()}</b> এর নতুন নাম লিখে পাঠান:", reply_markup=getCancelMenu())
        answer_callback(call["id"])
    elif data.startswith("wmm:"):
        k = data.split(":")[1]
        user_states[chat_id] = f"admin_wd_min:{k}"
        send_message(chat_id, f"💰 <b>{k.upper()}</b> এর মিনিমাম উইথড্র ব্যালেন্স (টাকায়) লিখুন (যেমন: <code>50</code>):", reply_markup=getCancelMenu())
        answer_callback(call["id"])
    elif data.startswith("wmc:"):
        k = data.split(":")[1]
        user_states[chat_id] = f"admin_wd_charge:{k}"
        send_message(chat_id, f"💸 <b>{k.upper()}</b> এর চার্জ লিখুন (যেমন: <code>5</code> অথবা <code>2%</code>):", reply_markup=getCancelMenu())
        answer_callback(call["id"])
    elif data.startswith("wmd:"):
        k = data.split(":")[1]
        if k in WD_M:
            WD_M.pop(k, None)
        admin_settings.get("wd", {}).pop(k, None)
        save_db()
        t, kb = wd_admin_list()
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], "পেমেন্ট মেথডটি ডিলিট করা হয়েছে!", show_alert=True)
    elif data == "admin_pending_wd": t, kb = wd_pending_list(); send_message(chat_id, t, reply_markup=kb); answer_callback(call["id"])
    elif data.startswith("wv:"): w = next((x for x in withdrawals if x["id"] == data.split(":")[1]), None); edit_message(chat_id, msg_id, wd_details(w), reply_markup=wd_kb(w, True)); answer_callback(call["id"])
    elif data.startswith(("wa:", "wr:")):
        w = next((x for x in withdrawals if x["id"] == data.split(":")[1]), None)
        wd_process(w, data.startswith("wa:")); edit_message(chat_id, msg_id, wd_details(w, w["status"])); answer_callback(call["id"], "Done")
    elif data == "admin_password": t, kb = pw_panel(); send_message(chat_id, t, reply_markup=kb); answer_callback(call["id"])
    elif data.startswith("pw_set:"): send_message(chat_id, "নতুন পাসওয়ার্ড লিখুন:"); user_states[chat_id] = f"admin_awaiting_pw:{data.split(':')[1]}"; answer_callback(call["id"])
    elif data == "pw_reset":
        admin_settings["passwords"] = {}
        save_db()
        t, kb = pw_panel()
        if msg_id:
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        else:
            send_message(chat_id, t, reply_markup=kb, auto=False)
        answer_callback(call["id"], "ডিফল্ট পাসওয়ার্ড রিসেট হয়েছে!", show_alert=True)
    elif data == "admin_download_db": send_document(chat_id, DB_FILE); answer_callback(call["id"])
    elif data == "admin_upload_db": send_message(chat_id, "database.json ফাইলটি পাঠান:"); user_states[chat_id] = "admin_awaiting_db"; answer_callback(call["id"])
    elif data == "owner_manage_admins":
        if str(chat_id) != str(ADMIN_ID):
            answer_callback(call["id"], "শুধুমাত্র মেইন অ্যাডমিন এটি ব্যবহার করতে পারবেন!", show_alert=True); return
        t, kb = admin_manage_panel()
        if msg_id: edit_message(chat_id, msg_id, t, reply_markup=kb)
        else: send_message(chat_id, t, reply_markup=kb, auto=False)
        answer_callback(call["id"])
    elif data == "adm_add":
        if str(chat_id) != str(ADMIN_ID):
            answer_callback(call["id"], "শুধুমাত্র মেইন অ্যাডমিন এটি ব্যবহার করতে পারবেন!", show_alert=True); return
        send_message(chat_id, "নতুন অ্যাডমিন বানাতে তার <b>Telegram User ID (UID)</b> লিখে পাঠান:", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_add_admin"
        answer_callback(call["id"])
    elif data.startswith("adm_rem:"):
        if str(chat_id) != str(ADMIN_ID):
            answer_callback(call["id"], "শুধুমাত্র মেইন অ্যাডমিন এটি ব্যবহার করতে পারবেন!", show_alert=True); return
        aid = int(data.split(":")[1])
        adms = admin_settings.get("admins", [])
        if aid in adms:
            adms.remove(aid)
            save_db()
            send_message(aid, f"{PEM['warn']} আপনাকে বটের অ্যাডমিন পদ থেকে রিমুভ করা হয়েছে।", reply_markup=getMainMenu(aid), auto=False)
        t, kb = admin_manage_panel()
        if msg_id: edit_message(chat_id, msg_id, t, reply_markup=kb)
        else: send_message(chat_id, t, reply_markup=kb, auto=False)
        answer_callback(call["id"], f"{aid} রিমুভ করা হয়েছে!", show_alert=True)
    elif data == "admin_back": delete_message(chat_id, msg_id); answer_callback(call["id"])
    else: answer_callback(call["id"])

def auto_backup_check():
    now = time.time()
    if now - admin_settings.get("last_backup", 0) >= 86400 and os.path.exists(DB_FILE):
        send_document(ADMIN_ID, DB_FILE)
        admin_settings["last_backup"] = now; save_db()

def main():
    global bot_username, bot_id
    load_db()
    res = api_call("getMe")
    if res.get("ok"):
        bot_username = res["result"].get("username", bot_username)
        bot_id = res["result"].get("id")
        print(f"Bot started: @{bot_username}")
    else:
        print("Error: Invalid TOKEN"); return
    
    offset = None
    processed_updates = set()
    
    while True:
        try:
            auto_backup_check()
            params = {"timeout": 30}
            if offset is not None:
                params["offset"] = offset
            updates = api_call("getUpdates", params)
            if updates and "result" in updates:
                for update in updates["result"]:
                    uid = update["update_id"]
                    offset = uid + 1
                    if uid in processed_updates:
                        continue
                    processed_updates.add(uid)
                    if len(processed_updates) > 500:
                        processed_updates.clear()
                    if "message" in update:
                        _handle_message(update["message"])
                    elif "callback_query" in update:
                        _handle_callback(update["callback_query"])
        except Exception as e:
            print("Error:", e)
            time.sleep(2)

if __name__ == "__main__":
    main()
