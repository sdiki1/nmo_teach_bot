from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import (
    after_request_created_kb,
    cancel_kb,
    request_confirm_kb,
    service_kind_kb,
    subjects_kb,
    teacher_services_kb,
    teachers_kb,
)
from tg_bot.models import (
    ServiceKind,
    ServiceType,
    Subject,
    TeacherProfile,
    TeacherService,
    UserRole,
)
from tg_bot.services.order_requests import create_order_request
from tg_bot.services.users import ensure_student_profile, upsert_user
from tg_bot.states.order_request import OrderRequestStates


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

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        subject_result = await session.execute(select(Subject).where(Subject.id == subject_id))
        subject = subject_result.scalar_one_or_none()

        stmt = (
            select(TeacherProfile)
            .join(TeacherService, TeacherService.teacher_id == TeacherProfile.id)
            .join(ServiceType, ServiceType.id == TeacherService.service_type_id)
            .where(
                TeacherProfile.is_active.is_(True),
                TeacherService.is_active.is_(True),
                TeacherService.subject_id == subject_id,
            )
            .distinct()
            .order_by(TeacherProfile.completed_orders_count.desc(), TeacherProfile.rating_average.desc())
        )
        if kind_enum is not None:
            stmt = stmt.where(ServiceType.kind == kind_enum)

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

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_id(session, callback_query.from_user)
        service_result = await session.execute(
            select(TeacherService)
            .options(selectinload(TeacherService.teacher), selectinload(TeacherService.service_type))
            .where(TeacherService.id == teacher_service_id, TeacherService.is_active.is_(True))
        )
        teacher_service = service_result.scalar_one_or_none()
        if teacher_service is None:
            await callback_query.message.edit_text("Услуга не найдена.")
            return

        req = await create_order_request(
            session=session,
            student_id=student_id,
            teacher_id=teacher_service.teacher_id,
            teacher_service=teacher_service,
            comment=None,
        )

    await callback_query.message.edit_text(
        f"Заявка создана ✅\nID: {req.id}",
        reply_markup=after_request_created_kb(),
    )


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
    await state.update_data(teacher_service_id=teacher_service_id, kind=kind)
    await OrderRequestStates.comment.set()
    await callback_query.message.edit_text(
        "Напишите комментарий к заявке (можно '-' если без комментария):",
        reply_markup=cancel_kb(f"catalog:ts:{teacher_service_id}:{kind}", text="Отмена"),
    )


async def on_request_comment_text(message: types.Message, state: FSMContext) -> None:
    data = await state.get_data()
    teacher_service_id = data.get("teacher_service_id")
    kind = data.get("kind", "any")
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

        req = await create_order_request(
            session=session,
            student_id=student_id,
            teacher_id=teacher_service.teacher_id,
            teacher_service=teacher_service,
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
    dp.register_message_handler(on_request_comment_text, state=OrderRequestStates.comment)
