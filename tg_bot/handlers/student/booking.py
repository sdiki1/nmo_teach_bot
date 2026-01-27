from datetime import date, datetime, time, timedelta, timezone

from aiogram import Dispatcher, types
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb, student_booking_grid_kb
from tg_bot.models import (
    AvailabilitySlot,
    AvailabilityStatus,
    OrderRequest,
    RequestStatus,
    ServiceType,
    TeacherProfile,
    UserRole,
)
from tg_bot.services.booking_rules import is_slot_bookable
from tg_bot.services.bookings import create_booking_and_payment
from tg_bot.misc.datetime import utcnow
from tg_bot.misc.schedule_grid import (
    GRID_DAYS,
    GRID_DAY_END_MINUTES,
    GRID_DAY_START_MINUTES,
    GRID_DEFAULT_INTERVAL,
    GRID_WINDOW_SLOTS,
    build_days,
    build_time_slots,
    cell_range,
    clamp_time_offset,
    default_time_offset,
    get_grid_start,
    max_grid_offset,
    max_time_offset,
    normalize_interval,
)
from tg_bot.services.payments import send_booking_invoice
from tg_bot.services.restrictions import get_active_restriction
from tg_bot.services.users import ensure_student_profile, upsert_user



async def _ensure_student_profile_id(session, tg_user: types.User) -> int:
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


def _render_request_line(req: OrderRequest) -> str:
    teacher_name = (
        (req.teacher.display_name or f"Преподаватель #{req.teacher_id}")
        if req.teacher
        else f"Преподаватель #{req.teacher_id}"
    )
    subject = req.subject.title if req.subject else f"Предмет #{req.subject_id}"
    return f"#{req.id} • {teacher_name} • {subject}"


def _render_slot_label(slot: AvailabilitySlot) -> str:
    start = slot.start_at.strftime("%d.%m %H:%M")
    end = slot.end_at.strftime("%H:%M")
    return f"{start}-{end}"


def _render_range_label(start_at: datetime, end_at: datetime) -> str:
    start_label = start_at.strftime("%d.%m %H:%M")
    if end_at.date() == start_at.date():
        end_label = end_at.strftime("%H:%M")
    else:
        end_label = end_at.strftime("%d.%m %H:%M")
    return f"{start_label}-{end_label}"


def _slot_duration_minutes(slot: AvailabilitySlot) -> int:
    return int((slot.end_at - slot.start_at).total_seconds() / 60)


def _build_slots_by_start(
    slots: list[AvailabilitySlot],
    *,
    now: datetime,
    min_notice_minutes: int,
    horizon_days: int,
) -> dict[datetime, AvailabilitySlot]:
    slots_by_start: dict[datetime, AvailabilitySlot] = {}
    for slot in slots:
        if slot.status != AvailabilityStatus.AVAILABLE:
            continue
        if slot.end_at <= slot.start_at:
            continue
        if not is_slot_bookable(slot.start_at, now, min_notice_minutes, horizon_days):
            continue
        slots_by_start[slot.start_at] = slot
    return slots_by_start


def _build_slot_chain(
    start_slot: AvailabilitySlot,
    *,
    required_minutes: int,
    slots_by_start: dict[datetime, AvailabilitySlot],
) -> list[AvailabilitySlot] | None:
    total_minutes = _slot_duration_minutes(start_slot)
    if total_minutes <= 0:
        return None
    chain = [start_slot]
    current_end = start_slot.end_at
    while total_minutes < required_minutes:
        next_slot = slots_by_start.get(current_end)
        if next_slot is None:
            return None
        next_duration = _slot_duration_minutes(next_slot)
        if next_duration <= 0:
            return None
        chain.append(next_slot)
        total_minutes += next_duration
        current_end = next_slot.end_at
    return chain


def _is_grid_aligned(start_at: datetime, interval_minutes: int) -> bool:
    if start_at.second or start_at.microsecond:
        return False
    if start_at.minute % interval_minutes != 0:
        return False
    total_minutes = start_at.hour * 60 + start_at.minute
    return GRID_DAY_START_MINUTES <= total_minutes < GRID_DAY_END_MINUTES


