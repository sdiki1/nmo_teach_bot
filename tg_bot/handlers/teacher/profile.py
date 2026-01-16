from aiogram import Dispatcher, types

from tg_bot.keyboards import teacher_back_kb


async def on_teacher_profile(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Профиль преподавателя: заглушка для создания и редактирования.",
        reply_markup=teacher_back_kb(),
    )


def register_teacher_profile_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_profile, lambda c: c.data == "teacher:profile")
