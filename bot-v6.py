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
except ImportError:          # built-in TOTP (RFC 6238) so the bot runs without the pyotp package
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

    class pyotp:             # same name and API as the part of pyotp the bot uses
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
    import openpyxl          # optional: Excel (.xlsx). Without it the bot uses CSV files.
except Exception:
    openpyxl = None

# ==========================================
# Configuration
# ==========================================
TOKEN = "9016422567:AAHhM90CCZeYlqP8lIaPPRtM7MGowN6SveQ"  # <-- Replace with your bot token
ADMIN_ID = 5644709171          # <-- Replace with your Admin ID

BASE_URL = f"https://api.telegram.org/bot{TOKEN}"
DB_FILE = "database.json"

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
  "ban": '<tg-emoji emoji-id="6120639807698767375">🚫</tg-emoji>'
}

class _PemDict(dict):
    def __getitem__(self, k):
        if k in ("ig", "fb"):
            return em_tag(k)
        return dict.__getitem__(self, k)

PEM = _PemDict(_PEM_BASE)

# Databases
users = {}
submissions = []
withdrawals = []
rates = {"ig_2fa": 3.00, "fb_cookies": 4.50}
admin_settings = {
    "supportUrl": "",
    "wd": {},
    "newUserGuide": {"type": "text", "text": "কীভাবে কাজ করবেন তা জানতে আমাদের গাইড পড়ুন।"},
    "igGuide": {"type": "text", "text": "Instagram এর কাজ করার নিয়ম এখানে থাকবে।"},
    "fbGuide": {"type": "text", "text": "Facebook এর কাজ করার নিয়ম এখানে থাকবে।"},
    "referralTasksRequired": 5,
    "referralBonusAmount": 10.0,
    "refFixOn": True,
    "refPctOn": False,
    "refPct": 10.0,
    "join_channels": [],
    "support_links": [],
    "buttons": {},
    "passwords": {}
}
bot_username = "EasyIncomeX_bot"
bot_id = None

user_states = {}
user_current_task = {}
user_temp_data = {}

def load_db():
    global users, submissions, withdrawals, rates, admin_settings
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                users = {int(k): v for k, v in data.get("users", {}).items()}
                submissions = data.get("submissions", [])
                withdrawals = data.get("withdrawals", [])
                rates = data.get("rates", rates)
                admin_settings = data.get("admin_settings", admin_settings)
                if "referralTasksRequired" not in admin_settings:
                    admin_settings["referralTasksRequired"] = 5
                if "referralBonusAmount" not in admin_settings:
                    admin_settings["referralBonusAmount"] = 10.0
                if "admins" not in admin_settings:
                    admin_settings["admins"] = []
                if "must_join_channel" not in admin_settings:
                    admin_settings["must_join_channel"] = ""
                if "join_channels" not in admin_settings:
                    admin_settings["join_channels"] = [c for c in [admin_settings.get("must_join_channel", "")] if c]
                if "support_links" not in admin_settings:
                    admin_settings["support_links"] = [u for u in [admin_settings.get("supportUrl", "")] if u]
                if "wd" not in admin_settings:
                    admin_settings["wd"] = {}
                if "buttons" not in admin_settings:
                    admin_settings["buttons"] = {}
                if not isinstance(admin_settings.get("passwords"), dict):
                    admin_settings["passwords"] = {}
                if "supportUrl" not in admin_settings:
                    admin_settings["supportUrl"] = ""
                if "igGuide" not in admin_settings:
                    admin_settings["igGuide"] = {"type": "text", "text": "Instagram এর কাজ করার নিয়ম এখানে থাকবে।"}
                if "fbGuide" not in admin_settings:
                    admin_settings["fbGuide"] = {"type": "text", "text": "Facebook এর কাজ করার নিয়ম এখানে থাকবে।"}
        except:
            pass

def save_db():
    data = {
        "users": {str(k): v for k, v in users.items()},
        "submissions": submissions,
        "withdrawals": withdrawals,
        "rates": rates,
        "admin_settings": admin_settings
    }
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except:
        pass

def is_admin(chat_id):
    if str(chat_id) == str(ADMIN_ID): return True
    return int(chat_id) in admin_settings.get("admins", [])

def _items(key, default):
    out = []
    for i, it in enumerate(admin_settings.get(key) or []):
        if isinstance(it, str):
            it = {"name": f"{default} {i + 1}", "v": it}
        out.append(it)
    admin_settings[key] = out
    return out

def join_channel_items():
    return _items("join_channels", "Channel")

def join_channels():
    return [x["v"] for x in join_channel_items()]

def support_items():
    return _items("support_links", "Support")

def support_links():
    return [x["v"] for x in support_items()]

def check_force_sub(chat_id):
    chans = join_channels()
    if not chans or is_admin(chat_id):
        return True
    for channel in chans:
        res = api_call("getChatMember", {"chat_id": channel, "user_id": chat_id})
        if not res.get("ok"):
            return False
        if res["result"].get("status") not in ["member", "administrator", "creator"]:
            return False
    return True

def ask_force_sub(chat_id):
    kb = [[{"text": x["name"], "url": f"https://t.me/{x['v'].replace('@', '')}", "icon_custom_emoji_id": "5352597830089347330", "style": "primary"}] for x in join_channel_items()]
    kb.append([{"text": "Joined", "callback_data": "check_sub", "icon_custom_emoji_id": "6336942465328616971", "style": "success"}])
    send_message(chat_id, f"{PEM['warn']} <b>Must Join Channel!</b>\nYou must join our channel to use this bot.", reply_markup={"inline_keyboard": kb})

def join_date(u):
    ts = (u or {}).get("joinedAt")
    if not ts:
        return "N/A"
    return datetime.fromtimestamp(ts, timezone(timedelta(hours=6))).strftime("%d-%m-%Y")

def init_user(chat_id, username, first_name, referrer_id=None):
    if chat_id not in users:
        ref = None
        if referrer_id and referrer_id.isdigit():
            ref_int = int(referrer_id)
            if ref_int != chat_id:
                ref = ref_int
        users[chat_id] = {
            "id": chat_id,
            "username": username,
            "first_name": first_name,
            "balance": 0.0,
            "totalEarned": 0.0,
            "joinedAt": time.time(),
            "referredBy": ref,
            "referralBonusPaid": False
        }
        save_db()
    else:
        updated = False
        if users[chat_id].get("username") != username:
            users[chat_id]["username"] = username
            updated = True
        if users[chat_id].get("first_name") != first_name:
            users[chat_id]["first_name"] = first_name
            updated = True
        if updated:
            save_db()

# --- API Methods ---
def api_call(method, payload=None):
    url = f"{BASE_URL}/{method}"
    try:
        if payload:
            res = tg_session.post(url, json=payload, timeout=60)
        else:
            res = tg_session.get(url, timeout=60)
        return res.json()
    except Exception:
        return {}

_EMO_MAP = None
_TAG_RE = re.compile(r'(<tg-emoji[^>]*>.*?</tg-emoji>)', re.S)

def premiumize(text):
    """Plain emoji -> premium emoji (only the ones we know an ID for); tags already present are left alone."""
    global _EMO_MAP
    if _EMO_MAP is None:
        _EMO_MAP = {}
        for v in _PEM_BASE.values():
            m_ = re.search(r'emoji-id="(\d+)">(.+?)</tg-emoji>', v)
            if m_:
                _EMO_MAP.setdefault(m_.group(2), m_.group(1))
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
    if parse_mode == "HTML":
        text = prep_text(text, auto)
    payload = {"chat_id": chat_id, "text": text, "parse_mode": parse_mode, "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return api_call("sendMessage", payload)

def send_document(chat_id, document_path):
    url = f"{BASE_URL}/sendDocument"
    try:
        with open(document_path, "rb") as f:
            res = tg_session.post(url, data={"chat_id": chat_id}, files={"document": f}, timeout=60)
        return res.json()
    except Exception:
        return {}

def download_file(file_id, save_path):
    res = api_call("getFile", {"file_id": file_id})
    if res.get("ok"):
        file_path = res["result"].get("file_path")
        url = f"https://api.telegram.org/file/bot{TOKEN}/{file_path}"
        try:
            r = tg_session.get(url, timeout=60)
            if r.status_code == 200:
                with open(save_path, "wb") as f:
                    f.write(r.content)
                return True
        except Exception:
            pass
    return False

def get_file_bytes(file_id):
    res = api_call("getFile", {"file_id": file_id})
    if res.get("ok"):
        try:
            r = tg_session.get(f"https://api.telegram.org/file/bot{TOKEN}/{res['result'].get('file_path')}", timeout=60)
            if r.status_code == 200:
                return r.content
        except Exception:
            pass
    return None

def send_document_bytes(chat_id, data, filename, caption=""):
    try:
        res = tg_session.post(f"{BASE_URL}/sendDocument", data={"chat_id": chat_id, "caption": caption},
                              files={"document": (filename, data)}, timeout=60)
        return res.json()
    except Exception:
        return {}

def edit_message(chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
    if message_id is None:
        return send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
    if parse_mode == "HTML":
        text = prep_text(text)
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": parse_mode, "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return api_call("editMessageText", payload)

def delete_message(chat_id, message_id):
    if message_id is None:
        return {}
    return api_call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

def answer_callback(callback_id, text="", show_alert=False):
    if callback_id is None:
        return
    api_call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text, "show_alert": show_alert})

# --- Customizable buttons (admin: Customize) ---
BTN_DEF = {
    'work':        ("Work", "5197269100878907942", "primary"),
    'work_inline': ("Work", "5197269100878907942", "primary"),
    'balance':     ("Balance", "6312104703815590263", "success"),
    'withdraw':    ("Withdraw", "6053104294532487625", "primary"),
    'referrals':   ("My Referrals", "5420396762189831222", "success"),
    'support':     ("Support", "5337302974806922068", "primary"),
    'newuser':     ("Tutorial", "6314426086394436542", "primary"),
    'admin_panel': ("Admin Panel", "6053063247530039664", "danger"),
    'ig_task':     ("Instagram 2FA", "5281024850096301559", "success"),
    'fb_task':     ("Facebook Cookies", "6235748783817234507", "success"),
    'set2fa':      ("Set 2FA", "5429405838345265327", "success"),
    'send_uid':    ("Send UID", "5353001161878182134", "success"),
    'howto':       ("Task Tutorial", "5278611117130653414", "primary"),
    'done':        ("Account Done", "6336942465328616971", "success"),
    'cancel':      ("Cancel", "6052869226677410910", "danger"),
    'back':        ("Back", "6109360506319935223", "primary"),
}
STYLE_NAMES = {"primary": "Blue", "success": "Green", "danger": "Red", "default": "Default (grey)"}


MAIN_KEYS = ("work", "balance", "withdraw", "referrals", "support", "newuser")
TOGGLE_KEYS = MAIN_KEYS + ("work_inline", "fb_task", "ig_task", "howto")      # all others are required for the bot to keep working

def btn_on(key):
    return key not in TOGGLE_KEYS or (admin_settings.get("buttons") or {}).get(key, {}).get("on", True) is not False

def btn_over(key):
    return (admin_settings.get("buttons") or {}).get(key, {})


def btn_label(key):
    return btn_over(key).get("text") or BTN_DEF[key][0]


EM_DEF = {
    'em_fb': ("Facebook emoji (in messages)", "6235748783817234507", "📘"),
    'em_ig': ("Instagram emoji (in messages)", "5281024850096301559", "📸"),
}

def em_premium(name):
    o = btn_over("em_" + name)
    return o["emoji"] if "emoji" in o else EM_DEF["em_" + name][1]

def em_tag(name):
    pr = em_premium(name)
    if pr:
        return f'<tg-emoji emoji-id="{pr}">{EM_DEF["em_" + name][2]}</tg-emoji>'
    return btn_over("em_" + name).get("plain", "")

def btn_emoji(key):
    o = btn_over(key)
    if "emoji" in o:
        return o["emoji"]
    if key in ("fb_task", "ig_task"):
        return em_premium("fb" if key == "fb_task" else "ig")
    return BTN_DEF[key][1]

def btn_plain(key):
    o = btn_over(key)
    if "plain" in o:
        return o["plain"]
    if key in ("fb_task", "ig_task") and "emoji" not in o:
        return btn_over("em_fb" if key == "fb_task" else "em_ig").get("plain", "")
    return ""

def btn_style(key):
    o = btn_over(key)
    return o["style"] if "style" in o else BTN_DEF[key][2]

def B(key, suffix=""):
    d = {"text": btn_label(key) + suffix}
    e, s_, pl = btn_emoji(key), btn_style(key), btn_plain(key)
    if e:
        d["icon_custom_emoji_id"] = e
    elif pl:
        d["text"] = pl + " " + d["text"]
    if s_ and s_ != "default":
        d["style"] = s_
    return d

def _nrm(t):
    return re.sub(r"^[^\w]+", "", (t or "").strip())

LEGACY_LABEL = {"newuser": ("New User",), "howto": ("কিভাবে কাজ করব",)}

def is_btn(text, key, suffix=""):
    return _nrm(text) in (_nrm(btn_label(key) + suffix), _nrm(BTN_DEF[key][0] + suffix)) + tuple(_nrm(x + suffix) for x in LEGACY_LABEL.get(key, ()))

LEGACY_TASK = {"fb_task": ("FB Cookies", "Facebook"), "ig_task": ("Instagram",)}

def is_task(text, key):
    n = _nrm(text)
    for lab in (btn_label(key), BTN_DEF[key][0]) + LEGACY_TASK[key]:
        if n.startswith(_nrm(lab) + " ("):
            return True
    return False

def ig_suffix():
    return f" (৳{rates['ig_2fa']:.2f})"


def fb_suffix():
    return f" (৳{rates['fb_cookies']:.2f})"


# --- Keyboards ---

ADMIN_MODE = {}      # chat_id -> 'home' | 'tut'   (admin opened the Admin Panel reply keyboard)

def getMainMenu(chat_id=None):
    if chat_id is not None and chat_id in ADMIN_MODE and is_admin(chat_id):
        return getAdminReplyMenu(chat_id)
    flat = [B(k) for k in MAIN_KEYS if btn_on(k)]
    kb = [flat[i:i + 2] for i in range(0, len(flat), 2)]
    if chat_id is not None and is_admin(chat_id):
        kb.append([B("admin_panel")])
    return {"keyboard": kb, "resize_keyboard": True}

def getWorkMenu():
    kb = []
    if btn_on("fb_task"): kb.append([B("fb_task", fb_suffix())])
    if btn_on("ig_task"): kb.append([B("ig_task", ig_suffix())])
    kb.append([B("back")])
    return {"keyboard": kb, "resize_keyboard": True}

def guide_set(key):
    g_ = (admin_settings.get(key) or {})
    if g_.get("type") == "text":
        t_ = (g_.get("text") or "").strip()
        return bool(t_) and "এখানে থাকবে" not in t_ and "এখানে" not in t_[-25:] and not t_.endswith("থাকবে।")
    return bool(g_)

def done_em():
    i = btn_emoji("done")
    return f'<tg-emoji emoji-id="{i}">✅</tg-emoji>' if i else PEM["ok"]

def getIgActionMenu():
    return {"keyboard": [[B("set2fa")], [B("cancel")] + ([B("howto")] if btn_on("howto") and guide_set("igGuide") else [])], "resize_keyboard": True}