def _build_available_cells(
    *,
    interval_minutes: int,
    duration_minutes: int | None,
    slots_by_start: dict[datetime, AvailabilitySlot],
    allowed_cells: set[tuple[date, time]],
    horizon_end: datetime,
) -> tuple[dict[tuple[date, time], int], int]:
    available_cells: dict[tuple[date, time], int] = {}
    offgrid_count = 0
    for slot in slots_by_start.values():
        required_minutes = duration_minutes or _slot_duration_minutes(slot)
        if required_minutes <= 0:
            continue
        required_end = slot.start_at + timedelta(minutes=required_minutes)
        if required_end > horizon_end:
            continue
        chain = _build_slot_chain(
            slot, required_minutes=required_minutes, slots_by_start=slots_by_start
        )
        if chain is None:
            continue
        if not _is_grid_aligned(slot.start_at, interval_minutes):
            offgrid_count += 1
            continue
        day = slot.start_at.date()
        slot_time = time(slot.start_at.hour, slot.start_at.minute)
        if (day, slot_time) not in allowed_cells:
            offgrid_count += 1
            continue
        available_cells[(day, slot_time)] = slot.id
    return available_cells, offgrid_count


def _build_disabled_cells(
    grid_start: date,
    time_slots: list[time],
    earliest_start: datetime,
    horizon_end: datetime,
    interval_minutes: int,
) -> set[tuple[date, time]]:
    disabled: set[tuple[date, time]] = set()
    for day_offset in range(GRID_DAYS):
        day = grid_start + timedelta(days=day_offset)
        for slot_time in time_slots:
            cell_start, _ = cell_range(day, slot_time, slot_minutes=interval_minutes)
            if cell_start < earliest_start or cell_start > horizon_end:
                disabled.add((day, slot_time))
    return disabled


def _render_grid_text(grid_start: date, has_offgrid_slots: bool) -> str:
    grid_end = grid_start + timedelta(days=GRID_DAYS - 1)
    lines = [
        "Выберите слот (3 дня)",
        f"{grid_start.strftime('%d.%m')}–{grid_end.strftime('%d.%m')}",
        "",
        "✅ доступно • ⬜ нет слота • · недоступно",
    ]
    if has_offgrid_slots:
        lines.append("Есть слоты вне сетки — откройте список.")
    return "\n".join(lines)


async def _load_booking_context(
    session, student_id: int, request_id: int, now: datetime
) -> tuple[OrderRequest | None, TeacherProfile | None, str | None]:
    req_result = await session.execute(
        select(OrderRequest)
        .options(selectinload(OrderRequest.service_type), selectinload(OrderRequest.booking))
        .where(
            OrderRequest.id == request_id,
            OrderRequest.student_id == student_id,
            OrderRequest.status.in_([RequestStatus.NEW, RequestStatus.ACCEPTED]),
        )
    )
    req = req_result.scalar_one_or_none()
    if req is None or req.booking is not None:
        return None, None, "Заявка не найдена или уже забронирована."

    teacher_result = await session.execute(
        select(TeacherProfile).where(TeacherProfile.id == req.teacher_id)
    )
    teacher = teacher_result.scalar_one_or_none()
    if teacher is None or not teacher.is_active:
        return req, None, "Преподаватель недоступен."
    if teacher.subscription_end_at and teacher.subscription_end_at < now:
        return req, teacher, "Подписка преподавателя истекла."
    restriction = await get_active_restriction(session, req.teacher_id, now)
    if restriction is not None:
        return req, teacher, "Преподаватель временно недоступен."
    return req, teacher, None


async def _get_service_duration(session, req: OrderRequest) -> int | None:
    if req.service_type and req.service_type.duration_minutes:
        return req.service_type.duration_minutes
    if req.service_type_id is None:
        return None
    result = await session.execute(
        select(ServiceType.duration_minutes).where(ServiceType.id == req.service_type_id)
    )
    return result.scalar_one_or_none()


