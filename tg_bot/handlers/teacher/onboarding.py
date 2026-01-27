from __future__ import annotations

from datetime import timedelta

from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import and_, select

from tg_bot.keyboards import (
    teacher_menu_kb,
    teacher_onboarding_kind_kb,
    teacher_onboarding_service_types_kb,
    teacher_onboarding_subjects_kb,
)
from tg_bot.misc.datetime import parse_slot_input, utcnow
from tg_bot.models import (
    AvailabilitySlot,
    AvailabilityStatus,
    ServiceKind,
    ServiceType,
    Subject,
    TeacherProfile,
    TeacherService,
    UserRole,
)
from tg_bot.services.users import ensure_teacher_profile, upsert_user
from tg_bot.services.teacher_levels import price_cap_for_service, teacher_level_label
from tg_bot.states.teacher_onboarding import TeacherOnboardingStates


async def start_teacher_onboarding(
    event,
    state: FSMContext,
    *,
    send_completion: bool = True,
) -> bool:
    sessionmaker = event.bot["db_sessionmaker"]
    config = event.bot["config"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=event.from_user.id,
            role=UserRole.TEACHER,
            username=event.from_user.username,
            first_name=event.from_user.first_name,
            last_name=event.from_user.last_name,
        )
        profile = await ensure_teacher_profile(
            session, user, subscription_default_days=config.subscription.default_days
        )
        await session.commit()
        return await _ask_next_step(
            event, state, session, profile, config, send_completion=send_completion
        )


async def _ask_next_step(
    event,
    state: FSMContext,
    session,
    profile: TeacherProfile,
    config,
    *,
    send_completion: bool = True,
) -> bool:
    has_services = await _has_services(session, profile.id)
    has_slots = await _has_slots(session, profile.id)
    data = await state.get_data()

    if not profile.bio:
        await TeacherOnboardingStates.activity.set()
        await _send(event, "🧑‍🏫 Чем вы занимаетесь? Опишите кратко.")
        return True

    if not has_services and not data.get("kinds"):
        await TeacherOnboardingStates.kind.set()
        await _send(event, "📌 Какие типы занятий готовы брать?", reply_markup=teacher_onboarding_kind_kb())
        return True

    if not profile.education:
        await TeacherOnboardingStates.education.set()
        await _send(event, "🎓 Заполните ваше образование.")
        return True

    if not has_services:
        if not data.get("subject_id"):
            await TeacherOnboardingStates.subject.set()
            result = await session.execute(
                select(Subject).where(Subject.is_active.is_(True)).order_by(Subject.title)
            )
            subjects = list(result.scalars().all())
            await _send(event, "📚 Выберите предмет:", reply_markup=teacher_onboarding_subjects_kb(subjects))
            return True

        if not data.get("service_type_id"):
            await TeacherOnboardingStates.service_type.set()
            kinds = data.get("kinds") or [ServiceKind.LESSON, ServiceKind.HOMEWORK_REVIEW]
            result = await session.execute(
                select(ServiceType)
                .where(ServiceType.is_active.is_(True), ServiceType.kind.in_(kinds))
                .order_by(ServiceType.duration_minutes)
            )
            service_types = list(result.scalars().all())
            await _send(
                event,
                "🧩 Выберите тип занятия:",
                reply_markup=teacher_onboarding_service_types_kb(data["subject_id"], service_types),
            )
            return True

        await TeacherOnboardingStates.price.set()
        await _send(event, "💳 Какая стоимость на ваши услуги? Введите цену (целое число, RUB).")
        return True

    if not has_slots:
        await TeacherOnboardingStates.schedule.set()
        await _send(
            event,
            "🗓️ Какой у вас график? Введите слот:\n"
            "например: 24.01.2025 18:00-19:00 или 24.01.2025 18:00 +60",
        )
        return True

    await state.finish()
    if send_completion:
        await _send(
            event, "✅ Профиль преподавателя заполнен.", reply_markup=teacher_menu_kb()
        )
        return True
    return False


