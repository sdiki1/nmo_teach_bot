from aiogram import Dispatcher, types

from tg_bot.keyboards import student_back_kb


async def on_student_browse(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Подбор преподавателя: заглушка для поиска по направлениям и рейтингу.",
        reply_markup=student_back_kb(),
    )


def register_student_browse_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_browse, lambda c: c.data == "student:browse")
