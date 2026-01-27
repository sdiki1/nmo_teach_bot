from datetime import timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tg_bot.models import StudentProfile, TeacherProfile, User, UserRole
from tg_bot.misc.datetime import utcnow


async def get_user_by_tg_user_id(session: AsyncSession, tg_user_id: int) -> Optional[User]:
    result = await session.execute(select(User).where(User.tg_user_id == tg_user_id))
    return result.scalar_one_or_none()


async def upsert_user(
    session: AsyncSession,
    tg_user_id: int,
    role: UserRole,
    username: Optional[str],
    first_name: Optional[str],
    last_name: Optional[str],
) -> User:
    result = await session.execute(select(User).where(User.tg_user_id == tg_user_id))
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            tg_user_id=tg_user_id,
            role=role,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )
        session.add(user)
        await session.flush()
        return user

    user.role = role
    user.username = username
    user.first_name = first_name
    user.last_name = last_name
    await session.flush()
    return user


async def ensure_teacher_profile(
    session: AsyncSession,
    user: User,
    *,
    subscription_default_days: Optional[int] = None,
) -> TeacherProfile:
    result = await session.execute(select(TeacherProfile).where(TeacherProfile.user_id == user.id))
    profile = result.scalar_one_or_none()
    if profile is not None:
        if subscription_default_days is not None and profile.subscription_end_at is None:
            now = utcnow()
            profile.subscription_start_at = now
            profile.subscription_end_at = now + timedelta(days=subscription_default_days)
            await session.flush()
        return profile

    display_name = (user.first_name or user.username or "Преподаватель").strip()
    profile = TeacherProfile(user_id=user.id, display_name=display_name)
    if subscription_default_days is not None:
        now = utcnow()
        profile.subscription_start_at = now
        profile.subscription_end_at = now + timedelta(days=subscription_default_days)
    session.add(profile)
    await session.flush()
    return profile


async def ensure_student_profile(session: AsyncSession, user: User) -> StudentProfile:
    result = await session.execute(select(StudentProfile).where(StudentProfile.user_id == user.id))
    profile = result.scalar_one_or_none()
    if profile is not None:
        return profile

    profile = StudentProfile(user_id=user.id)
    session.add(profile)
    await session.flush()
    return profile