async def on_onboarding_activity(message: types.Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not value or value == "-":
        await message.answer("Введите описание, чтобы продолжить.")
        return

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
        profile.bio = value
        await session.commit()
        await _ask_next_step(message, state, session, profile, config)


async def on_onboarding_kind(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    kind = parts[2]
    if kind == "lesson":
        kinds = [ServiceKind.LESSON]
    elif kind == "homework_review":
        kinds = [ServiceKind.HOMEWORK_REVIEW]
    elif kind == "both":
        kinds = [ServiceKind.LESSON, ServiceKind.HOMEWORK_REVIEW]
    else:
        await callback_query.message.edit_text("Ошибка: некорректный выбор.")
        return

    await state.update_data(kinds=kinds)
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
        await _ask_next_step(callback_query, state, session, profile, config)


async def on_onboarding_education(message: types.Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not value or value == "-":
        await message.answer("Введите образование, чтобы продолжить.")
        return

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
        profile.education = value
        await session.commit()
        await _ask_next_step(message, state, session, profile, config)


async def on_onboarding_subject(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return
    try:
        subject_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректный предмет.")
        return

    await state.update_data(subject_id=subject_id)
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
        await _ask_next_step(callback_query, state, session, profile, config)


async def on_onboarding_service_type(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return
    try:
        service_type_id = int(parts[2])
        subject_id = int(parts[3])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    await state.update_data(service_type_id=service_type_id, subject_id=subject_id)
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
        await _ask_next_step(callback_query, state, session, profile, config)


async def on_onboarding_price(message: types.Message, state: FSMContext) -> None:
    raw_value = (message.text or "").strip()
    try:
        price = int(raw_value)
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите корректную цену (целое число больше 0).")
        return

    data = await state.get_data()
    subject_id = data.get("subject_id")
    service_type_id = data.get("service_type_id")
    if not isinstance(subject_id, int) or not isinstance(service_type_id, int):
        await message.answer("Ошибка: не выбран предмет или тип занятия.")
        return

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

        service_type_result = await session.execute(
            select(ServiceType).where(ServiceType.id == service_type_id)
        )
        service_type = service_type_result.scalar_one_or_none()
        if service_type is None:
            await message.answer("Ошибка: не найден тип занятия.")
            return

        cap = price_cap_for_service(profile.level, service_type)
        if cap is not None and price > cap:
            await message.answer(
                f"Для уровня «{teacher_level_label(profile.level)}» "
                f"максимальная цена за {service_type.duration_minutes} мин — {cap} RUB."
            )
            return

        existing_result = await session.execute(
            select(TeacherService).where(
                TeacherService.teacher_id == profile.id,
                TeacherService.subject_id == subject_id,
                TeacherService.service_type_id == service_type_id,
            )
        )
        existing = existing_result.scalar_one_or_none()
        if existing is None:
            service = TeacherService(
                teacher_id=profile.id,
                subject_id=subject_id,
                service_type_id=service_type_id,
                price_amount=price,
                currency="RUB",
                is_active=True,
            )
            session.add(service)
        else:
            existing.price_amount = price
            existing.currency = "RUB"
            existing.is_active = True

        await session.commit()

        await state.update_data(subject_id=None, service_type_id=None)
        await _ask_next_step(message, state, session, profile, config)


async def on_onboarding_schedule(message: types.Message, state: FSMContext) -> None:
    raw_value = (message.text or "").strip()
    parsed = parse_slot_input(raw_value)
    if parsed is None:
        await message.answer("Не удалось распознать слот. Пример: 24.01.2025 18:00-19:00")
        return
    start_at, end_at = parsed
    if end_at <= start_at:
        await message.answer("Время окончания должно быть позже начала.")
        return

    config = message.bot["config"]
    now = utcnow()
    horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)
    if start_at < now:
        await message.answer("Нельзя добавлять слоты в прошлом.")
        return
    if start_at > horizon_end:
        await message.answer("Слот выходит за пределы горизонта расписания.")
        return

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
        profile = await ensure_teacher_profile(
            session, user, subscription_default_days=config.subscription.default_days
        )

        overlap = await session.execute(
            select(AvailabilitySlot).where(
                AvailabilitySlot.teacher_id == profile.id,
                and_(AvailabilitySlot.start_at < end_at, AvailabilitySlot.end_at > start_at),
            )
        )
        if overlap.scalar_one_or_none() is not None:
            await message.answer("Этот слот пересекается с уже существующим.")
            return

        slot = AvailabilitySlot(
            teacher_id=profile.id,
            start_at=start_at,
            end_at=end_at,
            status=AvailabilityStatus.AVAILABLE,
        )
        session.add(slot)
        await session.commit()

        await state.finish()
        await message.answer("✅ Профиль преподавателя заполнен.", reply_markup=teacher_menu_kb())


def register_teacher_onboarding_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(
        on_onboarding_kind, lambda c: (c.data or "").startswith("teacher:onboard_kind:"), state="*"
    )
    dp.register_callback_query_handler(
        on_onboarding_subject, lambda c: (c.data or "").startswith("teacher:onboard_subject:"), state="*"
    )
    dp.register_callback_query_handler(
        on_onboarding_service_type, lambda c: (c.data or "").startswith("teacher:onboard_type:"), state="*"
    )
    dp.register_message_handler(on_onboarding_activity, state=TeacherOnboardingStates.activity)
    dp.register_message_handler(on_onboarding_education, state=TeacherOnboardingStates.education)
    dp.register_message_handler(on_onboarding_price, state=TeacherOnboardingStates.price)
    dp.register_message_handler(on_onboarding_schedule, state=TeacherOnboardingStates.schedule)


async def _has_services(session, teacher_id: int) -> bool:
    result = await session.execute(
        select(TeacherService.id)
        .where(TeacherService.teacher_id == teacher_id, TeacherService.is_active.is_(True))
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _has_slots(session, teacher_id: int) -> bool:
    result = await session.execute(
        select(AvailabilitySlot.id)
        .where(AvailabilitySlot.teacher_id == teacher_id)
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _send(event, text: str, reply_markup=None) -> None:
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=reply_markup)
    else:
        await event.answer(text, reply_markup=reply_markup)
