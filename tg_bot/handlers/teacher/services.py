from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import (
    cancel_add_service_kb,
    service_types_pick_kb,
    subjects_pick_kb,
    teacher_services_manage_kb,
)
from tg_bot.models import ServiceType, Subject, TeacherProfile, TeacherService, UserRole
from tg_bot.services.users import ensure_teacher_profile, upsert_user
from tg_bot.services.teacher_levels import price_cap_for_service, teacher_level_label
from tg_bot.states.teacher_services import TeacherServiceAddStates


def _render_services(services: list[TeacherService]) -> str:
    if not services:
        return (
            "Услуги и цены\n\n"
            "Пока нет услуг. Нажмите «Добавить услугу», чтобы появиться в каталоге."
        )

    lines = ["Услуги и цены\n"]
    for idx, service in enumerate(services, start=1):
        subject = service.subject.title if service.subject else f"Предмет #{service.subject_id}"
        service_type = (
            service.service_type.title if service.service_type else f"Тип #{service.service_type_id}"
        )
        lines.append(f"{idx}. {subject} / {service_type} — {service.price_amount} {service.currency}")
    return "\n".join(lines)


async def _ensure_teacher_id(session, tg_user: types.User, config) -> int:
    user = await upsert_user(
        session=session,
        tg_user_id=tg_user.id,
        role=UserRole.TEACHER,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
    )
    profile = await ensure_teacher_profile(
        session, user, subscription_default_days=config.subscription.default_days
    )
    await session.commit()
    return profile.id


async def on_teacher_services(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    config = callback_query.bot["config"]
    async with sessionmaker() as session:
        teacher_id = await _ensure_teacher_id(session, callback_query.from_user, config)
        result = await session.execute(
            select(TeacherService)
            .options(selectinload(TeacherService.subject), selectinload(TeacherService.service_type))
            .where(TeacherService.teacher_id == teacher_id, TeacherService.is_active.is_(True))
            .order_by(TeacherService.id.desc())
        )
        services = list(result.scalars().all())

    await callback_query.message.edit_text(
        _render_services(services),
        reply_markup=teacher_services_manage_kb(services),
    )


async def on_teacher_service_add(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(select(Subject).where(Subject.is_active.is_(True)).order_by(Subject.title))
        subjects = list(result.scalars().all())

    await callback_query.message.edit_text(
        "Выберите предмет:",
        reply_markup=subjects_pick_kb(subjects),
    )


async def on_teacher_service_add_subject(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректный предмет.", reply_markup=None)
        return

    try:
        subject_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректный предмет.", reply_markup=None)
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(ServiceType).where(ServiceType.is_active.is_(True)).order_by(ServiceType.duration_minutes)
        )
        service_types = list(result.scalars().all())

    await callback_query.message.edit_text(
        "Выберите формат/длительность:",
        reply_markup=service_types_pick_kb(subject_id, service_types),
    )


async def on_teacher_service_add_type(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректный тип услуги.", reply_markup=None)
        return

    try:
        service_type_id = int(parts[2])
        subject_id = int(parts[3])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректный тип услуги.", reply_markup=None)
        return

    await state.update_data(subject_id=subject_id, service_type_id=service_type_id)
    await TeacherServiceAddStates.price.set()
    await callback_query.message.edit_text(
        "Введите цену (целое число, RUB):",
        reply_markup=cancel_add_service_kb(),
    )


async def on_teacher_service_add_price(message: types.Message, state: FSMContext) -> None:
    raw_price = (message.text or "").strip()
    try:
        price = int(raw_price)
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите корректную цену (целое число больше 0).")
        return

    data = await state.get_data()
    subject_id = data.get("subject_id")
    service_type_id = data.get("service_type_id")
    if not isinstance(subject_id, int) or not isinstance(service_type_id, int):
        await state.finish()
        await message.answer("Ошибка: не выбран предмет/тип услуги.")
        return

    sessionmaker = message.bot["db_sessionmaker"]
    config = message.bot["config"]
    async with sessionmaker() as session:
        teacher_id = await _ensure_teacher_id(session, message.from_user, config)

        service_type_result = await session.execute(
            select(ServiceType).where(ServiceType.id == service_type_id)
        )
        service_type = service_type_result.scalar_one_or_none()
        if service_type is None:
            await message.answer("Ошибка: не найден тип услуги.")
            return

        teacher_result = await session.execute(
            select(TeacherProfile).where(TeacherProfile.id == teacher_id)
        )
        teacher = teacher_result.scalar_one_or_none()
        if teacher is None:
            await message.answer("Ошибка: профиль преподавателя не найден.")
            return

        cap = price_cap_for_service(teacher.level, service_type)
        if cap is not None and price > cap:
            await message.answer(
                f"Для уровня «{teacher_level_label(teacher.level)}» "
                f"максимальная цена за {service_type.duration_minutes} мин — {cap} RUB."
            )
            return

        existing_result = await session.execute(
            select(TeacherService).where(
                TeacherService.teacher_id == teacher_id,
                TeacherService.subject_id == subject_id,
                TeacherService.service_type_id == service_type_id,
            )
        )
        existing = existing_result.scalar_one_or_none()
        if existing is None:
            service = TeacherService(
                teacher_id=teacher_id,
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

        result = await session.execute(
            select(TeacherService)
            .options(selectinload(TeacherService.subject), selectinload(TeacherService.service_type))
            .where(TeacherService.teacher_id == teacher_id, TeacherService.is_active.is_(True))
            .order_by(TeacherService.id.desc())
        )
        services = list(result.scalars().all())

    await state.finish()
    await message.answer("Сохранено ✅")
    await message.answer(_render_services(services), reply_markup=teacher_services_manage_kb(services))


async def on_teacher_service_delete(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.", reply_markup=None)
        return

    try:
        service_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.", reply_markup=None)
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    config = callback_query.bot["config"]
    async with sessionmaker() as session:
        teacher_id = await _ensure_teacher_id(session, callback_query.from_user, config)
        result = await session.execute(
            select(TeacherService).where(
                TeacherService.id == service_id, TeacherService.teacher_id == teacher_id
            )
        )
        service = result.scalar_one_or_none()
        if service is None:
            await callback_query.message.edit_text("Услуга не найдена.", reply_markup=None)
            return

        service.is_active = False
        await session.commit()

        result = await session.execute(
            select(TeacherService)
            .options(selectinload(TeacherService.subject), selectinload(TeacherService.service_type))
            .where(TeacherService.teacher_id == teacher_id, TeacherService.is_active.is_(True))
            .order_by(TeacherService.id.desc())
        )
        services = list(result.scalars().all())

    await callback_query.message.edit_text(
        _render_services(services),
        reply_markup=teacher_services_manage_kb(services),
    )


def register_teacher_services_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_services, lambda c: c.data == "teacher:services", state="*")
    dp.register_callback_query_handler(on_teacher_service_add, lambda c: c.data == "teacher:service_add", state="*")
    dp.register_callback_query_handler(
        on_teacher_service_add_subject,
        lambda c: (c.data or "").startswith("teacher:service_add_subject:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_teacher_service_add_type,
        lambda c: (c.data or "").startswith("teacher:service_add_type:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_teacher_service_delete,
        lambda c: (c.data or "").startswith("teacher:service_del:"),
        state="*",
    )
    dp.register_message_handler(on_teacher_service_add_price, state=TeacherServiceAddStates.price)
