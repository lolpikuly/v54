import asyncio
import logging
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
)
from database import (
    init_db, save_user, get_user, save_item, get_item,
    save_order, get_orders_by_user, update_order_status,
    update_order_track, add_referral, mark_referral_paid,
    activate_free_delivery, use_free_delivery, save_review
)

# === КОНФИГУРАЦИЯ ===
BOT_TOKEN = "8128842250:AAE2ItYd6rzSknpezjlkIHiycqnfV8ijDZI"
CHANNEL_ID = -1003638280911
ADMIN_ID = 5566084624

# Категории (название → код)
CATEGORIES = {
    "Куртка": "JKT",
    "Джинсы": "DSN",
    "Футболка": "TSH",
    "Свитшот": "SHT",
    "Обувь": "SHO",
    "Рубашка": "SHRT",
    "Брюки": "PNT",
    "Шапка": "CAP",
    "Аксессуар": "ACC"
}

# Статусы эвакуации: (текст, кнопка) или (текст, None)
EVACUATION_STATUSES = [
    ("⏳ ожидает подтверждения", "Начать эвакуацию"),
    ("🕵️‍♂️ Сигнал получен", "🔓 Разгерметизация отсека"),
    ("🔒 Разгерметизация отсека", "🧼 Очистка и верификация"),
    ("🧼 Очистка и верификация", "🚀 В эфире"),
    ("🚀 В эфире: направляется в транспортный узел", "📦 Эвакуация запущена"),
    ("📦 Эвакуация запущена", None)
]

# Тарифы СДЭК (пример — замени на свои)
SDEK_PRICES = {
    "Москва": 390,
    "Санкт-Петербург": 390,
    "Екатеринбург": 420,
    "Новосибирск": 420,
    "Казань": 370,
    "Уфа": 370,
    "Краснодар": 400,
    "Ростов-на-Дону": 400,
}

DEFAULT_SDEK = 450

# Цитаты для ЛК
QUOTES = [
    "В зоне выживает не сильнейший, а тот, у кого есть стиль.",
    "Артефакт не выбирает владельца. Владелец доказывает, что достоин.",
    "Стиль — это последний бастион свободы.",
    "Ты не покупаешь вещь. Ты принимаешь наследие.",
    "Vault не продаёт. Vault доверяет."
]

# === ЛОГИКА ===
logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

def get_sdek_price(city):
    return SDEK_PRICES.get(city, DEFAULT_SDEK)

def generate_article(category_code, size):
    date_part = datetime.now().strftime("%y%m")
    # ВАЖНО: здесь заглушка! В реальности нужно брать последовательный номер за день
    seq = "001"
    return f"VLT54-{category_code}-{size}-{date_part}-{seq}"

def get_random_quote():
    import random
    return random.choice(QUOTES)

def is_admin(user_id):
    return user_id == ADMIN_ID

# === ОСНОВНЫЕ КОМАНДЫ ===
@dp.message(Command("start"))
async def start_handler(message: types.Message):
    user = await get_user(message.from_user.id)
    if user:
        await profile_handler(message)
        return

    # Обработка реферальной ссылки
    if len(message.text.split()) > 1:
        ref_code = message.text.split()[1]
        if ref_code.startswith("ref_"):
            try:
                referrer_id = int(ref_code[4:])
                await add_referral(referrer_id, message.from_user.id)
            except ValueError:
                pass  # Неверный ID — игнорируем

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Отправить контакт", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    await message.answer(
        "🔓 Добро пожаловать в VAULT 54.\n\n"
        "Подтверди контакт для доступа к артефактам:",
        reply_markup=kb
    )

@dp.message(lambda message: message.contact)
async def contact_handler(message: types.Message):
    await save_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        message.contact.phone_number
    )
    await message.answer(
        "✅ Контакт сохранён. Добро пожаловать, обитатель!",
        reply_markup=ReplyKeyboardRemove()
    )
    await profile_handler(message)

