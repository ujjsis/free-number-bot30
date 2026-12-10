#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FREE Number / OTP Telegram Bot — সম্পূর্ণ ফ্রি, কোনো টাকা লাগবে না
API: 2oo9 (Voltx) — /liveaccess, number allocation POST (পুরো রেঞ্জ,
     যেমন {"range": "26136XXX"} — প্যানেল যেমন করে),
     /success-otp, /console
BotFather টোকেন .env-এ বসাতে হবে (BOT_TOKEN)।
API টোকেন শুধু .env বা Render Environment Variables-এ থাকবে — bot.py-তে লেখা নেই।
"""
import os
import re
import json
import asyncio
import sqlite3
import logging
import threading
import urllib.request
import urllib.error
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes,
)

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_SCRIPT_DIR, ".env"))

# ---- Config ----
# টোকেন শুধু .env (ফোনে চালালে) বা Render-এর Environment Variables (Render-এ চালালে) থেকে আসবে।
# কোডে কোনো আসল টোকেন লেখা নেই — তাই এই ফাইল GitHub-এ দিলেও টোকেন ফাঁস হবে না।
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "8587704793").split(",") if x.strip()]
API_TOKEN = os.getenv("API_TOKEN", "").strip()

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "otp.db")
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("free-number-bot")


# ---------------- Render keep-alive ওয়েব সার্ভার ----------------
# Render ফ্রি Web Service-এ অ্যাপকে $PORT-এ শুনতে হয়, না হলে ডিপ্লয় ফেল করে।
# এটা শুধু Python-এর নিজের লাইব্রেরি দিয়ে বানানো ছোট সার্ভার — বটের কাজে কোনো হাত দেয় না।
class KeepAliveHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/health"):
            body = b"Bot is running" if self.path == "/" else b"OK"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        # লগ ভরে যাওয়া ঠেকাতে চুপ থাকি
        pass


def start_keepalive_server():
    try:
        port = int(os.environ.get("PORT", "10000"))
    except ValueError:
        port = 10000
    try:
        server = ThreadingHTTPServer(("0.0.0.0", port), KeepAliveHandler)
    except Exception as e:
        print(f"⚠️ keep-alive সার্ভার চালু হয়নি: {e}")
        return
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"🌐 keep-alive সার্ভার চলছে — পোর্ট {port}")


# ---- Database ----
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    c = db()
    cur = c.cursor()
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, username TEXT, name TEXT, joined TEXT);
    CREATE TABLE IF NOT EXISTS numbers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, service TEXT, range_text TEXT,
        number TEXT, rid TEXT, status TEXT DEFAULT 'active',
        otp TEXT DEFAULT '', created TEXT);
    """)
    c.commit()
    c.close()


def ensure_user(u):
    c = db()
    cur = c.cursor()
    if not cur.execute("SELECT id FROM users WHERE id=?", (u.id,)).fetchone():
        cur.execute(
            "INSERT INTO users(id, username, name, joined) VALUES(?,?,?,?)",
            (u.id, u.username or "", u.full_name,
             datetime.now().isoformat(timespec="seconds")))
        c.commit()
    c.close()


def is_admin(uid):
    return uid in ADMIN_IDS


def norm_number(n):
    return re.sub(r"\D", "", str(n or ""))


# ---- API (blocking urllib -> to_thread থেকে ডাকা হয়) ----
def api_headers():
    return {
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0",
        "mauthapi": API_TOKEN,
    }


def api_get(path):
    url = "https://api.2oo9.cloud/MXS47FLFX0U/tnevs/@public/api" + path
    try:
        req = urllib.request.Request(url, headers=api_headers())
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as e:
        try:
            return {"meta": {"code": e.code}, "error": e.read().decode("utf-8", "ignore")[:200]}
        except Exception:
            return {"meta": {"code": e.code}, "error": str(e)}
    except Exception as e:
        return {"meta": {"code": 0}, "error": str(e)[:200]}


def api_post(data):
    url = "https://api.2oo9.cloud/MXS47FLFX0U/tnevs/@public/api"
    try:
        h = api_headers()
        h["Content-Type"] = "application/json"
        req = urllib.request.Request(
            url, data=json.dumps(data).encode(), headers=h, method="POST")
        with urllib.request.urlopen(req, timeout=25) as r:
            text = r.read().decode("utf-8", "ignore")
        try:
            return json.loads(text)
        except Exception:
            # API সাদা লেখায় নম্বর ফেরত দিলেও যাতে হারিয়ে না যায়
            return {"data": text}
    except urllib.error.HTTPError as e:
        try:
            return {"meta": {"code": e.code}, "error": e.read().decode("utf-8", "ignore")[:200]}
        except Exception:
            return {"meta": {"code": e.code}, "error": str(e)}
    except Exception as e:
        return {"meta": {"code": 0}, "error": str(e)[:200]}


def parse_services(data):
    """liveaccess উত্তর থেকে সার্ভিসের তালিকা বের করে।"""
    d = data.get("data", {}) if isinstance(data, dict) else {}
    services = []
    if isinstance(d, dict):
        services = d.get("services") or d.get("live") or []
    if isinstance(services, dict):
        services = [{"sid": k, "ranges": v} for k, v in services.items()]
    out = []
    for s in services or []:
        if not isinstance(s, dict):
            continue
        sid = str(s.get("sid") or s.get("service") or s.get("name") or "").strip()
        # সংখ্যা-শুধু sid (যেমন ফোন নম্বর) আসল সার্ভিস নয় — বাদ দাও
        if not sid or sid.isdigit():
            continue
        ranges = s.get("ranges") or s.get("numbers") or []
        if isinstance(ranges, str):
            ranges = [ranges]
        ranges = [str(r).strip() for r in ranges if str(r).strip()]
        if sid and ranges:
            out.append({"sid": sid, "ranges": ranges})
    return out


