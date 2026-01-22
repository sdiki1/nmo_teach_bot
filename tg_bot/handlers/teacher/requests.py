from aiogram import Dispatcher, types
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb
from tg_bot.models import OrderRequest, RequestStatus, StudentProfile, UserRole
from tg_bot.services.users import ensure_teacher_profile, upsert_user


STATUS_LABELS = {
    RequestStatus.NEW: "Новая",
    RequestStatus.ACCEPTED: "Принята",
    RequestStatus.DECLINED: "Отклонена",
    RequestStatus.CANCELLED: "Отменена",
    RequestStatus.COMPLETED: "Завершена",
}


async def _ensure_teacher_profile_id(session, tg_user: types.User) -> int:
    user = await upsert_user(
        session=session,
        tg_user_id=tg_user.id,
        role=UserRole.TEACHER,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
    )
    profile = await ensure_teacher_profile(session, user)
    await session.commit()
    return profile.id


def _render_request_short(req: OrderRequest) -> str:
    subject = req.subject.title if req.subject else f"Предмет #{req.subject_id}"
    status = STATUS_LABELS.get(req.status, req.status.value)
    return f"#{req.id} • {subject} • {status}"


def _render_request_details(req: OrderRequest) -> str:
    subject = req.subject.title if req.subject else f"Предмет #{req.subject_id}"
    service = req.service_type.title if req.service_type else f"Тип #{req.service_type_id}"
    status = STATUS_LABELS.get(req.status, req.status.value)

    student_name = "—"
    if req.student and req.student.user:
        student_name = (
            f"{(req.student.user.first_name or '').strip()} {(req.student.user.last_name or '').strip()}".strip()
            or (req.student.user.username or "—")
        )

    comment = (req.comment or "—").strip()
    return (
        "Заявка\n\n"
        f"ID: {req.id}\n"
        f"Ученик: {student_name}\n"
        f"Предмет: {subject}\n"
        f"Формат: {service}\n"
        f"Цена: {req.price_amount} {req.currency}\n"
        f"Статус: {status}\n\n"
        f"Комментарий: {comment}"
    )


async def on_teacher_requests(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        teacher_id = await _ensure_teacher_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(OrderRequest)
            .options(
                selectinload(OrderRequest.subject),
                selectinload(OrderRequest.service_type),
            )
            .where(OrderRequest.teacher_id == teacher_id)
            .order_by(OrderRequest.created_at.desc())
            .limit(10)
        )
        requests = list(result.scalars().all())

    if not requests:
        await callback_query.message.edit_text(
            "Заявки\n\nПока заявок нет.",
            reply_markup=back_kb("menu:teacher"),
        )
        return

    text = "Заявки (последние 10):\n\n" + "\n".join(_render_request_short(r) for r in requests)

    kb_rows = [
        [types.InlineKeyboardButton(text=_render_request_short(r), callback_data=f"teacher_req:view:{r.id}")]
        for r in requests
    ]
    kb_rows.append([types.InlineKeyboardButton(text="Назад", callback_data="menu:teacher")])
    await callback_query.message.edit_text(text, reply_markup=types.InlineKeyboardMarkup(inline_keyboard=kb_rows))


async def on_teacher_request_view(callback_query: types.CallbackQuery) -> None:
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
        teacher_id = await _ensure_teacher_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(OrderRequest)
            .options(
                selectinload(OrderRequest.subject),
                selectinload(OrderRequest.service_type),
                selectinload(OrderRequest.student).selectinload(StudentProfile.user),
            )
            .where(OrderRequest.id == request_id, OrderRequest.teacher_id == teacher_id)
        )
        req = result.scalar_one_or_none()

    if req is None:
        await callback_query.message.edit_text("Заявка не найдена.", reply_markup=back_kb("teacher:requests"))
        return

    rows = []
    if req.status == RequestStatus.NEW:
        rows.append(
            [
                types.InlineKeyboardButton(
                    text="✅ Принять", callback_data=f"teacher_req:accept:{req.id}"
                ),
                types.InlineKeyboardButton(
                    text="❌ Отклонить", callback_data=f"teacher_req:decline:{req.id}"
                ),
            ]
        )
    rows.append([types.InlineKeyboardButton(text="Назад", callback_data="teacher:requests")])

    await callback_query.message.edit_text(
        _render_request_details(req),
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _update_request_status(callback_query: types.CallbackQuery, new_status: RequestStatus) -> None:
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
        teacher_id = await _ensure_teacher_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(OrderRequest).where(OrderRequest.id == request_id, OrderRequest.teacher_id == teacher_id)
        )
        req = result.scalar_one_or_none()
        if req is None:
            await callback_query.message.edit_text("Заявка не найдена.", reply_markup=back_kb("teacher:requests"))
            return

        if req.status != RequestStatus.NEW:
            await callback_query.message.edit_text(
                "Заявка уже обработана.", reply_markup=back_kb(f"teacher_req:view:{req.id}")
            )
            return

        req.status = new_status
        await session.commit()

    await on_teacher_request_view(callback_query)


async def on_teacher_request_accept(callback_query: types.CallbackQuery) -> None:
    await _update_request_status(callback_query, RequestStatus.ACCEPTED)


async def on_teacher_request_decline(callback_query: types.CallbackQuery) -> None:
    await _update_request_status(callback_query, RequestStatus.DECLINED)


def register_teacher_requests_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_requests, lambda c: c.data == "teacher:requests", state="*")
    dp.register_callback_query_handler(
        on_teacher_request_view,
        lambda c: (c.data or "").startswith("teacher_req:view:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_teacher_request_accept,
        lambda c: (c.data or "").startswith("teacher_req:accept:"),
        state="*",
    )
    dp.register_callback_query_handler(
        on_teacher_request_decline,
        lambda c: (c.data or "").startswith("teacher_req:decline:"),
        state="*",
    )
