from aiogram import Dispatcher, types
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb
from tg_bot.models import (
    OrderRequest,
    RequestStatus,
    UserRole,
)
from tg_bot.services.users import ensure_student_profile, upsert_user


STATUS_LABELS = {
    RequestStatus.NEW: "Новая",
    RequestStatus.ACCEPTED: "Принята",
    RequestStatus.DECLINED: "Отклонена",
    RequestStatus.CANCELLED: "Отменена",
    RequestStatus.COMPLETED: "Завершена",
}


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


def _render_request_short(req: OrderRequest) -> str:
    teacher_name = (
        (req.teacher.display_name or f"Преподаватель #{req.teacher_id}")
        if req.teacher
        else f"Преподаватель #{req.teacher_id}"
    )
    subject = req.subject.title if req.subject else f"Предмет #{req.subject_id}"
    status = STATUS_LABELS.get(req.status, req.status.value)
    if len(teacher_name) > 18:
        teacher_name = teacher_name[:17] + "…"
    if len(subject) > 18:
        subject = subject[:17] + "…"
    return f"#{req.id} • {teacher_name} • {subject} • {status}"


def _render_request_details(req: OrderRequest) -> str:
    teacher_name = (
        (req.teacher.display_name or f"Преподаватель #{req.teacher_id}")
        if req.teacher
        else f"Преподаватель #{req.teacher_id}"
    )
    subject = req.subject.title if req.subject else f"Предмет #{req.subject_id}"
    service = req.service_type.title if req.service_type else f"Тип #{req.service_type_id}"
    status = STATUS_LABELS.get(req.status, req.status.value)
    desired = "—"
    if req.desired_start_at:
        desired = req.desired_start_at.strftime("%d.%m.%Y %H:%M")
    topic = (req.topic or "—").strip()
    comment = (req.comment or "—").strip()
    return (
        "Моя заявка\n\n"
        f"ID: {req.id}\n"
        f"Преподаватель: {teacher_name}\n"
        f"Предмет: {subject}\n"
        f"Формат: {service}\n"
        f"Цена: {req.price_amount} {req.currency}\n"
        f"Статус: {status}\n\n"
        f"Тема: {topic}\n"
        f"Желаемая дата: {desired}\n"
        f"Комментарий: {comment}"
    )


async def on_student_requests(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(OrderRequest)
            .options(
                selectinload(OrderRequest.teacher),
                selectinload(OrderRequest.subject),
                selectinload(OrderRequest.service_type),
            )
            .where(OrderRequest.student_id == student_id)
            .order_by(OrderRequest.created_at.desc())
            .limit(10)
        )
        requests = list(result.scalars().all())

    if not requests:
        await callback_query.message.edit_text(
            "Мои заявки\n\nПока заявок нет.",
            reply_markup=back_kb("menu:student"),
        )
        return

    text = "Мои заявки (последние 10):\n\n" + "\n".join(_render_request_short(r) for r in requests)
    kb_rows = [
        [types.InlineKeyboardButton(text=_render_request_short(r), callback_data=f"student_req:view:{r.id}")]
        for r in requests
    ]
    kb_rows.append([types.InlineKeyboardButton(text="Назад", callback_data="menu:student")])
    await callback_query.message.edit_text(text, reply_markup=types.InlineKeyboardMarkup(inline_keyboard=kb_rows))


async def on_student_request_view(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        request_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(OrderRequest)
            .options(
                selectinload(OrderRequest.teacher),
                selectinload(OrderRequest.subject),
                selectinload(OrderRequest.service_type),
            )
            .where(OrderRequest.id == request_id, OrderRequest.student_id == student_id)
        )
        req = result.scalar_one_or_none()

    if req is None:
        await callback_query.message.edit_text("Заявка не найдена.", reply_markup=back_kb("student:requests"))
        return

    rows = []
    if req.status == RequestStatus.NEW:
        rows.append(
            [
                types.InlineKeyboardButton(
                    text="Отменить", callback_data=f"student_req:cancel:{req.id}"
                )
            ]
        )
    rows.append([types.InlineKeyboardButton(text="Назад", callback_data="student:requests")])
    await callback_query.message.edit_text(
        _render_request_details(req),
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def on_student_request_cancel(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        request_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(OrderRequest).where(OrderRequest.id == request_id, OrderRequest.student_id == student_id)
        )
        req = result.scalar_one_or_none()
        if req is None:
            await callback_query.message.edit_text("Заявка не найдена.", reply_markup=back_kb("student:requests"))
            return
        if req.status != RequestStatus.NEW:
            await callback_query.message.edit_text("Нельзя отменить: заявка уже обработана.", reply_markup=back_kb("student:requests"))
            return

        req.status = RequestStatus.CANCELLED
        await session.commit()

    await on_student_request_view(callback_query)


def register_student_requests_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_requests, lambda c: c.data == "student:requests", state="*")
    dp.register_callback_query_handler(
        on_student_request_view, lambda c: (c.data or "").startswith("student_req:view:"), state="*"
    )
    dp.register_callback_query_handler(
        on_student_request_cancel, lambda c: (c.data or "").startswith("student_req:cancel:"), state="*"
    )