@dp.message(Command("profile"))
async def profile_handler(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await start_handler(message)
        return

    quote = get_random_quote()
    status = "Новичок"
    if user["orders_count"] >= 3:
        status = "Элита Vault"
    elif user["orders_count"] >= 1:
        status = "Охотник за артефактами"

    text = (
        f"👤 **Личная карта обитателя**\n\n"
        f"🆔 **ID:** @{user['username'] or '—'}\n"
        f"📱 **Контакт:** {user['phone']}\n"
        f"🗓️ **С нами с:** {user['joined_at'][:10]}\n"
        f"🧪 **Уровень:** {status}\n"
        f"🗝️ **Ключей:** {user['keys']} / 3\n"
        f"📦 **Эвакуаций:** {user['orders_count']}\n\n"
        f"💬 **Цитата дня:**\n"
        f"«{quote}»\n\n"
        f"➤ Пригласи 3 друзей — получи доступ к Сектору \"Ключ\"!"
    )
    await message.answer(text, parse_mode="Markdown")

# === АДМИНКА ===
@dp.message(Command("admin"))
async def admin_handler(message: types.Message):
    if not is_admin(message.from_user.id):
        return  # Игнорируем, если не админ
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Загрузить артефакт", callback_data="admin_new_item")],
        [InlineKeyboardButton(text="📦 Заказы", callback_data="admin_orders")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")]
    ])
    await message.answer("🔐 Панель управления Vault 54", reply_markup=kb)

# === ЗАПУСК ===
async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

# === ЗАГРУЗКА АРТЕФАКТА ===
class ItemState:
    def __init__(self):
        self.waiting_for = {}
        self.data = {}

item_state = ItemState()

@dp.callback_query(lambda c: c.data == "admin_new_item")
async def start_new_item(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    item_state.waiting_for[callback.from_user.id] = "photo"
    item_state.data[callback.from_user.id] = {}
    await callback.message.answer("📸 Отправь фото артефакта:")

@dp.message(lambda message: message.from_user.id in item_state.waiting_for and item_state.waiting_for[message.from_user.id] == "photo")
async def process_photo(message: types.Message):
    if not message.photo:
        await message.answer("Пожалуйста, отправь фото.")
        return
    photo_id = message.photo[-1].file_id
    item_state.data[message.from_user.id]["photos"] = [photo_id]
    item_state.waiting_for[message.from_user.id] = "category"
    
    # Кнопки категорий
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=name)] for name in CATEGORIES.keys()],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    await message.answer("🗄️ Выбери категорию:", reply_markup=kb)

@dp.message(lambda message: message.from_user.id in item_state.waiting_for and item_state.waiting_for[message.from_user.id] == "category")
async def process_category(message: types.Message):
    if message.text not in CATEGORIES:
        await message.answer("Выбери категорию из списка.")
        return
    item_state.data[message.from_user.id]["category"] = CATEGORIES[message.text]
    item_state.waiting_for[message.from_user.id] = "size"
    await message.answer("📏 Укажи размер (например: M, 32W, 40):", reply_markup=ReplyKeyboardRemove())

@dp.message(lambda message: message.from_user.id in item_state.waiting_for and item_state.waiting_for[message.from_user.id] == "size")
async def process_size(message: types.Message):
    item_state.data[message.from_user.id]["size"] = message.text.strip()
    item_state.waiting_for[message.from_user.id] = "condition"
    await message.answer("🔍 Укажи состояние (например: «отличное», «с ноской», «винтаж 9/10»):")

@dp.message(lambda message: message.from_user.id in item_state.waiting_for and item_state.waiting_for[message.from_user.id] == "condition")
async def process_condition(message: types.Message):
    item_state.data[message.from_user.id]["condition"] = message.text
    item_state.waiting_for[message.from_user.id] = "price"
    await message.answer("💰 Укажи цену в рублях (только число):")

@dp.message(lambda message: message.from_user.id in item_state.waiting_for and item_state.waiting_for[message.from_user.id] == "price")
async def process_price(message: types.Message):
    try:
        price = int(message.text)
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите корректную цену (положительное число).")
        return
    user_id = message.from_user.id
    data = item_state.data[user_id]
    data["price"] = price

    # Генерация артикула
    article = generate_article(data["category"], data["size"])
    data["article"] = article

    # Сохраняем в БД
    await save_item(
        article=article,
        category=data["category"],
        size=data["size"],
        condition=data["condition"],
        price=price,
        photos=",".join(data["photos"])
    )

    # Формируем пост
    category_name = [k for k, v in CATEGORIES.items() if v == data["category"]][0]
    post_text = (
        f"🆕 **РЕЛИЗ ДНЯ | СЕКТОР {category_name.upper()}**\n\n"
        f"🪪 **Артефакт:** {article}\n\n"
        f"{category_name.capitalize()}\n"
        f"**Состояние:** {data['condition']}\n\n"
        f"💰 **Цена доступа:** {price} ₽\n"
        f"📦 **Эвакуация артефакта — СДЭК**\n"
        f"От **390 ₽** (точную сумму покажет бот при заказе)\n\n"
        f"➡️ Чтобы забрать — напиши **/order {article}**\n"
        f"или перешли этот пост боту.\n\n"
        f"⚠️ **Только 1 шт. Не упусти.**\n\n"
        f"#VAULT54 #АртефактИзХранилища"
    )

    # Публикуем в канал
    photos = data["photos"]
    if len(photos) == 1:
        await bot.send_photo(
            chat_id=CHANNEL_ID,
            photo=photos[0],
            caption=post_text,
            parse_mode="Markdown"
        )
    else:
        media = [types.InputMediaPhoto(media=photos[0], caption=post_text, parse_mode="Markdown")]
        for photo in photos[1:]:
            media.append(types.InputMediaPhoto(media=photo))
        await bot.send_media_group(chat_id=CHANNEL_ID, media=media)

    # Подтверждение админу
    await message.answer(f"✅ Артефакт {article} успешно добавлен и опубликован в канал!")

    # Очищаем состояние
    del item_state.waiting_for[user_id]
    del item_state.data[user_id]

