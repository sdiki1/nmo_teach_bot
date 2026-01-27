from datetime import timedelta

from aiogram import Dispatcher, types
from sqlalchemy import func, select

from tg_bot.keyboards import teacher_back_kb
from tg_bot.models import Booking, BookingStatus, UserRole
from tg_bot.misc.datetime import utcnow
from tg_bot.services.users import ensure_teacher_profile, upsert_user
from tg_bot.services.teacher_levels import next_level_requirements, teacher_level_label


async def on_teacher_stats(callback_query: types.CallbackQuery) -> None:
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
        active_result = await session.execute(
            select(func.count(Booking.id)).where(
                Booking.teacher_id == profile.id,
                Booking.status.in_([BookingStatus.PAID, BookingStatus.IN_PROGRESS]),
            )
        )
        active_count = int(active_result.scalar() or 0)

    next_level = next_level_requirements(profile.level)
    next_line = "Максимальный уровень достигнут."
    if next_level:
        next_level_label, min_orders, min_rating = next_level
        next_line = (
            f"До уровня «{teacher_level_label(next_level_label)}»: "
            f"рейтинг ≥ {min_rating} • заказов ≥ {min_orders}"
        )

    await callback_query.message.edit_text(
        "Статистика\n\n"
        f"Уровень: {teacher_level_label(profile.level)}\n"
        f"Выполнено заказов: {profile.completed_orders_count}\n"
        f"Рейтинг: {profile.rating_average:.1f}\n"
        f"Активные заказы: {active_count}\n"
        f"За последние {config.booking.weekly_quota_window_days} дней: {completed_window}\n\n"
        f"{next_line}",
        reply_markup=teacher_back_kb(),
    )


def register_teacher_stats_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_stats, lambda c: c.data == "teacher:stats", state="*")
