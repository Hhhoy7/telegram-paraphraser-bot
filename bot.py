# bot.py
# -*- coding: utf-8 -*-
"""
Telegram bot that rewrites (paraphrases) news headlines and short articles in Arabic (and other languages),
with forced channel subscription.
"""

import os
import re
import time
from typing import Optional, Literal

from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from aiogram.utils.keyboard import ReplyKeyboardBuilder
import aiohttp
import asyncio

# تحميل القيم من ملف .env
load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
if not TELEGRAM_TOKEN:
    raise RuntimeError("Please set TELEGRAM_TOKEN in your .env file")

# إعدادات النماذج
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OLLAMA = os.getenv("OLLAMA", "0").strip() in {"1", "true", "True"}
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# إعدادات المستخدمين
USER_MODE: dict[int, Literal["headline", "article"]] = {}
USER_TONE: dict[int, Literal["neutral", "formal", "concise", "punchy"]] = {}
USER_LAST_TS: dict[int, float] = {}
RATE_SECONDS = int(os.getenv("RATE_SECONDS", 3))  # فترة الانتظار بين كل طلب

# ---------------------------------------------------------------------
# إعداد القناة المطلوب الاشتراك بها
CHANNEL_USERNAME = "TECH4U44"  # بدون @
CHANNEL_LINK = f"https://t.me/{CHANNEL_USERNAME}"

# ---------------------------------------------------------------------
# التحقق من الاشتراك في القناة
async def is_user_subscribed(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(f"@{CHANNEL_USERNAME}", user_id)
        return member.status in {"member", "administrator", "creator"}
    except Exception:
        return False

# ---------------------------------------------------------------------
# تعليمات النظام
SYSTEM_INSTRUCTIONS = (
    "أعد صياغة النص مع الحفاظ الصارم على الحقائق والأسماء والأرقام والتواريخ. "
    "لا تُدخل معلومات غير موجودة. إن كان في النص مصدر، اتركه. "
    "إن كان النص عنوان خبر: اجعله موجزًا ومؤثرًا. "
    "إن كان النص فقرة خبرية: حافظ على تسلسل منطقي وجمل قصيرة واضحة."
)

TONE_TO_HINT = {
    "neutral": "نبرة محايدة ومهنية.",
    "formal": "لغة فصحى رسمية.",
    "concise": "اختصر قدر الإمكان من دون حذف الحقائق.",
    "punchy": "صياغة جذّابة ومباشرة.",
}


def build_prompt(text: str, mode: str, tone: str) -> str:
    mode_hint = "" if mode == "article" else "أنتج سطرًا واحدًا كعنوان."
    tone_hint = TONE_TO_HINT.get(tone, TONE_TO_HINT["neutral"])
    return (
        f"{SYSTEM_INSTRUCTIONS}\n\n"
        f"الوضع: {('عنوان' if mode=='headline' else 'فقرة خبرية')}.\n"
        f"{mode_hint}\n"
        f"النبرة: {tone_hint}\n\n"
        f"النص:\n{text}\n\n"
        f"الإخراج فقط: الصياغة الجديدة دون شرح."
    )


async def paraphrase_with_openai(prompt: str) -> Optional[str]:
    if not OPENAI_API_KEY:
        return None
    url = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": "You are a careful rewriting assistant for news text. Preserve facts."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.4,
        "max_tokens": 300,
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(url, headers=headers, json=payload, timeout=60) as resp:
            if resp.status != 200:
                print("OpenAI error:", await resp.text())
                return None
            data = await resp.json()
            try:
                return data["choices"][0]["message"]["content"].strip()
            except Exception:
                return None


async def paraphrase_with_ollama(prompt: str) -> Optional[str]:
    if not OLLAMA:
        return None
    url = "http://localhost:11434/api/generate"
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.4}
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, timeout=120) as resp:
            if resp.status != 200:
                print("Ollama error:", await resp.text())
                return None
            data = await resp.json()
            return data.get("response", "").strip() or None


# إعادة صياغة بسيطة في حال عدم توفر API
AR_TATWEEL = "\u0640"

def simple_headline_fallback(text: str) -> str:
    t = text.replace(AR_TATWEEL, "")
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"([!؟?.,،])\1+", r"\1", t)
    t = re.sub(r"\s*[:\-—]\s*", ": ", t)
    if "،" in t:
        parts = [p.strip() for p in t.split("،")]
        if len(parts) >= 2:
            t = f"{parts[1]}، {parts[0]}"
    return t


