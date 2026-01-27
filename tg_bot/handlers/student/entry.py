from aiogram import Dispatcher, types

from tg_bot.handlers.common.offer import ensure_offer_accepted
from tg_bot.keyboards import student_menu_kb
from tg_bot.models import UserRole
from tg_bot.services.users import ensure_student_profile, upsert_user


async def cmd_student(message: types.Message) -> None:
    if not await ensure_offer_accepted(message):
        return
    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=message.from_user.id,
            role=UserRole.STUDENT,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
        )
        await ensure_student_profile(session, user)
        await session.commit()
    await message.answer("🎓 Меню ученика:", reply_markup=student_menu_kb())


def register_student_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_student, commands=["student"], state="*")