def getFbActionMenu():
    return {"keyboard": [[B("send_uid")], [B("cancel")] + ([B("howto")] if btn_on("howto") and guide_set("fbGuide") else [])], "resize_keyboard": True}

def getDoneMenu():
    return {"keyboard": [[B("done")], [B("cancel")]], "resize_keyboard": True}

def getCancelMenu():
    return {"keyboard": [[B("cancel")]], "resize_keyboard": True}

ICON_BY_TEXT = {"Delete": "6188343249791358585", "Reset": "6188343249791358585", "Rename": "6260111633616475361", "Edit": "6260111633616475361",
                "Emoji": "6314324085216123641", "Color": "6314128625549450770", "Blue": "6314128625549450770", "Green": "6314128625549450770",
                "Red": "6314128625549450770", "Default (grey)": "6314128625549450770"}

def ib(text, cb, icon=None, style="primary"):
    d = {"text": text, "callback_data": cb, "style": style}
    d["icon_custom_emoji_id"] = icon or ICON_BY_TEXT.get(text, "6260111633616475361")
    return d

def ab(text, icon, style="primary"):
    return {"text": text, "icon_custom_emoji_id": icon, "style": style}

ADMIN_LABELS = {
    "Status": "admin_users", "User Status": "admin_users", "Users List": "admin_users", "User Search": "admin_usersearch", "Broadcast": "admin_broadcast", "Control Panel": "admin_cp", "Set Rates": "admin_set_rates",
    "Support Link": "admin_support", "Join Channel": "admin_channel", "Withdraw Methods": "admin_withdraw_methods", "Pending Withdraw": "admin_pending_wd", "Tutorial Settings": "__tutorial",
    "Set IG Guide": "admin_set_ig_guide", "Set FB Guide": "admin_set_fb_guide", "Referral Settings": "admin_ref_settings", "Password Settings": "admin_password",
    "Customize": "admin_customize", "Download DB": "admin_download_db", "Upload DB": "admin_upload_db", "Manage Admins": "owner_manage_admins",
    "FB New User Video": "admin_set_nu_fb", "IG New User Video": "admin_set_nu_ig", "FB Work Video": "admin_set_fb_guide", "IG Work Video": "admin_set_ig_guide", "Back to Admin": "__home", "Main Menu": "__main",
}

def getAdminReplyMenu(chat_id):
    if ADMIN_MODE.get(chat_id) == "tut":
        return {"keyboard": [[ab("FB New User Video", em_premium("fb")), ab("IG New User Video", em_premium("ig"))],
                             [ab("FB Work Video", em_premium("fb"), "success"), ab("IG Work Video", em_premium("ig"), "success")],
                             [ab("Back to Admin", "6109360506319935223", "danger")]], "resize_keyboard": True}
    kb = [
        [ab("Status", "5352861489541714456"), ab("User Search", "5353032893096567467", "success")],
        [ab("Broadcast", "5337302974806922068", "success")],
        [ab("Control Panel", "5408854183610688918", "success"), ab("Set Rates", "5420155432272438703")],
        [ab("Support Link", "5337302974806922068"), ab("Join Channel", "6260265754222924781")],
        [ab("Pending Withdraw", "6206118633370818254", "success"), ab("Withdraw Methods", "6111799373434197692")],
        [ab("Tutorial Settings", "5353027129250453493", "success"), ab("Password Settings", "5429405838345265327", "success")],
        [ab("Referral Settings", "6053063247530039664", "success"), ab("Customize", "6053063247530039664", "success")],
        [ab("Download DB", "5352721946054268944"), ab("Upload DB", "5352721946054268944")],
    ]
    if str(chat_id) == str(ADMIN_ID):
        kb.append([ab("Manage Admins", "6053063247530039664", "danger")])
    kb.append([ab("Main Menu", "6109360506319935223", "danger")])
    return {"keyboard": kb, "resize_keyboard": True}

def admin_dispatch(chat_id, text):
    """Reply-keyboard buttons of the Admin Panel. Returns True when handled."""
    if not is_admin(chat_id):
        return False
    act = ADMIN_LABELS.get((text or "").strip())
    if not act:
        return False
    if chat_id not in ADMIN_MODE and any(is_btn(text, k) for k in BTN_DEF):
        return False
    user_states[chat_id] = "main"
    if act == "__main":
        ADMIN_MODE.pop(chat_id, None)
        send_message(chat_id, "Main menu", reply_markup=getMainMenu(chat_id))
    elif act == "__home":
        ADMIN_MODE[chat_id] = "home"
        send_message(chat_id, f"{PEM['admin']} <b>Admin Panel</b>", reply_markup=getAdminReplyMenu(chat_id))
    elif act == "__tutorial":
        ADMIN_MODE[chat_id] = "tut"
        send_message(chat_id, f"{PEM['view']} <b>Tutorial Settings</b>\nSelect which video to set:\n• New User video (shown under the New User button)\n• Work video (shown when the user opens a task)", reply_markup=getAdminReplyMenu(chat_id))
    else:
        if chat_id not in ADMIN_MODE:
            ADMIN_MODE[chat_id] = "home"
        _handle_callback({"id": None, "data": act, "message": {"chat": {"id": chat_id}, "message_id": None}})
    return True

# ---- Control Panel (Facebook / Instagram -> Download, Approve, Reject, Back) ----
CP = {"fb": ("Facebook Cookies", "FB Cookies"), "ig": ("Instagram 2FA", "Instagram 2FA")}

def cp_home_kb():
    return {"inline_keyboard": [
        [ib("Facebook Cookies", "cp:fb", em_premium("fb")), ib("Instagram 2FA", "cp:ig", em_premium("ig"))],
        [ib("Back", "admin_back", "6109360506319935223", "danger")]]}

def cp_kb(p):
    return {"inline_keyboard": [
        [ib("Download", f"cp_dl:{p}", "5352721946054268944"), ],
        [ib("Approve", f"cp_ap:{p}", "6336942465328616971", "success"), ib("Reject", f"cp_rj:{p}", "6052869226677410910", "danger")],
        [ib("Back", "admin_cp", "6109360506319935223", "danger")]]}

def sub_ident(s):
    if s.get("platform") == "FB Cookies":
        if s.get("uid"):
            return str(s["uid"])
        m = re.search(r"UID:\s*(\d+)", s.get("userSubmission", ""))
        return m.group(1) if m else ""
    if s.get("accUsername"):
        return str(s["accUsername"])
    return str(s.get("userSubmission", "")).strip()

def pending_subs(p):
    pf = CP[p][1]
    return [s for s in submissions if s.get("status") == "pending" and s.get("platform") == pf]

def build_pending_sheet(p, subs):
    """Returns (bytes, filename). Excel when openpyxl is installed, otherwise CSV. Same columns as the earlier bot."""
    fb = (p == "fb")
    head = ["UID", "Password", "Cookies"] if fb else ["Username", "Password", "2FA Key"]
    rows = []
    for s_ in subs:
        if fb:
            ck = s_.get("cookies") or s_.get("userSubmission", "").split("Cookies:", 1)[-1].strip()
            rows.append([sub_ident(s_), s_.get("password", TASK_PASS), ck])
        else:
            rows.append([sub_ident(s_), s_.get("password", TASK_PASS), s_.get("key") or s_.get("userSubmission", "")])
    name = f"{CP[p][0]}_Pending"
    if openpyxl:
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = name[:31]
        ws.append(head)
        for r in rows: ws.append(r)
        bio = io.BytesIO(); wb.save(bio)
        return bio.getvalue(), name + ".xlsx"
    bio = io.StringIO(); w = csv.writer(bio); w.writerow(head); w.writerows(rows)
    return ("\ufeff" + bio.getvalue()).encode("utf-8"), name + ".csv"

def build_result_sheet(p, action, done):
    ok = action == "accept"
    head = ["UID" if p == "fb" else "Username", "User ID", "Status", "Reward (BDT)"]
    rows = [[i, u, "Approved" if ok else "Rejected", f"{r:g}" if ok else "-"] for i, u, r in done]
    name = f"{CP[p][0]}_{'Approved' if ok else 'Rejected'}_Report"
    if openpyxl:
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = ("Approved" if ok else "Rejected")
        ws.append(head)
        for r in rows: ws.append(r)
        bio = io.BytesIO(); wb.save(bio)
        return bio.getvalue(), name + ".xlsx"
    bio = io.StringIO(); w = csv.writer(bio); w.writerow(head); w.writerows(rows)
    return ("\ufeff" + bio.getvalue()).encode("utf-8"), name + ".csv"

def sheet_rows(data, filename=""):
    name = (filename or "").lower()
    rows = []
    if name.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        if not openpyxl:
            raise ValueError("openpyxl missing")
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                for r in ws.iter_rows(values_only=True):
                    row = []
                    for c in r:
                        if c is None: continue
                        if isinstance(c, float) and c.is_integer(): c = int(c)
                        c = str(c).strip()
                        if c: row.append(c)
                    if row: rows.append(row)
        finally:
            wb.close()
        return rows
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    for ln in text.replace("\r", "").split("\n"):
        cells = [c.strip() for c in re.split(r"[,;\t]", ln) if c.strip()]
        if cells: rows.append(cells)
    return rows

def sheet_tokens(rows):
    toks = set()
    for row in rows:
        for cell in row:
            c = str(cell).strip().lower()
            if not c: continue
            toks.add(c)
            for part in re.split(r"[\s,;|:/\\\"'()\[\]{}<>=]+", c):
                if part: toks.add(part)
    return toks

def apply_review(p, action, matched):
    """Approve / reject the given pending submissions and message the users (same texts as the earlier bot)."""
    ok = action == "accept"
    name, em = TASK_NAME[p], PEM[p]
    done, totals = [], {}
    need = admin_settings.get("referralTasksRequired", 5)
    pct_list = []
    for s_ in matched:
        ident = sub_ident(s_)
        uid = s_["userId"]
        safe = html.escape(str(ident))
        if ok:
            s_["status"] = "approved"
            if uid in users:
                users[uid]["balance"] += s_["reward"]
                users[uid]["totalEarned"] += s_["reward"]
            done.append((ident, uid, s_["reward"]))
            rid = (users.get(uid) or {}).get("referredBy")
            if admin_settings.get("refPctOn") and rid in users:
                pct_list.append((rid, round(s_["reward"] * float(admin_settings.get("refPct", 0)) / 100.0, 2), name, ident))
            send_message(uid, f"{PEM['ok']} <b>Approved!</b>\n{em} আপনার {name} কাজ {safe} সফলভাবে সম্পন্ন হয়েছে এবং এর জন্য আপনার একাউন্টে {s_['reward']:g} টাকা যোগ হয়েছে।")
        else:
            s_["status"] = "rejected"
            done.append((ident, uid, 0))
            send_message(uid, f"{PEM['no']} <b>Reject!</b>\n{em} আপনার {name} কাজ {safe} রিজেক্ট করা হয়েছে।")
        totals[uid] = totals.get(uid, 0) + 1
        save_db()
        time.sleep(0.03)
    for uid, n in totals.items():
        if ok:
            ref_try_pay(uid)
        send_message(uid, f"{PEM['ok'] if ok else PEM['no']} Total {'Approved' if ok else 'Rejected'} {n}")
        time.sleep(0.03)
    for rid, amt, tname, ident in pct_list:
        if amt > 0 and rid in users:
            users[rid]["balance"] += amt
            users[rid]["totalEarned"] += amt
            users[rid]["refEarned"] = users[rid].get("refEarned", 0) + amt
            send_message(rid, f"{PEM['congrat']} <b>অভিনন্দন!</b>\nআপনার রেফার করা ইউজারের {tname} কাজ ({html.escape(str(ident))}) অ্যাপ্রুভ হয়েছে, সেজন্য আপনি {amt:g}৳ কমিশন পেয়েছেন।", auto=False)
    save_db()
    return done

def ref_try_pay(uid):
    """Pay the fixed referral bonus once. Tasks Required = 0 -> as soon as the user has started the bot
    (and joined the required channels); N -> when N of the user's tasks are approved."""
    u = users.get(uid)
    if not u or not u.get("referredBy") or u.get("referralBonusPaid") or not admin_settings.get("refFixOn", True):
        return
    need = int(admin_settings.get("referralTasksRequired", 5))
    if need > 0 and len([x for x in submissions if x["userId"] == uid and x["status"] == "approved"]) < need:
        return
    if need == 0 and not check_force_sub(uid):
        return
    rid = u["referredBy"]
    if rid not in users or rid == uid:
        return
    u["referralBonusPaid"] = True
    bonus = float(admin_settings.get("referralBonusAmount", 10.0))
    users[rid]["balance"] += bonus
    users[rid]["totalEarned"] += bonus
    users[rid]["refEarned"] = users[rid].get("refEarned", 0) + bonus
    save_db()
    send_message(rid, f"{PEM['congrat']} <b>অভিনন্দন!</b>\nআপনার রেফার লিংক থেকে একজন নতুন ইউজার জয়েন করেছেন। এবং আপনি {bonus:g}৳ রেফার বোনাস পেয়েছেন।", auto=False)

def run_review(chat_id, p, action, rows):
    toks = sheet_tokens(rows)
    pend = pending_subs(p)
    matched = [s for s in pend if (sub_ident(s) and sub_ident(s).lower() in toks) or s["id"].lower() in toks]
    done = apply_review(p, action, matched)
    ok = action == "accept"
    head = (f"{PEM['ok']} <b>{CP[p][0]} Approve complete! Approved: {len(done)}</b>" if ok else f"{PEM['no']} <b>{CP[p][0]} Reject complete! Rejected: {len(done)}</b>")
    head += f"\n{PEM['wait']} Still pending (not in your file): {len(pend) - len(matched)}"
    user_states[chat_id] = "main"
    send_message(chat_id, head, reply_markup=getMainMenu(chat_id))
    if done:
        data, fname = build_result_sheet(p, action, done)
        send_document_bytes(chat_id, data, fname, f"{CP[p][0]} {'Approved' if ok else 'Rejected'} report — {len(done)}")

# ---- Support link / join channel (set, change, delete) ----
def norm_support(t):
    t = (t or "").strip()
    if t.startswith("@") and re.fullmatch(r"@[A-Za-z0-9_]{4,}", t):
        return "https://t.me/" + t[1:]
    if re.fullmatch(r"[A-Za-z0-9_]{4,}", t):
        return "https://t.me/" + t
    if t.startswith(("t.me/", "telegram.me/")):
        t = "https://" + t
    return t if re.match(r"https?://\S+$", t) else None

def norm_channel(t):
    t = (t or "").strip()
    m = re.fullmatch(r"(?:https?://)?(?:t\.me/|telegram\.me/)?@?([A-Za-z][A-Za-z0-9_]{3,31})/?", t)
    return "@" + m.group(1) if m else None

KIND = {"ch": ("Join Channels", "Add Channel", "admin_channel", "join_channels"),
        "sp": ("Support Links", "Add Support", "admin_support", "support_links")}

def link_menu(kind):
    title, addlabel, menucb, key = KIND[kind]
    items = join_channel_items() if kind == "ch" else support_items()
    txt = f"{PEM['gear']} <b>{title}</b>\n\n" + ("Select a button to edit or delete it." if items else "<i>Nothing is set yet.</i>")
    rows = [[ib(addlabel, f"{kind}_add", "6312260233171312151", "success")]]
    for i, it in enumerate(items):
        rows.append([ib(it["name"], f"{kind}_i:{i}", "5352597830089347330", "primary")])
    rows.append([ib("Back", "admin_back", "6109360506319935223", "danger")])
    return txt, {"inline_keyboard": rows}