# ---- সার্ভিসের ইমোজি (বাটনে আসল লোগোর ছবি দেওয়া যায় না, তাই ইমোজি) ----
SERVICE_EMOJI = {
    "whatsapp": "💬", "facebook": "📘", "tiktok": "🎵", "imo": "💬",
    "telegram": "✈️", "gmail": "📧", "google": "🔎", "discord": "🎮",
    "instagram": "📸", "twitter": "🐦", "x": "🐦", "signal": "🔵",
    "viber": "📞", "snapchat": "👻", "linkedin": "💼", "paypal": "💰",
    "amazon": "🛒", "netflix": "🎬", "spotify": "🎧", "youtube": "▶️",
    "foodpanda": "🍔", "bolt": "🚕", "twilio": "☁️",
}


def service_emoji(sid):
    return SERVICE_EMOJI.get(str(sid or "").strip().lower(), "💬")


def api_reason(resp):
    """API উত্তরের ছোট কারণ বের করে — যেমন 403 বা timeout লেখা।"""
    if not isinstance(resp, dict):
        return ""
    meta = resp.get("meta", {}) if isinstance(resp.get("meta"), dict) else {}
    code = meta.get("code")
    err = str(resp.get("error", "") or "")[:120].strip()
    if code and code not in (200,):
        return f"কারণ: {code}" + (f" — {err}" if err else "")
    if err:
        return f"কারণ: {err}"
    return ""


def _extract_full(resp):
    """API উত্তরের যেকোনো জায়গা থেকে নম্বরটা বের করে।"""
    if not isinstance(resp, dict):
        return ""
    for container in (resp.get("data"), resp):
        if isinstance(container, str):
            digits = re.sub(r"\D", "", container)
            if len(digits) >= 7:
                return digits
        if isinstance(container, dict):
            for key in ("full_number", "number", "phone", "fullNumber", "full"):
                v = container.get(key)
                if v:
                    return str(v)
            nums = container.get("numbers")
            if isinstance(nums, list) and nums:
                first = nums[0]
                if isinstance(first, str):
                    return first
                if isinstance(first, dict):
                    for key in ("full_number", "number", "phone", "fullNumber"):
                        if first.get(key):
                            return str(first.get(key))
    return ""


