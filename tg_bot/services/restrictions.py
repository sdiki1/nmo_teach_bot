from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tg_bot.models import Booking, BookingStatus, RestrictionReason, TeacherRestriction


async def get_active_restriction(
    session: AsyncSession, teacher_id: int, now: datetime
) -> Optional[TeacherRestriction]:
    result = await session.execute(
        select(TeacherRestriction)
        .where(
            TeacherRestriction.teacher_id == teacher_id,
            TeacherRestriction.start_at <= now,
            TeacherRestriction.end_at >= now,
        )
        .order_by(TeacherRestriction.end_at.desc())
    )
    return result.scalars().first()


async def enforce_weekly_quota(
    session: AsyncSession,
    teacher_id: int,
    now: datetime,
    min_orders: int,
    window_days: int,
    block_days: int,
    *,
    subscription_start_at: Optional[datetime] = None,
) -> Optional[TeacherRestriction]:
    if min_orders <= 0:
        return None

    active = await get_active_restriction(session, teacher_id, now)
    if active is not None and active.reason == RestrictionReason.WEEKLY_QUOTA_MISS:
        return active

    if subscription_start_at and now - subscription_start_at < timedelta(days=window_days):
        return None

    window_start = now - timedelta(days=window_days)
    result = await session.execute(
        select(func.count(Booking.id)).where(
            Booking.teacher_id == teacher_id,
            Booking.status == BookingStatus.COMPLETED,
            Booking.completed_at.is_not(None),
            Booking.completed_at >= window_start,
        )
    )
    completed_count = int(result.scalar() or 0)
    if completed_count >= min_orders:
        return None

    restriction = TeacherRestriction(
        teacher_id=teacher_id,
        reason=RestrictionReason.WEEKLY_QUOTA_MISS,
        note=f"Недостаточно заказов за {window_days} дней ({completed_count}/{min_orders}).",
        start_at=now,
        end_at=now + timedelta(days=block_days),
    )
    session.add(restriction)
    await session.commit()
    return restriction
