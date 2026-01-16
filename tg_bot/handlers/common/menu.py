from aiogram import Dispatcher, types

from tg_bot.keyboards import main_menu_kb, student_menu_kb, teacher_menu_kb


async def cmd_menu(message: types.Message) -> None:
    await message.answer("Главное меню:", reply_markup=main_menu_kb())


async def on_main_menu(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text("Главное меню:", reply_markup=main_menu_kb())


async def on_teacher_menu(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Меню преподавателя:", reply_markup=teacher_menu_kb()
    )


async def on_student_menu(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Меню ученика:", reply_markup=student_menu_kb()
    )


def register_common_menu_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_menu, commands=["menu"], state="*")
    dp.register_callback_query_handler(on_main_menu, lambda c: c.data == "menu:main")
    dp.register_callback_query_handler(on_teacher_menu, lambda c: c.data == "menu:teacher")
    dp.register_callback_query_handler(on_student_menu, lambda c: c.data == "menu:student")