async def _send_booking_grid(
    callback_query: types.CallbackQuery,
    request_id: int,
    page_offset: int,
    interval_minutes: int,
    time_offset: int,
) -> None:
    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    now = utcnow()
    horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)
    earliest_start = now + timedelta(minutes=config.booking.min_booking_notice_minutes)

    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        req, _teacher, error = await _load_booking_context(session, student_id, request_id, now)
        if error:
            await callback_query.message.edit_text(error, reply_markup=back_kb("student:booking"))
            return
        if req is None:
            await callback_query.message.edit_text("Заявка не найдена.", reply_markup=back_kb("student:booking"))
            return

        max_offset = max_grid_offset(now, config.booking.schedule_horizon_days)
        safe_offset = max(0, min(page_offset, max_offset))
        interval = normalize_interval(interval_minutes)
        safe_time_offset = clamp_time_offset(
            time_offset,
            interval,
            window_slots=GRID_WINDOW_SLOTS,
            day_start_minutes=GRID_DAY_START_MINUTES,
            day_end_minutes=GRID_DAY_END_MINUTES,
        )
        grid_start = get_grid_start(now.date(), safe_offset)
        range_start = datetime.combine(grid_start, time(0, 0), tzinfo=timezone.utc)
        range_end = range_start + timedelta(days=GRID_DAYS)

        duration_minutes = await _get_service_duration(session, req)
        extend_minutes = duration_minutes or 0
        extended_end = range_end + timedelta(minutes=extend_minutes)

        slots_result = await session.execute(
            select(AvailabilitySlot)
            .where(
                AvailabilitySlot.teacher_id == req.teacher_id,
                AvailabilitySlot.start_at >= range_start,
                AvailabilitySlot.start_at < extended_end,
                AvailabilitySlot.start_at >= now,
            )
            .order_by(AvailabilitySlot.start_at)
        )
        slots = list(slots_result.scalars().all())
        time_slots = build_time_slots(
            interval_minutes=interval,
            time_offset=safe_time_offset,
            window_slots=GRID_WINDOW_SLOTS,
            day_start_minutes=GRID_DAY_START_MINUTES,
        )
        days = build_days(grid_start)
        allowed_cells = {(day, slot_time) for day in days for slot_time in time_slots}
        slots_by_start = _build_slots_by_start(
            slots,
            now=now,
            min_notice_minutes=config.booking.min_booking_notice_minutes,
            horizon_days=config.booking.schedule_horizon_days,
        )
        available_cells, offgrid_count = _build_available_cells(
            interval_minutes=interval,
            duration_minutes=duration_minutes,
            slots_by_start=slots_by_start,
            allowed_cells=allowed_cells,
            horizon_end=horizon_end,
        )
        disabled_cells = _build_disabled_cells(
            grid_start,
            time_slots,
            earliest_start,
            horizon_end,
            interval,
        )
        max_time = max_time_offset(
            interval,
            window_slots=GRID_WINDOW_SLOTS,
            day_start_minutes=GRID_DAY_START_MINUTES,
            day_end_minutes=GRID_DAY_END_MINUTES,
        )

        await callback_query.message.edit_text(
            _render_grid_text(grid_start, offgrid_count > 0),
            reply_markup=student_booking_grid_kb(
                days,
                time_slots,
                available_cells,
                disabled_cells,
                request_id=request_id,
                page_offset=safe_offset,
                max_offset=max_offset,
                interval_minutes=interval,
                time_offset=safe_time_offset,
                max_time_offset=max_time,
                show_list=True,
            ),
        )


