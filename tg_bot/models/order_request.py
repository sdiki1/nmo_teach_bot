from datetime import datetime
from tg_bot.misc.datetime import utcnow
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tg_bot.db.base import Base
from tg_bot.models.enums import RequestStatus


class OrderRequest(Base):
    __tablename__ = "order_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="RESTRICT"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="RESTRICT"))
    teacher_service_id: Mapped[int] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="RESTRICT")
    )
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    service_type_id: Mapped[int] = mapped_column(ForeignKey("service_types.id", ondelete="RESTRICT"))
    price_amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    topic: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    desired_start_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    desired_end_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[RequestStatus] = mapped_column(
        SAEnum(RequestStatus, name="request_status"),
        default=RequestStatus.NEW,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )

    student = relationship("StudentProfile", back_populates="order_requests")
    teacher = relationship("TeacherProfile", back_populates="order_requests")
    teacher_service = relationship("TeacherService")
    subject = relationship("Subject")
    service_type = relationship("ServiceType")
    booking = relationship("Booking", back_populates="order_request", uselist=False)
