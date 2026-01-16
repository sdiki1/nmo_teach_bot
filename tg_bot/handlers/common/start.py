from aiogram import Dispatcher, types

from tg_bot.keyboards import main_menu_kb

WELCOME_TEXT = (
    "Добро пожаловать! Это бот, который соединяет учеников и преподавателей.\n"
    "Выберите роль, чтобы продолжить."
)


async def cmd_start(message: types.Message) -> None:
    await message.answer(WELCOME_TEXT, reply_markup=main_menu_kb())


async def cmd_help(message: types.Message) -> None:
    await message.answer(
        "Помощь:\n"
        "Используйте кнопки меню для выбора роли и действий."
    )


def register_common_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_start, commands=["start"], state="*")
    dp.register_message_handler(cmd_help, commands=["help"], state="*")