async def _send_booking_list(
    callback_query: types.CallbackQuery,
    request_id: int,
) -> None:
    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    now = utcnow()

    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        req, _teacher, error = await _load_booking_context(session, student_id, request_id, now)
        if error:
            await callback_query.message.edit_text(error, reply_markup=back_kb("student:booking"))
            return
        if req is None:
            await callback_query.message.edit_text("Заявка не найдена.", reply_markup=back_kb("student:booking"))
            return

        duration_minutes = await _get_service_duration(session, req)
        horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)
        result = await session.execute(
            select(AvailabilitySlot)
            .where(
                AvailabilitySlot.teacher_id == req.teacher_id,
                AvailabilitySlot.status == AvailabilityStatus.AVAILABLE,
                AvailabilitySlot.start_at >= now,
                AvailabilitySlot.start_at <= horizon_end,
            )
            .order_by(AvailabilitySlot.start_at)
        )
        slots = list(result.scalars().all())
        slots_by_start = _build_slots_by_start(
            slots,
            now=now,
            min_notice_minutes=config.booking.min_booking_notice_minutes,
            horizon_days=config.booking.schedule_horizon_days,
        )

        start_slots: list[tuple[AvailabilitySlot, int]] = []
        for slot in sorted(slots_by_start.values(), key=lambda s: s.start_at):
            required = duration_minutes or _slot_duration_minutes(slot)
            if slot.start_at + timedelta(minutes=required) > horizon_end:
                continue
            chain = _build_slot_chain(
                slot,
                required_minutes=required,
                slots_by_start=slots_by_start,
            )
            if chain is None:
                continue
            start_slots.append((slot, required))
            if len(start_slots) >= 30:
                break

        if not start_slots:
            await callback_query.message.edit_text(
                "Свободных слотов пока нет.",
                reply_markup=back_kb("student:booking"),
            )
            return

        rows = [
            [
                types.InlineKeyboardButton(
                    text=_render_range_label(
                        slot.start_at,
                        slot.start_at + timedelta(minutes=required),
                    ),
                    callback_data=f"student_booking:slot:{request_id}:{slot.id}",
                )
            ]
            for slot, required in start_slots
        ]
        rows.insert(
            0,
            [
                types.InlineKeyboardButton(
                    text="🧩 Таблица",
                    callback_data=(
                        f"student_booking:grid:{request_id}:0:{GRID_DEFAULT_INTERVAL}:"
                        f"{default_time_offset(GRID_DEFAULT_INTERVAL)}"
                    ),
                )
            ],
        )
        rows.append([types.InlineKeyboardButton(text="Назад", callback_data="student:booking")])
        await callback_query.message.edit_text(
            "Выберите удобное время:",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows),
        )


