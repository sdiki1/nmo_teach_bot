from aiogram import Dispatcher, types

from tg_bot.keyboards import student_back_kb


async def on_student_chat(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Чат: заглушка для доступа к переписке после оплаты.",
        reply_markup=student_back_kb(),
    )


def register_student_chat_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_chat, lambda c: c.data == "student:chat")
