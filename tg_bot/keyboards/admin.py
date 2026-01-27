from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пользователи", callback_data="admin:users")],
            [InlineKeyboardButton(text="Заявки", callback_data="admin:requests")],
            [InlineKeyboardButton(text="Подписки", callback_data="admin:subscriptions")],
            [InlineKeyboardButton(text="Продлить подписку", callback_data="admin:subscription_set")],
            [InlineKeyboardButton(text="Блокировка", callback_data="admin:block")],
            [InlineKeyboardButton(text="Разблокировка", callback_data="admin:unblock")],
            [InlineKeyboardButton(text="Выгрузить заявки CSV", callback_data="admin:export_requests")],
            [InlineKeyboardButton(text="Назад", callback_data="menu:main")],
        ]
    )


def admin_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Назад", callback_data="admin:menu")]]
    )