def alloc_one(rng):
    """একটা রেঞ্জ থেকে একটা নম্বর নেয়। (full, rid, resp) ফেরত দেয়।

    প্যানেল (2oo9 SMS V4, Get Number) যেমন করে, তেমন পুরো রেঞ্জ
    X-সহ পাঠায় — যেমন 26136XXX। আগে বট X মুছে শুধু 26136
    পাঠাত, তাতে API 403 দিত, যদিও প্যানেলে ওই রেঞ্জেই নম্বর আসে।
    তাই একে একে ৩ ভাবে চেষ্টা করে — প্রথম যেটায় নম্বর আসে,
    সেখানেই থামে:
      1. {"range": "26136XXX"}  (প্যানেলের মতো পুরো রেঞ্জ)
      2. {"rid": "26136XXX"}    (পুরো রেঞ্জ, rid নামে)
      3. {"rid": "26136"}       (আগের মতো, X ছাড়া — শেষ ভরসা)
    """
    full_range = str(rng or "").strip()
    stripped = full_range.replace("X", "").replace("x", "")
    attempts = [
        {"range": full_range},
        {"rid": full_range},
        {"rid": stripped},
    ]
    seen = set()
    last_resp = {}
    for payload in attempts:
        key = json.dumps(payload, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        resp = api_post(payload)
        last_resp = resp
        full = _extract_full(resp)
        if full:
            return str(full), stripped, resp
    return "", stripped, last_resp


def top_countries(ranges):
    """রেঞ্জের তালিকা থেকে শুধু টপ ৪ দেশ বের করে — বেশি লাইন আগে।"""
    lines = build_country_lines(ranges)
    groups = {}
    order = []
    for ln in lines:
        if ln["code"] not in groups:
            groups[ln["code"]] = {"code": ln["code"], "country": ln["country"],
                                  "flag": ln["flag"], "ranges": []}
            order.append(ln["code"])
        groups[ln["code"]]["ranges"].append(ln["range"])
    ranked = sorted(groups.values(), key=lambda g: len(g["ranges"]), reverse=True)
    return ranked[:4]


# ---- দেশের নাম (ফোনের কান্ট্রি কোড → দেশ) ----
# রেঞ্জের কোড (যেমন 88014XXX) কখনো বোতামে দেখানো হয় না —
# শুধু ভেতরে rid বের করতে ব্যবহার হয়। ইউজার দেখবে দেশ + লাইন।
COUNTRY_NAMES = {
    "1": ("USA / Canada", "🇺🇸"), "7": ("Russia / Kazakhstan", "🇷🇺"),
    "20": ("Egypt", "🇪🇬"), "27": ("South Africa", "🇿🇦"),
    "30": ("Greece", "🇬🇷"), "31": ("Netherlands", "🇳🇱"),
    "32": ("Belgium", "🇧🇪"), "33": ("France", "🇫🇷"),
    "34": ("Spain", "🇪🇸"), "36": ("Hungary", "🇭🇺"),
    "39": ("Italy", "🇮🇹"), "40": ("Romania", "🇷🇴"),
    "41": ("Switzerland", "🇨🇭"), "43": ("Austria", "🇦🇹"),
    "44": ("UK", "🇬🇧"), "45": ("Denmark", "🇩🇰"),
    "46": ("Sweden", "🇸🇪"), "47": ("Norway", "🇳🇴"),
    "48": ("Poland", "🇵🇱"), "49": ("Germany", "🇩🇪"),
    "51": ("Peru", "🇵🇪"), "52": ("Mexico", "🇲🇽"),
    "53": ("Cuba", "🇨🇺"), "54": ("Argentina", "🇦🇷"),
    "55": ("Brazil", "🇧🇷"), "56": ("Chile", "🇨🇱"),
    "57": ("Colombia", "🇨🇴"), "58": ("Venezuela", "🇻🇪"),
    "60": ("Malaysia", "🇲🇾"), "61": ("Australia", "🇦🇺"),
    "62": ("Indonesia", "🇮🇩"), "63": ("Philippines", "🇵🇭"),
    "64": ("New Zealand", "🇳🇿"), "65": ("Singapore", "🇸🇬"),
    "66": ("Thailand", "🇹🇭"), "77": ("Kazakhstan", "🇰🇿"),
    "81": ("Japan", "🇯🇵"), "82": ("South Korea", "🇰🇷"),
    "84": ("Vietnam", "🇻🇳"), "86": ("China", "🇨🇳"),
    "90": ("Turkey", "🇹🇷"), "91": ("India", "🇮🇳"),
    "92": ("Pakistan", "🇵🇰"), "93": ("Afghanistan", "🇦🇫"),
    "94": ("Sri Lanka", "🇱🇰"), "95": ("Myanmar", "🇲🇲"),
    "98": ("Iran", "🇮🇷"), "212": ("Morocco", "🇲🇦"),
    "213": ("Algeria", "🇩🇿"), "216": ("Tunisia", "🇹🇳"),
    "218": ("Libya", "🇱🇾"), "220": ("Gambia", "🇬🇲"),
    "221": ("Senegal", "🇸🇳"), "222": ("Mauritania", "🇲🇷"),
    "223": ("Mali", "🇲🇱"), "224": ("Guinea", "🇬🇳"),
    "225": ("Ivory Coast", "🇨🇮"), "226": ("Burkina Faso", "🇧🇫"),
    "227": ("Niger", "🇳🇪"), "228": ("Togo", "🇹🇬"),
    "229": ("Benin", "🇧🇯"), "230": ("Mauritius", "🇲🇺"),
    "231": ("Liberia", "🇱🇷"), "232": ("Sierra Leone", "🇸🇱"),
    "233": ("Ghana", "🇬🇭"), "234": ("Nigeria", "🇳🇬"),
    "235": ("Chad", "🇹🇩"), "236": ("Central African Rep.", "🇨🇫"),
    "237": ("Cameroon", "🇨🇲"), "238": ("Cape Verde", "🇨🇻"),
    "239": ("Sao Tome", "🇸🇹"), "240": ("Equatorial Guinea", "🇬🇶"),
    "241": ("Gabon", "🇬🇦"), "242": ("Congo", "🇨🇬"),
    "243": ("DR Congo", "🇨🇩"), "244": ("Angola", "🇦🇴"),
    "245": ("Guinea-Bissau", "🇬🇼"), "248": ("Seychelles", "🇸🇨"),
    "249": ("Sudan", "🇸🇩"), "250": ("Rwanda", "🇷🇼"),
    "251": ("Ethiopia", "🇪🇹"), "252": ("Somalia", "🇸🇴"),
    "253": ("Djibouti", "🇩🇯"), "254": ("Kenya", "🇰🇪"),
    "255": ("Tanzania", "🇹🇿"), "256": ("Uganda", "🇺🇬"),
    "257": ("Burundi", "🇧🇮"), "258": ("Mozambique", "🇲🇿"),
    "260": ("Zambia", "🇿🇲"), "261": ("Madagascar", "🇲🇬"),
    "262": ("Reunion", "🇷🇪"), "263": ("Zimbabwe", "🇿🇼"),
    "264": ("Namibia", "🇳🇦"), "265": ("Malawi", "🇲🇼"),
    "266": ("Lesotho", "🇱🇸"), "267": ("Botswana", "🇧🇼"),
    "268": ("Eswatini", "🇸🇿"), "269": ("Comoros", "🇰🇲"),
    "291": ("Eritrea", "🇪🇷"), "297": ("Aruba", "🇦🇼"),
    "298": ("Faroe Islands", "🇫🇴"), "299": ("Greenland", "🇬🇱"),
    "350": ("Gibraltar", "🇬🇮"), "351": ("Portugal", "🇵🇹"),
    "352": ("Luxembourg", "🇱🇺"), "353": ("Ireland", "🇮🇪"),
    "354": ("Iceland", "🇮🇸"), "355": ("Albania", "🇦🇱"),
    "356": ("Malta", "🇲🇹"), "357": ("Cyprus", "🇨🇾"),
    "358": ("Finland", "🇫🇮"), "359": ("Bulgaria", "🇧🇬"),
    "370": ("Lithuania", "🇱🇹"), "371": ("Latvia", "🇱🇻"),
    "372": ("Estonia", "🇪🇪"), "373": ("Moldova", "🇲🇩"),
    "374": ("Armenia", "🇦🇲"), "375": ("Belarus", "🇧🇾"),
    "376": ("Andorra", "🇦🇩"), "377": ("Monaco", "🇲🇨"),
    "378": ("San Marino", "🇸🇲"), "380": ("Ukraine", "🇺🇦"),
    "381": ("Serbia", "🇷🇸"), "382": ("Montenegro", "🇲🇪"),
    "383": ("Kosovo", "🇽🇰"), "385": ("Croatia", "🇭🇷"),
    "386": ("Slovenia", "🇸🇮"), "387": ("Bosnia", "🇧🇦"),
    "389": ("North Macedonia", "🇲🇰"), "420": ("Czechia", "🇨🇿"),
    "421": ("Slovakia", "🇸🇰"), "423": ("Liechtenstein", "🇱🇮"),
    "500": ("Falkland Islands", "🇫🇰"), "501": ("Belize", "🇧🇿"),
    "502": ("Guatemala", "🇬🇹"), "503": ("El Salvador", "🇸🇻"),
    "504": ("Honduras", "🇭🇳"), "505": ("Nicaragua", "🇳🇮"),
    "506": ("Costa Rica", "🇨🇷"), "507": ("Panama", "🇵🇦"),
    "508": ("Saint Pierre", "🇵🇲"), "509": ("Haiti", "🇭🇹"),
    "590": ("Guadeloupe", "🇬🇵"), "591": ("Bolivia", "🇧🇴"),
    "592": ("Guyana", "🇬🇾"), "593": ("Ecuador", "🇪🇨"),
    "594": ("French Guiana", "🇬🇫"), "595": ("Paraguay", "🇵🇾"),
    "596": ("Martinique", "🇲🇶"), "597": ("Suriname", "🇸🇷"),
    "598": ("Uruguay", "🇺🇾"), "599": ("Curacao", "🇨🇼"),
    "670": ("Timor-Leste", "🇹🇱"), "672": ("Norfolk Island", "🇳🇫"),
    "673": ("Brunei", "🇧🇳"), "674": ("Nauru", "🇳🇷"),
    "675": ("Papua New Guinea", "🇵🇬"), "676": ("Tonga", "🇹🇴"),
    "677": ("Solomon Islands", "🇸🇧"), "678": ("Vanuatu", "🇻🇺"),
    "679": ("Fiji", "🇫🇯"), "680": ("Palau", "🇵🇼"),
    "681": ("Wallis & Futuna", "🇼🇫"), "682": ("Cook Islands", "🇨🇰"),
    "683": ("Niue", "🇳🇺"), "685": ("Samoa", "🇼🇸"),
    "686": ("Kiribati", "🇰🇮"), "687": ("New Caledonia", "🇳🇨"),
    "688": ("Tuvalu", "🇹🇻"), "689": ("French Polynesia", "🇵🇫"),
    "690": ("Tokelau", "🇹🇰"), "691": ("Micronesia", "🇫🇲"),
    "692": ("Marshall Islands", "🇲🇭"), "850": ("North Korea", "🇰🇵"),
    "852": ("Hong Kong", "🇭🇰"), "853": ("Macau", "🇲🇴"),
    "855": ("Cambodia", "🇰🇭"), "856": ("Laos", "🇱🇦"),
    "880": ("Bangladesh", "🇧🇩"), "886": ("Taiwan", "🇹🇼"),
    "960": ("Maldives", "🇲🇻"), "961": ("Lebanon", "🇱🇧"),
    "962": ("Jordan", "🇯🇴"), "963": ("Syria", "🇸🇾"),
    "964": ("Iraq", "🇮🇶"), "965": ("Kuwait", "🇰🇼"),
    "966": ("Saudi Arabia", "🇸🇦"), "967": ("Yemen", "🇾🇪"),
    "968": ("Oman", "🇴🇲"), "970": ("Palestine", "🇵🇸"),
    "971": ("UAE", "🇦🇪"), "972": ("Israel", "🇮🇱"),
    "973": ("Bahrain", "🇧🇭"), "974": ("Qatar", "🇶🇦"),
    "975": ("Bhutan", "🇧🇹"), "976": ("Mongolia", "🇲🇳"),
    "977": ("Nepal", "🇳🇵"), "992": ("Tajikistan", "🇹🇯"),
    "993": ("Turkmenistan", "🇹🇲"), "994": ("Azerbaijan", "🇦🇿"),
    "995": ("Georgia", "🇬🇪"), "996": ("Kyrgyzstan", "🇰🇬"),
    "998": ("Uzbekistan", "🇺🇿"),
}


def country_for_range(rng):
    """রেঞ্জ থেকে দেশ বের করে — (code, দেশের নাম, পতাকা)।"""
    digits = re.sub(r"\D", "", str(rng or ""))
    for code in sorted(COUNTRY_NAMES, key=len, reverse=True):
        if digits.startswith(code):
            name, flag = COUNTRY_NAMES[code]
            return code, name, flag
    return (digits[:3] or "?"), "দেশ +" + (digits[:3] or "?"), "🌍"


def build_country_lines(ranges):
    """রেঞ্জের তালিকাকে দেশ + লাইন হিসেবে সাজায়।

    এক দেশের একাধিক রেঞ্জ থাকলে লাইন ১, লাইন ২... হয়।
    প্রতিটা লাইনে আসল রেঞ্জ ভেতরে থাকে (rid-এর জন্য),
    ইউজার শুধু দেশ আর লাইন নম্বর দেখবে।
    """
    groups = {}
    order = []
    for r in ranges:
        code, name, flag = country_for_range(r)
        if code not in groups:
            groups[code] = {"code": code, "name": name, "flag": flag, "ranges": []}
            order.append(code)
        groups[code]["ranges"].append(r)
    lines = []
    for code in order:
        g = groups[code]
        for i, r in enumerate(g["ranges"], start=1):
            lines.append({"code": code, "country": g["name"], "flag": g["flag"],
                          "range": r, "line_no": i, "lines_total": len(g["ranges"])})
    return lines


def parse_otps(data):
    """success-otp / console উত্তর থেকে OTP আইটেম বের করে।"""
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        d = data.get("data", {})
        if isinstance(d, list):
            items = d
        elif isinstance(d, dict):
            items = d.get("otps") or d.get("hits") or d.get("messages") or d.get("sms") or []
        else:
            items = []
    else:
        items = []
    out = []
    for it in items or []:
        if isinstance(it, str):
            out.append({"number": "", "message": it})
        elif isinstance(it, dict):
            num = it.get("number") or it.get("phone") or it.get("to") or it.get("receiver") or ""
            msg = it.get("message") or it.get("text") or it.get("sms") or it.get("otp") or ""
            out.append({"number": str(num), "message": str(msg)})
    return out


def extract_code(msg):
    m = re.findall(r"\b\d{4,8}\b", msg or "")
    return m[0] if m else ""


# ---- Keyboards ----
def main_kb():
    return ReplyKeyboardMarkup([
        ["📱 ফ্রি নম্বর নিন", "📩 OTP দেখুন"],
        ["👤 আমার প্রোফাইল", "❓ সাহায্য"],
    ], resize_keyboard=True)


def home_inline():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🏠 হোম", callback_data="home")],
    ])


