from aiogram import Dispatcher, types

from tg_bot.keyboards import student_back_kb


async def on_student_payment(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Оплата: заглушка для платежного сценария и подтверждений.",
        reply_markup=student_back_kb(),
    )


def register_student_payment_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_payment, lambda c: c.data == "student:payment")
