from datetime import date, datetime, time, timedelta, timezone

from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import and_, select

from tg_bot.keyboards import cancel_kb, teacher_schedule_grid_kb, teacher_schedule_kb
from tg_bot.misc.datetime import parse_slot_input, utcnow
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
from tg_bot.models import AvailabilitySlot, AvailabilityStatus, TeacherProfile, UserRole
from tg_bot.services.restrictions import enforce_weekly_quota, get_active_restriction
from tg_bot.services.users import ensure_teacher_profile, upsert_user
from tg_bot.states.schedule import TeacherScheduleStates


STATUS_LABELS = {
    AvailabilityStatus.AVAILABLE: "✅ свободен",
    AvailabilityStatus.RESERVED: "⏳ занят",
    AvailabilityStatus.BLOCKED: "🚫 закрыт",
}



async def _ensure_teacher(session, tg_user: types.User, config) -> TeacherProfile:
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
    return profile


async def _check_teacher_access(
    session, profile: TeacherProfile, config
) -> str | None:
    now = utcnow()
    if not profile.is_active:
        return "Профиль преподавателя неактивен. Обратитесь к администратору."
    if profile.subscription_end_at and profile.subscription_end_at < now:
        until = profile.subscription_end_at.strftime("%d.%m.%Y")
        return f"Подписка истекла {until}. Обратитесь к администратору для продления."

    restriction = await get_active_restriction(session, profile.id, now)
    if restriction is not None:
        until = restriction.end_at.strftime("%d.%m.%Y")
        return f"Доступ ограничен до {until}. Причина: {restriction.note or restriction.reason.value}."

    await enforce_weekly_quota(
        session,
        profile.id,
        now,
        config.booking.weekly_quota_min_orders,
        config.booking.weekly_quota_window_days,
        config.booking.quota_block_days,
        subscription_start_at=profile.subscription_start_at,
    )
    restriction = await get_active_restriction(session, profile.id, now)
    if restriction is not None:
        until = restriction.end_at.strftime("%d.%m.%Y")
        return f"Доступ ограничен до {until}. Причина: {restriction.note or restriction.reason.value}."
    return None


def _render_slots(slots: list[AvailabilitySlot]) -> str:
    if not slots:
        return "График\n\nСлотов пока нет."
    lines = ["График (ближайшие слоты):\n"]
    for slot in slots:
        start = slot.start_at.strftime("%d.%m %H:%M")
        end = slot.end_at.strftime("%H:%M")
        status = STATUS_LABELS.get(slot.status, slot.status.value)
        lines.append(f"#{slot.id} • {start}–{end} • {status}")
    return "\n".join(lines)


async def _fetch_slots(session, teacher_id: int, config) -> list[AvailabilitySlot]:
    now = utcnow()
    horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)
    result = await session.execute(
        select(AvailabilitySlot)
        .where(
            AvailabilitySlot.teacher_id == teacher_id,
            AvailabilitySlot.start_at >= now,
            AvailabilitySlot.start_at <= horizon_end,
        )
        .order_by(AvailabilitySlot.start_at)
        .limit(30)
    )
    return list(result.scalars().all())


async def _fetch_slots_range(
    session, teacher_id: int, start_at: datetime, end_at: datetime
) -> list[AvailabilitySlot]:
    result = await session.execute(
        select(AvailabilitySlot)
        .where(
            AvailabilitySlot.teacher_id == teacher_id,
            AvailabilitySlot.start_at < end_at,
            AvailabilitySlot.end_at > start_at,
        )
        .order_by(AvailabilitySlot.start_at)
    )
    return list(result.scalars().all())