def back_home_inline():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅️ পিছনে", callback_data="back_services"),
         InlineKeyboardButton("🏠 হোম", callback_data="home")],
    ])


# ---- /start ----
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    ensure_user(u)
    await update.message.reply_text(
        "✨ ━━━━━━━━━━━━━━━ ✨\n"
        "📱 *FREE Number OTP* 🆓\n"
        "✨ ━━━━━━━━━━━━━━━ ✨\n\n"
        "💬 *সম্পূর্ণ ফ্রি — কোনো টাকা লাগবে না!*\n\n"
        "🌍 ফ্রি নম্বর নিয়ে WhatsApp, Facebook,\n"
        "TikTok, IMO সহ আরও অনেক সার্ভিসের\n"
        "OTP নিন — একদম ফ্রি।\n\n"
        "👇 নিচের মেনু থেকে শুরু করুন 👇",
        reply_markup=main_kb(), parse_mode="Markdown")


async def help_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    ensure_user(u)
    await update.message.reply_text(
        "❓ *কীভাবে ব্যবহার করবেন?*\n\n"
        "1️⃣ *📱 ফ্রি নম্বর নিন* চাপুন\n"
        "2️⃣ কোন সার্ভিসের OTP চান বেছে নিন\n"
        "   (WhatsApp / Facebook / TikTok / IMO...)\n"
        "3️⃣ টপ ৪ দেশ থেকে দেশ বেছে নিন — একসাথে ২টা নম্বর পাবেন, ফ্রি!\n"
        "4️⃣ সেই নম্বর দিয়ে ওই সার্ভিসে OTP চান\n"
        "5️⃣ *📩 OTP দেখুন* চাপলে কোড দেখাবে\n\n"
        "⚠️ মনে রাখবেন:\n"
        "• নম্বরগুলো সবার জন্য শেয়ার করা — তাই\n"
        "  ব্যাংক বা টাকার অ্যাকাউন্টে ব্যবহার করবেন না।\n"
        "• OTP না এলে একটু অপেক্ষা করে আবার\n"
        "  *📩 OTP দেখুন* চাপুন।\n"
        "• একটা নম্বর হয়ে গেলে *🔄 নতুন নম্বর* নিন।\n\n"
        "🆘 সমস্যা হলে অ্যাডমিনকে জানান।",
        reply_markup=main_kb(), parse_mode="Markdown")


