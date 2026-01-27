from datetime import timedelta

from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import (
    after_request_created_kb,
    cancel_kb,
    qualification_kb,
    request_confirm_kb,
    service_kind_kb,
    subjects_kb,
    teacher_services_kb,
    teachers_kb,
)
from tg_bot.models import (
    ServiceKind,
    AvailabilitySlot,
    AvailabilityStatus,
    ServiceType,
    Subject,
    TeacherProfile,
    TeacherRestriction,
    TeacherService,
    UserRole,
)
from tg_bot.services.order_requests import create_order_request
from tg_bot.services.users import ensure_student_profile, upsert_user
from tg_bot.services.teacher_levels import teacher_level_label
from tg_bot.states.order_request import OrderRequestStates
from tg_bot.misc.datetime import parse_datetime, utcnow


def _kind_label(kind: str) -> str:
    if kind == "any":
        return "Любой формат"
    if kind == ServiceKind.LESSON.value:
        return "Занятие"
    if kind == ServiceKind.HOMEWORK_REVIEW.value:
        return "Проверка ДЗ"
    return kind


async def _ensure_student_id(session, tg_user: types.User) -> int:
    user = await upsert_user(
        session=session,
        tg_user_id=tg_user.id,
        role=UserRole.STUDENT,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
    )
    profile = await ensure_student_profile(session, user)
    await session.commit()
    return profile.id


