from datetime import datetime
from tg_bot.misc.datetime import utcnow
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tg_bot.db.base import Base
from tg_bot.models.enums import RestrictionReason


class TeacherRestriction(Base):
    __tablename__ = "teacher_restrictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"))
    reason: Mapped[RestrictionReason] = mapped_column(
        SAEnum(RestrictionReason, name="restriction_reason"),
        default=RestrictionReason.MANUAL,
        index=True,
    )
    note: Mapped[Optional[str]] = mapped_column(String(256))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    teacher = relationship("TeacherProfile", back_populates="restrictions")
