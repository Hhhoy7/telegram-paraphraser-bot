# Telegram Paraphraser Bot (Arabic-friendly)

بوت تليجرام يعيد صياغة العناوين والأخبار بالعربية.
الملفات الموجودة:
- bot.py  ← الكود الرئيسي للبوت
- requirements.txt ← مكتبات التشغيل
- .env.example ← مثال لملف الإعداد

### لتشغيل البوت:
1. افتح PowerShell واكتب:
   cd Desktop\telegram_paraphraser_bot

2. أنشئ البيئة:
   python -m venv .venv

3. فعّلها:
   .\.venv\Scripts\Activate.ps1

4. ثبّت المكتبات:
   python -m pip install -r requirements.txt

5. انسخ `.env.example` وسمّه `.env`
   ثم ضع توكن البوت من BotFather داخل السطر:
   TELEGRAM_TOKEN=ضع_التوكن_هنا

6. شغّل البوت:
   python bot.py