def link_detail(kind, idx):
    title, addlabel, menucb, key = KIND[kind]
    items = join_channel_items() if kind == "ch" else support_items()
    if idx >= len(items):
        return link_menu(kind)
    txt = f"{PEM['gear']} <b>{html.escape(items[idx]['name'])}</b>\n\n{PEM['pin']} <code>{html.escape(items[idx]['v'])}</code>"
    return txt, {"inline_keyboard": [
        [ib("Edit Name", f"{kind}_n:{idx}", "6260111633616475361", "primary"), ib("Edit Link", f"{kind}_e:{idx}", "6260111633616475361", "primary")],
        [ib("Delete", f"{kind}_d:{idx}", "6188343249791358585", "danger")],
        [ib("Back", menucb, "6109360506319935223", "danger")]]}

# ---- Customize screens ----
def cz_list_kb():
    rows, cur = [], []
    for k in BTN_DEF:
        cur.append(ib(btn_label(k) + ("" if btn_on(k) else " (OFF)"), f"czs:{k}", btn_emoji(k) or None, btn_style(k) if btn_style(k) != "default" else "primary"))
        if len(cur) == 2:
            rows.append(cur); cur = []
    if cur: rows.append(cur)
    for k, d in EM_DEF.items():
        rows.append([ib(d[0], f"czs:{k}", em_premium(k[3:]) or None, "success")])
    rows.append([ib("Back", "admin_back", "6109360506319935223", "danger")])
    return {"inline_keyboard": rows}

def cz_emoji_line(k):
    if k in EM_DEF:
        e, pl = em_premium(k[3:]), btn_over(k).get("plain", "")
    else:
        e, pl = btn_emoji(k), btn_plain(k)
    if e:
        return f'<tg-emoji emoji-id="{e}">⭐</tg-emoji> premium <code>{e}</code>'
    if pl:
        return f"{html.escape(pl)} normal"
    return "<i>none</i>"

def cz_detail(k):
    if k in EM_DEF:
        txt = f"{PEM['gear']} <b>{EM_DEF[k][0]}</b>\n\nEmoji: " + cz_emoji_line(k)
        kb = {"inline_keyboard": [[ib("Emoji", f"cze:{k}", None), ib("Reset", f"czr:{k}", None, "danger")],
                                  [ib("Back", "admin_customize", "6109360506319935223", "danger")]]}
        return txt, kb
    on = btn_on(k)
    st = ("<b>ON</b>" if on else "<b>OFF</b> (hidden)") if k in TOGGLE_KEYS else "<b>Required</b> (cannot be turned off)"
    txt = (f"{PEM['gear']} <b>Customize button</b>\n\nName: <b>{html.escape(btn_label(k))}</b>\n"
           f"Emoji: " + cz_emoji_line(k) + f"\nColor: <b>{STYLE_NAMES.get(btn_style(k), btn_style(k))}</b>\nStatus: {st}")
    kb = {"inline_keyboard": [
        [ib("Rename", f"czn:{k}", None), ib("Emoji", f"cze:{k}", None)],
        [ib("Color", f"czc:{k}", None), ib("Reset", f"czr:{k}", None, "danger")]]}
    if k in TOGGLE_KEYS:
        kb["inline_keyboard"].append([ib("Turn OFF" if on else "Turn ON", f"czt:{k}", "6120639807698767375" if on else "6336942465328616971", "danger" if on else "success")])
    kb["inline_keyboard"].append([ib("Back", "admin_customize", "6109360506319935223", "danger")])
    return txt, kb

def cz_save(k, **kw):
    b = admin_settings.setdefault("buttons", {})
    b.setdefault(k, {}).update(kw)
    save_db()

def cz_name_taken(k, name):
    for k2, d in BTN_DEF.items():
        if k2 != k and k2 not in ("work", "work_inline") and name in (btn_label(k2), d[0]):
            return True
    return name in ADMIN_LABELS


# --- Handlers ---


# ==============================================================================
# WITHDRAW (same rules and texts as the PHP bot; the user gives the amount first, then the number / ID)
# ==============================================================================
WD_M = {   # key: (shown name, English name, number rule)
    "bkash":   ("bKash", "bKash", "bd"),
    "nagad":   ("Nagad", "Nagad", "bd"),
    "rocket":  ("Rocket", "Rocket", "rocket"),
    "binance": ("Binance", "Binance", "any"),
    "upay":    ("Upay", "Upay", "bd"),
}
WD_BN = {"বিকাশ": "bkash", "নগদ": "nagad", "রকেট": "rocket", "বাইনান্স": "binance", "উপায়": "upay"}
WD_PROMPT = {
    "bkash": "আপনার বিকাশ নাম্বার দেন।",
    "nagad": "আপনার নগদ নাম্বার দেন।",
    "rocket": "আপনার রকেট ১২ ডিজিটের নাম্বার দেন।",
    "binance": "আপনার <b>Binance Pay ID</b> অথবা <b>USDT (BEP20/TRC20)</b> অ্যাড্রেস দেন।",
    "upay": "আপনার উপায় নাম্বার দেন।",
}
WD_LABEL_RE = re.compile(r"^[^\w]*(" + "|".join([v[0] for v in WD_M.values()] + list(WD_BN)) + r")\s*->")

def wd_cfg(m):
    return (admin_settings.get("wd") or {}).get(m, {})

WD_EMOJI = {"bkash": "6237975191784266396", "nagad": "6235336389647407554", "rocket": "6235655011796261649",
            "binance": "6237610939902858402", "upay": "6205972007482300169"}

def wd_em(m):
    return f'<tg-emoji emoji-id="{wd_emoji(m)}">💸</tg-emoji>'

def wd_emoji(m):
    return str(wd_cfg(m).get("emoji") or WD_EMOJI.get(m) or "6111799373434197692")

def wd_on(m):
    return wd_cfg(m).get("on", True) is not False

def wd_min(m):
    try:
        return float(wd_cfg(m).get("min", 50))
    except Exception:
        return 50.0

def wd_charge_raw(m):
    return str(wd_cfg(m).get("charge", "0")).strip() or "0"

def wd_charge_calc(m, amount):
    raw = wd_charge_raw(m)
    c = amount * float(raw[:-1]) / 100.0 if raw.endswith("%") else float(raw)
    return round(c, 2)

def wd_charge_valid(v):
    v = (v or "").strip()
    if not re.fullmatch(r"\d+(\.\d+)?\s*%?", v):
        return False
    return not (v.endswith("%") and float(v[:-1]) > 100)

def wd_charge_store(v):
    v = v.strip()
    return f"{float(v.rstrip('%').strip()):g}" + ("%" if v.endswith("%") else "")

def wd_bn_digits(t):
    return str(t).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))

def wd_norm_number(m, t):
    t = re.sub(r"[\s\-]", "", bn2en(t))
    t = re.sub(r"^\+?88(?=01)", "", t)
    rx = r"01[3-9]\d{8,9}" if m == "rocket" else r"01[3-9]\d{8}"
    return t if re.fullmatch(rx, t) else ""

def wd_method_from_text(text):
    m_ = WD_LABEL_RE.match((text or "").strip())
    if not m_:
        return None
    if m_.group(1) in WD_BN:
        return WD_BN[m_.group(1)]
    for k, v in WD_M.items():
        if v[0] == m_.group(1):
            return k
    return None

def wd_menu_kb():
    rows = []
    for i, (k, v) in enumerate(WD_M.items()):
        if wd_on(k):
            rows.append([{"text": f"{v[0]} -> Min: {wd_min(k):g}৳ (Fee: {wd_charge_raw(k)})", "icon_custom_emoji_id": wd_emoji(k), "style": "primary" if i % 2 == 0 else "success"}])
    if not rows:
        return None
    rows.append([B("back")])
    return {"keyboard": rows, "resize_keyboard": True}

def wd_not_enough(chat_id, m):
    send_message(chat_id, f"{PEM['no']} আপনার অ্যাকাউন্টে পর্যাপ্ত ব্যালেন্স নেই।\n{PEM['bal']} মিনিমাম উইথড্র {wd_min(m):g} ৳", reply_markup=getMainMenu(chat_id))
    user_states[chat_id] = "main"

def wd_show_menu(chat_id):
    kb = wd_menu_kb()
    if not kb:
        send_message(chat_id, f"{PEM['warn']} দুঃখিত, বর্তমানে সকল পেমেন্ট উইথড্রাল অপশন সাময়িকভাবে বন্ধ রয়েছে।", reply_markup=getMainMenu(chat_id))
        return
    send_message(chat_id, f"{PEM['view']} <b>টাকা তোলার মাধ্যম সিলেক্ট করুন:</b>", reply_markup=kb)

def wd_select(chat_id, m):
    if not wd_on(m):
        send_message(chat_id, f"{PEM['warn']} দুঃখিত, এই উইথড্র মাধ্যমটি বর্তমানে বন্ধ আছে।", reply_markup=getMainMenu(chat_id))
        return
    mn = wd_min(m)
    if users[chat_id]["balance"] < mn:
        wd_not_enough(chat_id, m)
        return
    send_message(chat_id, f"{wd_em(m)} আপনি কত টাকা উইথড্র করতে চান এমাউন্ট দেন।", reply_markup=getCancelMenu())
    user_states[chat_id] = f"wd_amount:{m}"

