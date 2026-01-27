from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from tg_bot.models import OrderRequest, RequestStatus, TeacherService


async def create_order_request(
    session: AsyncSession,
    student_id: int,
    teacher_id: int,
    teacher_service: TeacherService,
    *,
    topic: Optional[str],
    desired_start_at: Optional[datetime],
    desired_end_at: Optional[datetime],
    comment: Optional[str],
) -> OrderRequest:
    request = OrderRequest(
        student_id=student_id,
        teacher_id=teacher_id,
        teacher_service_id=teacher_service.id,
        subject_id=teacher_service.subject_id,
        service_type_id=teacher_service.service_type_id,
        price_amount=teacher_service.price_amount,
        currency=teacher_service.currency,
        topic=topic,
        desired_start_at=desired_start_at,
        desired_end_at=desired_end_at,
        comment=comment,
        status=RequestStatus.NEW,
    )
    session.add(request)
    await session.flush()
    await session.commit()
    return request
