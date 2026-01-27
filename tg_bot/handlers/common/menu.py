from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import select

from tg_bot.handlers.common.offer import ensure_offer_accepted
from tg_bot.handlers.teacher.onboarding import start_teacher_onboarding
from tg_bot.keyboards import main_menu_kb, student_menu_kb, teacher_menu_kb
from tg_bot.models import StudentProfile, TeacherProfile, UserRole
from tg_bot.services.users import ensure_student_profile, ensure_teacher_profile, get_user_by_tg_user_id, upsert_user


async def cmd_menu(message: types.Message, state: FSMContext) -> None:
    if not await ensure_offer_accepted(message):
        return
    await route_user_menu(message, state)


async def on_main_menu(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    if not await ensure_offer_accepted(callback_query):
        return
    await route_user_menu(callback_query, state)


async def on_teacher_menu(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    if not await ensure_offer_accepted(callback_query):
        return
    sessionmaker = callback_query.bot["db_sessionmaker"]
    config = callback_query.bot["config"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=callback_query.from_user.id,
            role=UserRole.TEACHER,
            username=callback_query.from_user.username,
            first_name=callback_query.from_user.first_name,
            last_name=callback_query.from_user.last_name,
        )
        await ensure_teacher_profile(
            session, user, subscription_default_days=config.subscription.default_days
        )
        await session.commit()
    started = await start_teacher_onboarding(callback_query, state, send_completion=False)
    if started:
        return
    await callback_query.message.edit_text(
        "👩‍🏫 Меню преподавателя:", reply_markup=teacher_menu_kb()
    )


async def on_student_menu(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    if not await ensure_offer_accepted(callback_query):
        return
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
        "🎓 Меню ученика:", reply_markup=student_menu_kb()
    )


def register_common_menu_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_menu, commands=["menu"], state="*")
    dp.register_callback_query_handler(on_main_menu, lambda c: c.data == "menu:main", state="*")
    dp.register_callback_query_handler(on_teacher_menu, lambda c: c.data == "menu:teacher", state="*")
    dp.register_callback_query_handler(on_student_menu, lambda c: c.data == "menu:student", state="*")
    dp.register_callback_query_handler(
        on_role_select, lambda c: c.data == "role:select", state="*"
    )


async def route_user_menu(event, state: FSMContext) -> None:
    sessionmaker = event.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await get_user_by_tg_user_id(session, event.from_user.id)
        if user is None:
            await _send_role_selection(event)
            return

        teacher_profile = await session.execute(
            select(TeacherProfile).where(TeacherProfile.user_id == user.id)
        )
        teacher_profile = teacher_profile.scalar_one_or_none()
        student_profile = await session.execute(
            select(StudentProfile).where(StudentProfile.user_id == user.id)
        )
        student_profile = student_profile.scalar_one_or_none()

    if user.role == UserRole.TEACHER and teacher_profile is not None:
        started = await start_teacher_onboarding(event, state, send_completion=False)
        if started:
            return
        await _send(event, "👩‍🏫 Меню преподавателя:", teacher_menu_kb())
        return
    if user.role == UserRole.STUDENT and student_profile is not None:
        await _send(event, "🎓 Меню ученика:", student_menu_kb())
        return

    await _send_role_selection(event)


async def on_role_select(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()
    await _send_role_selection(callback_query)


async def _send_role_selection(event) -> None:
    await _send(event, "Выберите роль:", main_menu_kb())


async def _send(event, text: str, reply_markup=None) -> None:
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=reply_markup)
    else:
        await event.answer(text, reply_markup=reply_markup)