def _build_grid_cells(
    grid_start: date,
    time_slots: list[time],
    slots: list[AvailabilitySlot],
    interval_minutes: int,
) -> tuple[dict[tuple[date, time], AvailabilityStatus], set[tuple[date, time]]]:
    cell_statuses: dict[tuple[date, time], AvailabilityStatus] = {}
    overlap_cells: set[tuple[date, time]] = set()
    slot_lookup = {(slot.start_at, slot.end_at): slot for slot in slots}
    for day_offset in range(GRID_DAYS):
        day = grid_start + timedelta(days=day_offset)
        for slot_time in time_slots:
            cell_start, cell_end = cell_range(day, slot_time, slot_minutes=interval_minutes)
            exact_slot = slot_lookup.get((cell_start, cell_end))
            if exact_slot is not None:
                cell_statuses[(day, slot_time)] = exact_slot.status
                continue
            for slot in slots:
                if slot.start_at < cell_end and slot.end_at > cell_start:
                    overlap_cells.add((day, slot_time))
                    break
    return cell_statuses, overlap_cells


def _build_disabled_cells(
    grid_start: date,
    time_slots: list[time],
    now: datetime,
    horizon_end: datetime,
    interval_minutes: int,
) -> set[tuple[date, time]]:
    disabled: set[tuple[date, time]] = set()
    for day_offset in range(GRID_DAYS):
        day = grid_start + timedelta(days=day_offset)
        for slot_time in time_slots:
            cell_start, _ = cell_range(day, slot_time, slot_minutes=interval_minutes)
            if cell_start < now or cell_start > horizon_end:
                disabled.add((day, slot_time))
    return disabled


def _render_grid_text(grid_start: date) -> str:
    grid_end = grid_start + timedelta(days=GRID_DAYS - 1)
    return (
        "График (3 дня)\n"
        f"{grid_start.strftime('%d.%m')}–{grid_end.strftime('%d.%m')}\n\n"
        "Нажмите на ячейку, чтобы открыть/закрыть слот.\n"
        "✅ доступно • 🚫 закрыто • ⏳ занято\n"
        "⬜ свободно • · недоступно • ⛔ пересечение"
    )


async def _send_schedule_grid(
    callback_query: types.CallbackQuery,
    session,
    profile: TeacherProfile,
    config,
    page_offset: int,
    interval_minutes: int,
    time_offset: int,
) -> None:
    now = utcnow()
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
    slots = await _fetch_slots_range(session, profile.id, range_start, range_end)

    time_slots = build_time_slots(
        interval_minutes=interval,
        time_offset=safe_time_offset,
        window_slots=GRID_WINDOW_SLOTS,
        day_start_minutes=GRID_DAY_START_MINUTES,
    )
    cell_statuses, overlap_cells = _build_grid_cells(
        grid_start, time_slots, slots, interval
    )
    horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)
    disabled_cells = _build_disabled_cells(
        grid_start, time_slots, now, horizon_end, interval
    )
    days = build_days(grid_start)
    max_time = max_time_offset(
        interval,
        window_slots=GRID_WINDOW_SLOTS,
        day_start_minutes=GRID_DAY_START_MINUTES,
        day_end_minutes=GRID_DAY_END_MINUTES,
    )

    await callback_query.message.edit_text(
        _render_grid_text(grid_start),
        reply_markup=teacher_schedule_grid_kb(
            days,
            time_slots,
            cell_statuses,
            disabled_cells,
            overlap_cells,
            page_offset=safe_offset,
            max_offset=max_offset,
            interval_minutes=interval,
            time_offset=safe_time_offset,
            max_time_offset=max_time,
        ),
    )