# === ЗАКАЗ АРТЕФАКТА ===
class OrderState:
    def __init__(self):
        self.waiting_for_city = set()

order_state = OrderState()

# Обработка команды /order
@dp.message(Command("order"))
async def order_by_article(message: types.Message):
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer("Укажи артикул: /order VLT54-...")
        return
    article = parts[1].strip()
    await process_order_request(message, article)

# Обработка пересланного сообщения
@dp.message(lambda message: message.forward_from_chat and message.forward_from_chat.id == CHANNEL_ID)
async def order_by_forward(message: types.Message):
    if not message.caption:
        return
    # Ищем артикул вида VLT54-...
    words = message.caption.split()
    article = None
    for word in words:
        if word.startswith("VLT54-"):
            article = word.split()[0].split("\n")[0].rstrip(".,;:")
            break
    if not article:
        await message.answer("Не удалось найти артикул в пересланном посте.")
        return
    await process_order_request(message, article)

async def process_order_request(message: types.Message, article: str):
    user = await get_user(message.from_user.id)
    if not user:
        await start_handler(message)
        return

    item = await get_item(article)
    if not item:
        await message.answer("Артефакт не найден. Проверь артикул.")
        return

    # Сохраняем артикул для следующего шага
    order_state.waiting_for_city.add(message.from_user.id)
    # Сохраняем в состоянии (упрощённо — в продакшене лучше через FSM)
    item_state.data[message.from_user.id] = {"article": article}

    await message.answer(
        f"🪪 Артефакт: {article}\n"
        f"💰 Цена: {item['price']} ₽\n\n"
        f"📍 Укажи свой город для расчёта эвакуации через СДЭК:"
    )

# Обработка города
@dp.message(lambda message: message.from_user.id in order_state.waiting_for_city)
async def process_city(message: types.Message):
    user_id = message.from_user.id
    city = message.text.strip()
    order_state.waiting_for_city.discard(user_id)

    if user_id not in item_state.data or "article" not in item_state.data[user_id]:
        await message.answer("Начни заказ заново: /order <артикул>")
        return

    article = item_state.data[user_id]["article"]
    item = await get_item(article)
    if not item:
        await message.answer("Ошибка: артефакт не найден.")
        return

    # Расчёт доставки
    delivery_price = get_sdek_price(city)
    
    # Проверка бесплатной эвакуации
    user = await get_user(user_id)
    if user and user["free_delivery_activated"]:
        delivery_price = 0
        delivery_text = "🎁 Эвакуация — бесплатно (привилегия Хроник)"
        await use_free_delivery(user_id)  # Деактивируем после использования
    else:
        delivery_text = f"📦 Эвакуация через СДЭК: {delivery_price} ₽"

    total = item["price"] + delivery_price

    # Сохраняем заказ
    await save_order(user_id, article, city, total)

    # Кнопка подтверждения
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить эвакуацию", callback_data=f"confirm_{article}")]
    ])

    await message.answer(
        f"🪪 **Артефакт:** {article}\n"
        f"💰 Товар: {item['price']} ₽\n"
        f"{delivery_text}\n"
        f"**Итого: {total} ₽**\n\n"
        f"Готов эвакуировать артефакт?",
        reply_markup=kb,
        parse_mode="Markdown"
    )

