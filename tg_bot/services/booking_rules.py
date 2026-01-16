from datetime import datetime, timedelta


def is_within_notice(start_at: datetime, now: datetime, min_notice_minutes: int) -> bool:
    return start_at - now >= timedelta(minutes=min_notice_minutes)


def is_within_horizon(start_at: datetime, now: datetime, horizon_days: int) -> bool:
    return start_at <= now + timedelta(days=horizon_days)


def is_slot_bookable(
    start_at: datetime,
    now: datetime,
    min_notice_minutes: int,
    horizon_days: int,
) -> bool:
    return is_within_notice(start_at, now, min_notice_minutes) and is_within_horizon(
        start_at, now, horizon_days
    )
