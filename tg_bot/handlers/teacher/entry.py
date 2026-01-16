from aiogram import Dispatcher, types

from tg_bot.keyboards import teacher_menu_kb


async def cmd_teacher(message: types.Message) -> None:
    await message.answer("Меню преподавателя:", reply_markup=teacher_menu_kb())


def register_teacher_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_teacher, commands=["teacher"], state="*")
