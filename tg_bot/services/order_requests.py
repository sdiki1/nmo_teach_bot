from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from tg_bot.models import OrderRequest, RequestStatus, TeacherService


async def create_order_request(
    session: AsyncSession,
    student_id: int,
    teacher_id: int,
    teacher_service: TeacherService,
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
        comment=comment,
        status=RequestStatus.NEW,
    )
    session.add(request)
    await session.flush()
    await session.commit()
    return request
