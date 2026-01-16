from aiogram import Dispatcher, types

from tg_bot.keyboards import teacher_back_kb


async def on_teacher_stats(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Статистика: заглушка для выполненных заказов и рейтинга.",
        reply_markup=teacher_back_kb(),
    )


def register_teacher_stats_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_stats, lambda c: c.data == "teacher:stats")
