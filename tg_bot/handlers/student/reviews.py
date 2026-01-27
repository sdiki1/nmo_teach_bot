from aiogram import Dispatcher, types
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb, teacher_rating_kb
from tg_bot.models import Booking, BookingStatus, UserRole
from tg_bot.services.reviews import create_review
from tg_bot.services.users import ensure_student_profile, upsert_user


async def _ensure_student_profile_id(session, tg_user: types.User) -> int:
    user = await upsert_user(
        session=session,
        tg_user_id=tg_user.id,
        role=UserRole.STUDENT,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
    )
    profile = await ensure_student_profile(session, user)
    await session.commit()
    return profile.id


async def on_review_confirm(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        booking_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    answer = parts[3]
    if answer not in {"yes", "no"}:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(Booking)
            .options(
                selectinload(Booking.review),
                selectinload(Booking.teacher),
            )
            .where(Booking.id == booking_id, Booking.student_id == student_id)
        )
        booking = result.scalar_one_or_none()

        if booking is None:
            await callback_query.message.edit_text("Заказ не найден.")
            return
        if booking.review is not None:
            await callback_query.message.edit_text(
                "Оценка уже оставлена ✅",
                reply_markup=back_kb("menu:student"),
            )
            return
        if booking.status == BookingStatus.NO_SHOW:
            await callback_query.message.edit_text(
                "Урок уже отмечен как не состоявшийся.",
                reply_markup=back_kb("menu:student"),
            )
            return

        if answer == "yes":
            if booking.status != BookingStatus.COMPLETED:
                await callback_query.message.edit_text(
                    "Нельзя оценить этот заказ.",
                    reply_markup=back_kb("menu:student"),
                )
                return
            await callback_query.message.edit_text(
                "Спасибо! Поставьте оценку преподавателю:",
                reply_markup=teacher_rating_kb(booking.id),
            )
            return

        if booking.status != BookingStatus.NO_SHOW:
            booking.status = BookingStatus.NO_SHOW
            teacher = booking.teacher
            if teacher and teacher.completed_orders_count > 0:
                teacher.completed_orders_count -= 1
            await session.commit()

    await callback_query.message.edit_text(
        "Спасибо! Мы отметили, что урок не состоялся.",
        reply_markup=back_kb("menu:student"),
    )


async def on_review_rate(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        booking_id = int(parts[2])
        rating = int(parts[3])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    if rating < 1 or rating > 5:
        await callback_query.message.edit_text("Некорректная оценка.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(Booking)
            .options(selectinload(Booking.review))
            .where(Booking.id == booking_id, Booking.student_id == student_id)
        )
        booking = result.scalar_one_or_none()
        if booking is None:
            await callback_query.message.edit_text("Заказ не найден.")
            return
        if booking.review is not None:
            await callback_query.message.edit_text(
                "Оценка уже оставлена ✅",
                reply_markup=back_kb("menu:student"),
            )
            return
        if booking.status != BookingStatus.COMPLETED:
            await callback_query.message.edit_text(
                "Нельзя оценить этот заказ.",
                reply_markup=back_kb("menu:student"),
            )
            return

        await create_review(
            session,
            booking_id=booking.id,
            teacher_id=booking.teacher_id,
            student_id=booking.student_id,
            rating=rating,
        )

    await callback_query.message.edit_text(
        "Спасибо за оценку! ✅",
        reply_markup=back_kb("menu:student"),
    )


def register_student_review_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(
        on_review_confirm, lambda c: (c.data or "").startswith("review:confirm:"), state="*"
    )
    dp.register_callback_query_handler(
        on_review_rate, lambda c: (c.data or "").startswith("review:rate:"), state="*"
    )
