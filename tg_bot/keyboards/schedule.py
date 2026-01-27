from __future__ import annotations

from datetime import date, time, timedelta
from typing import Callable, Iterable, Mapping, Sequence, Set, Tuple

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from tg_bot.misc.schedule_grid import (
    GRID_DEFAULT_INTERVAL,
    GRID_INTERVALS,
    GRID_WINDOW_SLOTS,
    clamp_time_offset,
    default_time_offset,
    map_time_offset,
    time_range_label,
)
from tg_bot.models import AvailabilitySlot, AvailabilityStatus
from tg_bot.keyboards.common import limit_button_text

WEEKDAY_LABELS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def _build_interval_row(
    interval_minutes: int,
    time_offset: int,
    *,
    build_callback: Callable[[int, int], str],
) -> list[InlineKeyboardButton]:
    interval_row = []
    for interval in GRID_INTERVALS:
        target_offset = map_time_offset(time_offset, interval_minutes, interval)
        target_offset = clamp_time_offset(
            target_offset, interval, window_slots=GRID_WINDOW_SLOTS
        )
        label = f"✅ {interval}м" if interval == interval_minutes else f"{interval}м"
        interval_row.append(
            InlineKeyboardButton(
                text=label,
                callback_data=build_callback(interval, target_offset),
            )
        )
    return interval_row


def _build_time_scroll_row(
    interval_minutes: int,
    time_offset: int,
    max_time_offset: int,
    *,
    build_callback: Callable[[int], str],
    noop_callback: str,
) -> list[InlineKeyboardButton]:
    time_up_cb = build_callback(time_offset - 1) if time_offset > 0 else noop_callback
    time_down_cb = (
        build_callback(time_offset + 1) if time_offset < max_time_offset else noop_callback
    )
    return [
        InlineKeyboardButton(text="⬆️", callback_data=time_up_cb),
        InlineKeyboardButton(
            text=time_range_label(interval_minutes, time_offset),
            callback_data=noop_callback,
        ),
        InlineKeyboardButton(text="⬇️", callback_data=time_down_cb),
    ]


def teacher_schedule_kb(slots: Iterable[AvailabilitySlot]) -> InlineKeyboardMarkup:
    interval_minutes = GRID_DEFAULT_INTERVAL
    time_offset = default_time_offset(interval_minutes)
    rows = [
        [
            InlineKeyboardButton(
                text="🧩 Таблица",
                callback_data=(
                    f"teacher:schedule_grid:0:{interval_minutes}:{time_offset}"
                ),
            ),
            InlineKeyboardButton(text="✍️ Вручную", callback_data="teacher:schedule_add"),
        ]
    ]
    for slot in slots:
        status = slot.status
        if status == AvailabilityStatus.AVAILABLE:
            label = "Закрыть"
            action = "teacher:schedule_block"
        elif status == AvailabilityStatus.BLOCKED:
            label = "Открыть"
            action = "teacher:schedule_unblock"
        else:
            continue

        start = slot.start_at.strftime("%d.%m %H:%M")
        end = slot.end_at.strftime("%H:%M")
        rows.append(
            [
                InlineKeyboardButton(
                    text=limit_button_text(f"{label}: {start}-{end}"),
                    callback_data=f"{action}:{slot.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:teacher")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def teacher_schedule_grid_kb(
    days: Sequence[date],
    time_slots: Iterable[time],
    cell_statuses: Mapping[Tuple[date, time], AvailabilityStatus | None],
    disabled_cells: Set[Tuple[date, time]],
    overlap_cells: Set[Tuple[date, time]],
    *,
    page_offset: int,
    max_offset: int,
    interval_minutes: int,
    time_offset: int,
    max_time_offset: int,
) -> InlineKeyboardMarkup:
    rows = []
    rows.append(
        _build_interval_row(
            interval_minutes,
            time_offset,
            build_callback=lambda interval, target_offset: (
                f"teacher:schedule_grid:{page_offset}:{interval}:{target_offset}"
            ),
        )
    )
    rows.append(
        [
            InlineKeyboardButton(text="✍️ Вручную", callback_data="teacher:schedule_add"),
            InlineKeyboardButton(text="📋 Список", callback_data="teacher:schedule_list"),
        ]
    )
    rows.append(
        _build_time_scroll_row(
            interval_minutes,
            time_offset,
            max_time_offset,
            build_callback=lambda target_offset: (
                f"teacher:schedule_grid:{page_offset}:{interval_minutes}:{target_offset}"
            ),
            noop_callback="teacher:schedule_noop",
        )
    )

    header = [InlineKeyboardButton(text="🕒", callback_data="teacher:schedule_noop")]
    for day in days:
        weekday = WEEKDAY_LABELS[day.weekday()]
        header.append(
            InlineKeyboardButton(
                text=f"{weekday} {day.day:02d}",
                callback_data="teacher:schedule_noop",
            )
        )
    rows.append(header)

    for slot_time in time_slots:
        row = [
            InlineKeyboardButton(
                text=slot_time.strftime("%H:%M"),
                callback_data="teacher:schedule_noop",
            )
        ]
        for day in days:
            key = (day, slot_time)
            state = cell_statuses.get(key)
            if state == AvailabilityStatus.RESERVED:
                label = "⏳"
                callback = "teacher:schedule_disabled"
            elif key in overlap_cells:
                label = "⛔"
                callback = "teacher:schedule_disabled"
            elif key in disabled_cells:
                label = "·"
                callback = "teacher:schedule_disabled"
            elif state == AvailabilityStatus.AVAILABLE:
                label = "✅"
                callback = _grid_cell_callback(page_offset, interval_minutes, time_offset, day, slot_time)
            elif state == AvailabilityStatus.BLOCKED:
                label = "🚫"
                callback = _grid_cell_callback(page_offset, interval_minutes, time_offset, day, slot_time)
            else:
                label = "⬜"
                callback = _grid_cell_callback(page_offset, interval_minutes, time_offset, day, slot_time)
            row.append(InlineKeyboardButton(text=label, callback_data=callback))
        rows.append(row)

    week_start = days[0]
    week_end = days[-1]
    nav_row = []
    if page_offset > 0:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️",
                callback_data=f"teacher:schedule_grid:{page_offset - 1}:{interval_minutes}:{time_offset}",
            )
        )
    else:
        nav_row.append(
            InlineKeyboardButton(text=" ", callback_data="teacher:schedule_noop")
        )
    nav_row.append(
        InlineKeyboardButton(
            text=f"{week_start.strftime('%d.%m')}–{week_end.strftime('%d.%m')}",
            callback_data="teacher:schedule_noop",
        )
    )
    if page_offset < max_offset:
        nav_row.append(
            InlineKeyboardButton(
                text="➡️",
                callback_data=f"teacher:schedule_grid:{page_offset + 1}:{interval_minutes}:{time_offset}",
            )
        )
    else:
        nav_row.append(
            InlineKeyboardButton(text=" ", callback_data="teacher:schedule_noop")
        )
    rows.append(nav_row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:teacher")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _grid_cell_callback(
    page_offset: int,
    interval_minutes: int,
    time_offset: int,
    day: date,
    slot_time: time,
) -> str:
    return (
        "teacher:schedule_cell:"
        f"{page_offset}:{interval_minutes}:{time_offset}:{day.isoformat()}:{slot_time.strftime('%H%M')}"
    )


