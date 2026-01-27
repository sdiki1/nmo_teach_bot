from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext

from tg_bot.handlers.common.offer import ensure_offer_accepted
from tg_bot.handlers.teacher.onboarding import start_teacher_onboarding
from tg_bot.keyboards import teacher_menu_kb


async def cmd_teacher(message: types.Message, state: FSMContext) -> None:
    if not await ensure_offer_accepted(message):
        return
    started = await start_teacher_onboarding(message, state, send_completion=False)
    if started:
        return
    await message.answer("👩‍🏫 Меню преподавателя:", reply_markup=teacher_menu_kb())


def register_teacher_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_teacher, commands=["teacher"], state="*")
