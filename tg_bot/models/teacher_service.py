from datetime import datetime
from tg_bot.misc.datetime import utcnow

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tg_bot.db.base import Base


class TeacherService(Base):
    __tablename__ = "teacher_services"
    __table_args__ = (
        UniqueConstraint("teacher_id", "subject_id", "service_type_id", name="uq_teacher_service"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    service_type_id: Mapped[int] = mapped_column(ForeignKey("service_types.id", ondelete="RESTRICT"))
    price_amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    teacher = relationship("TeacherProfile", back_populates="services")
    subject = relationship("Subject", back_populates="teacher_services")
    service_type = relationship("ServiceType", back_populates="teacher_services")
    bookings = relationship("Booking", back_populates="teacher_service")
