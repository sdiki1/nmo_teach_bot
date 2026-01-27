from aiogram import Dispatcher, types
from aiogram.types import ContentTypes
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb
from tg_bot.models import Booking, BookingStatus, PaymentStatus, TeacherProfile, User, UserRole
from tg_bot.misc.datetime import utcnow
from tg_bot.services.bookings import mark_booking_paid
from tg_bot.services.payments import parse_booking_payload, send_booking_invoice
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


def _render_payment_line(booking: Booking) -> str:
    start = booking.start_at.strftime("%d.%m %H:%M")
    return f"#{booking.id} • {start} • {booking.price_amount} {booking.currency}"


async def on_student_payment(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(Booking)
            .options(selectinload(Booking.payment))
            .where(Booking.student_id == student_id, Booking.status == BookingStatus.PENDING_PAYMENT)
            .order_by(Booking.created_at.desc())
            .limit(10)
        )
        bookings = list(result.scalars().all())

    if not bookings:
        await callback_query.message.edit_text(
            "Оплата\n\nНет заказов, ожидающих оплату.",
            reply_markup=back_kb("menu:student"),
        )
        return

    rows = [
        [
            types.InlineKeyboardButton(
                text=_render_payment_line(booking),
                callback_data=f"student_pay:booking:{booking.id}",
            )
        ]
        for booking in bookings
    ]
    rows.append([types.InlineKeyboardButton(text="Назад", callback_data="menu:student")])
    await callback_query.message.edit_text(
        "Выберите заказ для оплаты:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def on_student_payment_pay(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        booking_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(Booking)
            .options(selectinload(Booking.payment))
            .where(Booking.id == booking_id, Booking.student_id == student_id)
        )
        booking = result.scalar_one_or_none()
        if booking is None or booking.status != BookingStatus.PENDING_PAYMENT:
            await callback_query.message.edit_text("Заказ не найден или уже оплачен.")
            return
        if booking.payment is None:
            await callback_query.message.edit_text("Ошибка: платеж не создан.")
            return

    try:
        sent = await send_booking_invoice(
            callback_query.bot,
            chat_id=callback_query.from_user.id,
            booking=booking,
            config=config,
        )
    except Exception:
        sent = False
    if not sent:
        await callback_query.message.edit_text(
            "Платежи не настроены. Обратитесь к администратору.",
            reply_markup=back_kb("menu:student"),
        )
        return

    await callback_query.message.edit_text(
        "Счет выставлен. Пожалуйста, завершите оплату в Telegram.",
        reply_markup=back_kb("menu:student"),
    )


async def pre_checkout_handler(pre_checkout_query: types.PreCheckoutQuery) -> None:
    booking_id = parse_booking_payload(pre_checkout_query.invoice_payload)
    if booking_id is None:
        await pre_checkout_query.answer(ok=False, error_message="Некорректный платеж.")
        return

    sessionmaker = pre_checkout_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(Booking).where(Booking.id == booking_id)
        )
        booking = result.scalar_one_or_none()
        if booking is None or booking.status != BookingStatus.PENDING_PAYMENT:
            await pre_checkout_query.answer(ok=False, error_message="Платеж недоступен.")
            return

    await pre_checkout_query.answer(ok=True)


async def successful_payment_handler(message: types.Message) -> None:
    payment = message.successful_payment
    booking_id = parse_booking_payload(payment.invoice_payload)
    if booking_id is None:
        await message.answer("Не удалось обработать платеж.")
        return

    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(Booking)
            .options(selectinload(Booking.payment))
            .where(Booking.id == booking_id)
        )
        booking = result.scalar_one_or_none()
        if booking is None or booking.payment is None:
            await message.answer("Заказ не найден.")
            return
        if booking.payment.status == PaymentStatus.SUCCEEDED:
            await message.answer("Оплата уже подтверждена ✅")
            return

        await mark_booking_paid(
            session,
            booking=booking,
            payment=booking.payment,
            provider_payment_id=payment.telegram_payment_charge_id,
            now=utcnow(),
        )

        teacher_result = await session.execute(
            select(User.tg_user_id)
            .join(TeacherProfile, TeacherProfile.user_id == User.id)
            .where(TeacherProfile.id == booking.teacher_id)
        )
        teacher_tg_id = teacher_result.scalar_one_or_none()

    await message.answer(
        "Оплата прошла успешно ✅\nЧат с преподавателем открыт.",
        reply_markup=back_kb("student:chat"),
    )
    if teacher_tg_id:
        try:
            await message.bot.send_message(
                teacher_tg_id,
                f"Получена оплата за заказ #{booking.id}. Перейдите в раздел заявок.",
            )
        except Exception:
            pass


def register_student_payment_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_payment, lambda c: c.data == "student:payment", state="*")
    dp.register_callback_query_handler(
        on_student_payment_pay,
        lambda c: (c.data or "").startswith("student_pay:booking:"),
        state="*",
    )
    dp.register_pre_checkout_query_handler(pre_checkout_handler, state="*")
    dp.register_message_handler(
        successful_payment_handler,
        content_types=ContentTypes.SUCCESSFUL_PAYMENT,
        state="*",
    )