async def on_student_browse(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(select(Subject).where(Subject.is_active.is_(True)).order_by(Subject.title))
        subjects = list(result.scalars().all())

    await callback_query.message.edit_text(
        "Каталог преподавателей\n\nВыберите направление:",
        reply_markup=subjects_kb(subjects),
    )


async def on_catalog_subject(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректный предмет.")
        return

    try:
        subject_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректный предмет.")
        return

    await callback_query.message.edit_text(
        "Выберите формат услуги:",
        reply_markup=service_kind_kb(subject_id),
    )


async def on_catalog_kind(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректный фильтр.")
        return

    kind = parts[2]
    try:
        subject_id = int(parts[3])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректный предмет.")
        return

    kind_enum = None
    if kind != "any":
        try:
            kind_enum = ServiceKind(kind)
        except ValueError:
            await callback_query.message.edit_text("Ошибка: некорректный фильтр.")
            return

    await callback_query.message.edit_text(
        "Выберите фильтр по квалификации:",
        reply_markup=qualification_kb(subject_id, kind),
    )


async def on_catalog_qualification(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 5:
        await callback_query.message.edit_text("Ошибка: некорректный фильтр.")
        return

    qual = parts[2]
    kind = parts[3]
    try:
        subject_id = int(parts[4])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректный предмет.")
        return

    kind_enum = None
    if kind != "any":
        try:
            kind_enum = ServiceKind(kind)
        except ValueError:
            await callback_query.message.edit_text("Ошибка: некорректный фильтр.")
            return

    config = callback_query.bot["config"]
    now = utcnow()
    earliest = now + timedelta(minutes=config.booking.min_booking_notice_minutes)
    horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        subject_result = await session.execute(select(Subject).where(Subject.id == subject_id))
        subject = subject_result.scalar_one_or_none()

        active_restriction = (
            select(TeacherRestriction.id)
            .where(
                TeacherRestriction.teacher_id == TeacherProfile.id,
                TeacherRestriction.start_at <= now,
                TeacherRestriction.end_at >= now,
            )
            .exists()
        )

        stmt = (
            select(TeacherProfile)
            .join(TeacherService, TeacherService.teacher_id == TeacherProfile.id)
            .join(ServiceType, ServiceType.id == TeacherService.service_type_id)
            .join(AvailabilitySlot, AvailabilitySlot.teacher_id == TeacherProfile.id)
            .where(
                TeacherProfile.is_active.is_(True),
                TeacherService.is_active.is_(True),
                TeacherService.subject_id == subject_id,
                AvailabilitySlot.status == AvailabilityStatus.AVAILABLE,
                AvailabilitySlot.start_at >= earliest,
                AvailabilitySlot.start_at <= horizon_end,
                ~active_restriction,
            )
            .distinct()
            .order_by(TeacherProfile.completed_orders_count.desc(), TeacherProfile.rating_average.desc())
        )
        if kind_enum is not None:
            stmt = stmt.where(ServiceType.kind == kind_enum)
        if qual == "qualified":
            stmt = stmt.where(
                TeacherProfile.education.is_not(None),
                TeacherProfile.education != "",
            )

        stmt = stmt.where(
            (TeacherProfile.subscription_end_at.is_(None))
            | (TeacherProfile.subscription_end_at >= now)
        )

        result = await session.execute(stmt)
        teachers = list(result.scalars().all())

    if not teachers:
        await callback_query.message.edit_text(
            "По выбранным фильтрам преподавателей пока нет.\n\n"
            f"Направление: {(subject.title if subject else f'#{subject_id}')}\n"
            f"Формат: {_kind_label(kind)}",
            reply_markup=types.InlineKeyboardMarkup(
                inline_keyboard=[
                    [types.InlineKeyboardButton(text="Назад", callback_data=f"catalog:subject:{subject_id}")]
                ]
            ),
        )
        return

    await callback_query.message.edit_text(
        f"Преподаватели\n\nНаправление: {(subject.title if subject else f'#{subject_id}')}\n"
        f"Формат: {_kind_label(kind)}\n\n"
        "Выберите преподавателя:",
        reply_markup=teachers_kb(teachers, subject_id, kind, limit=20),
    )


async def on_catalog_teacher(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 5:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        teacher_id = int(parts[2])
        subject_id = int(parts[3])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    kind = parts[4]
    kind_enum = None
    if kind != "any":
        try:
            kind_enum = ServiceKind(kind)
        except ValueError:
            await callback_query.message.edit_text("Ошибка: некорректный фильтр.")
            return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        teacher_result = await session.execute(
            select(TeacherProfile).where(TeacherProfile.id == teacher_id, TeacherProfile.is_active.is_(True))
        )
        teacher = teacher_result.scalar_one_or_none()
        if teacher is None:
            await callback_query.message.edit_text("Преподаватель не найден.")
            return

        stmt = (
            select(TeacherService)
            .options(selectinload(TeacherService.service_type), selectinload(TeacherService.subject))
            .join(ServiceType, ServiceType.id == TeacherService.service_type_id)
            .where(
                TeacherService.teacher_id == teacher_id,
                TeacherService.subject_id == subject_id,
                TeacherService.is_active.is_(True),
            )
            .order_by(ServiceType.duration_minutes)
        )
        if kind_enum is not None:
            stmt = stmt.where(ServiceType.kind == kind_enum)

        services_result = await session.execute(stmt)
        services = list(services_result.scalars().all())

    back_to_list = f"catalog:kind:{kind}:{subject_id}"
    if not services:
        await callback_query.message.edit_text(
            "У выбранного преподавателя пока нет доступных услуг по этим фильтрам.",
            reply_markup=types.InlineKeyboardMarkup(
                inline_keyboard=[[types.InlineKeyboardButton(text="Назад", callback_data=back_to_list)]]
            ),
        )
        return

    teacher_name = teacher.display_name or f"Преподаватель #{teacher.id}"
    await callback_query.message.edit_text(
        f"{teacher_name}\n"
        f"Уровень: {teacher_level_label(teacher.level)}\n"
        f"⭐ {teacher.rating_average:.1f} • выполнено: {teacher.completed_orders_count}\n\n"
        "Выберите услугу:",
        reply_markup=teacher_services_kb(services, back_callback_data=back_to_list, kind=kind),
    )


async def on_catalog_teacher_service(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        teacher_service_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    kind = parts[3]

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(TeacherService)
            .options(
                selectinload(TeacherService.teacher),
                selectinload(TeacherService.subject),
                selectinload(TeacherService.service_type),
            )
            .where(TeacherService.id == teacher_service_id, TeacherService.is_active.is_(True))
        )
        service = result.scalar_one_or_none()

    if service is None:
        await callback_query.message.edit_text("Услуга не найдена.")
        return

    teacher = service.teacher
    subject = service.subject
    service_type = service.service_type

    teacher_name = teacher.display_name if teacher else f"Преподаватель #{service.teacher_id}"
    subject_title = subject.title if subject else f"Предмет #{service.subject_id}"
    service_title = service_type.title if service_type else f"Тип #{service.service_type_id}"
    duration = f"{service_type.duration_minutes} мин" if service_type else "—"

    back_callback_data = f"catalog:teacher:{service.teacher_id}:{service.subject_id}:{kind}"
    await callback_query.message.edit_text(
        "Вы выбрали услугу:\n\n"
        f"Преподаватель: {teacher_name}\n"
        f"Направление: {subject_title}\n"
        f"Формат: {service_title} ({duration})\n"
        f"Цена: {service.price_amount} {service.currency}\n\n"
        "Создать заявку?",
        reply_markup=request_confirm_kb(
            service.id, back_callback_data=back_callback_data, kind=kind
        ),
    )


async def on_request_create(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) not in (3, 4):
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        teacher_service_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    kind = parts[3] if len(parts) == 4 else "any"
    await _start_request_flow(callback_query, state, teacher_service_id, kind)


async def on_request_comment(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) not in (3, 4):
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        teacher_service_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    kind = parts[3] if len(parts) == 4 else "any"
    await _start_request_flow(callback_query, state, teacher_service_id, kind)


async def _start_request_flow(
    callback_query: types.CallbackQuery,
    state: FSMContext,
    teacher_service_id: int,
    kind: str,
) -> None:
    await state.update_data(teacher_service_id=teacher_service_id, kind=kind)
    await OrderRequestStates.topic.set()
    await callback_query.message.edit_text(
        "Введите тему занятия (например: дроби). Можно '-' чтобы пропустить:",
        reply_markup=cancel_kb(f"catalog:ts:{teacher_service_id}:{kind}", text="Отмена"),
    )


async def on_request_topic(message: types.Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if not topic:
        await message.answer("Введите тему или '-' чтобы пропустить.")
        return
    if topic == "-":
        topic = None

    await state.update_data(topic=topic)
    await OrderRequestStates.desired_datetime.set()
    await message.answer(
        "Введите желаемую дату и время (например: 24.01.2025 18:00). "
        "Можно '-' если пока не знаете:",
        reply_markup=cancel_kb("student:browse", text="Отмена"),
    )


async def on_request_desired_datetime(message: types.Message, state: FSMContext) -> None:
    raw_value = (message.text or "").strip()
    if not raw_value:
        await message.answer("Введите дату/время или '-' чтобы пропустить.")
        return
    if raw_value == "-":
        await state.update_data(desired_start_at=None)
    else:
        desired_start_at = parse_datetime(raw_value)
        if desired_start_at is None:
            await message.answer("Не смог распознать дату. Формат: 24.01.2025 18:00")
            return
        await state.update_data(desired_start_at=desired_start_at)

    await OrderRequestStates.comment.set()
    await message.answer(
        "Комментарий к заявке (можно '-' если без комментария):",
        reply_markup=cancel_kb("student:browse", text="Отмена"),
    )


async def on_request_comment_text(message: types.Message, state: FSMContext) -> None:
    data = await state.get_data()
    teacher_service_id = data.get("teacher_service_id")
    kind = data.get("kind", "any")
    topic = data.get("topic")
    desired_start_at = data.get("desired_start_at")
    if not isinstance(teacher_service_id, int):
        await state.finish()
        await message.answer("Ошибка: не выбрана услуга.")
        return

    comment = (message.text or "").strip()
    if not comment:
        await message.answer("Введите комментарий или '-' чтобы продолжить без комментария.")
        return
    if comment == "-":
        comment = None

    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_id(session, message.from_user)
        service_result = await session.execute(
            select(TeacherService)
            .options(selectinload(TeacherService.teacher), selectinload(TeacherService.service_type))
            .where(TeacherService.id == teacher_service_id, TeacherService.is_active.is_(True))
        )
        teacher_service = service_result.scalar_one_or_none()
        if teacher_service is None:
            await state.finish()
            await message.answer("Услуга не найдена.")
            return

        desired_end_at = None
        if desired_start_at is not None and teacher_service.service_type:
            desired_end_at = desired_start_at + timedelta(
                minutes=teacher_service.service_type.duration_minutes
            )

        req = await create_order_request(
            session=session,
            student_id=student_id,
            teacher_id=teacher_service.teacher_id,
            teacher_service=teacher_service,
            topic=topic,
            desired_start_at=desired_start_at,
            desired_end_at=desired_end_at,
            comment=comment,
        )

    await state.finish()
    await message.answer(f"Заявка создана ✅\nID: {req.id}", reply_markup=after_request_created_kb())


def register_student_browse_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_browse, lambda c: c.data == "student:browse", state="*")
    dp.register_callback_query_handler(
        on_catalog_subject, lambda c: (c.data or "").startswith("catalog:subject:"), state="*"
    )
    dp.register_callback_query_handler(
        on_catalog_kind, lambda c: (c.data or "").startswith("catalog:kind:"), state="*"
    )
    dp.register_callback_query_handler(
        on_catalog_qualification, lambda c: (c.data or "").startswith("catalog:qual:"), state="*"
    )
    dp.register_callback_query_handler(
        on_catalog_teacher, lambda c: (c.data or "").startswith("catalog:teacher:"), state="*"
    )
    dp.register_callback_query_handler(
        on_catalog_teacher_service, lambda c: (c.data or "").startswith("catalog:ts:"), state="*"
    )
    dp.register_callback_query_handler(
        on_request_create, lambda c: (c.data or "").startswith("request:create:"), state="*"
    )
    dp.register_callback_query_handler(
        on_request_comment, lambda c: (c.data or "").startswith("request:comment:"), state="*"
    )
    dp.register_message_handler(on_request_topic, state=OrderRequestStates.topic)
    dp.register_message_handler(on_request_desired_datetime, state=OrderRequestStates.desired_datetime)
    dp.register_message_handler(on_request_comment_text, state=OrderRequestStates.comment)
