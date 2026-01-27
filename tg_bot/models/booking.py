from datetime import datetime
from tg_bot.misc.datetime import utcnow
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tg_bot.db.base import Base
from tg_bot.models.enums import BookingStatus


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_request_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("order_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="RESTRICT"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="RESTRICT"))
    availability_slot_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("availability_slots.id", ondelete="SET NULL"),
        nullable=True,
    )
    reserved_slot_ids: Mapped[Optional[list[int]]] = mapped_column(
        ARRAY(Integer),
        nullable=True,
    )
    teacher_service_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="SET NULL"),
        nullable=True,
    )
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    service_type_id: Mapped[int] = mapped_column(ForeignKey("service_types.id", ondelete="RESTRICT"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    price_amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    status: Mapped[BookingStatus] = mapped_column(
        SAEnum(BookingStatus, name="booking_status"),
        default=BookingStatus.PENDING_PAYMENT,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    student = relationship("StudentProfile", back_populates="bookings")
    teacher = relationship("TeacherProfile", back_populates="bookings")
    availability_slot = relationship("AvailabilitySlot", back_populates="booking")
    teacher_service = relationship("TeacherService", back_populates="bookings")
    subject = relationship("Subject")
    service_type = relationship("ServiceType")
    order_request = relationship("OrderRequest", back_populates="booking")
    payment = relationship("Payment", back_populates="booking", uselist=False)
    chat_session = relationship("ChatSession", back_populates="booking", uselist=False)
    review = relationship("Review", back_populates="booking", uselist=False)
