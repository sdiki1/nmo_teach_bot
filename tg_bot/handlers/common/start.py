from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext

from tg_bot.handlers.common.offer import accept_offer, ensure_offer_accepted
from tg_bot.handlers.common.menu import route_user_menu


async def cmd_start(message: types.Message, state: FSMContext) -> None:
    if not await ensure_offer_accepted(message):
        return
    await route_user_menu(message, state)


async def cmd_help(message: types.Message) -> None:
    await message.answer(
        "ℹ️ Помощь:\n"
        "Используйте кнопки меню для выбора роли и действий."
    )


def register_common_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_start, commands=["start"], state="*")
    dp.register_message_handler(cmd_help, commands=["help"], state="*")
    dp.register_callback_query_handler(
        on_start_offer_accept, lambda c: (c.data or "").startswith("start:offer_accept:"), state="*"
    )


async def on_start_offer_accept(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return
    try:
        doc_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    accepted = await accept_offer(callback_query, doc_id)
    if not accepted:
        await callback_query.message.edit_text("Оферта недоступна.")
        return

    await route_user_menu(callback_query, state)
