from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

GRID_DAYS = 3
GRID_INTERVALS = (60, 30, 15)
GRID_DEFAULT_INTERVAL = 60
GRID_DAY_START_MINUTES = 0
GRID_DAY_END_MINUTES = 24 * 60
GRID_DEFAULT_START_MINUTES = 9 * 60
GRID_WINDOW_SLOTS = 10


def normalize_interval(interval_minutes: int) -> int:
    return interval_minutes if interval_minutes in GRID_INTERVALS else GRID_DEFAULT_INTERVAL


def get_grid_start(base_date: date, page_offset: int, *, days: int = GRID_DAYS) -> date:
    return base_date + timedelta(days=page_offset * days)


def build_days(grid_start: date, *, days: int = GRID_DAYS) -> list[date]:
    return [grid_start + timedelta(days=offset) for offset in range(days)]


def default_time_offset(
    interval_minutes: int,
    *,
    day_start_minutes: int = GRID_DAY_START_MINUTES,
    default_start_minutes: int = GRID_DEFAULT_START_MINUTES,
) -> int:
    interval = max(1, interval_minutes)
    start_minutes = max(default_start_minutes, day_start_minutes)
    return max(0, (start_minutes - day_start_minutes) // interval)


def max_time_offset(
    interval_minutes: int,
    *,
    window_slots: int = GRID_WINDOW_SLOTS,
    day_start_minutes: int = GRID_DAY_START_MINUTES,
    day_end_minutes: int = GRID_DAY_END_MINUTES,
) -> int:
    interval = max(1, interval_minutes)
    total_slots = (day_end_minutes - day_start_minutes) // interval
    return max(0, total_slots - window_slots)


def clamp_time_offset(
    time_offset: int,
    interval_minutes: int,
    *,
    window_slots: int = GRID_WINDOW_SLOTS,
    day_start_minutes: int = GRID_DAY_START_MINUTES,
    day_end_minutes: int = GRID_DAY_END_MINUTES,
) -> int:
    max_offset = max_time_offset(
        interval_minutes,
        window_slots=window_slots,
        day_start_minutes=day_start_minutes,
        day_end_minutes=day_end_minutes,
    )
    return max(0, min(time_offset, max_offset))


def build_time_slots(
    *,
    interval_minutes: int,
    time_offset: int,
    window_slots: int = GRID_WINDOW_SLOTS,
    day_start_minutes: int = GRID_DAY_START_MINUTES,
) -> list[time]:
    interval = max(1, interval_minutes)
    start_minutes = day_start_minutes + time_offset * interval
    slots: list[time] = []
    for idx in range(window_slots):
        minutes = start_minutes + idx * interval
        slots.append(time(minutes // 60, minutes % 60))
    return slots


def cell_range(
    day: date,
    slot_time: time,
    *,
    slot_minutes: int,
) -> tuple[datetime, datetime]:
    start_at = datetime.combine(day, slot_time, tzinfo=timezone.utc)
    end_at = start_at + timedelta(minutes=slot_minutes)
    return start_at, end_at


def max_grid_offset(
    now: datetime,
    horizon_days: int,
    *,
    days: int = GRID_DAYS,
) -> int:
    base = get_grid_start(now.date(), 0, days=days)
    horizon_end = now.date() + timedelta(days=horizon_days)
    diff_days = (horizon_end - base).days
    return max(0, diff_days // days)


def time_range_label(
    interval_minutes: int,
    time_offset: int,
    *,
    window_slots: int = GRID_WINDOW_SLOTS,
    day_start_minutes: int = GRID_DAY_START_MINUTES,
    day_end_minutes: int = GRID_DAY_END_MINUTES,
) -> str:
    interval = max(1, interval_minutes)
    start_minutes = day_start_minutes + time_offset * interval
    end_minutes = min(start_minutes + window_slots * interval, day_end_minutes)
    start_time = time(start_minutes // 60, start_minutes % 60)
    start_label = start_time.strftime("%H:%M")
    if end_minutes >= day_end_minutes:
        end_label = "24:00"
    else:
        end_time = time(end_minutes // 60, end_minutes % 60)
        end_label = end_time.strftime("%H:%M")
    return f"{start_label}–{end_label}"


def map_time_offset(
    time_offset: int,
    current_interval: int,
    new_interval: int,
    *,
    day_start_minutes: int = GRID_DAY_START_MINUTES,
) -> int:
    current_interval = max(1, current_interval)
    new_interval = max(1, new_interval)
    start_minutes = day_start_minutes + time_offset * current_interval
    return max(0, (start_minutes - day_start_minutes) // new_interval)
