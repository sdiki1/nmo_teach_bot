from aiogram import Dispatcher, types

from tg_bot.keyboards import teacher_back_kb


async def on_teacher_schedule(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "График: заглушка для управления свободными слотами (14 дней).",
        reply_markup=teacher_back_kb(),
    )


def register_teacher_schedule_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_schedule, lambda c: c.data == "teacher:schedule")
