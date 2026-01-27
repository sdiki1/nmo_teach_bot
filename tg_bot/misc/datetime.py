from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from typing import Optional, Tuple


DATE_TIME_FORMATS = ("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def parse_datetime(value: str) -> Optional[datetime]:
    raw = (value or "").strip()
    for fmt in DATE_TIME_FORMATS:
        try:
            parsed = datetime.strptime(raw, fmt)
            return ensure_aware(parsed)
        except ValueError:
            continue
    return None


def parse_slot_input(value: str) -> Optional[Tuple[datetime, datetime]]:
    raw = (value or "").strip()
    if not raw:
        return None

    match = re.match(r"^(.+?)\s*-\s*(\d{1,2}:\d{2})$", raw)
    if match:
        start_str = match.group(1).strip()
        end_time = match.group(2).strip()
        start_at = parse_datetime(start_str)
        if start_at is None:
            return None
        end_at = parse_datetime(f"{start_at.strftime('%d.%m.%Y')} {end_time}")
        if end_at is None:
            return None
        if end_at <= start_at:
            end_at = end_at + timedelta(days=1)
        return start_at, end_at

    match = re.match(r"^(.+?)\s*\+\s*(\d{1,4})$", raw)
    if match:
        start_str = match.group(1).strip()
        minutes = int(match.group(2))
        start_at = parse_datetime(start_str)
        if start_at is None or minutes <= 0:
            return None
        return start_at, start_at + timedelta(minutes=minutes)

    return None