async def paraphrase(text: str, mode: str, tone: str) -> str:
    prompt = build_prompt(text, mode, tone)
    out = await paraphrase_with_openai(prompt)
    if out:
        return out
    out = await paraphrase_with_ollama(prompt)
    if out:
        return out
    if mode == "headline":
        return simple_headline_fallback(text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------
# إعداد البوت
bot = Bot(TELEGRAM_TOKEN)
dp = Dispatcher()

def main_menu():
    kb = ReplyKeyboardBuilder()
    kb.button(text="/mode headline")
    kb.button(text="/mode article")
    kb.button(text="/tone neutral")
    kb.button(text="/tone formal")
    kb.button(text="/tone concise")
    kb.button(text="/tone punchy")
    kb.button(text="/help")
    kb.adjust(2, 2, 2, 1)
    return kb.as_markup(resize_keyboard=True)


# ---------------------------------------------------------------------
# الأوامر الأساسية

@dp.message(Command("start"))
async def cmd_start(message: Message):
    uid = message.from_user.id
    if not await is_user_subscribed(uid):
        return await message.answer(f"⚠️ لا يمكنك استخدام البوت قبل الاشتراك في القناة:\n👉 {CHANNEL_LINK}")
    USER_MODE[uid] = "headline"
    USER_TONE[uid] = "neutral"
    await message.answer(
        "👋 أهلاً بك!\nأرسل لي عنوانًا أو نصًا خبريًا وسأعيد صياغته لك.\n\n"
        "الأوامر:\n"
        "/mode headline — وضع العناوين\n"
        "/mode article — وضع الفقرات\n"
        "/tone neutral|formal|concise|punchy — اختيار النبرة\n"
        "/help — المساعدة",
        reply_markup=main_menu()
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "📘 المساعدة:\nأرسل النص مباشرة وسأعيد صياغته.\n"
        "يمكنك تغيير الوضع أو النبرة بالأوامر الموجودة في القائمة."
    )


@dp.message(Command("mode"))
async def cmd_mode(message: Message, command: CommandObject):
    uid = message.from_user.id
    if not await is_user_subscribed(uid):
        return await message.answer(f"⚠️ لا يمكنك استخدام البوت قبل الاشتراك في القناة:\n👉 {CHANNEL_LINK}")
    arg = (command.args or "").strip().lower()
    if arg not in {"headline", "article"}:
        return await message.answer("استخدم: /mode headline أو /mode article")
    USER_MODE[uid] = arg
    await message.answer(f"تم اختيار الوضع: {arg}")


@dp.message(Command("tone"))
async def cmd_tone(message: Message, command: CommandObject):
    uid = message.from_user.id
    if not await is_user_subscribed(uid):
        return await message.answer(f"⚠️ لا يمكنك استخدام البوت قبل الاشتراك في القناة:\n👉 {CHANNEL_LINK}")
    arg = (command.args or "").strip().lower()
    if arg not in {"neutral", "formal", "concise", "punchy"}:
        return await message.answer("استخدم: /tone neutral|formal|concise|punchy")
    USER_TONE[uid] = arg
    await message.answer(f"تم اختيار النبرة: {arg}")


@dp.message(F.text.len() > 0)
async def handle_text(message: Message):
    uid = message.from_user.id
    if not await is_user_subscribed(uid):
        return await message.answer(f"⚠️ لا يمكنك استخدام البوت قبل الاشتراك في القناة:\n👉 {CHANNEL_LINK}")
    now = time.time()
    if now - USER_LAST_TS.get(uid, 0) < RATE_SECONDS:
        return await message.answer("⏳ لحظة من فضلك… جرّب بعد ثوانٍ قليلة.")
    USER_LAST_TS[uid] = now
    mode = USER_MODE.get(uid, "headline")
    tone = USER_TONE.get(uid, "neutral")
    text = message.text.strip()
    if len(text) < 4:
        return await message.answer("الرجاء إرسال نص أطول قليلًا ✍️")
    try:
        rewritten = await paraphrase(text, mode, tone)
        await message.answer(rewritten)
    except Exception as e:
        print("Error:", e)
        await message.answer("حدث خطأ غير متوقع. حاول مجددًا.")


# ---------------------------------------------------------------------
if __name__ == "__main__":
    asyncio.run(dp.start_polling(bot))
