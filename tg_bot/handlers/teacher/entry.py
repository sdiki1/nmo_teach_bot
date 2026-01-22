from aiogram import Dispatcher, types

from tg_bot.keyboards import teacher_menu_kb
from tg_bot.models import UserRole
from tg_bot.services.users import ensure_teacher_profile, upsert_user


async def cmd_teacher(message: types.Message) -> None:
    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=message.from_user.id,
            role=UserRole.TEACHER,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
        )
        await ensure_teacher_profile(session, user)
        await session.commit()
    await message.answer("Меню преподавателя:", reply_markup=teacher_menu_kb())


def register_teacher_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_teacher, commands=["teacher"], state="*")
