from aiogram import Dispatcher, types

from tg_bot.keyboards import student_menu_kb


async def cmd_student(message: types.Message) -> None:
    await message.answer("Меню ученика:", reply_markup=student_menu_kb())


def register_student_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_student, commands=["student"], state="*")