def wd_state(chat_id, state, text):
    """Withdraw states of a user. Returns True when handled."""
    if state.startswith("wd_amount:"):
        m = state.split(":")[1]
        try:
            amount = float(bn2en(text))
            if amount <= 0:
                raise ValueError
        except ValueError:
            send_message(chat_id, f"{PEM['warn']} সঠিক টাকার পরিমাণ সংখ্যায় লিখুন।", reply_markup=getCancelMenu())
            return True
        mn = wd_min(m)
        if amount > users[chat_id]["balance"]:
            wd_not_enough(chat_id, m)
            return True
        if amount < mn:
            send_message(chat_id, f"{PEM['no']} লিমিট সমস্যা। {WD_M[m][0]}তে সর্বনিম্ন {mn:g} টাকা উত্তোলন করতে হবে।", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"
            return True
        charge = wd_charge_calc(m, amount)
        if charge >= amount:
            send_message(chat_id, f"{PEM['no']} চার্জ ৳{charge:g} এর চেয়ে বেশি টাকা উইথড্র করুন।", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"
            return True
        send_message(chat_id, f"{wd_em(m)} " + WD_PROMPT[m], reply_markup=getCancelMenu())
        user_states[chat_id] = f"wd_number:{m}:{amount}"
        return True
    if state.startswith("wd_number:"):
        _, m, amt = state.split(":")
        amount = float(amt)
        rule = WD_M[m][2]
        if rule == "any":
            acc = text.strip()
            ok = 5 <= len(acc) <= 120 and not re.search(r"\s", acc)
        else:
            acc = wd_norm_number(m, text)
            ok = bool(acc)
        if not ok:
            send_message(chat_id, f"{PEM['no']} নাম্বারটি সঠিক ফরমেটে দিন।" if rule != "any" else f"{PEM['no']} আইডি বা অ্যাড্রেসটি সঠিক ফরমেটে দিন।", reply_markup=getCancelMenu())
            return True
        if not wd_on(m):
            send_message(chat_id, f"{PEM['warn']} দুঃখিত, এই উইথড্র মাধ্যমটি বর্তমানে বন্ধ আছে।", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"
            return True
        if amount > users[chat_id]["balance"]:
            wd_not_enough(chat_id, m)
            return True
        charge = wd_charge_calc(m, amount)
        users[chat_id]["balance"] -= amount
        users[chat_id]["pendingWithdraw"] = users[chat_id].get("pendingWithdraw", 0) + amount
        w = {"id": uuid.uuid4().hex[:13], "userId": chat_id, "method": m, "account": acc, "amount": amount,
             "charge": charge, "chargeRaw": wd_charge_raw(m), "net": round(amount - charge, 2), "status": "pending", "time": time.strftime("%Y-%m-%d %H:%M:%S"), "notif": []}
        withdrawals.append(w)
        save_db()
        user_states[chat_id] = "main"
        send_message(chat_id, wd_details(w, "pending", user_view=True), reply_markup=getMainMenu(chat_id))
        wd_notify_admins(w)
        return True
    return False

def wd_fee_text(w):
    raw = str(w.get("chargeRaw", ""))
    if raw.endswith("%"):
        return f"{raw} (৳{w.get('charge', 0):g})"
    return f"৳{w.get('charge', 0):g}"

def wd_details(w, status="pending", user_view=False):
    u = users.get(w["userId"], {})
    nm = html.escape(str(u.get("first_name") or "User"))
    link = f"tg://user?id={w['userId']}"
    line = "──────────────────"
    st = {"pending": f"{PEM['wait']} Status: <b>Pending</b>", "approved": f"{PEM['ok']} Status: <b>Approved</b>",
          "rejected": f"{PEM['no']} Status: <b>Rejected</b>"}[status]
    head = "Withdraw Pending" if user_view else "New Withdraw Request"
    who = nm if user_view else f"<a href=\"{link}\"><b>{nm}</b></a>"
    gap = "" if user_view else "\n"
    fee = wd_fee_text(w) if user_view else f"৳{w.get('charge', 0):g}"
    last = "You will get" if user_view else "Payable"
    return (f"{PEM['wait']} <b>{head}</b>\n{line}\n{gap}"
            f"{PEM['user']} User: {who}\n"
            f"{PEM['pw']} User ID: <code>{w['userId']}</code>\n"
            f"{wd_em(w['method'])} {WD_M[w['method']][1]}: <code>{html.escape(w['account'])}</code>\n"
            f"{PEM['wd']} Amount: <b>৳{w['amount']:g}</b>\n"
            f"{PEM['bal']} Fee: <b>{fee}</b>\n"
            f"{PEM['money']} {last}: <b>৳{w.get('net', w['amount']):g}</b>\n"
            f"{PEM['jd']} Date: <b>{html.escape(str(w.get('time', ''))[:16])}</b>\n{gap}"
            f"{line}\n{st}")

def wd_pending_list():
    pend = [w for w in withdrawals if w["status"] == "pending"]
    if not pend:
        return f"{PEM['ok']} No pending withdraw requests.", None
    rows = []
    for w in pend[:90]:
        nm = str((users.get(w["userId"]) or {}).get("first_name") or w["userId"])[:14]
        rows.append([ib(f"{WD_M[w['method']][1]} ৳{w['amount']:g} • {nm}", f"wv:{w['id']}", wd_emoji(w["method"]), "primary")])
    return f"{PEM['wait']} <b>Pending Withdraw</b>\nTotal: <b>{len(pend)}</b>. Tap a request to see details:", {"inline_keyboard": rows}

def wd_kb(w, back=False):
    rows = [[ib("Approve", f"wa:{w['id']}", "6336942465328616971", "success"), ib("Reject", f"wr:{w['id']}", "6052869226677410910", "danger")]]
    if back:
        rows.append([ib("Back", "admin_pending_wd", "6109360506319935223", "danger")])
    return {"inline_keyboard": rows}

def wd_notify_admins(w):
    txt = wd_details(w)
    for a in admin_ids():
        res = send_message(a, txt, reply_markup=wd_kb(w))
        try:
            w["notif"].append([a, res["result"]["message_id"]])
        except Exception:
            pass
    save_db()

def wd_process(w, ok):
    uid = w["userId"]
    w["status"] = "approved" if ok else "rejected"
    u = users.get(uid)
    if u:
        u["pendingWithdraw"] = max(0.0, u.get("pendingWithdraw", 0) - w["amount"])
        if ok:
            u["totalWithdrawn"] = u.get("totalWithdrawn", 0) + w["amount"]
        else:
            u["balance"] += w["amount"]
    save_db()
    amt = f"{w['amount']:g}"
    if ok:
        send_message(uid, f"{PEM['ok']} <b>পেমেন্ট সফল হয়েছে!</b>\nআপনার উইথড্র করা {wd_bn_digits(amt)}৳ ({WD_M[w['method']][0]}) উত্তোলনের অনুরোধ অনুমোদিত হয়েছে এবং পেমেন্ট পাঠানো হয়েছে। ধন্যবাদ!")
    else:
        send_message(uid, f"{PEM['no']} আপনার ৳{amt} ({WD_M[w['method']][1].upper()}) উত্তোলনের অনুরোধটি প্রত্যাখ্যান করা হয়েছে এবং ব্যালেন্সটি আপনার অ্যাকাউন্টে ফেরত দেওয়া হয়েছে।")
    for chat, mid in w.get("notif", []):
        edit_message(chat, mid, wd_details(w, w["status"]))

# ---- admin: Withdraw Methods (on/off, minimum, charge per method) ----
def wd_admin_list():
    rows = [[ib(f"{v[1]} — {'ON' if wd_on(k) else 'OFF'}", f"wm:{k}", wd_emoji(k), "success" if wd_on(k) else "danger")] for k, v in WD_M.items()]
    rows.append([ib("Back", "admin_back", "6109360506319935223", "danger")])
    return f"{PEM['view']} <b>Withdraw Methods</b>\nSelect a method:", {"inline_keyboard": rows}

def wd_admin_detail(k):
    v = WD_M[k]
    t = (f"{PEM['gear']} <b>{v[1]}</b>\n\nStatus: <b>{'ON' if wd_on(k) else 'OFF'}</b>\nMinimum: <b>{wd_min(k):g}৳</b>\nCharge: <b>{wd_charge_raw(k)}</b>")
    return t, {"inline_keyboard": [
        [ib("Turn OFF" if wd_on(k) else "Turn ON", f"wmt:{k}", "6120639807698767375" if wd_on(k) else "6336942465328616971", "danger" if wd_on(k) else "success")],
        [ib("Set Minimum", f"wmm:{k}", "6111799373434197692"), ib("Set Charge", f"wmc:{k}", "6111799373434197692")],
        [ib("Set Emoji", f"wmi:{k}", wd_emoji(k))],
        [ib("Back", "admin_withdraw_methods", "6109360506319935223", "danger")]]}


# ---- User search (info + balance add / cut + ban / unban) ----
def is_banned(uid):
    return (not is_admin(uid)) and bool(users.get(uid, {}).get("banned"))

def usr_find(q):
    q = bn2en(q)
    if re.fullmatch(r"\d{3,15}", q) and int(q) in users:
        return int(q)
    name = q.lstrip("@").lower()
    if name:
        for uid, u in users.items():
            if str(u.get("username") or "").lower() == name:
                return uid
    return None

def usr_info(uid):
    u = users.get(uid, {})
    banned = is_banned(uid)
    cnt = lambda st: len([x for x in submissions if x["userId"] == uid and x["status"] == st])
    refs = len([x for x in users.values() if x.get("referredBy") == uid])
    t = (f"{PEM['user']} <b>ইউজার তথ্য (ID: <a href=\"tg://user?id={uid}\">{uid}</a>)</b>\n━━━━━━━━━━━━━━━━\n"
         f"{PEM['user']} নাম: {html.escape(str(u.get('first_name') or 'N/A'))}\n"
         f"{PEM['jd']} জয়েন ডেট: {join_date(u)}\n"
         f"{PEM['msg']} ইউজার: {('@' + html.escape(u['username'])) if u.get('username') else 'N/A'}\n"
         f"{PEM['bal']} ব্যালেন্স: {u.get('balance', 0):g} টাকা\n"
         f"{PEM['earn']} মোট আয়: {u.get('totalEarned', 0):g} টাকা\n"
         f"{PEM['group']} মোট রেফার : {refs}\n"
         f"{PEM['ok']} সম্পন্ন টাস্ক: {cnt('approved')} টি\n"
         f"{PEM['wait']} রিভিউ টাস্ক: {cnt('pending')} টি\n"
         f"{PEM['no']} রিজেক্ট টাস্ক: {cnt('rejected')} টি\n"
         f"{PEM['ban']} স্ট্যাটাস: {'ব্যান' if banned else 'সক্রিয়'}\n━━━━━━━━━━━━━━━━")
    rows = [[ib("Add Balance", f"ub_add:{uid}", "6312260233171312151", "success"), ib("Cut Balance", f"ub_sub:{uid}", "6188343249791358585", "danger")]]
    if not is_admin(uid):
        rows.append([ib("Unban" if banned else "Ban", f"ub_ban:{uid}", "6120639807698767375", "success" if banned else "danger")])
    return t, {"inline_keyboard": rows}


# --- task helpers (same rules as the earlier bot: generated names, validated inputs) ---
TASK_PASS = "abdta@16"
_U_FIRST = ['rahim', 'karim', 'sajal', 'arif', 'tanvir', 'shakil', 'rony', 'mim', 'rifat', 'tamim', 'hasan', 'anik', 'joy', 'fahim', 'rubel', 'sumon', 'emran', 'nabil', 'sakib', 'faisal', 'kamal', 'jamal', 'babul', 'sohel']
_U_LAST = ['khan', 'ahmed', 'ali', 'islam', 'miah', 'sarker', 'hasan', 'rana']
_FB_FIRST = _U_FIRST + ['sultana', 'ismail', 'sabbir']
_FB_LAST = ['khan', 'ahmed', 'hossain', 'ali', 'islam', 'rahman', 'chowdhury', 'bhuiyan', 'shaikh', 'miah', 'talukder', 'patwary', 'sarker', 'mozumder']
TASK_NAME = {"fb": "Facebook Cookies", "ig": "Instagram 2FA"}

def default_password():
    """Default password: abdta@<day of month> (Bangladesh time, UTC+6). Changes every day."""
    day = datetime.now(timezone(timedelta(hours=6))).strftime("%d")
    return f"abdta@{day}"

def custom_password(k):
    return (admin_settings.get("passwords") or {}).get(k) or ""

def task_password(k):
    # Admin-set password stays the same until the admin changes it; otherwise the daily default is used.
    return custom_password(k) or default_password()

def pw_panel():
    t = f"{PEM['key']} <b>Password Settings</b>\n\n"
    for k, label, em in (("ig", "Instagram", PEM["ig"]), ("fb", "Facebook", PEM["fb"])):
        c = custom_password(k)
        mode = "Custom" if c else "Default, changes daily"
        t += f"{em} <b>{label}:</b> <code>{html.escape(task_password(k))}</code> ({mode})\n"
    t += ("\nThis password is shown to users when they open the task. "
          "A password you set stays the same until you change it. "
          "Default format: <code>abdta@</code> + today's date.")
    kb = {"inline_keyboard": [
        [ib("Instagram Password", "pw_set:ig", em_premium("ig"), "success"), ib("Facebook Password", "pw_set:fb", em_premium("fb"), "success")],
        [ib("Set Same for Both", "pw_set:both", "5429405838345265327", "primary")],
        [ib("Reset to Default", "pw_reset", "6188343249791358585", "danger")],
        [ib("Back", "admin_back", "6109360506319935223", "danger")]]}
    return t, kb

def gen_username():
    used = {str(x.get("accUsername", "")).lower() for x in submissions}
    for _ in range(30):
        u = f"{random.choice(_U_FIRST)}_{random.choice(_U_LAST)}{random.randint(10, 999)}"
        if len(u) <= 15 and u.lower() not in used:
            return u
    return f"{random.choice(_U_FIRST)}{random.randint(100, 9999)}"

def gen_fb_name():
    return random.choice(_FB_FIRST).capitalize(), random.choice(_FB_LAST).capitalize()

def bn2en(t):
    return str(t or "").translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")).strip()

def valid_2fa(key):
    key = str(key or "").strip()
    if not key or re.search(r"[^\x20-\x7E]", key):
        return False
    key = key.replace(" ", "")
    return len(key) in (16, 24, 32) and re.fullmatch(r"[A-Za-z2-7]+", key) is not None

def totp_codes(key):
    try:
        t = pyotp.TOTP(key)
        return t.now(), t.at(int(time.time()) + 30)
    except Exception:
        return None, None

def parse_cookies(raw):
    raw = str(raw or "").strip()
    if raw == "" or len(raw) > 3800 or re.search(r"[^\x20-\x7E\r\n\t]", raw):
        return None
    pairs = {}
    if raw[0] in "[{":
        try:
            j = json.loads(raw)
        except Exception:
            return None
        if isinstance(j, dict):
            if "name" not in j:
                return None
            j = [j]
        if not isinstance(j, list):
            return None
        for c in j:
            if not isinstance(c, dict) or "name" not in c or "value" not in c or not isinstance(c["name"], str) or isinstance(c["value"], (dict, list)) or c["value"] is None:
                return None
            pairs[c["name"].strip()] = str(c["value"]).strip()
    else:
        raw = re.sub(r"[\r\n]+", ";", raw)
        if "\t" in raw:
            return None
        for part in raw.split(";"):
            part = part.strip()
            if part == "":
                continue
            eq = part.find("=")
            if eq <= 0:
                return None
            pairs[part[:eq].strip()] = part[eq + 1:].strip()
    if not pairs:
        return None
    for k_, v_ in pairs.items():
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}", k_) or not re.fullmatch(r"[\x21-\x7E]{1,2048}", v_) or ";" in v_ or "|" in v_:
            return None
    return pairs

def validate_fb_cookies(raw, uid):
    c = parse_cookies(raw)
    if c is None or "c_user" not in c or "xs" not in c:
        return False
    if not re.fullmatch(r"[0-9]{9,16}", c["c_user"]) or c["c_user"] != str(uid):
        return False
    if not re.fullmatch(r"[A-Za-z0-9%_.\-:+/=]{10,}", c["xs"]):
        return False
    return "; ".join(f"{a}={b}" for a, b in c.items())

def admin_ids():
    return [ADMIN_ID] + [a for a in admin_settings.get("admins", []) if a != ADMIN_ID]

def start_task(chat_id, k):
    price = rates["fb_cookies"] if k == "fb" else rates["ig_2fa"]
    pw = html.escape(task_password(k))
    if k == "fb":
        fn, ln = gen_fb_name()
        details = (f"{PEM['user']} First Name: <code>{fn}</code>\n{PEM['user']} Last Name: <code>{ln}</code>\n{PEM['key']} Password: <code>{pw}</code>")
        txt = (f"{PEM['fb']} <b>নিচের দেওয়া তথ্যগুলো ব্যবহার করে ফেসবুক কুকিজ কাজ সম্পন্ন করুন এবং উপার্জন করুন ({price:.2f}৳)</b>\n\n{details}\n\n"
               f"{PEM['fb']} উপরের ফার্স্ট নেম, লাস্ট নেম এবং পাসওয়ার্ড দিয়ে অ্যাকাউন্ট তৈরি করে <b>{html.escape(btn_label('send_uid'))}</b> বাটনে ক্লিক করুন।")
        task = {"k": "fb", "platform": "FB Cookies", "providedDetails": f"First Name: {fn}\nLast Name: {ln}\nPassword: {task_password(k)}", "reward": rates["fb_cookies"], "password": task_password(k)}
        kb = getFbActionMenu()
    else:
        un = gen_username()
        details = f"{PEM['user']} Username: <code>{un}</code>\n{PEM['key']} Password: <code>{pw}</code>"
        txt = (f"{PEM['ig']} <b>নিচের দেওয়া তথ্যগুলো ব্যবহার করে ইনস্টাগ্রাম কাজ সম্পন্ন করুন এবং উপার্জন করুন ({price:.2f}৳)</b>\n\n{details}\n\n"
               f"{PEM['ig']} উপরের ইউজারনেম এবং পাসওয়ার্ড দিয়ে ইনস্টাগ্রাম অ্যাকাউন্ট খুলুন এবং ২এফএ অন করুন। তারপর নিচে <b>{html.escape(btn_label('set2fa'))}</b> বাটনে চাপ দিন।")
        task = {"k": "ig", "platform": "Instagram 2FA", "providedDetails": f"Username: {un}\nPassword: {task_password(k)}", "reward": rates["ig_2fa"], "accUsername": un, "password": task_password(k)}
        kb = getIgActionMenu()
    res = send_message(chat_id, txt, reply_markup=kb)
    try:
        task["msg_id"] = res["result"]["message_id"]
    except Exception:
        pass
    user_current_task[chat_id] = task
    user_states[chat_id] = "main"

def submit_task(chat_id, username):
    task = user_current_task.get(chat_id)
    k = (task or {}).get("k")
    if not task or k not in ("fb", "ig"):
        send_message(chat_id, f"{PEM['no']} Error, start again.", reply_markup=getMainMenu(chat_id))
        user_states[chat_id] = "main"
        return
    rec = {"id": str(uuid.uuid4())[:8], "userId": chat_id, "username": username, "platform": task["platform"],
           "providedDetails": task["providedDetails"], "password": task.get("password", ""), "status": "pending",
           "reward": task["reward"], "submittedAt": time.time()}
    if k == "fb":
        if "uid" not in task or "cookies" not in task:
            send_message(chat_id, f"{PEM['no']} Error, start again.", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"
            return
        rec["uid"], rec["cookies"] = task["uid"], task["cookies"]
        rec["userSubmission"] = f"UID: {task['uid']}\nCookies: {task['cookies']}"
        ident, id_label = task["uid"], "UID"
        if any(x.get("uid") == task["uid"] for x in submissions):
            send_message(chat_id, f"{PEM['no']} এই UID দিয়ে ইতিমধ্যে একটি টাস্ক জমা দেওয়া হয়েছে!", reply_markup=getMainMenu(chat_id))
            user_current_task.pop(chat_id, None); user_states[chat_id] = "main"
            return
    else:
        if "key" not in task:
            send_message(chat_id, f"{PEM['no']} Error, start again.", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"
            return
        rec["accUsername"], rec["key"] = task["accUsername"], task["key"]
        rec["userSubmission"] = task["key"]
        ident, id_label = task["accUsername"], "Username"
    submissions.append(rec)
    user_current_task.pop(chat_id, None)
    user_states[chat_id] = "main"
    save_db()
    if task.get("msg_id"):
        delete_message(chat_id, task["msg_id"])      # task details disappear after submit
    em = PEM[k]
    send_message(chat_id, f"{PEM['wait']} <b>Pending</b>\n{em} কাজ সফলভাবে সম্পন্ন হয়েছে এবং বর্তমান রিভিউতে রয়েছে, সব ঠিক থাকলে ৬ থেকে ৭২ ঘন্টার মধ্যে আপনার কাজের ব্যালেন্স একাউন্টে যোগ করে দেওয়া হবে।", reply_markup=getMainMenu(chat_id))


def send_guide(chat_id, guide):
    gtype = guide.get("type", "text")
    fileId = guide.get("fileId", "")
    caption = guide.get("caption", "")
    if gtype == "text":
        send_message(chat_id, guide.get("text", ""), auto=False)
        return
    method = {"photo": "sendPhoto", "video": "sendVideo", "audio": "sendAudio", "voice": "sendVoice", "document": "sendDocument"}.get(gtype)
    if method:
        api_call(method, {"chat_id": chat_id, gtype: fileId, "caption": caption, "parse_mode": "HTML"})


def _handle_message(msg):
    chat = msg.get("chat", {})
    chat_id = chat.get("id")
    if not chat_id: return
    text = msg.get("text", "")
    username = msg.get("from", {}).get("username", "")
    first_name = msg.get("from", {}).get("first_name", "")
    
    referrer_id = None
    if text.startswith("/start ") and len(text.split()) > 1:
        referrer_id = text.split()[1]

    init_user(chat_id, username, first_name, referrer_id)
    state = user_states.get(chat_id, "main")
    if is_banned(chat_id):
        send_message(chat_id, f"{PEM['ban']} <b>আপনাকে বট থেকে ব্যান করা হয়েছে।</b>")
        return

    if text.startswith("/start"):
        user_states[chat_id] = "main"
        ADMIN_MODE.pop(chat_id, None)
        if not check_force_sub(chat_id):
            ask_force_sub(chat_id)
            return
        ref_try_pay(chat_id)
        send_message(chat_id, f"{PEM['smile']} <b>স্বাগতম {html.escape(str(users[chat_id].get('first_name') or 'User'))} !</b>\n{PEM['ok']} প্রয়োজনীয় সকল ফিচার ব্যবহার করতে নিচের বাটনে ক্লিক করুন।", reply_markup=getMainMenu(chat_id))
        return

    if not check_force_sub(chat_id):
        ask_force_sub(chat_id)
        return

    if admin_dispatch(chat_id, text):
        return

    if is_btn(text, "cancel"):
        if chat_id in user_current_task:
            del user_current_task[chat_id]
        send_message(chat_id, f"{PEM['no']} Cancelled.", reply_markup=getMainMenu(chat_id))
        user_states[chat_id] = "main"
        return

    # Dynamic "How to work" button handler
    if is_btn(text, "howto"):
        task = user_current_task.get(chat_id)
        if not task:
            send_message(chat_id, f"{PEM['no']} Please select a work task first.", reply_markup=getMainMenu(chat_id))
            return
        
        # Decide which guide to send based on current platform
        guide_key = "igGuide" if task["platform"] == "Instagram 2FA" else "fbGuide"
        guide = admin_settings.get(guide_key, {})
        gtype = guide.get("type", "text")
        fileId = guide.get("fileId", "")
        caption = guide.get("caption", "")
        
        # Keep the relevant action menu open
        rm = getIgActionMenu() if task["platform"] == "Instagram 2FA" else getFbActionMenu()
        
        if gtype == "text":
            send_message(chat_id, guide.get("text", "গাইড সেট করা হয়নি।"), reply_markup=rm, auto=False)
        elif gtype == "photo":
            api_call("sendPhoto", {"chat_id": chat_id, "photo": fileId, "caption": caption, "parse_mode": "HTML", "reply_markup": rm})
        elif gtype == "video":
            api_call("sendVideo", {"chat_id": chat_id, "video": fileId, "caption": caption, "parse_mode": "HTML", "reply_markup": rm})
        elif gtype == "audio":
            api_call("sendAudio", {"chat_id": chat_id, "audio": fileId, "caption": caption, "parse_mode": "HTML", "reply_markup": rm})
        elif gtype == "voice":
            api_call("sendVoice", {"chat_id": chat_id, "voice": fileId, "caption": caption, "parse_mode": "HTML", "reply_markup": rm})
        elif gtype == "document":
            api_call("sendDocument", {"chat_id": chat_id, "document": fileId, "caption": caption, "parse_mode": "HTML", "reply_markup": rm})
        return

    # User States
    if state == "admin_awaiting_broadcast":
        success_count = 0
        for uid in list(users.keys()):
            res = api_call("copyMessage", {"chat_id": uid, "from_chat_id": chat_id, "message_id": msg.get("message_id")}) if msg.get("message_id") else {}
            if not res.get("ok"):
                res = send_message(uid, text, parse_mode="HTML", auto=False)
            if res.get("ok"): success_count += 1
            time.sleep(0.04)
        send_message(chat_id, f"{PEM['ok']} Broadcast sent to {success_count} users.", reply_markup=getMainMenu(chat_id))
        user_states[chat_id] = "main"
        return

    elif state.startswith("admin_awaiting_rate_"):
        ptype = state.split("_")[3]
        try:
            new_rate = float(text)
            if new_rate < 0: raise ValueError
            if ptype == "ig": rates["ig_2fa"] = new_rate
            if ptype == "fb": rates["fb_cookies"] = new_rate
            save_db()
            send_message(chat_id, f"{PEM['ok']} Rate updated to ৳{new_rate:.2f}.", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"
        except:
            send_message(chat_id, f"{PEM['no']} Invalid rate. Enter a valid number:")
        return

    elif state.startswith(("admin_awaiting_ch_", "admin_awaiting_sp_")):
        kind = "ch" if state.startswith("admin_awaiting_ch_") else "sp"
        key = KIND[kind][3]
        part = state.split("_", 3)[3]            # name | add | edit:<n> | ren:<n>
        if part == "name" or part.startswith("ren:"):
            nm = html.escape(text.strip())[:40]
            if not nm or text.strip().startswith("/"):
                send_message(chat_id, f"{PEM['no']} Send a button name (e.g. Official Channel):", reply_markup=getCancelMenu())
                return
            if part == "name":
                user_temp_data[chat_id] = {"link_name": nm}
                send_message(chat_id, "Send the public channel username (e.g. @mychannel). The bot must be an admin of that channel:" if kind == "ch"
                             else "Send the support link (https://t.me/yourname or @yourname):", reply_markup=getCancelMenu())
                user_states[chat_id] = f"admin_awaiting_{kind}_add"
                return
            lst = join_channel_items() if kind == "ch" else support_items()
            idx = int(part.split(":")[1])
            if idx < len(lst):
                lst[idx]["name"] = nm
            save_db()
            user_states[chat_id] = "main"
            t, kb = link_detail(kind, idx)
            send_message(chat_id, f"{PEM['ok']} Saved.", reply_markup=getMainMenu(chat_id))
            send_message(chat_id, t, reply_markup=kb)
            return
        if kind == "ch":
            val = norm_channel(text)
            if not val:
                send_message(chat_id, f"{PEM['no']} Invalid channel. Send the public channel username like @mychannel:", reply_markup=getCancelMenu())
                return
            chk = api_call("getChatMember", {"chat_id": val, "user_id": bot_id}) if bot_id else {}
            if not (chk.get("ok") and chk.get("result", {}).get("status") in ("administrator", "creator")):
                send_message(chat_id, f"{PEM['no']} I cannot verify {val}. Add this bot as an ADMIN of the channel and send the username again:", reply_markup=getCancelMenu())
                return
        else:
            val = norm_support(text)
            if not val:
                send_message(chat_id, f"{PEM['no']} Invalid link. Send a link like https://t.me/yourname or @yourname:", reply_markup=getCancelMenu())
                return
        items = join_channel_items() if kind == "ch" else support_items()
        if part == "add":
            if val.lower() in [x["v"].lower() for x in items]:
                send_message(chat_id, f"{PEM['warn']} This one is already added.", reply_markup=getCancelMenu())
                return
            nm = (user_temp_data.pop(chat_id, None) or {}).get("link_name") or f"{'Channel' if kind == 'ch' else 'Support'} {len(items) + 1}"
            items.append({"name": nm, "v": val})
        else:
            idx = int(part.split(":")[1])
            if idx < len(items):
                items[idx]["v"] = val
        admin_settings[key] = items
        save_db()
        user_states[chat_id] = "main"
        t, kb = link_menu(kind)
        send_message(chat_id, f"{PEM['ok']} Saved.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        return

        admin_settings["supportUrl"] = url
        save_db()
        t, kb = link_menu("support")
        send_message(chat_id, f"{PEM['ok']} Support link updated.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        user_states[chat_id] = "main"
        return

    elif state == "admin_awaiting_db":
        if "document" in msg:
            file_id = msg["document"]["file_id"]
            if download_file(file_id, DB_FILE):
                load_db()
                send_message(chat_id, f"{PEM['ok']} Database uploaded and loaded successfully.", reply_markup=getMainMenu(chat_id))
            else:
                send_message(chat_id, f"{PEM['no']} Failed to download the database file.", reply_markup=getMainMenu(chat_id))
        else:
            send_message(chat_id, f"{PEM['no']} Please send a document (database.json).", reply_markup=getMainMenu(chat_id))
        user_states[chat_id] = "main"
        return

    # Shared handler logic for storing guide files/text
    elif state in ["admin_awaiting_nu_fb", "admin_awaiting_nu_ig", "admin_awaiting_ig_guide", "admin_awaiting_fb_guide"]:
        if state == "admin_awaiting_nu_fb": guide_key = "newUserFb"
        elif state == "admin_awaiting_nu_ig": guide_key = "newUserIg"
        elif state == "admin_awaiting_ig_guide": guide_key = "igGuide"
        else: guide_key = "fbGuide"

        if "photo" in msg:
            admin_settings[guide_key] = {"type": "photo", "fileId": msg["photo"][-1]["file_id"], "caption": msg.get("caption", "")}
        elif "video" in msg:
            admin_settings[guide_key] = {"type": "video", "fileId": msg["video"]["file_id"], "caption": msg.get("caption", "")}
        elif "audio" in msg:
            admin_settings[guide_key] = {"type": "audio", "fileId": msg["audio"]["file_id"], "caption": msg.get("caption", "")}
        elif "voice" in msg:
            admin_settings[guide_key] = {"type": "voice", "fileId": msg["voice"]["file_id"], "caption": msg.get("caption", "")}
        elif "document" in msg:
            admin_settings[guide_key] = {"type": "document", "fileId": msg["document"]["file_id"], "caption": msg.get("caption", "")}
        else:
            admin_settings[guide_key] = {"type": "text", "text": text}
        save_db()
        send_message(chat_id, f"{PEM['ok']} The Guide setup is saved successfully.", reply_markup=getMainMenu(chat_id))
        user_states[chat_id] = "main"
        return

    elif state.startswith("admin_awaiting_pw:"):
        which = state.split(":", 1)[1]
        pwd = (text or "").strip()
        if which not in ("ig", "fb", "both") or len(pwd) < 6 or len(pwd) > 40 or re.search(r"[^\x21-\x7E]", pwd):
            send_message(chat_id, f"{PEM['no']} Invalid. Use 6-40 characters, English letters/numbers/symbols, no spaces. Send again:", reply_markup=getCancelMenu())
            return
        pws = admin_settings.setdefault("passwords", {})
        for k in (("ig", "fb") if which == "both" else (which,)):
            pws[k] = pwd
        save_db()
        user_states[chat_id] = "main"
        t, kb = pw_panel()
        send_message(chat_id, f"{PEM['ok']} Password saved.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        return

    elif state == "admin_awaiting_ref_tasks":
        try:
            req = int(bn2en(text))
            if req < 0: raise ValueError
            admin_settings["referralTasksRequired"] = req
            save_db()
            send_message(chat_id, f"{PEM['ok']} Required tasks updated to {req}.", reply_markup=getMainMenu(chat_id))
            user_states[chat_id] = "main"
        except:
            send_message(chat_id, f"{PEM['no']} Invalid number. Enter again:")
        return

    elif state == "admin_awaiting_ref_bonus":
        raw = bn2en(text).strip()
        m_ = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(%?)", raw)
        if not m_ or (m_.group(2) and float(m_.group(1)) > 100):
            send_message(chat_id, f"{PEM['no']} Invalid. Send like 10% or 10:", reply_markup=getCancelMenu())
            return
        v = float(m_.group(1))
        if m_.group(2):
            admin_settings["refPct"] = v
            msg_ = f"Percent commission set to {v:g}%."
        else:
            admin_settings["referralBonusAmount"] = v
            msg_ = f"Fixed bonus set to ৳{v:g}."
        save_db()
        user_states[chat_id] = "main"
        send_message(chat_id, f"{PEM['ok']} {msg_}", reply_markup=getMainMenu(chat_id))
        return

    elif state == "owner_awaiting_add_admin":
        if str(chat_id) == str(ADMIN_ID):
            try:
                new_admin = int(text)
                if "admins" not in admin_settings:
                    admin_settings["admins"] = []
                if new_admin not in admin_settings["admins"]:
                    admin_settings["admins"].append(new_admin)
                    save_db()
                    send_message(chat_id, f"{PEM['ok']} Added {new_admin} as an admin.", reply_markup=getMainMenu(chat_id))
                else:
                    send_message(chat_id, f"{PEM['warn']} {new_admin} is already an admin.", reply_markup=getMainMenu(chat_id))
            except ValueError:
                send_message(chat_id, f"{PEM['no']} Invalid User ID. Enter again:")
                return
        user_states[chat_id] = "main"
        return

    elif state == "owner_awaiting_remove_admin":
        if str(chat_id) == str(ADMIN_ID):
            try:
                rem_admin = int(text)
                if "admins" in admin_settings and rem_admin in admin_settings["admins"]:
                    admin_settings["admins"].remove(rem_admin)
                    save_db()
                    send_message(chat_id, f"{PEM['ok']} Removed {rem_admin} from admins.", reply_markup=getMainMenu(chat_id))
                else:
                    send_message(chat_id, f"{PEM['warn']} {rem_admin} is not an admin.", reply_markup=getMainMenu(chat_id))
            except ValueError:
                send_message(chat_id, f"{PEM['no']} Invalid User ID. Enter again:")
                return
        user_states[chat_id] = "main"
        return

        chk = api_call("getChatMember", {"chat_id": ch, "user_id": bot_id}) if bot_id else {}
        if not (chk.get("ok") and chk.get("result", {}).get("status") in ("administrator", "creator")):
            send_message(chat_id, f"{PEM['no']} I cannot verify {ch}. Add this bot as an ADMIN of the channel and send the username again:", reply_markup=getCancelMenu())
            return
        admin_settings["must_join_channel"] = ch
        save_db()
        t, kb = link_menu("channel")
        send_message(chat_id, f"{PEM['ok']} Must join channel updated.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        user_states[chat_id] = "main"
        return

    elif state.startswith("admin_awaiting_wd_emoji:"):
        k = state.split(":")[1]
        eid = None
        for e in msg.get("entities", []) or []:
            if e.get("type") == "custom_emoji":
                eid = e.get("custom_emoji_id"); break
        t_ = (text or "").strip()
        if eid is None and t_.isdigit() and len(t_) >= 10:
            eid = t_
        if eid is None:
            send_message(chat_id, f"{PEM['no']} Send ONE premium emoji or its numeric ID:", reply_markup=getCancelMenu())
            return
        admin_settings.setdefault("wd", {}).setdefault(k, {})["emoji"] = eid
        save_db()
        user_states[chat_id] = "main"
        t, kb = wd_admin_detail(k)
        send_message(chat_id, f"{PEM['ok']} Updated.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        return

    elif state.startswith("admin_awaiting_wd_"):
        kind, k = state.split(":")[0][len("admin_awaiting_wd_"):], state.split(":")[1]
        if kind == "min":
            try:
                v = float(bn2en(text))
                if v <= 0:
                    raise ValueError
            except ValueError:
                send_message(chat_id, f"{PEM['no']} সঠিক সংখ্যা লিখুন।", reply_markup=getCancelMenu())
                return
            admin_settings.setdefault("wd", {}).setdefault(k, {})["min"] = v
        else:
            val = bn2en(text)
            if not wd_charge_valid(val):
                send_message(chat_id, f"{PEM['no']} সঠিক ফরম্যাটে লিখুন (যেমন 10 অথবা 10%)।", reply_markup=getCancelMenu())
                return
            admin_settings.setdefault("wd", {}).setdefault(k, {})["charge"] = wd_charge_store(val)
        save_db()
        user_states[chat_id] = "main"
        t, kb = wd_admin_detail(k)
        send_message(chat_id, f"{PEM['ok']} Updated.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        return

    elif state == "admin_awaiting_usersearch":
        uid = usr_find(text)
        if uid is None:
            send_message(chat_id, f"{PEM['no']} কোনো ইউজার পাওয়া যায়নি।", reply_markup=getCancelMenu())
            return
        user_states[chat_id] = "main"
        t, kb = usr_info(uid)
        send_message(chat_id, t, reply_markup=kb)
        return

    elif state.startswith("admin_ub_reason:"):
        _, op, uid = state.split(":")
        user_temp_data[chat_id] = {"reason": html.escape(text.strip())}
        user_states[chat_id] = f"admin_ub_amt:{op}:{uid}"
        send_message(chat_id, f"{PEM['money']} ইউজার আইডি {uid} — এখন টাকার পরিমাণ (এমাউন্ট) লিখুন:", reply_markup=getCancelMenu())
        return

    elif state.startswith("admin_ub_amt:"):
        _, op, uid = state.split(":")
        uid = int(uid)
        try:
            amt = float(bn2en(text))
            if amt <= 0:
                raise ValueError
        except ValueError:
            send_message(chat_id, f"{PEM['warn']} সঠিক টাকার পরিমাণ সংখ্যায় লিখুন।", reply_markup=getCancelMenu())
            return
        reason = (user_temp_data.pop(chat_id, None) or {}).get("reason", "")
        user_states[chat_id] = "main"
        if uid not in users:
            send_message(chat_id, f"{PEM['no']} ইউজার খুঁজে পাওয়া যায়নি।", reply_markup=getMainMenu(chat_id))
            return
        if op == "add":
            users[uid]["balance"] += amt
            send_message(chat_id, f"{PEM['ok']} ইউজার আইডি {uid} এর ব্যালেন্সে সফলভাবে ৳{amt:g} যোগ করা হয়েছে!", reply_markup=getMainMenu(chat_id))
            default = f"{PEM['bal']} <b>ব্যালেন্স রিসিভ!</b>\n\nঅ্যাডমিন কর্তৃক আপনার একাউন্টে ৳{amt:g} যোগ করা হয়েছে। আপনার বর্তমান ব্যালেন্স: ৳{users[uid]['balance']:g}"
        else:
            users[uid]["balance"] = max(0.0, users[uid]["balance"] - amt)
            send_message(chat_id, f"{PEM['ok']} ইউজার আইডি {uid} এর ব্যালেন্স থেকে সফলভাবে ৳{amt:g} কেটে নেওয়া হয়েছে!", reply_markup=getMainMenu(chat_id))
            default = f"{PEM['warn']} <b>ব্যালেন্স কর্তন!</b>\n\nঅ্যাডমিন কর্তৃক আপনার একাউন্ট থেকে ৳{amt:g} কেটে নেওয়া হয়েছে। আপনার বর্তমান ব্যালেন্স: ৳{users[uid]['balance']:g}"
        save_db()
        send_message(uid, reason or default)
        return

    elif state.startswith("admin_awaiting_cp:"):
        act, p = state.split(":")[1], state.split(":")[2]
        rows = None
        if "document" in msg:
            data = get_file_bytes(msg["document"]["file_id"])
            if data is None:
                send_message(chat_id, f"{PEM['no']} Could not download the file. Send it again.", reply_markup=getCancelMenu())
                return
            try:
                rows = sheet_rows(data, msg["document"].get("file_name", ""))
            except Exception:
                send_message(chat_id, f"{PEM['no']} Could not read the file. Send .xlsx, .csv or .txt.", reply_markup=getCancelMenu())
                return
        elif text:
            rows = [[ln.strip()] for ln in text.splitlines() if ln.strip()]
        if not rows:
            send_message(chat_id, f"{PEM['no']} No IDs found. Send the file (.xlsx / .csv / .txt) or type the IDs:", reply_markup=getCancelMenu())
            return
        run_review(chat_id, p, act, rows)
        return

    elif state.startswith("admin_awaiting_cz_name:"):
        k = state.split(":", 1)[1]
        name = text.strip()
        if not name or len(name) > 32 or name.startswith("/"):
            send_message(chat_id, f"{PEM['no']} Name must be 1-32 characters and not start with /. Try again:", reply_markup=getCancelMenu())
            return
        if cz_name_taken(k, name):
            send_message(chat_id, f"{PEM['no']} Another button already uses this name. Try another:", reply_markup=getCancelMenu())
            return
        cz_save(k, text=name)
        user_states[chat_id] = "main"
        t, kb = cz_detail(k)
        send_message(chat_id, f"{PEM['ok']} Updated.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        return

    elif state.startswith("admin_awaiting_cz_emoji:"):
        k = state.split(":", 1)[1]
        eid, plain = None, None
        for e in msg.get("entities", []) or []:
            if e.get("type") == "custom_emoji":
                eid = e.get("custom_emoji_id"); break
        t_ = text.strip()
        if eid is None and t_.isdigit() and len(t_) >= 10:
            eid = t_
        if eid is None and t_.lower() in ("none", "remove"):
            eid, plain = "", ""
        if eid is None and t_ and len(t_) <= 8 and not re.search(r"[A-Za-z0-9\u0980-\u09FF]", t_):
            plain = t_
        if eid is None and plain is None:
            send_message(chat_id, f"{PEM['no']} Send ONE premium emoji, a normal emoji, or a premium emoji ID (numbers). Send 'none' to remove:", reply_markup=getCancelMenu())
            return
        if eid:
            cz_save(k, emoji=eid, plain="")
        else:
            cz_save(k, emoji="", plain=plain or "")
        user_states[chat_id] = "main"
        t, kb = cz_detail(k)
        send_message(chat_id, f"{PEM['ok']} Updated.", reply_markup=getMainMenu(chat_id))
        send_message(chat_id, t, reply_markup=kb)
        return

    elif state.startswith("wd_"):
        if wd_state(chat_id, state, text):
            return

    elif state == "awaiting_ig_2fa":
        task = user_current_task.get(chat_id)
        if not task or task.get("k") != "ig":
            user_states[chat_id] = "main"
            send_message(chat_id, f"{PEM['no']} আপনার এই টাস্কটির সেশন শেষ হয়ে গেছে। দয়া করে নতুন করে কাজ শুরু করুন।", reply_markup=getMainMenu(chat_id))
            return
        if not valid_2fa(text):
            send_message(chat_id, f"{PEM['no']} 2FA Key সঠিক নয়! সঠিক 2FA Key দিন।", reply_markup=getCancelMenu())
            return
        key = text.replace(" ", "").strip().upper()
        live, nxt = totp_codes(key)
        if not live:
            send_message(chat_id, f"{PEM['no']} ২এফএ কী ভুল। পুনরায় দিন:", reply_markup=getCancelMenu())
            return
        if any(x.get("key") == key and x.get("status") == "pending" for x in submissions):
            send_message(chat_id, f"{PEM['no']} এই 2FA Key টি ইতিমধ্যে পেন্ডিং অবস্থায় আছে। নতুন একটি Key দিন:", reply_markup=getCancelMenu())
            return
        task["key"] = key
        send_message(chat_id,
            f"{PEM['key']} <b>আপনার ২এফএ কী সফলভাবে যাচাই করা হয়েছে।</b>\n\n"
            f"{PEM['ig']} <b>অ্যাকাউন্ট খোলা শেষ হলে নিচের কোডগুলো ইনস্টাগ্রামে ট্রাই করুন:</b>\n\n"
            f"{PEM['key']} <b>কোড ১ (বর্তমান):</b> <code>{live}</code>\n"
            f"{PEM['key']} <b>কোড ২ (পরবর্তী ৩০ সেকেন্ড):</b> <code>{nxt}</code>\n\n"
            f"{done_em()} কাজটি জমা দিতে নিচে <b>{html.escape(btn_label('done'))}</b> বাটনে ক্লিক করুন।", reply_markup=getDoneMenu())
        user_states[chat_id] = "awaiting_confirm"
        return

    elif state == "awaiting_fb_uid":
        task = user_current_task.get(chat_id)
        if not task or task.get("k") != "fb":
            user_states[chat_id] = "main"
            send_message(chat_id, f"{PEM['no']} আপনার এই টাস্কটির সেশন শেষ হয়ে গেছে। দয়া করে নতুন করে কাজ শুরু করুন।", reply_markup=getMainMenu(chat_id))
            return
        uid = bn2en(text)
        if not uid.isdigit() or not (9 <= len(uid) <= 16):
            send_message(chat_id, f"{PEM['no']} ফেসবুক UID সঠিক নয়! সঠিক UID দিন।", reply_markup=getCancelMenu())
            return
        if any(x.get("uid") == uid for x in submissions):
            send_message(chat_id, f"{PEM['no']} এই UID দিয়ে ইতিমধ্যে একটি টাস্ক জমা দেওয়া হয়েছে!", reply_markup=getCancelMenu())
            return
        task["uid"] = uid
        send_message(chat_id, f"{PEM['cookie']} আপনার ফেসবুক অ্যাকাউন্টের <b>Cookies</b> টি এখানে পেস্ট করে পাঠান:", reply_markup=getCancelMenu())
        user_states[chat_id] = "awaiting_fb_cookies"
        return

    elif state == "awaiting_fb_cookies":
        task = user_current_task.get(chat_id)
        if not task or "uid" not in task:
            user_states[chat_id] = "main"
            send_message(chat_id, f"{PEM['no']} আপনার এই টাস্কটির সেশন শেষ হয়ে গেছে। দয়া করে নতুন করে কাজ শুরু করুন।", reply_markup=getMainMenu(chat_id))
            return
        cookies = validate_fb_cookies(text, task["uid"])
        if cookies is False:
            send_message(chat_id, f"{PEM['no']} ফেসবুক কুকিজ সঠিক নয়! সঠিক কুকিজ দিন।", reply_markup=getCancelMenu())
            return
        task["cookies"] = cookies
        send_message(chat_id, f"{PEM['fb']} ফেসবুক কুকিজ ডাটা record করা হয়েছে।\n\n{done_em()} কাজটি ফাইনাল সাবমিট করতে নিচের <b>{html.escape(btn_label('done'))}</b> বাটনে চাপুন।", reply_markup=getDoneMenu())
        user_states[chat_id] = "awaiting_confirm"
        return

    elif state == "awaiting_confirm":
        if is_btn(text, "done"):
            submit_task(chat_id, username)
        else:
            em = PEM["fb"] if user_current_task.get(chat_id, {}).get("k") == "fb" else PEM["ig"]
            send_message(chat_id, f"{em} Please click the <b>{html.escape(btn_label('done'))}</b> button below to finish.", reply_markup=getDoneMenu())
        return

    # Regular Menu Matches
    for _k in TOGGLE_KEYS:
        if _k == "work_inline":
            continue
        if not btn_on(_k) and (is_btn(text, _k) or (_k in LEGACY_TASK and is_task(text, _k))):
            send_message(chat_id, f"{PEM['warn']} Please select an option from the menu.", reply_markup=getMainMenu(chat_id))
            return
    if is_btn(text, "work") or text in ("Instagram Work", "Facebook Work"):
        send_message(chat_id, f"{PEM['view']} <b>Select a task:</b>", reply_markup=getWorkMenu())
    elif is_btn(text, "balance"):
        user = users[chat_id]
        pending = len([s for s in submissions if s["userId"] == chat_id and s["status"] == "pending"])
        approved = len([s for s in submissions if s["userId"] == chat_id and s["status"] == "approved"])
        cnt = lambda st: len([x for x in submissions if x["userId"] == chat_id and x["status"] == st])
        refs = len([x for x in users.values() if x.get("referredBy") == chat_id])
        wd_total = sum(w["amount"] for w in withdrawals if w["userId"] == chat_id and w["status"] == "approved")
        L = "━━━━━━━━━━━━━━━━━━━━"
        E = lambda i, ch: f'<tg-emoji emoji-id="{i}">{ch}</tg-emoji>'
        txt = (f"{PEM['bal']} <b>Your Balance</b>\n{L}\n"
               f"{E('6307589808424228455', '👤')} User ID: <code>{chat_id}</code>\n"
               f"{E('6307777408300753473', '👤')} Name: {html.escape(str(user.get('first_name') or 'N/A'))}\n"
               f"{PEM['bal']} Balance: <b>{user['balance']:.2f}</b> BDT\n"
               f"{PEM['earn']} Total Earned: {user['totalEarned']:.2f} BDT\n"
               f"{PEM['wd']} Total Withdraw: {wd_total:.2f} BDT\n"
               f"{PEM['ok']} Approved Tasks: {cnt('approved')}\n"
               f"{PEM['no']} Rejected Tasks: {cnt('rejected')}\n"
               f"{PEM['wait']} In Review: {cnt('pending')}\n"
               f"{PEM['jd']} Join Date: {join_date(user)}\n{L}")
        wb = B("work_inline")
        wb["callback_data"] = "bal_work"
        send_message(chat_id, txt, reply_markup={"inline_keyboard": [[wb]]} if btn_on("work_inline") else None)
    elif is_btn(text, "withdraw"):
        wd_show_menu(chat_id)
    elif wd_method_from_text(text):
        wd_select(chat_id, wd_method_from_text(text))
    elif is_btn(text, "referrals"):
        total_ref = len([u for u in users.values() if u.get("referredBy") == chat_id])
        link = f"https://t.me/{bot_username}?start={chat_id}"
        bon, rules = [], []
        if admin_settings.get("refFixOn", True):
            bon.append(f"{admin_settings.get('referralBonusAmount', 10.0):g}৳")
            rules.append(f"আপনার রেফার করা ইউজার {'বট স্টার্ট করলেই' if admin_settings.get('referralTasksRequired', 5) == 0 else str(admin_settings.get('referralTasksRequired', 5)) + 'টি কাজ সম্পন্ন করলে'} আপনি {admin_settings.get('referralBonusAmount', 10.0):g}৳ বোনাস পাবেন।")
        if admin_settings.get("refPctOn"):
            bon.append(f"{admin_settings.get('refPct', 10):g}%")
            rules.append(f"রেফার করা ইউজারের প্রতিটি অ্যাপ্রুভ হওয়া কাজ থেকে আপনি {admin_settings.get('refPct', 10):g}% কমিশন পাবেন।")
        if not rules:
            bon, rules = ["0৳"], ["বর্তমানে রেফার বোনাস বন্ধ আছে।"]
        line = "──────────────────"
        earn = []
        if admin_settings.get("refFixOn", True):
            earn.append(f"প্রতি রেফারে {admin_settings.get('referralBonusAmount', 10.0):g}৳")
        if admin_settings.get("refPctOn"):
            earn.append(f"রেফার করা ইউজারের প্রতিটি অ্যাপ্রুভ কাজে {admin_settings.get('refPct', 10):g}%")
        msg = (f"{PEM['ref']} <b>Refer</b>\n{line}\n"
               f"{PEM['ref']} Total Refer: <b>{total_ref}</b>\n"
               f"{PEM['ref']} Refer Bonus: <b>{' + '.join(bon)}</b>\n"
               f"{PEM['ref']} Refer Income: <b>{users[chat_id].get('refEarned', 0):g}৳</b>\n\n"
               f"{PEM['rocket2']} আপনার রেফার লিংক:\n{link}\n{line}\n"
               f"{PEM['party']} আপনার রেফার লিংক শেয়ার করুন এবং ইনকাম বাড়ান " + (" এবং ".join(earn) if earn else "(বর্তমানে রেফার বোনাস বন্ধ আছে)") + "।")
        share = "https://t.me/share/url?url=" + urllib.parse.quote(link, safe="") + "&text=" + urllib.parse.quote("এই বটে কাজ করে ইনকাম করুন!", safe="")
        rkb = {"inline_keyboard": [[
            {"text": "Share", "url": share, "icon_custom_emoji_id": "5420396762189831222", "style": "success"},
            {"text": "Copy", "copy_text": {"text": link}, "icon_custom_emoji_id": "6111410240807245099", "style": "primary"}]]}
        send_message(chat_id, msg, reply_markup=rkb)
    elif is_btn(text, "support"):
        rows = []
        for x in support_items():
            sb = B("support")
            sb["text"] = x["name"]
            sb["style"] = "success"
            sb["url"] = x["v"]
            rows.append([sb])
        if not rows:
            sb = B("support")
            sb["style"] = "success"
            sb["callback_data"] = "sup_unset"
            rows.append([sb])
        send_message(chat_id, f"{PEM['msg']} Contact our support team:", reply_markup={"inline_keyboard": rows})
    elif is_btn(text, "admin_panel"):
        if is_admin(chat_id):
            ADMIN_MODE[chat_id] = "home"
            send_message(chat_id, f"{PEM['admin']} <b>Admin Panel</b>", reply_markup=getAdminReplyMenu(chat_id))
    elif is_btn(text, "newuser"):
        rows = []
        if admin_settings.get("newUserFb"):
            rows.append([ib("Facebook Cookies Video", "nu:fb", em_premium("fb"), "primary")])
        if admin_settings.get("newUserIg"):
            rows.append([ib("Instagram 2FA Video", "nu:ig", em_premium("ig"), "primary")])
        if rows:
            send_message(chat_id, f"{PEM['view']} <b>Select a tutorial video:</b>", reply_markup={"inline_keyboard": rows})
        else:
            send_message(chat_id, f"{PEM['warn']} Tutorial videos are not set yet.", reply_markup=getMainMenu(chat_id))
    elif is_task(text, "ig_task"):
        start_task(chat_id, "ig")
    elif is_btn(text, "set2fa"):
        if user_current_task.get(chat_id, {}).get("k") != "ig":
            send_message(chat_id, f"{PEM['warn']} Please select a task first.", reply_markup=getWorkMenu())
        else:
            send_message(chat_id, f"{PEM['key']} এখন আপনার তৈরি করা অ্যাকাউন্টের সঠিক <b>2FA Key</b> টি এখানে লিখে দিন:", reply_markup=getCancelMenu())
            user_states[chat_id] = "awaiting_ig_2fa"
    elif is_task(text, "fb_task"):
        start_task(chat_id, "fb")
    elif is_btn(text, "send_uid"):
        if user_current_task.get(chat_id, {}).get("k") != "fb":
            send_message(chat_id, f"{PEM['warn']} Please select a task first.", reply_markup=getWorkMenu())
        else:
            send_message(chat_id, f"{PEM['user']} আপনার ফেসবুক অ্যাকাউন্টের <b>UID (ইউজার আইডি)</b> টি লিখে পাঠান:", reply_markup=getCancelMenu())
            user_states[chat_id] = "awaiting_fb_uid"
    elif is_btn(text, "back"):
        send_message(chat_id, "Main menu", reply_markup=getMainMenu(chat_id))
    else:
        if state == "main" and not text.startswith("/"):
            task = user_current_task.get(chat_id)
            if task:
                is_fb = task.get("k") == "fb"
                t = bn2en(text)
                if is_fb and t.isdigit() and 9 <= len(t) <= 16:
                    user_states[chat_id] = "awaiting_fb_uid"       # user typed the UID without pressing the button
                    return handle_message(msg)
                if (not is_fb) and valid_2fa(t):
                    user_states[chat_id] = "awaiting_ig_2fa"       # user typed the 2FA key without pressing the button
                    return handle_message(msg)
                if is_fb:
                    send_message(chat_id, f"{PEM['fb']} Press <b>{html.escape(btn_label('send_uid'))}</b> or send your UID.", reply_markup=getFbActionMenu())
                else:
                    send_message(chat_id, f"{PEM['ig']} Press <b>{html.escape(btn_label('set2fa'))}</b> or send your 2FA key.", reply_markup=getIgActionMenu())
            else:
                send_message(chat_id, "Please select an option from the menu.", reply_markup=getMainMenu(chat_id))

def _handle_callback(call):
    chat_id = call.get("message", {}).get("chat", {}).get("id")
    msg_id = call.get("message", {}).get("message_id")
    data = call.get("data", "")
    
    if not chat_id:
        return

    if is_banned(chat_id):
        answer_callback(call["id"], "You are banned from this bot.", show_alert=True)
        return

    if data == "bal_work":
        send_message(chat_id, f"{PEM['view']} <b>Select a task:</b>", reply_markup=getWorkMenu())
        answer_callback(call["id"])
        return

    if data == "check_sub":
        if check_force_sub(chat_id):
            delete_message(chat_id, msg_id)
            send_message(chat_id, f"{PEM['ok']} Thank you for joining!", reply_markup=getMainMenu(chat_id))
            ref_try_pay(chat_id)
            answer_callback(call["id"], "Verified!")
        else:
            answer_callback(call["id"], "You haven't joined yet!", show_alert=True)
        return

    if data == "sup_unset":
        answer_callback(call["id"], "Support link is not set yet.", show_alert=True)
        return

    if data in ("nu:fb", "nu:ig"):
        guide = admin_settings.get("newUserFb" if data == "nu:fb" else "newUserIg")
        if guide:
            send_guide(chat_id, guide)
            answer_callback(call["id"])
        else:
            answer_callback(call["id"], "Video is not set yet.", show_alert=True)
        return

    if not is_admin(chat_id):
        answer_callback(call["id"], "Not authorized.", show_alert=True)
        return

    if data == "admin_usersearch":
        send_message(chat_id, "Send the user's Telegram ID or @username:", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_usersearch"
        answer_callback(call["id"])
    elif re.fullmatch(r"ub_(add|sub|ban):\d+", data):
        op, uid = data[3:6], int(data.split(":")[1])
        if uid not in users:
            answer_callback(call["id"], "User not found", show_alert=True)
        elif op == "ban":
            if is_admin(uid):
                answer_callback(call["id"], "Cannot ban an admin", show_alert=True)
                return
            users[uid]["banned"] = not users[uid].get("banned")
            save_db()
            now = users[uid]["banned"]
            send_message(uid, f"{PEM['ban']} You have been banned from using this bot." if now else f"{PEM['ok']} You have been unbanned. You can use the bot again.")
            t, kb = usr_info(uid)
            edit_message(chat_id, msg_id, t, reply_markup=kb)
            answer_callback(call["id"], "User banned" if now else "User unbanned")
        else:
            eg = "আপনার একাউন্টে 20 টাকা বোনাস দেওয়া হয়েছে।" if op == "add" else "আপনার একাউন্ট থেকে 10 টাকা কাটা হয়েছে।"
            send_message(chat_id, f"{PEM['msg']} আগে কারণ লিখুন। এই লেখাটিই ইউজার দেখবে।\nযেমন: {eg}", reply_markup=getCancelMenu())
            user_states[chat_id] = f"admin_ub_reason:{op}:{uid}"
            answer_callback(call["id"])
    elif data == "admin_users":
        now = time.time()
        tz = timezone(timedelta(hours=6))
        today = datetime.now(tz).date()
        is_today = lambda ts: bool(ts) and datetime.fromtimestamp(ts, tz).date() == today
        P = lambda x: x.get("platform")
        FBp, IGp = "FB Cookies", "Instagram 2FA"
        subs_today = [x for x in submissions if is_today(x.get("submittedAt"))]
        cnt = lambda st, p=None: len([x for x in submissions if x["status"] == st and (p is None or P(x) == p)])
        wdsum = lambda st: sum(w["amount"] for w in withdrawals if w["status"] == st)
        banned_n = len([u for u in users if is_banned(u)])
        t = (f"{PEM['ctl']} <b>Bot Status</b>\n━━━━━━━━━━━━━━━━\n"
             f"{PEM['group']} Total Users: <b>{len(users)}</b>\n"
             f"{PEM['add']} Joined Today: <b>{len([u for u in users.values() if is_today(u.get('joinedAt'))])}</b>\n"
             f"{PEM['ban']} Total Banned: <b>{banned_n}</b>\n"
             f"{PEM['ok']} Total Unbanned: <b>{len(users) - banned_n}</b>\n"
             f"{PEM['gift']} Referred Users: <b>{len([u for u in users.values() if u.get('referredBy')])}</b>\n\n"
             f"{PEM['work'] if 'work' in _PEM_BASE else PEM['target']} Total Work Submitted: <b>{len(submissions)}</b>\n"
             f"{PEM['target']} Today Work Submitted: <b>{len(subs_today)}</b>\n"
             f"{PEM['fb']} Today Facebook: <b>{len([x for x in subs_today if P(x) == FBp])}</b>\n"
             f"{PEM['ig']} Today Instagram: <b>{len([x for x in subs_today if P(x) == IGp])}</b>\n"
             f"{PEM['fb']} Total Facebook: <b>{len([x for x in submissions if P(x) == FBp])}</b>\n"
             f"{PEM['ig']} Total Instagram: <b>{len([x for x in submissions if P(x) == IGp])}</b>\n"
             f"{PEM['ok']} Approved: <b>{cnt('approved')}</b>\n"
             f"{PEM['no']} Rejected: <b>{cnt('rejected')}</b>\n"
             f"{PEM['wait']} Pending: <b>{cnt('pending')}</b>  (FB {cnt('pending', FBp)} / IG {cnt('pending', IGp)})\n\n"
             f"{PEM['bal']} Total User Balance: <b>{sum(u.get('balance', 0) for u in users.values()):.2f}</b> BDT\n"
             f"{PEM['earn']} Total Earned: <b>{sum(u.get('totalEarned', 0) for u in users.values()):.2f}</b> BDT\n"
             f"{PEM['gift']} Referral Bonus Paid: <b>{sum(u.get('refEarned', 0) for u in users.values()):.2f}</b> BDT\n"
             f"{PEM['wd']} Total Withdrawn: <b>{wdsum('approved'):.2f}</b> BDT\n"
             f"{PEM['wait']} Pending Withdraw: <b>{len([w for w in withdrawals if w['status'] == 'pending'])}</b> ({wdsum('pending'):.2f} BDT)\n"
             f"{PEM['no']} Rejected Withdraw: <b>{len([w for w in withdrawals if w['status'] == 'rejected'])}</b>")
        send_message(chat_id, t)
        answer_callback(call["id"])
    elif data == "admin_broadcast":
        send_message(chat_id, f"{PEM['msg']} Enter the message you want to broadcast:")
        user_states[chat_id] = "admin_awaiting_broadcast"
        answer_callback(call["id"])
    elif data == "admin_cp":
        edit_message(chat_id, msg_id, f"{PEM['ctl']} <b>Control Panel</b>\nSelect a task:", reply_markup=cp_home_kb())
        answer_callback(call["id"])
    elif data.startswith("cp:"):
        p = data.split(":")[1]
        edit_message(chat_id, msg_id, f"{PEM['ctl']} <b>{CP[p][0]} Control Panel</b>\nPending: <b>{len(pending_subs(p))}</b>", reply_markup=cp_kb(p))
        answer_callback(call["id"])
    elif data.startswith("cp_dl:"):
        p = data.split(":")[1]
        subs = [x for x in pending_subs(p) if not x.get("sheetSent")]
        if not subs:
            answer_callback(call["id"], "No new pending submissions.", show_alert=True)
            return
        fdata, fname = build_pending_sheet(p, subs)
        send_document_bytes(chat_id, fdata, fname, f"{CP[p][0]} pending sheet — {len(subs)}")
        for x in subs:
            x["sheetSent"] = True
        save_db()
        answer_callback(call["id"], "Downloaded!")
    elif data.startswith(("cp_ap:", "cp_rj:")):
        p = data.split(":")[1]
        act = "accept" if data.startswith("cp_ap") else "reject"
        user_states[chat_id] = f"admin_awaiting_cp:{act}:{p}"
        send_message(chat_id, f"{PEM['view']} Send the <b>{'APPROVE' if act == 'accept' else 'REJECT'}</b> file for {CP[p][0]} (.xlsx / .csv / .txt), or type the IDs one per line:", reply_markup=getCancelMenu())
        answer_callback(call["id"])
    elif data == "admin_set_rates":
        kb = [
            [{"text": f"Instagram 2FA (Current: ৳{rates['ig_2fa']:.2f})", "callback_data": "rate_ig", "icon_custom_emoji_id": "5420155432272438703", "style": "primary"}],
            [{"text": f"Facebook Cookies (Current: ৳{rates['fb_cookies']:.2f})", "callback_data": "rate_fb", "icon_custom_emoji_id": "5420155432272438703", "style": "primary"}]
        ]
        send_message(chat_id, "Select task to change rate:", reply_markup={"inline_keyboard": kb})
        answer_callback(call["id"])
    elif data == "rate_ig":
        send_message(chat_id, "Enter new rate for Instagram 2FA:")
        user_states[chat_id] = "admin_awaiting_rate_ig"
        answer_callback(call["id"])
    elif data == "rate_fb":
        send_message(chat_id, "Enter new rate for Facebook Cookies:")
        user_states[chat_id] = "admin_awaiting_rate_fb"
        answer_callback(call["id"])
    elif data in ("admin_support", "admin_channel"):
        t, kb = link_menu("sp" if data == "admin_support" else "ch")
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"])
    elif data in ("ch_add", "sp_add"):
        kind = data[:2]
        send_message(chat_id, f"{PEM['pin']} Send the <b>button name</b> (e.g. Official Channel):" if kind == "ch"
                     else f"{PEM['pin']} Send the <b>button name</b> (e.g. Official Support):", reply_markup=getCancelMenu())
        user_states[chat_id] = f"admin_awaiting_{kind}_name"
        answer_callback(call["id"])
    elif re.fullmatch(r"(ch|sp)_[iedn]:\d+", data):
        kind, op, idx = data[:2], data[3], int(data.split(":")[1])
        key = KIND[kind][3]
        if op == "i":
            t, kb = link_detail(kind, idx)
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        elif op == "e":
            send_message(chat_id, "Send the new link:", reply_markup=getCancelMenu())
            user_states[chat_id] = f"admin_awaiting_{kind}_edit:{idx}"
        elif op == "n":
            send_message(chat_id, "Send the new button name:", reply_markup=getCancelMenu())
            user_states[chat_id] = f"admin_awaiting_{kind}_ren:{idx}"
        else:
            items = join_channel_items() if kind == "ch" else support_items()
            if idx < len(items):
                items.pop(idx)
                admin_settings[key] = items
                save_db()
            t, kb = link_menu(kind)
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], "Deleted." if op == "d" else "")
    elif data == "admin_customize":
        edit_message(chat_id, msg_id, f"{PEM['gear']} <b>Customize buttons</b>\nSelect a button:", reply_markup=cz_list_kb())
        answer_callback(call["id"])
    elif data.startswith("czt:") and data[4:] in BTN_DEF:
        k = data[4:]
        if k not in TOGGLE_KEYS:
            answer_callback(call["id"], "This button is required and cannot be turned off.", show_alert=True)
            return
        if btn_on(k) and k in MAIN_KEYS and len([x for x in MAIN_KEYS if btn_on(x)]) <= 1:
            answer_callback(call["id"], "At least one main menu button must stay ON.", show_alert=True)
            return
        cz_save(k, on=not btn_on(k))
        t, kb = cz_detail(k)
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"], "Done.")
    elif data[:4] in ("czs:", "czn:", "cze:", "czc:", "czr:", "czk:") and (data[4:].split(":")[0] in BTN_DEF or data[4:].split(":")[0] in EM_DEF):
        op, rest = data[:3], data[4:]
        k = rest.split(":")[0]
        if op == "czs":
            t, kb = cz_detail(k)
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        elif op == "czn":
            user_states[chat_id] = f"admin_awaiting_cz_name:{k}"
            send_message(chat_id, f"Send the new name for <b>{html.escape(btn_label(k))}</b>:", reply_markup=getCancelMenu())
        elif op == "cze":
            user_states[chat_id] = f"admin_awaiting_cz_emoji:{k}"
            send_message(chat_id, "Send ONE premium emoji, a normal emoji, or a premium emoji ID (numbers). Send 'none' to remove:", reply_markup=getCancelMenu())
        elif op == "czc":
            rows = [[ib(STYLE_NAMES[st], f"czk:{k}:{st}", None, st if st != "default" else "primary")] for st in ("primary", "success", "danger", "default")]
            rows.append([ib("Back", f"czs:{k}", "6109360506319935223", "danger")])
            edit_message(chat_id, msg_id, "Select a color:", reply_markup={"inline_keyboard": rows})
        elif op == "czr":
            (admin_settings.setdefault("buttons", {})).pop(k, None)
            save_db()
            t, kb = cz_detail(k)
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        elif op == "czk":
            st = rest.split(":")[1]
            if st in STYLE_NAMES:
                cz_save(k, style=st)
            t, kb = cz_detail(k)
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"])
    elif data in ("admin_ref_settings", "rf_tf", "rf_tp"):
        if data == "rf_tf":
            admin_settings["refFixOn"] = not admin_settings.get("refFixOn", True)
            save_db()
        elif data == "rf_tp":
            admin_settings["refPctOn"] = not admin_settings.get("refPctOn", False)
            save_db()
        fx, pc = admin_settings.get("refFixOn", True), admin_settings.get("refPctOn", False)
        kb = [
            [ib(f"Fixed ৳{admin_settings.get('referralBonusAmount', 10.0):g}: {'ON' if fx else 'OFF'}", "rf_tf", "6336942465328616971" if fx else "6120639807698767375", "success" if fx else "danger")],
            [ib(f"Percent {admin_settings.get('refPct', 10):g}%: {'ON' if pc else 'OFF'}", "rf_tp", "6336942465328616971" if pc else "6120639807698767375", "success" if pc else "danger")],
            [ib("Set Commission", "ref_set_bonus", "6111799373434197692")],
            [ib(f"Tasks Required ({admin_settings.get('referralTasksRequired', 5)})", "ref_set_tasks", "6109432142079466939")],
            [ib("Back", "admin_back", "6109360506319935223", "danger")]]
        t = (f"{PEM['gear']} <b>Referral Settings</b>\n\n"
             f"Fixed: <b>৳{admin_settings.get('referralBonusAmount', 10.0):g}</b> once, {'as soon as the referral starts the bot' if admin_settings.get('referralTasksRequired', 5) == 0 else 'after the referral completes ' + str(admin_settings.get('referralTasksRequired', 5)) + ' tasks'} — <b>{'ON' if fx else 'OFF'}</b>\n"
             f"Percent: <b>{admin_settings.get('refPct', 10):g}%</b> of every approved task reward — <b>{'ON' if pc else 'OFF'}</b>\n\n"
             "Both can be ON, OFF, or only one ON.")
        if data == "admin_ref_settings":
            send_message(chat_id, t, reply_markup={"inline_keyboard": kb})
        else:
            edit_message(chat_id, msg_id, t, reply_markup={"inline_keyboard": kb})
        answer_callback(call["id"])
    elif data == "ref_set_tasks":
        send_message(chat_id, "Enter how many tasks the referred user must complete for the fixed bonus.\n<code>0</code> = bonus is paid as soon as the user starts the bot (after joining the required channels).\n<code>1</code>, <code>2</code>... = after that many approved tasks:", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_ref_tasks"
        answer_callback(call["id"])
    elif data == "ref_set_bonus":
        send_message(chat_id, f"{PEM['pin']} Send the commission:\n<code>10%</code> → percent of each approved task\n<code>10</code> → fixed ৳10 bonus", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_ref_bonus"
        answer_callback(call["id"])
    elif data == "admin_back":
        delete_message(chat_id, msg_id)
        answer_callback(call["id"])
    elif data == "admin_password":
        t, kb = pw_panel()
        send_message(chat_id, t, reply_markup=kb)
        answer_callback(call["id"])
    elif re.fullmatch(r"pw_set:(ig|fb|both)", data):
        which = data.split(":")[1]
        name = {"ig": "Instagram", "fb": "Facebook", "both": "Instagram and Facebook"}[which]
        send_message(chat_id, f"{PEM['key']} Send the new password for <b>{name}</b>:", reply_markup=getCancelMenu())
        user_states[chat_id] = f"admin_awaiting_pw:{which}"
        answer_callback(call["id"])
    elif data == "pw_reset":
        admin_settings["passwords"] = {}
        save_db()
        t, kb = pw_panel()
        if msg_id:
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        else:
            send_message(chat_id, t, reply_markup=kb)
        answer_callback(call["id"], "Reset to default")
    
    # NEW admin panel button handlers for FB and IG guides
    elif data == "admin_set_ig_guide":
        send_message(chat_id, "Send the message (text, photo, video, audio, voice, document) for the 'Instagram Work Video' (shown when the user opens the Instagram task):")
        user_states[chat_id] = "admin_awaiting_ig_guide"
        answer_callback(call["id"])
    elif data == "admin_set_fb_guide":
        send_message(chat_id, "Send the message (text, photo, video, audio, voice, document) for the 'Facebook Work Video' (shown when the user opens the Facebook task):")
        user_states[chat_id] = "admin_awaiting_fb_guide"
        answer_callback(call["id"])
        
    elif data in ("admin_set_nu_fb", "admin_set_nu_ig"):
        fb = data.endswith("fb")
        send_message(chat_id, f"Send the video (or photo / text / document) for the 'New User - {'Facebook' if fb else 'Instagram'}' tutorial:", reply_markup=getCancelMenu())
        user_states[chat_id] = "admin_awaiting_nu_fb" if fb else "admin_awaiting_nu_ig"
        answer_callback(call["id"])
    elif data == "admin_withdraw_methods":
        t, kb = wd_admin_list()
        edit_message(chat_id, msg_id, t, reply_markup=kb)
        answer_callback(call["id"])
    elif re.fullmatch(r"wm[tmci]?:\w+", data) and data.split(":")[1] in WD_M:
        op, k = data.split(":")[0], data.split(":")[1]
        if op == "wmt":
            admin_settings.setdefault("wd", {}).setdefault(k, {})["on"] = not wd_on(k)
            save_db()
        if op in ("wm", "wmt"):
            t, kb = wd_admin_detail(k)
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        elif op == "wmi":
            send_message(chat_id, f"{PEM['pin']} Send ONE premium emoji (or its numeric ID) for <b>{WD_M[k][1]}</b>:", reply_markup=getCancelMenu())
            user_states[chat_id] = f"admin_awaiting_wd_emoji:{k}"
        elif op == "wmm":
            send_message(chat_id, f"{WD_M[k][1]}: সর্বনিম্ন কত টাকা উত্তোলন করা যাবে লিখুন:", reply_markup=getCancelMenu())
            user_states[chat_id] = f"admin_awaiting_wd_min:{k}"
        else:
            send_message(chat_id, f"{PEM['pin']} <b>ফরম্যাট:</b>\n<code>10%</code> লিখলে ইউজার যত টাকা উইথড্র করবে তার ১০% কাটা হবে।\n<code>10</code> লিখলে যত টাকাই উইথড্র করুক ১০ টাকা কাটা হবে।")
            send_message(chat_id, f"{WD_M[k][1]}: চার্জ লিখুন:", reply_markup=getCancelMenu())
            user_states[chat_id] = f"admin_awaiting_wd_charge:{k}"
        answer_callback(call["id"])
    elif data == "admin_pending_wd":
        t, kb = wd_pending_list()
        if msg_id and call.get("id"):
            edit_message(chat_id, msg_id, t, reply_markup=kb)
        else:
            send_message(chat_id, t, reply_markup=kb)
        answer_callback(call["id"])
    elif re.fullmatch(r"wv:\w+", data):
        w = next((x for x in withdrawals if x["id"] == data.split(":")[1]), None)
        if not w:
            answer_callback(call["id"], "Not found.", show_alert=True)
        else:
            edit_message(chat_id, msg_id, wd_details(w, w["status"]), reply_markup=wd_kb(w, True) if w["status"] == "pending" else {"inline_keyboard": [[ib("Back", "admin_pending_wd", "6109360506319935223", "danger")]]})
            answer_callback(call["id"])
    elif re.fullmatch(r"w[ar]:\w+", data):
        w = next((x for x in withdrawals if x["id"] == data.split(":")[1]), None)
        if not w or w["status"] != "pending":
            answer_callback(call["id"], "Already processed.", show_alert=True)
        else:
            wd_process(w, data.startswith("wa"))
            edit_message(chat_id, msg_id, wd_details(w, w["status"]), reply_markup={"inline_keyboard": [[ib("Pending Withdraw", "admin_pending_wd", "6206118633370818254", "primary")]]})
            answer_callback(call["id"], "Approved" if data.startswith("wa") else "Rejected")
    elif data == "admin_download_db":
        send_document(chat_id, DB_FILE)
        answer_callback(call["id"], "Database sent!")
    elif data == "admin_upload_db":
        send_message(chat_id, "Send the database.json file to upload.")
        user_states[chat_id] = "admin_awaiting_db"
        answer_callback(call["id"])
    elif data == "owner_manage_admins":
        if str(chat_id) != str(ADMIN_ID):
            answer_callback(call["id"], "Owner only.", show_alert=True)
            return
        kb = [
            [{"text": "Add Admin", "icon_custom_emoji_id": "6312260233171312151", "callback_data": "admin_add_admin", "style": "success"}],
            [{"text": "Remove Admin", "icon_custom_emoji_id": "6188343249791358585", "callback_data": "admin_remove_admin", "style": "danger"}],
            [{"text": "View Admins", "icon_custom_emoji_id": "6188447235244562676", "callback_data": "admin_view_admins", "style": "primary"}],
            [{"text": "Back to Admin", "icon_custom_emoji_id": "5352597830089347330", "callback_data": "admin_back", "style": "primary"}]
        ]
        send_message(chat_id, f"{PEM['crown']} <b>Manage Admins</b>\nHere you can add or remove admin access.", reply_markup={"inline_keyboard": kb})
        answer_callback(call["id"])
    elif data == "admin_add_admin":
        if str(chat_id) != str(ADMIN_ID): return answer_callback(call["id"], "Owner only.", show_alert=True)
        send_message(chat_id, "Enter the User ID of the new admin:")
        user_states[chat_id] = "owner_awaiting_add_admin"
        answer_callback(call["id"])
    elif data == "admin_remove_admin":
        if str(chat_id) != str(ADMIN_ID): return answer_callback(call["id"], "Owner only.", show_alert=True)
        send_message(chat_id, "Enter the User ID to remove from admins:")
        user_states[chat_id] = "owner_awaiting_remove_admin"
        answer_callback(call["id"])
    elif data == "admin_view_admins":
        if str(chat_id) != str(ADMIN_ID): return answer_callback(call["id"], "Owner only.", show_alert=True)
        admins = admin_settings.get("admins", [])
        if not admins:
            txt = "No extra admins added."
        else:
            txt = "<b>Current Admins:</b>\n"
            for a in admins:
                txt += f"- <code>{a}</code>\n"
        send_message(chat_id, txt)
        answer_callback(call["id"])
    else:
        answer_callback(call["id"])

SESS_FILE = "sessions.json"
_sess_last = {}

def load_sessions():
    try:
        with open(SESS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in data.items():
            cid = int(k)
            if v.get("state") and v["state"] != "main":
                user_states[cid] = v["state"]
            if v.get("task"):
                user_current_task[cid] = v["task"]
            if v.get("temp"):
                user_temp_data[cid] = v["temp"]
            _sess_last[cid] = v
    except Exception:
        pass

def persist_session(cid):
    if cid is None:
        return
    cur = {"state": user_states.get(cid, "main"), "task": user_current_task.get(cid), "temp": user_temp_data.get(cid)}
    if cur["state"] == "main" and not cur["task"] and not cur["temp"]:
        if cid not in _sess_last:
            return
        _sess_last.pop(cid, None)
    elif _sess_last.get(cid) == cur:
        return
    else:
        _sess_last[cid] = cur
    try:
        with open(SESS_FILE, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in _sess_last.items()}, f)
    except Exception:
        pass

def handle_message(msg):
    try:
        _handle_message(msg)
    finally:
        persist_session(msg.get("chat", {}).get("id"))

def handle_callback(call):
    try:
        _handle_callback(call)
    finally:
        persist_session(call.get("message", {}).get("chat", {}).get("id"))

def main():
    global bot_username, bot_id
    load_db()
    load_sessions()
    res = api_call("getMe")
    if res.get("ok"):
        bot_username = res["result"].get("username", bot_username)
        bot_id = res["result"].get("id")
        print(f"Bot started successfully: @{bot_username}")
    else:
        print("Error connecting to bot API. Please check your TOKEN.")
        return

    api_call("setMyCommands", {"commands": [{"command": "start", "description": "Start the bot"}]})
    api_call("setChatMenuButton", {"menu_button": {"type": "commands"}})
    offset = None
    while True:
        try:
            updates = api_call(f"getUpdates?timeout=50&offset={offset}")
            if updates and "result" in updates:
                for update in updates["result"]:
                    offset = update["update_id"] + 1
                    if "message" in update:
                        handle_message(update["message"])
                    elif "callback_query" in update:
                        handle_callback(update["callback_query"])
        except Exception as e:
            import traceback; traceback.print_exc()
            time.sleep(2)

if __name__ == "__main__":
    main()
