from __future__ import annotations

from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tg_bot.models import Review, TeacherProfile
from tg_bot.services.teacher_levels import maybe_upgrade_teacher_level


async def create_review(
    session: AsyncSession,
    *,
    booking_id: int,
    teacher_id: int,
    student_id: int,
    rating: int,
    comment: Optional[str] = None,
) -> Review:
    review = Review(
        booking_id=booking_id,
        teacher_id=teacher_id,
        student_id=student_id,
        rating=rating,
        comment=comment,
    )
    session.add(review)
    await session.flush()

    await recalc_teacher_rating(session, teacher_id)
    await session.commit()
    return review


async def recalc_teacher_rating(session: AsyncSession, teacher_id: int) -> None:
    result = await session.execute(
        select(func.avg(Review.rating)).where(Review.teacher_id == teacher_id)
    )
    avg = float(result.scalar() or 0.0)
    teacher_result = await session.execute(
        select(TeacherProfile).where(TeacherProfile.id == teacher_id)
    )
    teacher = teacher_result.scalar_one_or_none()
    if teacher is None:
        return
    teacher.rating_average = avg
    maybe_upgrade_teacher_level(teacher)

