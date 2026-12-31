import asyncio
import json
import logging
import random
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BufferedInputFile,
    CallbackQuery,
    InputMediaPhoto
)
from PIL import Image, ImageDraw, ImageFont

TOKEN = "9049621457:AAEunX8kbA5lKUk41gQmOpZMv3hwF38-hQo"
TZ = ZoneInfo("Asia/Yekaterinburg")

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
dp = Dispatcher()

ADMIN_ID = 1676789577
DEFAULT_ALLOWED_USERS = {1215982877, 7446888378, 1676789577}
WHITELIST_FILE = Path("whitelist.json")


def load_allowed_users() -> set[int]:
    if WHITELIST_FILE.exists():
        try:
            data = json.loads(WHITELIST_FILE.read_text(encoding="utf-8"))
            users = {int(uid) for uid in data}
            users.add(ADMIN_ID)
            return users
        except Exception:
            pass
    users = set(DEFAULT_ALLOWED_USERS)
    users.add(ADMIN_ID)
    save_allowed_users(users)
    return users


def save_allowed_users(users: set[int]) -> None:
    users.add(ADMIN_ID)
    WHITELIST_FILE.write_text(
        json.dumps(sorted(users), ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


ALLOWED_USERS = load_allowed_users()


def is_allowed(user_id: int | None) -> bool:
    return user_id is not None and user_id in ALLOWED_USERS


def is_admin(user_id: int | None) -> bool:
    return user_id == ADMIN_ID


class GenState(StatesGroup):
    waiting_for_date = State()
    waiting_for_time = State()


main_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="⚡️ Сгенерировать чеки")]],
    resize_keyboard=True
)


def get_date_keyboard():
    today_str = datetime.now(TZ).strftime("%d.%m.%Y")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"📅 Сегодня ({today_str})", callback_data=f"date_{today_str}")],
        [InlineKeyboardButton(text="✏️ Ввести другую дату", callback_data="date_custom")]
    ])


def get_time_keyboard():
    now_str = datetime.now(TZ).strftime("%H:%M")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⏰ Текущее время ({now_str})", callback_data=f"time_{now_str}")],
        [InlineKeyboardButton(text="✏️ Ввести другое время", callback_data="time_custom")]
    ])


