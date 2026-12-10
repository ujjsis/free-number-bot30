# ☁️ Render ফ্রি হোস্টিং গাইড — ফ্রি নম্বর বট

সবুজের জন্য, খুব সহজ ভাষায়, একটা একটা করে। শুধু ফোন দিয়েই হবে, কম্পিউটার লাগবে না। Termux / Pydroid লাগবে না।

**আপনার GitHub অ্যাকাউন্ট আগেই আছে** — তাই ধাপ ১ থেকেই শুরু করুন।

**আগে যা যা হাতে রাখুন:**
- ১. আপনার বটের Token (BotFather থেকে পাওয়া — বটের `.env` ফাইলে আগেই বসানো আছে)
- ২. আপনার API টোকেন (বটের `.env` ফাইলে আগেই বসানো আছে)

> ⚠️ **সাবধান:** আসল Token কাউকে দেবেন না। GitHub-এ শুধু `.env.example` ফাইলটা যাবে, `.env` ফাইলটা কখনো আপলোড করবেন না। `.env`-এ আপনার আসল Token আছে।

---

## ধাপ ১: GitHub-এ ফাইল তুলুন

১. ফোনের ব্রাউজার (Chrome) খুলুন, যান: `github.com`
২. **Sign in** চাপুন, আপনার GitHub অ্যাকাউন্টে লগইন করুন
৩. উপরে **+** চিহ্ন চাপুন → **New repository** চাপুন
৪. Repository name লিখুন: `free-number-bot`
৫. **Public** বেছে নিন, তারপর **Create repository** চাপুন
৬. এবার **Add file** চাপুন → **Upload files** চাপুন
৭. এই ফাইলগুলো একটা একটা করে বেছে নিন:
   - `bot.py`
   - `requirements.txt`
   - `render.yaml`
   - `.env.example`
   - `README.md`
   - `MOBILE-GUIDE.md`
   - `RENDER-GUIDE.md`
   - `.gitignore`
৮. নিচে **Commit changes** চাপুন

> ফাইল খুঁজে না পেলে আগে জিপ ফাইলটা Downloads-এ Extract করে নিন। `.env` নামের ফাইল আপলোড করবেন না।

---

## ধাপ ২: Render অ্যাকাউন্ট খুলুন

১. ব্রাউজারে যান: `render.com`
২. **Get Started** চাপুন → **GitHub** দিয়ে লগইন করুন (আপনার GitHub অ্যাকাউন্টটাই ব্যবহার করুন)
৩. GitHub অনুমতি চাইলে **Authorize render** চাপুন
৪. Render-এর Dashboard খুলবে

---

## ধাপ ৩: Web Service বানান

১. Dashboard-এ **New +** চাপুন → **Web Service** চাপুন
২. **Build and deploy from a Git repository** চাপুন
৩. আপনার `free-number-bot` repo-টা খুঁজে **Connect** চাপুন
৪. এবার এগুলো ঠিকমতো বসান:
   - **Name:** `free-number-bot`
   - **Region:** `Singapore` (বাংলাদেশের সবচেয়ে কাছের)
   - **Branch:** `main`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python bot.py`
   - **Instance Type:** `Free` বেছে নিন (টাকা লাগবে না)
৫. **Environment Variables** অংশে গিয়ে একটা একটা করে Add করুন:
   - `BOT_TOKEN` = আপনার বটের Token (আপনার `.env` ফাইলে যেটা লেখা আছে, সেটা কপি করে এখানে বসান)
   - `API_TOKEN` = আপনার API টোকেন (আপনার `.env` ফাইলে যেটা লেখা আছে, সেটা কপি করে এখানে বসান)
   - `ADMIN_IDS` = `8587704793`
৬. **Create Web Service** চাপুন

> Environment Variables-এ আসল মানগুলো লিখুন। এগুলো শুধু Render-এ থাকবে, GitHub-এ যাবে না।

---

## ধাপ ৪: Deploy হয়েছে কি না দেখুন

১. Deploy শুরু হলে কয়েক মিনিট অপেক্ষা করুন (প্রথমবার ৩-৫ মিনিট লাগতে পারে)
২. বামে **Logs** চাপুন, এই লেখাগুলো আসলে বুঝবেন বট চালু হয়েছে:
   ```
   🌐 keep-alive সার্ভার চলছে
   ✅ FREE Number OTP Bot চালু হচ্ছে...
   Application started
   ```
৩. উপরে আপনার বটের লিংক দেখাবে, যেমন:
   `https://free-number-bot.onrender.com`
   এই লিংকটা কপি করে রাখুন — ধাপ ৫-এ লাগবে।
