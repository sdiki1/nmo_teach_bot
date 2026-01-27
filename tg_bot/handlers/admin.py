from __future__ import annotations

import csv
from datetime import timedelta
import io

from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import admin_back_kb, admin_menu_kb
from tg_bot.misc.datetime import utcnow
from tg_bot.models import (
    OrderRequest,
    RequestStatus,
    StudentProfile,
    TeacherProfile,
    User,
)
from tg_bot.states.admin import AdminStates


def _is_admin(user_id: int, config) -> bool:
    return user_id in config.tg_bot.admin_ids


async def cmd_admin(message: types.Message) -> None:
    config = message.bot["config"]
    if not _is_admin(message.from_user.id, config):
        await message.answer("Нет доступа.")
        return
    await message.answer("Админ‑меню:", reply_markup=admin_menu_kb())


async def on_admin_menu(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return
    await callback_query.message.edit_text("Админ‑меню:", reply_markup=admin_menu_kb())


async def on_admin_users(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(User).order_by(User.created_at.desc()).limit(10)
        )
        users = list(result.scalars().all())

    if not users:
        await callback_query.message.edit_text("Пользователей пока нет.", reply_markup=admin_back_kb())
        return

    lines = ["Пользователи (последние 10):\n"]
    for user in users:
        lines.append(
            f"#{user.id} • tg:{user.tg_user_id} • {user.role.value} • "
            f"{'активен' if user.is_active else 'заблокирован'}"
        )
    await callback_query.message.edit_text("\n".join(lines), reply_markup=admin_back_kb())


async def on_admin_requests(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(OrderRequest)
            .options(
                selectinload(OrderRequest.student).selectinload(StudentProfile.user),
                selectinload(OrderRequest.teacher),
            )
            .order_by(OrderRequest.created_at.desc())
            .limit(10)
        )
        requests = list(result.scalars().all())

    if not requests:
        await callback_query.message.edit_text("Заявок пока нет.", reply_markup=admin_back_kb())
        return

    lines = ["Заявки (последние 10):\n"]
    for req in requests:
        student_name = "—"
        if req.student and req.student.user:
            student_name = (
                f"{(req.student.user.first_name or '').strip()} {(req.student.user.last_name or '').strip()}".strip()
                or (req.student.user.username or "—")
            )
        status = req.status.value if isinstance(req.status, RequestStatus) else str(req.status)
        lines.append(
            f"#{req.id} • {student_name} • {req.price_amount} {req.currency} • {status}"
        )
    await callback_query.message.edit_text("\n".join(lines), reply_markup=admin_back_kb())


async def on_admin_subscriptions(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(TeacherProfile)
            .options(selectinload(TeacherProfile.user))
            .order_by(TeacherProfile.subscription_end_at.desc().nullslast())
            .limit(10)
        )
        teachers = list(result.scalars().all())

    if not teachers:
        await callback_query.message.edit_text("Подписок пока нет.", reply_markup=admin_back_kb())
        return

    lines = ["Подписки (последние 10):\n"]
    for teacher in teachers:
        user = teacher.user
        name = teacher.display_name or (user.username if user else f"Teacher #{teacher.id}")
        until = teacher.subscription_end_at.strftime("%d.%m.%Y") if teacher.subscription_end_at else "не задана"
        lines.append(f"#{teacher.id} • {name} • до {until}")
    await callback_query.message.edit_text("\n".join(lines), reply_markup=admin_back_kb())


async def on_admin_block(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return

    await AdminStates.block_user.set()
    await callback_query.message.edit_text(
        "Введите ID пользователя (tg_user_id или внутренний user_id) для блокировки:",
        reply_markup=admin_back_kb(),
    )


async def on_admin_unblock(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return

    await AdminStates.unblock_user.set()
    await callback_query.message.edit_text(
        "Введите ID пользователя (tg_user_id или внутренний user_id) для разблокировки:",
        reply_markup=admin_back_kb(),
    )


async def _set_user_active(message: types.Message, *, is_active: bool) -> None:
    config = message.bot["config"]
    if not _is_admin(message.from_user.id, config):
        await message.answer("Нет доступа.")
        return

    raw_value = (message.text or "").strip()
    try:
        identifier = int(raw_value)
    except ValueError:
        await message.answer("Введите числовой ID.")
        return

    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(User).where(
                (User.id == identifier) | (User.tg_user_id == identifier)
            )
        )
        user = result.scalar_one_or_none()
        if user is None:
            await message.answer("Пользователь не найден.")
            return

        user.is_active = is_active
        if user.role.value == "teacher":
            teacher_result = await session.execute(
                select(TeacherProfile).where(TeacherProfile.user_id == user.id)
            )
            teacher = teacher_result.scalar_one_or_none()
            if teacher is not None:
                teacher.is_active = is_active
        await session.commit()

    status = "разблокирован" if is_active else "заблокирован"
    await message.answer(f"Пользователь {status}.", reply_markup=admin_menu_kb())


async def on_admin_block_text(message: types.Message, state: FSMContext) -> None:
    await state.finish()
    await _set_user_active(message, is_active=False)


async def on_admin_unblock_text(message: types.Message, state: FSMContext) -> None:
    await state.finish()
    await _set_user_active(message, is_active=True)


async def on_admin_subscription_set(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return

    await AdminStates.subscription.set()
    await callback_query.message.edit_text(
        "Введите tg_user_id преподавателя и количество дней, например: 123456789 30",
        reply_markup=admin_back_kb(),
    )


async def on_admin_subscription_text(message: types.Message, state: FSMContext) -> None:
    config = message.bot["config"]
    if not _is_admin(message.from_user.id, config):
        await message.answer("Нет доступа.")
        return

    parts = (message.text or "").split()
    if len(parts) != 2:
        await message.answer("Формат: tg_user_id дни")
        return

    try:
        tg_user_id = int(parts[0])
        days = int(parts[1])
    except ValueError:
        await message.answer("Введите числовые значения.")
        return
    if days <= 0:
        await message.answer("Количество дней должно быть больше 0.")
        return

    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(User).where(User.tg_user_id == tg_user_id)
        )
        user = result.scalar_one_or_none()
        if user is None:
            await message.answer("Пользователь не найден.")
            return
        teacher_result = await session.execute(
            select(TeacherProfile).where(TeacherProfile.user_id == user.id)
        )
        teacher = teacher_result.scalar_one_or_none()
        if teacher is None:
            await message.answer("Профиль преподавателя не найден.")
            return

        now = utcnow()
        start_at = teacher.subscription_start_at or now
        end_at = teacher.subscription_end_at or now
        if end_at < now:
            end_at = now
        teacher.subscription_start_at = start_at
        teacher.subscription_end_at = end_at + timedelta(days=days)
        await session.commit()

    await state.finish()
    await message.answer("Подписка продлена ✅", reply_markup=admin_menu_kb())


async def on_admin_export_requests(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()
    config = callback_query.bot["config"]
    if not _is_admin(callback_query.from_user.id, config):
        await callback_query.message.edit_text("Нет доступа.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(OrderRequest).order_by(OrderRequest.created_at.desc()).limit(200)
        )
        requests = list(result.scalars().all())

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "student_id",
            "teacher_id",
            "subject_id",
            "service_type_id",
            "price_amount",
            "currency",
            "topic",
            "desired_start_at",
            "desired_end_at",
            "comment",
            "status",
            "created_at",
        ]
    )
    for req in requests:
        writer.writerow(
            [
                req.id,
                req.student_id,
                req.teacher_id,
                req.subject_id,
                req.service_type_id,
                req.price_amount,
                req.currency,
                req.topic or "",
                req.desired_start_at.isoformat() if req.desired_start_at else "",
                req.desired_end_at.isoformat() if req.desired_end_at else "",
                req.comment or "",
                req.status.value if isinstance(req.status, RequestStatus) else str(req.status),
                req.created_at.isoformat(),
            ]
        )

    output.seek(0)
    data = io.BytesIO(output.getvalue().encode("utf-8"))
    data.name = "order_requests.csv"
    await callback_query.message.answer_document(
        types.InputFile(data),
        caption="Выгрузка заявок",
    )


def register_admin_handlers(dp: Dispatcher) -> None:
    dp.register_message_handler(cmd_admin, commands=["admin"], state="*")
    dp.register_callback_query_handler(on_admin_menu, lambda c: c.data == "admin:menu", state="*")
    dp.register_callback_query_handler(on_admin_users, lambda c: c.data == "admin:users", state="*")
    dp.register_callback_query_handler(on_admin_requests, lambda c: c.data == "admin:requests", state="*")
    dp.register_callback_query_handler(
        on_admin_subscriptions, lambda c: c.data == "admin:subscriptions", state="*"
    )
    dp.register_callback_query_handler(on_admin_block, lambda c: c.data == "admin:block", state="*")
    dp.register_callback_query_handler(on_admin_unblock, lambda c: c.data == "admin:unblock", state="*")
    dp.register_callback_query_handler(
        on_admin_subscription_set, lambda c: c.data == "admin:subscription_set", state="*"
    )
    dp.register_callback_query_handler(
        on_admin_export_requests, lambda c: c.data == "admin:export_requests", state="*"
    )
    dp.register_message_handler(on_admin_block_text, state=AdminStates.block_user)
    dp.register_message_handler(on_admin_unblock_text, state=AdminStates.unblock_user)
    dp.register_message_handler(on_admin_subscription_text, state=AdminStates.subscription)