async def profile(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    ensure_user(u)
    c = db()
    row = c.execute("SELECT * FROM users WHERE id=?", (u.id,)).fetchone()
    cnt = c.execute("SELECT COUNT(*) FROM numbers WHERE user_id=?", (u.id,)).fetchone()[0]
    rows = c.execute(
        "SELECT * FROM numbers WHERE user_id=? ORDER BY id DESC LIMIT 5",
        (u.id,)).fetchall()
    c.close()
    msg = (
        f"👤 *আমার প্রোফাইল*\n\n"
        f"নাম: {row['name'] if row else u.full_name}\n"
        f"🆓 ফ্রি নম্বর নিয়েছেন: {cnt}টি\n"
        f"📅 যোগ দিয়েছেন: {(row['joined'][:10] if row and row['joined'] else '-')}\n"
    )
    if rows:
        msg += "\n📦 *আপনার শেষ নম্বর:*\n"
        for r in rows:
            mark = "✅" if r["status"] == "active" else "❌"
            msg += f"{mark} {r['service']} — `{r['number']}`\n"
    await update.message.reply_text(msg, reply_markup=main_kb(), parse_mode="Markdown")


# ---- OTP দেখা ----
async def show_otp(update: Update, ctx: ContextTypes.DEFAULT_TYPE, uid: int,
                   edit_query=None):
    c = db()
    rows = c.execute(
        "SELECT * FROM numbers WHERE user_id=? AND status='active' "
        "ORDER BY id DESC LIMIT 5", (uid,)).fetchall()
    c.close()
    my_numbers = [norm_number(r["number"]) for r in rows]
    found = []
    for path in ["/success-otp", "/console"]:
        data = await asyncio.to_thread(api_get, path)
        for it in parse_otps(data):
            num = norm_number(it["number"])
            msg = it["message"]
            if not msg:
                continue
            # নিজের নম্বরের OTP হলে দেখাও; নম্বর না থাকলে সব দেখাও না —
            # শুধু নিজের নম্বরের সঙ্গে মিললে দেখাবে।
            if my_numbers and num and num not in my_numbers:
                # শেষের 7+ ডিজিট মিললেও চলবে (কান্ট্রি কোডের হেরফের)
                if not any(num.endswith(m[-7:]) or m.endswith(num[-7:])
                           for m in my_numbers if len(m) >= 7 and len(num) >= 7):
                    continue
            code = extract_code(msg)
            found.append((it["number"] or "—", code, msg))
    if found:
        lines = ["🔐 *আপনার OTP:*\n"]
        for num, code, msg in found[:10]:
            lines.append(f"• `{num}` — OTP: *{code or '—'}*")
            if code and msg.strip() != code:
                lines.append(f"  _{msg[:120]}_")
        text = "\n".join(lines)
    else:
        if not my_numbers:
            text = ("📩 এখনো কোনো নম্বর নেননি।\n\n"
                    "আগে *📱 ফ্রি নম্বর নিন* চাপুন।")
        else:
            text = ("📩 এখনো OTP আসেনি।\n\n"
                    "নম্বর দিয়ে OTP চাওয়ার পর একটু অপেক্ষা করে\n"
                    "আবার *📩 OTP দেখুন* চাপুন।")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 আবার চেক করুন", callback_data="check_otp"),
         InlineKeyboardButton("📱 নতুন নম্বর", callback_data="new_number")],
        [InlineKeyboardButton("🏠 হোম", callback_data="home")],
    ])
    if edit_query is not None:
        try:
            await edit_query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)
            return
        except Exception:
            pass
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=kb)


