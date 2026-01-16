from aiogram import Dispatcher, types

from tg_bot.keyboards import teacher_back_kb


async def on_teacher_rules(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text(
        "Правила работы: заглушка для подтверждения и памятки.",
        reply_markup=teacher_back_kb(),
    )


def register_teacher_rules_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_rules, lambda c: c.data == "teacher:rules")
