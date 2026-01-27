from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext

from tg_bot.keyboards import cancel_kb, teacher_profile_kb
from tg_bot.models import TeacherProfile, UserRole
from tg_bot.services.teacher_levels import next_level_requirements, teacher_level_label
from tg_bot.services.users import ensure_teacher_profile, upsert_user
from tg_bot.states.teacher_profile import TeacherProfileStates

EDITABLE_FIELDS = {
    "display_name": "Имя",
    "bio": "Био",
    "education": "Образование",
    "timezone": "Часовой пояс",
}


def _render_teacher_profile(profile: TeacherProfile) -> str:
    level_label = teacher_level_label(profile.level)
    next_level = next_level_requirements(profile.level)
    if next_level:
        next_level_label, min_orders, min_rating = next_level
        next_line = (
            f"До уровня «{teacher_level_label(next_level_label)}»: "
            f"рейтинг ≥ {min_rating} • заказов ≥ {min_orders}"
        )
    else:
        next_line = "Максимальный уровень достигнут."

    return (
        "Профиль преподавателя\n\n"
        f"Уровень: {level_label}\n"
        f"Выполнено заказов: {profile.completed_orders_count}\n"
        f"Рейтинг: {profile.rating_average:.1f}\n\n"
        f"{next_line}\n\n"
        f"Имя: {profile.display_name or '—'}\n"
        f"Био: {profile.bio or '—'}\n"
        f"Образование: {profile.education or '—'}\n"
        f"Часовой пояс: {profile.timezone or '—'}\n"
    )


async def on_teacher_profile(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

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
        profile = await ensure_teacher_profile(
            session, user, subscription_default_days=config.subscription.default_days
        )
        await session.commit()

        await callback_query.message.edit_text(
            _render_teacher_profile(profile),
            reply_markup=teacher_profile_kb(),
        )


async def on_teacher_profile_edit(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.", reply_markup=teacher_profile_kb())
        return

    field = parts[2]
    if field not in EDITABLE_FIELDS:
        await callback_query.message.edit_text("Ошибка: поле недоступно.", reply_markup=teacher_profile_kb())
        return

    await state.update_data(field=field)
    await TeacherProfileStates.value.set()
    await callback_query.message.edit_text(
        f"Введите новое значение для поля «{EDITABLE_FIELDS[field]}»:",
        reply_markup=cancel_kb("teacher:profile", text="Отмена"),
    )


async def on_teacher_profile_value(message: types.Message, state: FSMContext) -> None:
    data = await state.get_data()
    field = data.get("field")
    if field not in EDITABLE_FIELDS:
        await state.finish()
        await message.answer("Ошибка: поле недоступно.")
        return

    value = (message.text or "").strip()
    if not value or value == "-":
        value = None

    sessionmaker = message.bot["db_sessionmaker"]
    config = message.bot["config"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=message.from_user.id,
            role=UserRole.TEACHER,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
        )
        profile = await ensure_teacher_profile(
            session, user, subscription_default_days=config.subscription.default_days
        )
        setattr(profile, field, value)
        await session.commit()

        await state.finish()
        await message.answer(_render_teacher_profile(profile), reply_markup=teacher_profile_kb())


def register_teacher_profile_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_profile, lambda c: c.data == "teacher:profile", state="*")
    dp.register_callback_query_handler(
        on_teacher_profile_edit,
        lambda c: (c.data or "").startswith("teacher:profile_edit:"),
        state="*",
    )
    dp.register_message_handler(on_teacher_profile_value, state=TeacherProfileStates.value)