# ---- লাইভ সার্ভিস ----
async def show_services(update: Update, ctx: ContextTypes.DEFAULT_TYPE,
                        edit_query=None):
    data = await asyncio.to_thread(api_get, "/liveaccess")
    services = parse_services(data)
    if not services:
        text = ("😔 এখন লাইভ সার্ভিস পাওয়া যাচ্ছে না।\n\n"
                "একটু পরে আবার চেষ্টা করুন।")
        if edit_query is not None:
            try:
                await edit_query.edit_message_text(text, reply_markup=home_inline())
                return
            except Exception:
                pass
        await update.message.reply_text(text, reply_markup=main_kb())
        return
    ctx.user_data["live_services"] = services
    kb = []
    for i, s in enumerate(services):
        lines = build_country_lines(s["ranges"])
        countries = {ln["code"] for ln in lines}
        label = f"{service_emoji(s['sid'])} {s['sid']} — {len(countries)}টি দেশ · {len(lines)}টি লাইন লাইভ"
        kb.append([InlineKeyboardButton(label, callback_data=f"svc_{i}")])
    kb.append([InlineKeyboardButton("🏠 হোম", callback_data="home")])
    text = ("✨ ━━━━━━━━━━━ ✨\n"
            "💬 *কোন সার্ভিসের OTP চান?*\n"
            "✨ ━━━━━━━━━━━ ✨\n\n"
            "👇 নিচ থেকে বেছে নিন — সম্পূর্ণ ফ্রি 👇")
    if edit_query is not None:
        try:
            await edit_query.edit_message_text(
                text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(kb))
            return
        except Exception:
            pass
    await update.message.reply_text(
        text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(kb))


# ---- Text handler ----
async def text_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    ensure_user(u)
    t = (update.message.text or "").strip()
    if t == "📱 ফ্রি নম্বর নিন":
        await update.message.reply_text("⏳ লাইভ সার্ভিস দেখছি...")
        await show_services(update, ctx)
    elif t == "📩 OTP দেখুন":
        await show_otp(update, ctx, u.id)
    elif t == "👤 আমার প্রোফাইল":
        await profile(update, ctx)
    elif t == "❓ সাহায্য":
        await help_text(update, ctx)
    else:
        await update.message.reply_text(
            "নিচের মেনু থেকে বেছে নিন 👇", reply_markup=main_kb())