async def on_student_booking(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(OrderRequest)
            .options(
                selectinload(OrderRequest.teacher),
                selectinload(OrderRequest.subject),
                selectinload(OrderRequest.booking),
            )
            .where(
                OrderRequest.student_id == student_id,
                OrderRequest.status.in_([RequestStatus.NEW, RequestStatus.ACCEPTED]),
                ~OrderRequest.booking.has(),
            )
            .order_by(OrderRequest.created_at.desc())
            .limit(10)
        )
        requests = list(result.scalars().all())

    if not requests:
        await callback_query.message.edit_text(
            "Бронирование\n\nНет заявок, готовых к выбору времени.",
            reply_markup=back_kb("menu:student"),
        )
        return

    rows = [
        [
            types.InlineKeyboardButton(
                text=_render_request_line(req),
                callback_data=f"student_booking:req:{req.id}",
            )
        ]
        for req in requests
    ]
    rows.append([types.InlineKeyboardButton(text="Назад", callback_data="menu:student")])
    await callback_query.message.edit_text(
        "Выберите заявку для бронирования:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def on_student_booking_request(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        request_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    interval_minutes = GRID_DEFAULT_INTERVAL
    await _send_booking_grid(
        callback_query,
        request_id,
        0,
        interval_minutes,
        default_time_offset(interval_minutes),
    )


async def on_student_booking_grid(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) not in (4, 6):
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return
    try:
        request_id = int(parts[2])
        page_offset = int(parts[3])
        if len(parts) == 6:
            interval_minutes = int(parts[4])
            time_offset = int(parts[5])
        else:
            interval_minutes = GRID_DEFAULT_INTERVAL
            time_offset = default_time_offset(interval_minutes)
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    await _send_booking_grid(
        callback_query,
        request_id,
        page_offset,
        interval_minutes,
        time_offset,
    )


async def on_student_booking_list(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return
    try:
        request_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    await _send_booking_list(callback_query, request_id)


async def on_student_booking_noop(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()


async def on_student_booking_disabled(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer("Слот недоступен.")


async def on_student_booking_slot(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        request_id = int(parts[2])
        slot_id = int(parts[3])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        now = utcnow()
        req, _teacher, error = await _load_booking_context(session, student_id, request_id, now)
        if error:
            await callback_query.message.edit_text(error, reply_markup=back_kb("student:booking"))
            return
        if req is None:
            await callback_query.message.edit_text(
                "Заявка не найдена или уже забронирована.",
                reply_markup=back_kb("student:booking"),
            )
            return

        slot_result = await session.execute(
            select(AvailabilitySlot).where(
                AvailabilitySlot.id == slot_id,
                AvailabilitySlot.teacher_id == req.teacher_id,
                AvailabilitySlot.status == AvailabilityStatus.AVAILABLE,
            )
        )
        slot = slot_result.scalar_one_or_none()
        if slot is None:
            await callback_query.message.edit_text(
                "Слот недоступен.",
                reply_markup=back_kb("student:booking"),
            )
            return

        if not is_slot_bookable(
            slot.start_at,
            now,
            config.booking.min_booking_notice_minutes,
            config.booking.schedule_horizon_days,
        ):
            await callback_query.message.edit_text(
                "Этот слот уже недоступен.",
                reply_markup=back_kb("student:booking"),
            )
            return

        duration_minutes = await _get_service_duration(session, req)
        if duration_minutes is None:
            await callback_query.message.edit_text(
                "Не удалось определить длительность услуги.",
                reply_markup=back_kb("student:booking"),
            )
            return

        chain_end = slot.start_at + timedelta(minutes=duration_minutes)
        horizon_limit = now + timedelta(days=config.booking.schedule_horizon_days)
        if chain_end > horizon_limit:
            await callback_query.message.edit_text(
                "Выбранный слот выходит за пределы горизонта расписания.",
                reply_markup=back_kb("student:booking"),
            )
            return
        chain_result = await session.execute(
            select(AvailabilitySlot)
            .where(
                AvailabilitySlot.teacher_id == req.teacher_id,
                AvailabilitySlot.status == AvailabilityStatus.AVAILABLE,
                AvailabilitySlot.start_at >= slot.start_at,
                AvailabilitySlot.start_at < chain_end,
            )
            .order_by(AvailabilitySlot.start_at)
        )
        chain_slots = list(chain_result.scalars().all())
        slots_by_start = _build_slots_by_start(
            chain_slots,
            now=now,
            min_notice_minutes=config.booking.min_booking_notice_minutes,
            horizon_days=config.booking.schedule_horizon_days,
        )
        start_slot = slots_by_start.get(slot.start_at)
        if start_slot is None:
            await callback_query.message.edit_text(
                "Слот недоступен.",
                reply_markup=back_kb("student:booking"),
            )
            return

        chain = _build_slot_chain(
            start_slot,
            required_minutes=duration_minutes,
            slots_by_start=slots_by_start,
        )
        if chain is None:
            await callback_query.message.edit_text(
                "Недостаточно подряд идущих слотов для выбранной длительности.",
                reply_markup=back_kb("student:booking"),
            )
            return

        booking, _payment = await create_booking_and_payment(
            session,
            order_request=req,
            slots=chain,
            duration_minutes=duration_minutes,
            provider=config.payment.provider,
            start_at=start_slot.start_at,
            end_at=start_slot.start_at + timedelta(minutes=duration_minutes),
        )

    try:
        sent = await send_booking_invoice(
            callback_query.bot,
            chat_id=callback_query.from_user.id,
            booking=booking,
            config=config,
        )
    except Exception:
        sent = False
    if sent:
        await callback_query.message.edit_text(
            f"Бронирование создано ✅\nЗаказ #{booking.id}\n"
            "Счет выставлен, завершите оплату в Telegram.",
            reply_markup=back_kb("menu:student"),
        )
    else:
        await callback_query.message.edit_text(
            f"Бронирование создано ✅\nЗаказ #{booking.id}\n"
            "Перейдите в раздел «Оплата», чтобы завершить оплату.",
            reply_markup=back_kb("student:payment"),
        )


def register_student_booking_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_booking, lambda c: c.data == "student:booking", state="*")
    dp.register_callback_query_handler(
        on_student_booking_request,
        lambda c: (c.data or "").startswith("student_booking:req:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_student_booking_grid,
        lambda c: (c.data or "").startswith("student_booking:grid:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_student_booking_list,
        lambda c: (c.data or "").startswith("student_booking:list:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_student_booking_slot,
        lambda c: (c.data or "").startswith("student_booking:slot:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_student_booking_noop,
        lambda c: c.data == "student_booking:noop",
        state="*",
    )
    dp.register_callback_query_handler(
        on_student_booking_disabled,
        lambda c: c.data == "student_booking:disabled",
        state="*",
    )
