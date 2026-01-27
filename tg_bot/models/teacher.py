from datetime import datetime
from tg_bot.misc.datetime import utcnow
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tg_bot.db.base import Base
from tg_bot.models.enums import TeacherLevel


class TeacherProfile(Base):
    __tablename__ = "teacher_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(128))
    bio: Mapped[Optional[str]] = mapped_column(String(1024))
    education: Mapped[Optional[str]] = mapped_column(String(256))
    timezone: Mapped[Optional[str]] = mapped_column(String(64))
    level: Mapped[TeacherLevel] = mapped_column(
        SAEnum(TeacherLevel, name="teacher_level"),
        default=TeacherLevel.TEACHER,
    )
    completed_orders_count: Mapped[int] = mapped_column(Integer, default=0)
    rating_average: Mapped[float] = mapped_column(Float, default=0.0)
    subscription_start_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    subscription_end_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )

    user = relationship("User", back_populates="teacher_profile")
    availability_slots = relationship(
        "AvailabilitySlot",
        back_populates="teacher",
        cascade="all, delete-orphan",
    )
    services = relationship("TeacherService", back_populates="teacher")
    bookings = relationship("Booking", back_populates="teacher")
    restrictions = relationship("TeacherRestriction", back_populates="teacher")
    order_requests = relationship("OrderRequest", back_populates="teacher")