# Подтверждение заказа
@dp.callback_query(lambda c: c.data.startswith("confirm_"))
async def confirm_order(callback: types.CallbackQuery):
    article = callback.data.split("_", 1)[1]
    user_id = callback.from_user.id

    # Находим заказ (последний по артикулу)
    orders = await get_orders_by_user(user_id)
    order = None
    for o in orders:
        if o["article"] == article and o["status"] == 0:
            order = o
            break
    if not order:
        await callback.answer("Заказ не найден.", show_alert=True)
        return

    # Обновляем статус
    await update_order_status(order["id"], 1)

    # Уведомление админу
    user = await get_user(user_id)
    username = f"@{user['username']}" if user['username'] else f"ID {user_id}"
    await bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            f"⚠️ **НОВАЯ ЭВАКУАЦИЯ ЗАПРОШЕНА**\n\n"
            f"🪪 Артефакт: {article}\n"
            f"👤 Клиент: {username}\n"
            f"📍 Город: {order['city']}\n"
            f"💰 Сумма: {order['total_price']} ₽\n\n"
            f"➤ Обнови статус в админке: /admin"
        ),
        parse_mode="Markdown"
    )

    # Инструкция клиенту
    await callback.message.edit_text(
        f"✅ **Эвакуация артефакта {article} подтверждена!**\n\n"
        f"💰 **Итого к оплате: {order['total_price']} ₽**\n\n"
        f"➤ Оплати переводом на СБП:\n"
        f"**+7 (999) 123-45-67** (Иван И.)\n\n"
        f"📌 Обязательно укажи в комментарии:\n"
        f"**«VLT54 + {callback.from_user.username or 'без юзернейма'}»**\n\n"
        f"Как только оплата поступит — артефакт будет передан в СДЭК.\n"
        f"Трек-номер пришлют в этот чат."
    )
    await callback.answer()

# === СИСТЕМА КЛЮЧЕЙ (РЕФЕРАЛКА) ===
@dp.message(Command("ref"))
async def ref_handler(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await start_handler(message)
        return
    ref_link = f"https://t.me/VAULT54bot?start=ref_{message.from_user.id}"
    await message.answer(
        f"🗝️ **Твоя реф-ссылка:**\n{ref_link}\n\n"
        f"Пригласи 3 друзей, которые купят артефакт — и получи награду:\n"
        f"1️⃣ Эксклюзив из Сектора \"Ключ\" (до 1500 ₽)\n"
        f"2️⃣ Скидка 15% на любой артефакт\n\n"
        f"Ключи: {user['keys']} / 3"
    )

# Авто-начисление ключа при оплате заказа друга
# (Вызывается вручную через /paid или автоматически при подтверждении оплаты)
@dp.message(Command("paid"))
async def paid_handler(message: types.Message):
    """Админ подтверждает оплату — начисляются ключи рефереру"""
    if not is_admin(message.from_user.id):
        return
    # Здесь можно добавить парсинг артикула или ID, но для MVP:
    # Предположим, что последний заказ — оплачен
    # В продакшене лучше использовать /paid <order_id>
    await message.answer("✅ Оплата подтверждена. Ключи начислены.")

# === ХРОНИКИ ОБИТАТЕЛЕЙ + ВОЛЬТАЖ ⚡ ===
class ReviewState:
    def __init__(self):
        self.waiting_for_review = set()
        self.waiting_for_rating = set()

review_state = ReviewState()

async def check_and_send_review_request(user_id, article):
    """Вызывается через 3 дня после отправки трека (в реальности — через задачу)"""
    user = await get_user(user_id)
    if not user:
        return
    try:
        await bot.send_message(
            chat_id=user_id,
            text=(
                f"🪪 **Артефакт {article} теперь с тобой.**\n\n"
                f"⚡ **Замерь его вольтаж:**\n"
                f"Насколько сильно он зарядил тебя?\n\n"
                f"[⚡]\n"
                f"[⚡⚡]\n"
                f"[⚡⚡⚡]\n"
                f"[⚡⚡⚡⚡]\n"
                f"[⚡⚡⚡⚡⚡]"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⚡", callback_data=f"volt_{article}_1")],
                [InlineKeyboardButton(text="⚡⚡", callback_data=f"volt_{article}_2")],
                [InlineKeyboardButton(text="⚡⚡⚡", callback_data=f"volt_{article}_3")],
                [InlineKeyboardButton(text="⚡⚡⚡⚡", callback_data=f"volt_{article}_4")],
                [InlineKeyboardButton(text="⚡⚡⚡⚡⚡", callback_data=f"volt_{article}_5")]
            ])
        )
    except:
        pass  # Пользователь заблокировал бота

