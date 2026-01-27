from __future__ import annotations

from typing import Iterable, Optional

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from tg_bot.models import ServiceKind, ServiceType, Subject, TeacherProfile, TeacherService
from tg_bot.keyboards.common import limit_button_text


def subjects_kb(subjects: Iterable[Subject]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=s.title, callback_data=f"catalog:subject:{s.id}")] for s in subjects]
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:student")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def service_kind_kb(subject_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Любой формат", callback_data=f"catalog:kind:any:{subject_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Занятие", callback_data=f"catalog:kind:{ServiceKind.LESSON.value}:{subject_id}"
                ),
                InlineKeyboardButton(
                    text="Проверка ДЗ",
                    callback_data=f"catalog:kind:{ServiceKind.HOMEWORK_REVIEW.value}:{subject_id}",
                ),
            ],
            [InlineKeyboardButton(text="Назад", callback_data="student:browse")],
        ]
    )


def qualification_kb(subject_id: int, kind: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Любая квалификация", callback_data=f"catalog:qual:any:{kind}:{subject_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="С квалификацией",
                    callback_data=f"catalog:qual:qualified:{kind}:{subject_id}",
                )
            ],
            [InlineKeyboardButton(text="Назад", callback_data=f"catalog:subject:{subject_id}")],
        ]
    )


def teachers_kb(
    teachers: Iterable[TeacherProfile],
    subject_id: int,
    kind: str,
    *,
    limit: Optional[int] = None,
) -> InlineKeyboardMarkup:
    items = list(teachers)
    if limit is not None:
        items = items[:limit]

    rows = []
    for teacher in items:
        name = teacher.display_name or f"Преподаватель #{teacher.id}"
        title = limit_button_text(
            f"{name} • ⭐{teacher.rating_average:.1f} • {teacher.completed_orders_count}"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=title,
                    callback_data=f"catalog:teacher:{teacher.id}:{subject_id}:{kind}",
                )
            ]
        )

    rows.append([InlineKeyboardButton(text="Назад", callback_data=f"catalog:subject:{subject_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def teacher_services_kb(
    services: Iterable[TeacherService],
    *,
    back_callback_data: str,
    kind: str,
) -> InlineKeyboardMarkup:
    rows = []
    for service in services:
        service_type: Optional[ServiceType] = getattr(service, "service_type", None)
        title = service_type.title if service_type else f"Услуга #{service.id}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=limit_button_text(f"{title} — {service.price_amount} {service.currency}"),
                    callback_data=f"catalog:ts:{service.id}:{kind}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Назад", callback_data=back_callback_data)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def request_confirm_kb(
    teacher_service_id: int, *, back_callback_data: str, kind: Optional[str] = None
) -> InlineKeyboardMarkup:
    suffix = f":{kind}" if kind else ""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Создать заявку", callback_data=f"request:create:{teacher_service_id}{suffix}"
                )
            ],
            [InlineKeyboardButton(text="Назад", callback_data=back_callback_data)],
        ]
    )


def after_request_created_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Мои заявки", callback_data="student:requests")],
            [InlineKeyboardButton(text="Каталог", callback_data="student:browse")],
            [InlineKeyboardButton(text="Меню", callback_data="menu:student")],
        ]
    )
