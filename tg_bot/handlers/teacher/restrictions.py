from datetime import timedelta

from aiogram import Dispatcher, types
from sqlalchemy import func, select

from tg_bot.keyboards import teacher_back_kb
from tg_bot.models import Booking, BookingStatus, UserRole
from tg_bot.misc.datetime import utcnow
from tg_bot.services.restrictions import get_active_restriction
from tg_bot.services.users import ensure_teacher_profile, upsert_user


async def on_teacher_restrictions(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=callback_query.from_user.id,
            role=UserRole.TEACHER,
            username=callback_query.from_user.username,
            first_name=callback_query.from_user.first_name,
            last_name=callback_query.from_user.last_name,
        )
        profile = await ensure_teacher_profile(
            session, user, subscription_default_days=config.subscription.default_days
        )
        await session.commit()

        now = utcnow()
        restriction = await get_active_restriction(session, profile.id, now)
        subscription_until = (
            profile.subscription_end_at.strftime("%d.%m.%Y")
            if profile.subscription_end_at
            else "не задана"
        )

        window_start = now - timedelta(days=config.booking.weekly_quota_window_days)
        completed_result = await session.execute(
            select(func.count(Booking.id)).where(
                Booking.teacher_id == profile.id,
                Booking.status == BookingStatus.COMPLETED,
                Booking.completed_at.is_not(None),
                Booking.completed_at >= window_start,
            )
        )
        completed_window = int(completed_result.scalar() or 0)

    restriction_text = "Нет активных ограничений."
    if restriction is not None:
        restriction_text = (
            f"Активное ограничение до {restriction.end_at.strftime('%d.%m.%Y')}\n"
            f"Причина: {restriction.note or restriction.reason.value}"
        )

    await callback_query.message.edit_text(
        "Ограничения и подписка\n\n"
        f"Подписка до: {subscription_until}\n"
        f"Квота: {completed_window}/{config.booking.weekly_quota_min_orders} "
        f"за {config.booking.weekly_quota_window_days} дней\n\n"
        f"{restriction_text}",
        reply_markup=teacher_back_kb(),
    )


def register_teacher_restrictions_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(
        on_teacher_restrictions, lambda c: c.data == "teacher:restrictions", state="*"
    )