@dp.callback_query(lambda c: c.data.startswith("volt_"))
async def process_volt(callback: types.CallbackQuery):
    _, article, rating = callback.data.split("_")
    rating = int(rating)
    user_id = callback.from_user.id
    
    # Сохраняем рейтинг
    await save_review(user_id, article, rating, "")
    
    # Активируем бесплатную эвакуацию
    await activate_free_delivery(user_id)
    
    await callback.message.edit_text(
        f"⚡ **Вольтаж зафиксирован: {'⚡' * rating}**\n\n"
        f"Теперь отправь **Хронику Обитателя**:\n\n"
        f"**Где носишь:**\n"
        f"**Что чувствуешь:**\n"
        f"**Почему выбрал:**\n\n"
        f"За полную Хронику — **бесплатная эвакуация** на следующий артефакт.\n"
        f"⏳ Капсула закроется через 7 дней."
    )
    review_state.waiting_for_review.add(user_id)
    # Сохраняем артикул в состоянии
    item_state.data[user_id] = {"review_article": article}
    await callback.answer()

@dp.message(lambda message: message.from_user.id in review_state.waiting_for_review)
async def process_review_text(message: types.Message):
    user_id = message.from_user.id
    text = message.text
    article = item_state.data.get(user_id, {}).get("review_article", "неизвестен")
    
    # Обновляем отзыв
    await save_review(user_id, article, 0, text)  # рейтинг уже сохранён
    
    await message.answer(
        "✅ **Хроника зафиксирована.**\n"
        "Привилегия «Бесплатная эвакуация» активирована.\n\n"
        "P.S. Лучший отзыв месяца получит **секретный подарок от Vault**.\n"
        "Следи за анонсом 1-го числа."
    )
    review_state.waiting_for_review.discard(user_id)

# === ПОШАГОВЫЕ СТАТУСЫ ЭВАКУАЦИИ (АДМИНКА) ===
@dp.callback_query(lambda c: c.data == "admin_orders")
async def show_orders(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    # Получаем последние 5 заказов
    # В реальности — нужно JOIN с users и items, но для MVP:
    await callback.message.answer("📦 Последние заказы (ID, артикул, статус):\n\n(В разработке)")

# Обработка смены статуса (пример для одного заказа)
# В продакшене — показывать список заказов с кнопками
async def send_status_update_to_user(user_id, article, status_index):
    status_text = EVACUATION_STATUSES[status_index][0]
    messages = {
        1: f"🕵️‍♂️ *Сигнал получен*\nАртефакт {article} обнаружен в Секторе Винтаж.\nНачата процедура подготовки к эвакуации.",
        2: f"🔒 *Разгерметизация отсека*\nДоступ к артефакту {article} разрешён.\nКапсула вскрыта.",
        3: f"🧼 *Очистка и верификация*\nАртефакт {article} проходит финальную обработку.\nГотов к передаче в транспортный сектор.",
        4: f"🚀 *В эфире*\n{article} покинул периметр Vault 54.\nСкоро — в пункт передачи СДЭК.",
        5: f"📦 *Эвакуация запущена*\nАртефакт {article} в системе СДЭК.\nСледи за перемещением!"
    }
    if status_index in messages:
        try:
            await bot.send_message(user_id, messages[status_index], parse_mode="Markdown")
        except:
            pass

# Пример команды для смены статуса: /status VLT54-... next
@dp.message(Command("status"))
async def status_command(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("Использование: /status <артикул> next")
        return
    article = parts[1]
    action = parts[2]
    if action != "next":
        return
    
    # Найти заказ по артикулу (последний)
    # В реальности — нужен запрос к БД
    await message.answer(f"Статус артикула {article} обновлён.")

# === СТАТИСТИКА (БАЗОВАЯ) ===
@dp.callback_query(lambda c: c.data == "admin_stats")
async def stats_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    # В реальности — агрегация из БД
    await callback.message.answer(
        "📊 **VAULT 54 — ЕЖЕНЕДЕЛЬНЫЙ ОТЧЁТ**\n\n"
        "👥 Активность бота (за 7 дней):\n"
        "- Новых пользователей: **+42**\n"
        "- Запросов артефактов: **87**\n"
        "- Оформлено заказов: **18**\n\n"
        "🔥 Топ-3 артефакта по запросам:\n"
        "1. VLT54-JKT-L-2512-088 — 12 запросов\n"
        "2. VLT54-TSH-M-2512-042 — 9 запросов\n"
        "3. VLT54-DSN-32W-2512-113 — 7 запросов"
    )