async def send_two_numbers(q, u, svc_name, country_label, ranges):
    """একটা দেশ থেকে একসাথে ২টা নম্বর নিয়ে এক মেসেজে দেখায়।

    ranges: ওই দেশের রেঞ্জের তালিকা — প্রথম ২টা আলাদা রেঞ্জ থেকে
    একটা করে নম্বর নেওয়ার চেষ্টা করে। একটাই রেঞ্জ থাকলে সেই
    রেঞ্জ থেকেই ২ বার চেষ্টা করে।
    """
    use = list(ranges or [])[:2]
    if len(use) == 1:
        use = [use[0], use[0]]
    if not use:
        await q.edit_message_text(
            "😔 এই দেশে এখন কোনো লাইন নেই। অন্য দেশ চেষ্টা করুন।",
            reply_markup=back_home_inline())
        return
    await q.edit_message_text(
        f"⏳ {country_label} থেকে একসাথে ২টা নম্বর নিচ্ছি...",
        parse_mode="Markdown")
    got = []  # (full, rng, rid)
    last_reason = ""
    for rng in use:
        full, rid, resp = await asyncio.to_thread(alloc_one, rng)
        if full:
            got.append((full, rng, rid))
        else:
            last_reason = api_reason(resp)
        if len(got) >= 2:
            break
    if not got:
        await q.edit_message_text(
            "❌ নম্বর পাওয়া যায়নি।\n\n"
            "এই দেশে এখন নম্বর শেষ হতে পারে।\n"
            "অন্য দেশ চেষ্টা করুন।"
            + (f"\n{last_reason}" if last_reason else ""),
            reply_markup=back_home_inline())
        return
    # দুটো নম্বরই ডেটাবেজে রাখো — OTP চেক দুটোর জন্যই কাজ করবে।
    c = db()
    cur = c.cursor()
    num_ids = []
    for full, rng, rid in got:
        cur.execute(
            "INSERT INTO numbers(user_id, service, range_text, number, rid, created) "
            "VALUES(?,?,?,?,?,?)",
            (u.id, svc_name, rng, str(full), rid,
             datetime.now().isoformat(timespec="seconds")))
        num_ids.append(cur.lastrowid)
    c.commit()
    c.close()
    kb_rows = [
        [InlineKeyboardButton("📩 OTP দেখুন", callback_data="check_otp")],
        [InlineKeyboardButton("🔄 নতুন নম্বর", callback_data="new_number")],
    ]
    for j, nid in enumerate(num_ids, start=1):
        kb_rows.append([InlineKeyboardButton(
            f"❌ {j} নম্বর ছেড়ে দিন", callback_data=f"cancel_{nid}")])
    kb_rows.append([InlineKeyboardButton("🏠 হোম", callback_data="home")])
    lines = [
        "✨ ━━━━━━━━━━━ ✨",
        "✅ *একসাথে ২টা নম্বর পেয়ে গেছেন — সম্পূর্ণ ফ্রি!*",
        "✨ ━━━━━━━━━━━ ✨",
        "",
        f"{service_emoji(svc_name)} সার্ভিস: {svc_name}",
        f"🌍 দেশ: {country_label}",
        "",
    ]
    for j, (full, rng, rid) in enumerate(got, start=1):
        lines.append(f"📱 নম্বর {j}: `{full}`")
    if len(got) == 1:
        lines.append("")
        lines.append("⚠️ ২ নম্বর নম্বরটি পাওয়া যায়নি — ওই লাইনে")
        lines.append("নম্বর শেষ হতে পারে।" + (f" {last_reason}" if last_reason else ""))
    lines.append("")
    lines.append(f"এই নম্বর {svc_name}-এ দিয়ে OTP চান,")
    lines.append("তারপর *📩 OTP দেখুন* চাপুন।")
    await q.edit_message_text(
        "\n".join(lines), parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb_rows))


