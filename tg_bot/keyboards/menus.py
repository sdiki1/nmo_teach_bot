from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎓 Я ученик", callback_data="menu:student"),
            InlineKeyboardButton(text="👩‍🏫 Я преподаватель", callback_data="menu:teacher"),
        ],
    ])


def teacher_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📥 Заявки", callback_data="teacher:requests"),
            InlineKeyboardButton(text="👤 Профиль", callback_data="teacher:profile"),
        ],
        [
            InlineKeyboardButton(text="🗓️ График", callback_data="teacher:schedule"),
            InlineKeyboardButton(text="💼 Услуги", callback_data="teacher:services"),
        ],
        [
            InlineKeyboardButton(text="💬 Чаты", callback_data="teacher:chat"),
            InlineKeyboardButton(text="📊 Статистика", callback_data="teacher:stats"),
        ],
        [
            InlineKeyboardButton(text="🧾 Оферта", callback_data="teacher:offer"),
            InlineKeyboardButton(text="📚 Правила", callback_data="teacher:rules"),
        ],
        [InlineKeyboardButton(text="⚠️ Ограничения", callback_data="teacher:restrictions")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")],
    ])


def student_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👤 Профиль", callback_data="student:profile"),
            InlineKeyboardButton(text="🔎 Каталог", callback_data="student:browse"),
        ],
        [
            InlineKeyboardButton(text="📝 Мои заявки", callback_data="student:requests"),
            InlineKeyboardButton(text="📅 Бронирование", callback_data="student:booking"),
        ],
        [
            InlineKeyboardButton(text="💳 Оплата", callback_data="student:payment"),
            InlineKeyboardButton(text="💬 Чат", callback_data="student:chat"),
        ],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")],
    ])


def teacher_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:teacher")]]
    )


def student_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:student")]]
    )
