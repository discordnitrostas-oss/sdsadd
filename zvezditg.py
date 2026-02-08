import asyncio
import json
import os
import time

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder

# ================== НАСТРОЙКИ ==================

BOT_TOKEN = "8210500922:AAFFqBlU-6pMnWBdGWYH940i1ay6BpJs2Pg"
ADMIN_ID = 7564214415

CARD_NUMBER = "2204 3203 9312 7750"
CARD_HOLDER = "LEONID L."

STAR_PACKS = {
    100: 160,
    150: 240,
    200: 310,
    250: 380,
    300: 460
}

USERS_FILE = "users.json"
PROMO_FILE = "promos.json"
TICKETS_FILE = "tickets.json"
PAYMENTS_FILE = "payments.json"
PURCHASES_FILE = "purchases.json"

# ================== BOT ==================

bot = Bot(BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ================== STORAGE ==================

def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

USERS = load(USERS_FILE, {})
PROMOS = load(PROMO_FILE, {})
TICKETS = load(TICKETS_FILE, {})
PAYMENTS = load(PAYMENTS_FILE, {})
PURCHASES = load(PURCHASES_FILE, {})

def get_user(uid: int):
    uid = str(uid)
    if uid not in USERS:
        USERS[uid] = {"balance": 0, "history": []}
        save(USERS_FILE, USERS)
    return USERS[uid]

# ================== FSM ==================

class BuyFSM(StatesGroup):
    username = State()

class PaymentFSM(StatesGroup):
    amount = State()
    proof = State()

class TicketFSM(StatesGroup):
    text = State()

# ================== KEYBOARDS ==================

def main_kb(uid):
    kb = [
        [InlineKeyboardButton(text="⭐ Купить", callback_data="buy")],
        [InlineKeyboardButton(text="💳 Пополнить", callback_data="pay")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile")],
        [InlineKeyboardButton(text="🎫 Поддержка", callback_data="ticket")]
    ]
    if uid == ADMIN_ID:
        kb.append([InlineKeyboardButton(text="👑 Админ", callback_data="admin")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

def buy_kb():
    kb = []
    for stars, price in STAR_PACKS.items():
        kb.append([
            InlineKeyboardButton(
                text=f"{stars} ⭐ — {price} ₽",
                callback_data=f"buy_{stars}"
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=kb)

def purchase_admin_kb(pid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"buy_ok_{pid}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"buy_no_{pid}")
    ]])

# ================== START ==================

@dp.message(Command("start"))
async def start(m: Message):
    get_user(m.from_user.id)
    await m.answer("👋 Добро пожаловать", reply_markup=main_kb(m.from_user.id))

# ================== PROFILE ==================

@dp.callback_query(F.data == "profile")
async def profile(c: CallbackQuery):
    u = get_user(c.from_user.id)
    await c.message.answer(f"Баланс: {u['balance']} ₽")
    await c.answer()

# ================== BUY ==================

@dp.callback_query(F.data == "buy")
async def buy(c: CallbackQuery):
    await c.message.answer("Выберите пакет:", reply_markup=buy_kb())
    await c.answer()

@dp.callback_query(F.data.regexp(r"^buy_\d+$"))
async def buy_pack(c: CallbackQuery, state: FSMContext):

    stars = int(c.data.split("_")[1])

    price = STAR_PACKS[stars]

    u = get_user(c.from_user.id)

    if u["balance"] < price:
        await c.message.answer("❌ Недостаточно средств")
        return

    u["balance"] -= price
    save(USERS_FILE, USERS)

    await state.set_state(BuyFSM.username)
    await state.update_data(stars=stars, price=price)

    await c.message.answer("✍️ Напиши свой юзер (@username), чтобы получить звезды")
    await c.answer()

@dp.message(BuyFSM.username)
async def buy_username(m: Message, state: FSMContext):

    data = await state.get_data()
    pid = str(int(time.time()))

    PURCHASES[pid] = {
        "user": m.from_user.id,
        "username": m.text,
        "stars": data["stars"],
        "price": data["price"],
        "status": "pending"
    }

    save(PURCHASES_FILE, PURCHASES)

    await bot.send_message(
        ADMIN_ID,
        f"⭐ ПОКУПКА #{pid}\n"
        f"👤 ID: {m.from_user.id}\n"
        f"🔗 Юзер: {m.text}\n"
        f"⭐ {data['stars']} звезд\n"
        f"💰 {data['price']} ₽",
        reply_markup=purchase_admin_kb(pid)
    )

    await m.answer("⏳ Заявка отправлена\n⭐ Звезды придут в течение 2–5 минут")
    await state.clear()

# ================== BUY ADMIN ==================

@dp.callback_query(F.data.startswith("buy_ok_"))
async def buy_ok(c: CallbackQuery):

    pid = c.data.split("_")[-1]

    if pid not in PURCHASES:
        await c.answer("Покупка не найдена", show_alert=True)
        return

    p = PURCHASES[pid]
    p["status"] = "ok"

    save(PURCHASES_FILE, PURCHASES)

    await bot.send_message(
        p["user"],
        "✅ Покупка подтверждена\n⭐ Звезды будут начислены в течение 2–5 минут"
    )

    await c.message.edit_text("✅ Покупка подтверждена")
    await c.answer()

@dp.callback_query(F.data.startswith("buy_no_"))
async def buy_no(c: CallbackQuery):

    pid = c.data.split("_")[-1]

    if pid not in PURCHASES:
        await c.answer("Покупка не найдена", show_alert=True)
        return

    p = PURCHASES[pid]
    u = get_user(p["user"])

    u["balance"] += p["price"]
    p["status"] = "rejected"

    save(USERS_FILE, USERS)
    save(PURCHASES_FILE, PURCHASES)

    await bot.send_message(p["user"], "❌ Покупка отклонена, средства возвращены")

    await c.message.edit_text("❌ Покупка отклонена")
    await c.answer()

# ================== PAYMENT ANY SUM ==================

@dp.callback_query(F.data == "pay")
async def pay_start(c: CallbackQuery, state: FSMContext):
    await state.set_state(PaymentFSM.amount)
    await c.message.answer("💳 Введите сумму пополнения:")
    await c.answer()

@dp.message(PaymentFSM.amount)
async def pay_amount(m: Message, state: FSMContext):

    if not m.text.isdigit():
        await m.answer("❌ Введите число")
        return

    amount = int(m.text)

    if amount < 10:
        await m.answer("❌ Минимум 10 ₽")
        return

    await state.update_data(amount=amount)
    await state.set_state(PaymentFSM.proof)

    await m.answer(
        f"💳 Переведите {amount} ₽\n\n"
        f"🏦 {CARD_NUMBER}\n"
        f"👤 {CARD_HOLDER}\n\n"
        "📸 Отправьте чек"
    )

@dp.message(PaymentFSM.proof)
async def pay_proof(m: Message, state: FSMContext):

    data = await state.get_data()
    amount = data["amount"]

    pid = str(int(time.time()))

    PAYMENTS[pid] = {
        "user": m.from_user.id,
        "amount": amount,
        "status": "pending"
    }

    save(PAYMENTS_FILE, PAYMENTS)

    file_id = None
    if m.photo:
        file_id = m.photo[-1].file_id
    elif m.document:
        file_id = m.document.file_id

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"pay_ok_{pid}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"pay_no_{pid}")
    ]])

    text = (
        f"💳 ПОПОЛНЕНИЕ #{pid}\n"
        f"👤 ID: {m.from_user.id}\n"
        f"💰 {amount} ₽"
    )

    if file_id:
        await bot.send_photo(ADMIN_ID, file_id, caption=text, reply_markup=kb)
    else:
        await bot.send_message(ADMIN_ID, text, reply_markup=kb)

    await m.answer("⏳ Платёж отправлен на проверку")
    await state.clear()

# ================== PAYMENT ADMIN ==================

@dp.callback_query(F.data.startswith("pay_ok_"))
async def pay_ok(c: CallbackQuery):

    pid = c.data.split("_")[-1]

    if pid not in PAYMENTS:
        await c.answer("Платёж не найден", show_alert=True)
        return

    pay = PAYMENTS[pid]
    user = get_user(pay["user"])

    user["balance"] += pay["amount"]
    pay["status"] = "ok"

    save(USERS_FILE, USERS)
    save(PAYMENTS_FILE, PAYMENTS)

    await bot.send_message(
        pay["user"],
        f"✅ Пополнение подтверждено\n💰 +{pay['amount']} ₽"
    )

    try:
        await c.message.edit_caption("✅ Пополнение подтверждено")
    except:
        await c.message.edit_text("✅ Пополнение подтверждено")

    await c.answer()

@dp.callback_query(F.data.startswith("pay_no_"))
async def pay_no(c: CallbackQuery):

    pid = c.data.split("_")[-1]

    if pid not in PAYMENTS:
        await c.answer("Платёж не найден", show_alert=True)
        return

    PAYMENTS[pid]["status"] = "rejected"
    save(PAYMENTS_FILE, PAYMENTS)

    await bot.send_message(
        PAYMENTS[pid]["user"],
        "❌ Платёж отклонён"
    )

    try:
        await c.message.edit_caption("❌ Пополнение отклонено")
    except:
        await c.message.edit_text("❌ Пополнение отклонено")

    await c.answer()

# ================== RUN ==================

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