def generate_bank_state(user_date: str, user_time: str) -> dict:
    first_names = [
        "Александр", "Дмитрий", "Максим", "Артём", "Никита", "Иван", "Даниил", "Егор", "Кирилл", "Роман",
        "Виктория", "Анастасия", "Дарья", "Мария", "Екатерина", "Полина", "София", "Ксения", "Алина", "Валерия"
    ]
    last_initials = [
        "А.", "Б.", "В.", "Г.", "Д.", "Е.", "Ж.", "З.", "И.", "К.",
        "Л.", "М.", "Н.", "О.", "П.", "Р.", "С.", "Т.", "У.", "Ф.", "Х.", "Ч.", "Ш.", "Э.", "Ю."
    ]
    months_gen = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
    purchase_templates = [
        {"name": "Магнит", "category": "Супермаркеты", "min": 90, "max": 520, "bg": "#E31E24", "color": "#FFFFFF", "letter": "М", "card": "Black", "kopecks": True, "weight": 32},
        {"name": "Монетка", "category": "Супермаркеты", "min": 85, "max": 460, "bg": "#FF6B00", "color": "#FFFFFF", "letter": "М", "card": "Black", "kopecks": True, "weight": 32},
        {"name": "ТК - Челябинская область QR", "category": "Местный транспорт", "min": 46, "max": 46, "bg": "#06C8A6", "color": "#FFFFFF", "isBus": True, "card": "Black", "kopecks": False, "weight": 18},
        {"name": "Ozon", "category": "Маркетплейсы", "min": 190, "max": 850, "bg": "#005BFF", "color": "#FFFFFF", "letter": "O", "card": "Black", "kopecks": False, "weight": 12},
        {"name": "WILDBERRIES", "category": "Маркетплейсы", "min": 240, "max": 980, "bg": "#CB11AB", "color": "#FFFFFF", "letter": "WB", "card": "Black", "kopecks": False, "weight": 6}
    ]
    weights = [item["weight"] for item in purchase_templates]

    try:
        base_dt = datetime.strptime(f"{user_date} {user_time}", "%d.%m.%Y %H:%M")
    except ValueError:
        base_dt = datetime.now(TZ)

    from datetime import timedelta

    def day_title(days_ago: int) -> str:
        if days_ago == 0:
            return "Сегодня"
        if days_ago == 1:
            return "Вчера"
        d = base_dt - timedelta(days=days_ago)
        return f"{d.day} {months_gen[d.month - 1]}"

    chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    used_persons = set()
    operations = []

    sbp_id = "A631013" + "".join(random.choice(chars) for _ in range(18))
    receipt_num = f"Квитанция № 1-{random.randint(100, 999)}-{random.randint(100, 999)}-{random.randint(100, 999)}"

    last_bus = {
        "dayName": "Сегодня",
        "dateStr": user_date,
        "time": user_time,
        "name": "ТК - Челябинская область QR",
        "detailTitle": "ТК - Челябинская область QR",
        "category": "Местный транспорт",
        "mccLabel": "Местный транспорт • МСС 4111",
        "type": "expense",
        "amount": 46,
        "bg": "#06C8A6",
        "color": "#FFFFFF",
        "isBus": True,
        "card": "Black",
        "pending": False,
        "isLatest": True,
        "hasReceipt": True,
        "sbpId": sbp_id,
        "receiptNum": receipt_num
    }

    for day in range(14):
        d_name = day_title(day)
        d_str = (base_dt - timedelta(days=day)).strftime("%d.%m.%Y")
        total_for_day = random.randint(1, 3)
        day_list = []

        if day == 0:
            day_list.append(last_bus)

        extra_count = max(0, total_for_day - 1) if day == 0 else total_for_day
        for _ in range(extra_count):
            is_transfer = random.random() < 0.45
            hh = f"{random.randint(9, max(10, base_dt.hour) if day == 0 else 21):02d}"
            mm = f"{random.randint(0, 59):02d}"
            if not is_transfer:
                tpl = random.choices(purchase_templates, weights=weights, k=1)[0]
                raw_amount = random.randint(tpl["min"], tpl["max"])
                if tpl["kopecks"] and raw_amount > 10:
                    raw_amount = round(raw_amount + 0.98, 2)
                day_list.append({
                    "dayName": d_name,
                    "dateStr": d_str,
                    "time": f"{hh}:{mm}",
                    "name": tpl["name"],
                    "detailTitle": tpl["name"],
                    "category": tpl["category"],
                    "mccLabel": tpl["category"],
                    "type": "expense",
                    "amount": raw_amount,
                    "bg": tpl["bg"],
                    "color": tpl["color"],
                    "isBus": bool(tpl.get("isBus", False)),
                    "letter": tpl.get("letter", ""),
                    "card": tpl["card"],
                    "pending": False,
                    "isLatest": False,
                    "hasReceipt": False
                })
            else:
                person_type = "income" if random.random() < 0.5 else "transfer"
                for _ in range(50):
                    full_name = f"{random.choice(first_names)} {random.choice(last_initials)}"
                    key = f"{person_type}:{full_name}"
                    if key not in used_persons:
                        used_persons.add(key)
                        break
                parts = full_name.split(" ")
                initials = parts[0][0] + parts[1][0]
                if person_type == "income":
                    day_list.append({
                        "dayName": d_name,
                        "dateStr": d_str,
                        "time": f"{hh}:{mm}",
                        "name": full_name,
                        "detailTitle": full_name,
                        "category": "Переводы",
                        "mccLabel": "Переводы",
                        "type": "income",
                        "amount": random.randint(200, 1450),
                        "bg": "#1E3A2F",
                        "color": "#30D158",
                        "isArrowDown": True,
                        "letter": initials,
                        "card": "Black",
                        "pending": False,
                        "isLatest": False,
                        "hasReceipt": False
                    })
                else:
                    day_list.append({
                        "dayName": d_name,
                        "dateStr": d_str,
                        "time": f"{hh}:{mm}",
                        "name": full_name,
                        "detailTitle": full_name,
                        "category": "Переводы",
                        "mccLabel": "Переводы",
                        "type": "transfer",
                        "amount": random.randint(110, 780),
                        "bg": "#3A3A3C",
                        "color": "#FFFFFF",
                        "letter": initials,
                        "card": "Black",
                        "pending": False,
                        "isLatest": False,
                        "hasReceipt": False
                    })

        if day == 0:
            rest = sorted([x for x in day_list if not x.get("isLatest")], key=lambda x: x["time"], reverse=True)
            operations.extend([last_bus] + rest)
        else:
            day_list.sort(key=lambda x: x["time"], reverse=True)
            operations.extend(day_list)

    months_in = ["январе", "феврале", "марте", "апреле", "мае", "июне", "июля", "августе", "сентябре", "октябре", "ноябре", "декабре"]
    return {
        "snapshotId": f"{base_dt.strftime('%Y%m%d%H%M%S')}_{random.randint(100000, 999999)}",
        "balance": random.randint(300, 4000),
        "cashback": random.randint(12, 185) if random.random() > 0.4 else 0,
        "monthLabel": months_in[base_dt.month - 1],
        "userDate": user_date,
        "userTime": user_time,
        "operations": operations
    }


