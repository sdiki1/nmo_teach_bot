from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext

from tg_bot.keyboards import cancel_kb, student_profile_kb
from tg_bot.models import StudentProfile, UserRole
from tg_bot.services.users import ensure_student_profile, upsert_user
from tg_bot.states.student_profile import StudentProfileStates


def _render_student_profile(profile: StudentProfile) -> str:
    return (
        "Профиль ученика\n\n"
        f"Класс/уровень: {profile.grade or '—'}\n"
    )


async def on_student_profile(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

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
        profile = await ensure_student_profile(session, user)
        await session.commit()

    await callback_query.message.edit_text(
        _render_student_profile(profile),
        reply_markup=student_profile_kb(),
    )


async def on_student_profile_edit_grade(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.update_data(field="grade")
    await StudentProfileStates.grade.set()
    await callback_query.message.edit_text(
        "Введите класс/уровень (например: 3 класс). Можно '-' чтобы удалить значение:",
        reply_markup=cancel_kb("student:profile", text="Отмена"),
    )


async def on_student_profile_grade(message: types.Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not value:
        await message.answer("Введите значение или '-' чтобы удалить.")
        return

    if value == "-":
        value = None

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
        profile = await ensure_student_profile(session, user)
        profile.grade = value
        await session.commit()

    await state.finish()
    await message.answer(_render_student_profile(profile), reply_markup=student_profile_kb())


def register_student_profile_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_profile, lambda c: c.data == "student:profile", state="*")
    dp.register_callback_query_handler(
        on_student_profile_edit_grade, lambda c: c.data == "student:profile_edit_grade", state="*"
    )
    dp.register_message_handler(on_student_profile_grade, state=StudentProfileStates.grade)
