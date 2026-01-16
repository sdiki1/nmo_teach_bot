from aiogram import Dispatcher, types

from tg_bot.keyboards import teacher_back_kb


async def on_teacher_restrictions(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Ограничения: заглушка для блокировок и квот.",
        reply_markup=teacher_back_kb(),
    )


def register_teacher_restrictions_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(
        on_teacher_restrictions, lambda c: c.data == "teacher:restrictions"
    )