async def on_teacher_schedule(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        profile = await _ensure_teacher(session, callback_query.from_user, config)

        access_error = await _check_teacher_access(session, profile, config)
        if access_error:
            await callback_query.message.edit_text(access_error, reply_markup=teacher_schedule_kb([]))
            return

        slots = await _fetch_slots(session, profile.id, config)

        await callback_query.message.edit_text(
            _render_slots(slots),
            reply_markup=teacher_schedule_kb(slots),
        )


async def on_teacher_schedule_grid(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    await state.finish()

    parts = (callback_query.data or "").split(":")
    if len(parts) not in (3, 5):
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return
    try:
        page_offset = int(parts[2])
        if len(parts) == 5:
            interval_minutes = int(parts[3])
            time_offset = int(parts[4])
        else:
            interval_minutes = GRID_DEFAULT_INTERVAL
            time_offset = default_time_offset(interval_minutes)
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        profile = await _ensure_teacher(session, callback_query.from_user, config)
        access_error = await _check_teacher_access(session, profile, config)
        if access_error:
            await callback_query.message.edit_text(access_error, reply_markup=teacher_schedule_kb([]))
            return
        await _send_schedule_grid(
            callback_query,
            session,
            profile,
            config,
            page_offset,
            interval_minutes,
            time_offset,
        )


async def on_teacher_schedule_list(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await on_teacher_schedule(callback_query, state)


async def on_teacher_schedule_cell(callback_query: types.CallbackQuery) -> None:
    parts = (callback_query.data or "").split(":")
    if len(parts) not in (5, 7):
        await callback_query.answer("Ошибка: некорректная команда.", show_alert=True)
        return

    try:
        if len(parts) == 7:
            page_offset = int(parts[2])
            interval_minutes = int(parts[3])
            time_offset = int(parts[4])
            day = date.fromisoformat(parts[5])
            time_raw = parts[6]
        else:
            page_offset = int(parts[2])
            interval_minutes = GRID_DEFAULT_INTERVAL
            time_offset = default_time_offset(interval_minutes)
            day = date.fromisoformat(parts[3])
            time_raw = parts[4]
        if len(time_raw) != 4:
            raise ValueError
        slot_time = time(int(time_raw[:2]), int(time_raw[2:]))
    except ValueError:
        await callback_query.answer("Ошибка: некорректная команда.", show_alert=True)
        return

    interval = normalize_interval(interval_minutes)
    safe_time_offset = clamp_time_offset(
        time_offset,
        interval,
        window_slots=GRID_WINDOW_SLOTS,
        day_start_minutes=GRID_DAY_START_MINUTES,
        day_end_minutes=GRID_DAY_END_MINUTES,
    )
    cell_start, cell_end = cell_range(day, slot_time, slot_minutes=interval)
    config = callback_query.bot["config"]
    now = utcnow()
    horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)
    if cell_start < now:
        await callback_query.answer("Этот слот уже в прошлом.", show_alert=True)
        return
    if cell_start > horizon_end:
        await callback_query.answer("Слот за пределами горизонта.", show_alert=True)
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        profile = await _ensure_teacher(session, callback_query.from_user, config)
        access_error = await _check_teacher_access(session, profile, config)
        if access_error:
            await callback_query.answer(access_error, show_alert=True)
            return

        existing_result = await session.execute(
            select(AvailabilitySlot).where(
                AvailabilitySlot.teacher_id == profile.id,
                AvailabilitySlot.start_at == cell_start,
                AvailabilitySlot.end_at == cell_end,
            )
        )
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            if existing.status == AvailabilityStatus.RESERVED:
                await callback_query.answer("Слот уже занят.", show_alert=True)
                return
            existing.status = (
                AvailabilityStatus.BLOCKED
                if existing.status == AvailabilityStatus.AVAILABLE
                else AvailabilityStatus.AVAILABLE
            )
            await session.commit()
            await callback_query.answer()
            await _send_schedule_grid(
                callback_query,
                session,
                profile,
                config,
                page_offset,
                interval,
                safe_time_offset,
            )
            return

        overlap = await session.execute(
            select(AvailabilitySlot.id).where(
                AvailabilitySlot.teacher_id == profile.id,
                AvailabilitySlot.start_at < cell_end,
                AvailabilitySlot.end_at > cell_start,
            )
        )
        if overlap.scalar_one_or_none() is not None:
            await callback_query.answer("Слот пересекается с существующим.", show_alert=True)
            return

        slot = AvailabilitySlot(
            teacher_id=profile.id,
            start_at=cell_start,
            end_at=cell_end,
            status=AvailabilityStatus.AVAILABLE,
        )
        session.add(slot)
        await session.commit()

        await callback_query.answer()
        await _send_schedule_grid(
            callback_query,
            session,
            profile,
            config,
            page_offset,
            interval,
            safe_time_offset,
        )


async def on_teacher_schedule_noop(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()


async def on_teacher_schedule_disabled(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer("Слот недоступен.")


async def on_teacher_schedule_add(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()

    await TeacherScheduleStates.slot.set()
    await callback_query.message.edit_text(
        "Введите слот в формате:\n"
        "- 24.01.2025 18:00-19:00\n"
        "- 24.01.2025 18:00 +60\n",
        reply_markup=cancel_kb("teacher:schedule", text="Отмена"),
    )


async def on_teacher_schedule_slot(message: types.Message, state: FSMContext) -> None:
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
    if start_at < now:
        await message.answer("Нельзя добавлять слоты в прошлом.")
        return
    horizon_end = now + timedelta(days=config.booking.schedule_horizon_days)
    if start_at > horizon_end:
        await message.answer("Слот выходит за пределы горизонта расписания.")
        return

    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        profile = await _ensure_teacher(session, message.from_user, config)
        teacher_id = profile.id

        access_error = await _check_teacher_access(session, profile, config)
        if access_error:
            await state.finish()
            await message.answer(access_error, reply_markup=teacher_schedule_kb([]))
            return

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
    await message.answer("Слот добавлен ✅")
    async with sessionmaker() as session:
        slots = await _fetch_slots(session, teacher_id, config)
    await message.answer(_render_slots(slots), reply_markup=teacher_schedule_kb(slots))


async def _toggle_slot(callback_query: types.CallbackQuery, status: AvailabilityStatus) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        slot_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        profile = await _ensure_teacher(session, callback_query.from_user, config)
        result = await session.execute(
            select(AvailabilitySlot).where(
                AvailabilitySlot.id == slot_id,
                AvailabilitySlot.teacher_id == profile.id,
            )
        )
        slot = result.scalar_one_or_none()
        if slot is None:
            await callback_query.message.edit_text("Слот не найден.")
            return
        if slot.status == AvailabilityStatus.RESERVED:
            await callback_query.message.edit_text("Слот уже занят и не может быть изменен.")
            return

        slot.status = status
        await session.commit()

        slots = await _fetch_slots(session, profile.id, config)
        await callback_query.message.edit_text(
            _render_slots(slots),
            reply_markup=teacher_schedule_kb(slots),
        )


async def on_teacher_schedule_block(callback_query: types.CallbackQuery) -> None:
    await _toggle_slot(callback_query, AvailabilityStatus.BLOCKED)


async def on_teacher_schedule_unblock(callback_query: types.CallbackQuery) -> None:
    await _toggle_slot(callback_query, AvailabilityStatus.AVAILABLE)


def register_teacher_schedule_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_schedule, lambda c: c.data == "teacher:schedule", state="*")
    dp.register_callback_query_handler(
        on_teacher_schedule_grid,
        lambda c: (c.data or "").startswith("teacher:schedule_grid:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_teacher_schedule_list, lambda c: c.data == "teacher:schedule_list", state="*"
    )
    dp.register_callback_query_handler(
        on_teacher_schedule_add, lambda c: c.data == "teacher:schedule_add", state="*"
    )
    dp.register_message_handler(on_teacher_schedule_slot, state=TeacherScheduleStates.slot)
    dp.register_callback_query_handler(
        on_teacher_schedule_cell,
        lambda c: (c.data or "").startswith("teacher:schedule_cell:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_teacher_schedule_noop, lambda c: c.data == "teacher:schedule_noop", state="*"
    )
    dp.register_callback_query_handler(
        on_teacher_schedule_disabled, lambda c: c.data == "teacher:schedule_disabled", state="*"
    )
    dp.register_callback_query_handler(
        on_teacher_schedule_block,
        lambda c: (c.data or "").startswith("teacher:schedule_block:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_teacher_schedule_unblock,
        lambda c: (c.data or "").startswith("teacher:schedule_unblock:"),
        state="*",
    )
