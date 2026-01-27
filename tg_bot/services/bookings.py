from __future__ import annotations

from datetime import datetime
from typing import Iterable, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tg_bot.models import (
    AvailabilitySlot,
    AvailabilityStatus,
    Booking,
    BookingStatus,
    ChatSession,
    ChatStatus,
    OrderRequest,
    Payment,
    PaymentStatus,
    RequestStatus,
    TeacherProfile,
)
from tg_bot.services.teacher_levels import maybe_upgrade_teacher_level


async def create_booking_and_payment(
    session: AsyncSession,
    *,
    order_request: OrderRequest,
    slots: Iterable[AvailabilitySlot],
    duration_minutes: int,
    provider: str,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
) -> Tuple[Booking, Payment]:
    slot_list = list(slots)
    if not slot_list:
        raise ValueError("Slots list is empty")

    primary_slot = slot_list[0]
    start_at = start_at or primary_slot.start_at
    end_at = end_at or primary_slot.end_at

    booking = Booking(
        order_request_id=order_request.id,
        student_id=order_request.student_id,
        teacher_id=order_request.teacher_id,
        availability_slot_id=primary_slot.id,
        reserved_slot_ids=[slot.id for slot in slot_list] if len(slot_list) > 1 else None,
        teacher_service_id=order_request.teacher_service_id,
        subject_id=order_request.subject_id,
        service_type_id=order_request.service_type_id,
        start_at=start_at,
        end_at=end_at,
        duration_minutes=duration_minutes,
        price_amount=order_request.price_amount,
        currency=order_request.currency,
        status=BookingStatus.PENDING_PAYMENT,
    )
    for slot in slot_list:
        slot.status = AvailabilityStatus.RESERVED
    payment = Payment(
        booking=booking,
        provider=provider,
        amount=booking.price_amount,
        currency=booking.currency,
        status=PaymentStatus.NEW,
    )
    session.add(booking)
    session.add(payment)
    await session.commit()
    return booking, payment


async def mark_booking_paid(
    session: AsyncSession,
    *,
    booking: Booking,
    payment: Payment,
    provider_payment_id: Optional[str],
    now: datetime,
) -> Optional[ChatSession]:
    if booking.status != BookingStatus.PENDING_PAYMENT:
        return None

    booking.status = BookingStatus.PAID
    booking.paid_at = now
    payment.status = PaymentStatus.SUCCEEDED
    payment.provider_payment_id = provider_payment_id

    chat = ChatSession(booking_id=booking.id, status=ChatStatus.ACTIVE, opened_at=now)
    session.add(chat)
    await session.commit()
    return chat


async def mark_booking_in_progress(session: AsyncSession, booking: Booking, now: datetime) -> None:
    booking.status = BookingStatus.IN_PROGRESS
    if booking.order_request:
        booking.order_request.status = RequestStatus.ACCEPTED
    await session.commit()


async def mark_booking_completed(session: AsyncSession, booking: Booking, now: datetime) -> None:
    booking.status = BookingStatus.COMPLETED
    booking.completed_at = now
    if booking.order_request:
        booking.order_request.status = RequestStatus.COMPLETED

    result = await session.execute(select(TeacherProfile).where(TeacherProfile.id == booking.teacher_id))
    teacher = result.scalar_one_or_none()
    if teacher is not None:
        teacher.completed_orders_count += 1
        maybe_upgrade_teacher_level(teacher)
    if booking.chat_session:
        booking.chat_session.status = ChatStatus.CLOSED
        booking.chat_session.closed_at = now
    await session.commit()


async def cancel_booking(
    session: AsyncSession,
    booking: Booking,
    now: datetime,
    *,
    release_slot: bool = True,
    payment_status: Optional[PaymentStatus] = None,
    request_status: Optional[RequestStatus] = None,
) -> None:
    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = now
    if booking.order_request:
        booking.order_request.status = request_status or RequestStatus.CANCELLED

    if release_slot:
        slot_ids: list[int] = []
        if booking.reserved_slot_ids:
            slot_ids.extend(booking.reserved_slot_ids)
        elif booking.availability_slot_id is not None:
            slot_ids.append(booking.availability_slot_id)

        if slot_ids:
            result = await session.execute(
                select(AvailabilitySlot).where(AvailabilitySlot.id.in_(slot_ids))
            )
            for slot in result.scalars().all():
                if slot.status == AvailabilityStatus.RESERVED:
                    slot.status = AvailabilityStatus.AVAILABLE
    if booking.payment and payment_status is not None:
        booking.payment.status = payment_status
    if booking.chat_session:
        booking.chat_session.status = ChatStatus.CLOSED
        booking.chat_session.closed_at = now
    await session.commit()