def build_html_snapshot(user_date: str, user_time: str) -> bytes:
    html_path = Path("Т-БАНК.html")
    html_text = html_path.read_text(encoding="utf-8")
    state = generate_bank_state(user_date, user_time)
    state_json = json.dumps(state, ensure_ascii=False)
    placeholder = "window.__FROZEN_STATE__ = null;"
    replacement = f"window.__FROZEN_STATE__ = {state_json};"
    if placeholder in html_text:
        html_text = html_text.replace(placeholder, replacement, 1)
    else:
        html_text = html_text.replace("<script>", f"<script>\n    {replacement}\n", 1)
    return html_text.encode("utf-8")


def process_all_images_in_memory(user_date: str, user_time: str):
    font_status = ImageFont.truetype("GreaterTheory.otf", size=47)
    font_inter_med = ImageFont.truetype("Inter-Medium.otf", size=19)
    font_inter_small = ImageFont.truetype("Inter-Medium.otf", size=17)
    font_inter_receipt = ImageFont.truetype("Inter-Regular.otf", size=29)
    font_fio = ImageFont.truetype("Inter-Bold.otf", size=17.93)

    fios = [
        "Кузьмин Константин Александрович",
        "Лебедев Александр Михайлович",
        "Григорьев Алексей Вадимович",
        "Панков Станислав Артёмович",
        "Ермаков Марсель Андреевич"
    ]
    random_fio = random.choice(fios) + ":"

    img1 = Image.open("template_doc.png")
    draw1 = ImageDraw.Draw(img1)
    draw1.text((130, 65), user_time, fill=(255, 255, 255), font=font_status)
    draw1.text((119, 763), user_date, fill=(0, 0, 0), font=font_inter_med)
    table_datetime_str = f"{user_date} {user_time}"
    draw1.text((124, 1220), table_datetime_str, fill=(0, 0, 0), font=font_inter_small)
    draw1.text((652, 1053), random_fio, fill=(0, 0, 0), font=font_fio)

    bio1 = BytesIO()
    bio1.name = "result_doc.png"
    img1.save(bio1, "PNG")
    bio1.seek(0)

    img2 = Image.open("template_receipt.png")
    draw2 = ImageDraw.Draw(img2)
    draw2.text((130, 65), user_time, fill=(255, 255, 255), font=font_status)
    receipt_datetime_str = f"{user_date} {user_time}"
    draw2.text((100, 605), receipt_datetime_str, fill=(120, 120, 120), font=font_inter_receipt)

    bio2 = BytesIO()
    bio2.name = "result_receipt.png"
    img2.save(bio2, "PNG")
    bio2.seek(0)

    return bio1.read(), bio2.read()


@dp.message(Command("allow"))
async def cmd_allow(message: Message):
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Использование: /allow <ID пользователя>")
        return
    target_id = int(parts[1].strip())
    ALLOWED_USERS.add(target_id)
    save_allowed_users(ALLOWED_USERS)
    await message.answer(f"✅ Пользователь {target_id} добавлен в белый список.")


@dp.message(Command("unallow"))
async def cmd_unallow(message: Message):
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Использование: /unallow <ID пользователя>")
        return
    target_id = int(parts[1].strip())
    if target_id == ADMIN_ID:
        await message.answer("❌ Нельзя убрать самого себя из белого списка.")
        return
    ALLOWED_USERS.discard(target_id)
    save_allowed_users(ALLOWED_USERS)
    await message.answer(f"🗑 Пользователь {target_id} удалён из белого списка.")