৪. এবার Telegram-এ আপনার বটকে `/start` দিন। উত্তর আসলে বুঝবেন চলছে। ✅

> **ভুল হলে:** Logs-এ লাল লেখা দেখুন। বেশিরভাগ সময় `BOT_TOKEN` বা `API_TOKEN` ভুল বসানোর কারণে হয়। Environment Variables-এ গিয়ে ঠিক করে আবার Deploy করুন।

---

## ধাপ ৫: বট যাতে ঘুমিয়ে না যায় — UptimeRobot (ফ্রি)

⚠️ **ফ্রি Render-এর সীমা:** ১৫ মিনিট কেউ মেসেজ না দিলে বট ঘুমিয়ে যায়। ঘুম থেকে উঠতে প্রথম মেসেজের উত্তর আসতে ৩০-৫০ সেকেন্ড সময় লাগে। এটা ঠেকাতে UptimeRobot দিয়ে ৫ মিনিট পরপর বটকে জাগিয়ে রাখতে হয় — এটাও ফ্রি।

১. ব্রাউজারে যান: `uptimerobot.com`
২. **Sign Up Free** চাপুন, ইমেইল দিয়ে অ্যাকাউন্ট খুলুন
৩. Dashboard-এ **Add New Monitor** চাপুন
৪. এগুলো বসান:
   - **Monitor Type:** `HTTP(s)`
   - **Friendly Name:** `free-number-bot`
   - **URL:** ধাপ ৪-এ পাওয়া আপনার Render লিংক, যেমন `https://free-number-bot.onrender.com`
   - **Monitoring Interval:** `5 minutes` বেছে নিন
৫. **Create Monitor** চাপুন

ব্যস! এখন থেকে ৫ মিনিট পরপর UptimeRobot বটকে ডাকবে, বট আর ঘুমাবে না।

---

## ধাপ ৬: একটা সত্যি কথা — নম্বরের হিসাব মুছে যেতে পারে

⚠️ **এটা লুকাবো না:** Render ফ্রি প্ল্যানে বট restart বা নতুন Deploy হলে `otp.db` ফাইলটা মুছে যায়।

এর মানে:
- ইউজার কয়টা নম্বর নিয়েছে, সেই হিসাব মুছে যেতে পারে
- কার নম্বরের OTP কী ছিল, সেই হিসাবও মুছে যেতে পারে

তাই বটের হিসাবের উপর ভরসা করে থাকবেন না। এই সমস্যা শুধু ফ্রি প্ল্যানে হয়। পরে টাকা দিয়ে Render-এর Paid প্ল্যান নিলে আর এই সমস্যা থাকবে না।

---

## ❌ সমস্যা হলে

**১. বট উত্তর দেয় না / ঘুমিয়ে আছে**
- ৩০-৫০ সেকেন্ড অপেক্ষা করুন, প্রথম মেসেজে সময় লাগে
- UptimeRobot-এর Monitor চালু আছে কি না দেখুন

**২. Logs-এ `BOT_TOKEN নেই` লেখা আসে**
- Render Dashboard → আপনার Service → **Environment**-এ গিয়ে `BOT_TOKEN` ঠিক আছে কি না দেখুন

**৩. `API_TOKEN বসানো নেই` লেখা আসে**
- Environment-এ `API_TOKEN` ঠিকমতো বসেছে কি না দেখুন

**৪. `নম্বর পাওয়া যায়নি` লেখা আসে**
- ওই দেশের ওই লাইনে এখন নম্বর শেষ হতে পারে। অন্য দেশ চেষ্টা করুন। বট এখন কারণটাও দেখায় (যেমন 403)।

**৫. Render-এ Deploy ফেল করে**
- Logs পড়ুন। বেশিরভাগ সময় Build Command বা Start Command ভুল থাকে। ধাপ ৩-এর মতো করে আবার বসান।