def student_booking_grid_kb(
    days: Sequence[date],
    time_slots: Iterable[time],
    available_cells: Mapping[Tuple[date, time], int],
    disabled_cells: Set[Tuple[date, time]],
    *,
    request_id: int,
    page_offset: int,
    max_offset: int,
    interval_minutes: int,
    time_offset: int,
    max_time_offset: int,
    show_list: bool = True,
) -> InlineKeyboardMarkup:
    rows = []
    rows.append(
        _build_interval_row(
            interval_minutes,
            time_offset,
            build_callback=lambda interval, target_offset: (
                f"student_booking:grid:{request_id}:{page_offset}:{interval}:{target_offset}"
            ),
        )
    )
    if show_list:
        rows.append(
            [InlineKeyboardButton(text="📋 Список", callback_data=f"student_booking:list:{request_id}")]
        )
    rows.append(
        _build_time_scroll_row(
            interval_minutes,
            time_offset,
            max_time_offset,
            build_callback=lambda target_offset: (
                f"student_booking:grid:{request_id}:{page_offset}:{interval_minutes}:{target_offset}"
            ),
            noop_callback="student_booking:noop",
        )
    )

    header = [InlineKeyboardButton(text="🕒", callback_data="student_booking:noop")]
    for day in days:
        weekday = WEEKDAY_LABELS[day.weekday()]
        header.append(
            InlineKeyboardButton(
                text=f"{weekday} {day.day:02d}",
                callback_data="student_booking:noop",
            )
        )
    rows.append(header)

    for slot_time in time_slots:
        row = [
            InlineKeyboardButton(
                text=slot_time.strftime("%H:%M"),
                callback_data="student_booking:noop",
            )
        ]
        for day in days:
            key = (day, slot_time)
            slot_id = available_cells.get(key)
            if slot_id is not None:
                label = "✅"
                callback = f"student_booking:slot:{request_id}:{slot_id}"
            elif key in disabled_cells:
                label = "·"
                callback = "student_booking:disabled"
            else:
                label = "⬜"
                callback = "student_booking:noop"
            row.append(InlineKeyboardButton(text=label, callback_data=callback))
        rows.append(row)

    range_start = days[0]
    range_end = days[-1]
    nav_row = []
    if page_offset > 0:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️",
                callback_data=(
                    f"student_booking:grid:{request_id}:{page_offset - 1}:{interval_minutes}:{time_offset}"
                ),
            )
        )
    else:
        nav_row.append(
            InlineKeyboardButton(text=" ", callback_data="student_booking:noop")
        )
    nav_row.append(
        InlineKeyboardButton(
            text=f"{range_start.strftime('%d.%m')}–{range_end.strftime('%d.%m')}",
            callback_data="student_booking:noop",
        )
    )
    if page_offset < max_offset:
        nav_row.append(
            InlineKeyboardButton(
                text="➡️",
                callback_data=(
                    f"student_booking:grid:{request_id}:{page_offset + 1}:{interval_minutes}:{time_offset}"
                ),
            )
        )
    else:
        nav_row.append(
            InlineKeyboardButton(text=" ", callback_data="student_booking:noop")
        )
    rows.append(nav_row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="student:booking")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
