from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tg_bot.db.base import Base


class TeacherProfile(Base):
    __tablename__ = "teacher_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(128))
    bio: Mapped[Optional[str]] = mapped_column(String(1024))
    education: Mapped[Optional[str]] = mapped_column(String(256))
    timezone: Mapped[Optional[str]] = mapped_column(String(64))
    completed_orders_count: Mapped[int] = mapped_column(Integer, default=0)
    rating_average: Mapped[float] = mapped_column(Float, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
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