# ---- Callback handler ----
async def callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    u = q.from_user
    ensure_user(u)
    d = q.data or ""

    if d == "home":
        try:
            await q.edit_message_text(
                "📱 *FREE Number OTP* 🆓\n\nনিচের মেনু থেকে ফ্রি নম্বর নিন 👇",
                parse_mode="Markdown")
        except Exception:
            pass
        return

    if d in ("back_services", "new_number"):
        await show_services(update, ctx, edit_query=q)
        return

    if d == "check_otp":
        await show_otp(update, ctx, u.id, edit_query=q)
        return

    if d.startswith("svc_"):
        try:
            idx = int(d[4:])
            svc = ctx.user_data.get("live_services", [])[idx]
        except Exception:
            await q.edit_message_text("😔 সার্ভিস খুঁজে পাওয়া যায়নি। আবার চেষ্টা করুন।",
                                      reply_markup=home_inline())
            return
        ctx.user_data["svc_idx"] = idx
        ctx.user_data["svc"] = svc["sid"]
        lines = build_country_lines(svc["ranges"])
        ctx.user_data["country_lines"] = lines
        # শুধু টপ ৪ দেশ দেখাও — বেশি লাইভ লাইন আছে যেই দেশে, সেই দেশ আগে।
        tops = top_countries(svc["ranges"])
        ctx.user_data["top_countries"] = tops
        total_countries = {ln["code"] for ln in lines}
        kb = []
        for i, g in enumerate(tops):
            kb.append([InlineKeyboardButton(
                f"{g['flag']} {g['country']} — {len(g['ranges'])}টি লাইন লাইভ",
                callback_data=f"ctry_{i}")])
        kb.append([InlineKeyboardButton("⬅️ পিছনে", callback_data="back_services"),
                   InlineKeyboardButton("🏠 হোম", callback_data="home")])
        await q.edit_message_text(
            f"{service_emoji(svc['sid'])} *{svc['sid']}*\n\n"
            f"🌍 টপ {len(tops)} দেশ — কোন দেশের নম্বর চান?\n"
            f"({len(total_countries)}টি দেশে মোট {len(lines)}টি লাইন লাইভ আছে —\n"
            f"এক চাপে একসাথে ২টা নম্বর পাবেন)",
            parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(kb))
        return

    if d.startswith("ctry_"):
        try:
            idx = int(d[5:])
            svc = ctx.user_data.get("live_services", [])[ctx.user_data.get("svc_idx", 0)]
            g = ctx.user_data.get("top_countries", [])[idx]
            svc_name = svc["sid"]
            country_label = f"{g['flag']} {g['country']}"
            ranges = g["ranges"]
        except Exception:
            await q.edit_message_text("😔 দেশ খুঁজে পাওয়া যায়নি। আবার চেষ্টা করুন।",
                                      reply_markup=home_inline())
            return
        await send_two_numbers(q, u, svc_name, country_label, ranges)
        return

    if d.startswith("rng_"):
        # পুরনো মেসেজে থাকা লাইন-বোতাম — একইভাবে ওই দেশ থেকে ২টা নম্বর দেয়।
        try:
            idx = int(d[4:])
            svc = ctx.user_data.get("live_services", [])[ctx.user_data.get("svc_idx", 0)]
            ln = ctx.user_data.get("country_lines", [])[idx]
            svc_name = svc["sid"]
            country_label = f"{ln['flag']} {ln['country']} (লাইন {ln['line_no']})"
            ranges = [x["range"] for x in ctx.user_data.get("country_lines", [])
                      if x["code"] == ln["code"]] or [ln["range"]]
        except Exception:
            await q.edit_message_text("😔 দেশ/লাইন খুঁজে পাওয়া যায়নি। আবার চেষ্টা করুন।",
                                      reply_markup=home_inline())
            return
        await send_two_numbers(q, u, svc_name, country_label, ranges)
        return

    if d.startswith("cancel_"):
        try:
            num_id = int(d[7:])
            c = db()
            c.execute("UPDATE numbers SET status='cancelled' WHERE id=? AND user_id=?",
                      (num_id, u.id))
            c.commit()
            c.close()
        except Exception:
            pass
        await q.edit_message_text(
            "❌ নম্বরটি ছেড়ে দেওয়া হয়েছে।\n\nনতুন নম্বর নিতে *📱 ফ্রি নম্বর নিন* চাপুন।",
            reply_markup=home_inline())
        return

    if d.startswith("adm_"):
        if not is_admin(u.id):
            await q.edit_message_text("⛔ আপনি অ্যাডমিন নন।")
            return
        if d == "adm_stats":
            c = db()
            users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            total = c.execute("SELECT COUNT(*) FROM numbers").fetchone()[0]
            today = c.execute(
                "SELECT COUNT(*) FROM numbers WHERE substr(created,1,10)=?",
                (datetime.now().date().isoformat(),)).fetchone()[0]
            c.close()
            await q.edit_message_text(
                f"📊 *পরিসংখ্যান*\n\n👥 মোট ইউজার: {users}\n"
                f"📱 মোট নম্বর: {total}\n📱 আজকের নম্বর: {today}",
                parse_mode="Markdown", reply_markup=admin_kb())
        elif d == "adm_users":
            c = db()
            rows = c.execute(
                "SELECT id, name, username, joined FROM users ORDER BY rowid DESC LIMIT 10").fetchall()
            c.close()
            lines = ["👥 *শেষ ১০ ইউজার:*\n"]
            for r in rows:
                lines.append(f"• {r['name']} (@{r['username'] or '-'}) — `{r['id']}`")
            await q.edit_message_text("\n".join(lines), parse_mode="Markdown",
                                      reply_markup=admin_kb())
        elif d == "adm_broadcast":
            await q.edit_message_text(
                "📣 *ব্রডকাস্ট*\n\nসবাইকে মেসেজ পাঠাতে লিখুন:\n"
                "`/broadcast আপনার মেসেজ`\n\nউদাহরণ:\n`/broadcast সবাইকে সালাম`",
                parse_mode="Markdown", reply_markup=admin_kb())
        return


def admin_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 পরিসংখ্যান", callback_data="adm_stats"),
         InlineKeyboardButton("👥 ইউজার", callback_data="adm_users")],
        [InlineKeyboardButton("📣 ব্রডকাস্ট", callback_data="adm_broadcast")],
        [InlineKeyboardButton("🏠 হোম", callback_data="home")],
    ])


async def admin_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ আপনি অ্যাডমিন নন।")
        return
    await update.message.reply_text(
        "🛠️ *অ্যাডমিন প্যানেল*\n\n🆓 ফ্রি নম্বর বট — কোনো পেমেন্ট নেই।",
        parse_mode="Markdown", reply_markup=admin_kb())


async def broadcast_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ আপনি অ্যাডমিন নন।")
        return
    text = update.message.text or ""
    msg = text[len("/broadcast"):].strip()
    if not msg:
        await update.message.reply_text(
            "ব্যবহার: `/broadcast আপনার মেসেজ`", parse_mode="Markdown")
        return
    c = db()
    users = [r["id"] for r in c.execute("SELECT id FROM users").fetchall()]
    c.close()
    sent, failed = 0, 0
    for uid in users:
        try:
            await ctx.bot.send_message(uid, f"📣 *ঘোষণা*\n\n{msg}", parse_mode="Markdown")
            sent += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"✅ ব্রডকাস্ট শেষ — পাঠানো হয়েছে: {sent} জন, ব্যর্থ: {failed} জন")


def main():
    init_db()
    if not BOT_TOKEN or BOT_TOKEN == "PASTE_BOT_TOKEN_HERE":
        print("❌ BOT_TOKEN নেই! .env-এ নতুন বটের BOT_TOKEN বসান।")
        print("   BotFather থেকে নতুন বট বানিয়ে টোকেন নিন।")
        return
    if not API_TOKEN:
        print("⚠️ API_TOKEN বসানো নেই — নম্বর আসবে না। .env-এ API_TOKEN বসান।")
    print("✅ FREE Number OTP Bot চালু হচ্ছে...")
    # Render-এর জন্য আগে keep-alive সার্ভার চালু করি, তারপর বট
    start_keepalive_server()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.run_polling()


if __name__ == "__main__":
    main()
