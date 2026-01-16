from aiogram import Dispatcher, types

from tg_bot.keyboards import student_back_kb


async def on_student_booking(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Бронирование: заглушка для выбора времени и слота.",
        reply_markup=student_back_kb(),
    )


def register_student_booking_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_booking, lambda c: c.data == "student:booking")