@dp.message(Command("whitelist"))
async def cmd_whitelist(message: Message):
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    lines = "\n".join(f"• {uid}" for uid in sorted(ALLOWED_USERS))
    await message.answer(f"📋 Белый список:\n{lines}")


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    if not is_allowed(message.from_user.id if message.from_user else None):
        return
    await state.clear()
    await message.answer(
        "👋 Привет! Это бот для генерации чеков.\n\nНажми кнопку ниже, чтобы начать:",
        reply_markup=main_kb
    )


@dp.message(F.text == "⚡️ Сгенерировать чеки")
async def start_generation(message: Message, state: FSMContext):
    if not is_allowed(message.from_user.id if message.from_user else None):
        return
    await state.clear()
    await message.answer(
        "📅 Шаг 1 из 2: Выберите дату или введите её вручную:",
        reply_markup=get_date_keyboard()
    )
    await state.set_state(GenState.waiting_for_date)


@dp.callback_query(F.data.startswith("date_"))
async def callback_date(callback: CallbackQuery, state: FSMContext):
    if not is_allowed(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return
    action = callback.data.split("_")[1]
    if action == "custom":
        await callback.message.answer("✏️ Введите желаемую дату в формате ДД.ММ.ГГГГ (например, 18.11.2026):")
    else:
        selected_date = action
        await state.update_data(user_date=selected_date)
        await callback.message.answer(
            f"✅ Дата выбрана: {selected_date}\n\n⏰ Шаг 2 из 2: Выберите время:",
            reply_markup=get_time_keyboard()
        )
        await state.set_state(GenState.waiting_for_time)
    await callback.answer()


@dp.message(GenState.waiting_for_date)
async def process_custom_date(message: Message, state: FSMContext):
    if not is_allowed(message.from_user.id if message.from_user else None):
        return
    user_date = message.text.strip()
    await state.update_data(user_date=user_date)
    await message.answer(
        f"✅ Дата принята: {user_date}\n\n⏰ Шаг 2 из 2: Выберите время:",
        reply_markup=get_time_keyboard()
    )
    await state.set_state(GenState.waiting_for_time)


@dp.callback_query(F.data.startswith("time_"))
async def callback_time(callback: CallbackQuery, state: FSMContext):
    if not is_allowed(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return
    action = callback.data.split("_")[1]
    if action == "custom":
        await callback.message.answer("✏️ Введите желаемое время в формате ЧЧ:MM (например, 16:45):")
    else:
        user_time = action
        data = await state.get_data()
        user_date = data.get("user_date")
        if not user_date:
            user_date = datetime.now(TZ).strftime("%d.%m.%Y")
        status_msg = await callback.message.answer("⏳ Генерирую чеки...")
        await generate_and_send(status_msg, user_date, user_time, state)
    await callback.answer()


@dp.message(GenState.waiting_for_time)
async def process_custom_time(message: Message, state: FSMContext):
    if not is_allowed(message.from_user.id if message.from_user else None):
        return
    user_time = message.text.strip()
    data = await state.get_data()
    user_date = data.get("user_date")
    if not user_date:
        user_date = datetime.now(TZ).strftime("%d.%m.%Y")
    status_msg = await message.answer("⏳ Генерирую чеки...")
    await generate_and_send(status_msg, user_date, user_time, state)


@dp.callback_query()
async def fallback_callback(callback: CallbackQuery, state: FSMContext):
    if not is_allowed(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return
    await callback.answer()
    await state.clear()


async def generate_and_send(message: Message, user_date: str, user_time: str, state: FSMContext):
    try:
        img_bytes1, img_bytes2 = await asyncio.to_thread(process_all_images_in_memory, user_date, user_time)
        media_group = [
            InputMediaPhoto(media=BufferedInputFile(img_bytes1, filename="doc.png")),
            InputMediaPhoto(media=BufferedInputFile(img_bytes2, filename="receipt.png"))
        ]
        await message.answer_media_group(media=media_group)
        if Path("Т-БАНК.html").exists():
            html_bytes = await asyncio.to_thread(build_html_snapshot, user_date, user_time)
            await message.answer_document(document=BufferedInputFile(html_bytes, filename="Т-БАНК.html"))
    except Exception as e:
        await message.answer(f"❌ Произошла ошибка при генерации: {e}", reply_markup=main_kb)
        print(f"Ошибка: {e}")
    await state.clear()


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())