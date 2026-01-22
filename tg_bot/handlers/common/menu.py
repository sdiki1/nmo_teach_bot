from aiogram import Dispatcher, types

from tg_bot.keyboards import main_menu_kb, student_menu_kb, teacher_menu_kb
from tg_bot.models import UserRole
from tg_bot.services.users import ensure_student_profile, ensure_teacher_profile, upsert_user


async def cmd_menu(message: types.Message) -> None:
    await message.answer("Главное меню:", reply_markup=main_menu_kb())


async def on_main_menu(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    await callback_query.message.edit_text("Главное меню:", reply_markup=main_menu_kb())


async def on_teacher_menu(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=callback_query.from_user.id,
            role=UserRole.TEACHER,
            username=callback_query.from_user.username,
            first_name=callback_query.from_user.first_name,
            last_name=callback_query.from_user.last_name,
        )
        await ensure_teacher_profile(session, user)
        await session.commit()
    await callback_query.message.edit_text(
        "Меню преподавателя:", reply_markup=teacher_menu_kb()
    )


async def on_student_menu(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=callback_query.from_user.id,
            role=UserRole.STUDENT,
            username=callback_query.from_user.username,
            first_name=callback_query.from_user.first_name,
            last_name=callback_query.from_user.last_name,
        )
        await ensure_student_profile(session, user)
        await session.commit()
    await callback_query.message.edit_text(
        "Меню ученика:", reply_markup=student_menu_kb()
    )


def register_common_menu_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_menu, commands=["menu"], state="*")
    dp.register_callback_query_handler(on_main_menu, lambda c: c.data == "menu:main")
    dp.register_callback_query_handler(on_teacher_menu, lambda c: c.data == "menu:teacher")
    dp.register_callback_query_handler(on_student_menu, lambda c: c.data == "menu:student")
