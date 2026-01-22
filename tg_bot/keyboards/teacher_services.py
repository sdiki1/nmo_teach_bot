from __future__ import annotations

from typing import Iterable

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from tg_bot.models import ServiceType, Subject, TeacherService
from tg_bot.keyboards.common import limit_button_text


def teacher_services_manage_kb(services: Iterable[TeacherService]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="Добавить услугу", callback_data="teacher:service_add")]]
    for service in services:
        subject = getattr(service, "subject", None)
        service_type = getattr(service, "service_type", None)
        subject_title = subject.title if subject else f"Предмет #{service.subject_id}"
        type_title = service_type.title if service_type else f"Тип #{service.service_type_id}"
        title = limit_button_text(f"Удалить: {subject_title} / {type_title}")
        rows.append(
            [
                InlineKeyboardButton(
                    text=title,
                    callback_data=f"teacher:service_del:{service.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:teacher")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def subjects_pick_kb(subjects: Iterable[Subject]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=s.title, callback_data=f"teacher:service_add_subject:{s.id}")] for s in subjects]
    rows.append([InlineKeyboardButton(text="Назад", callback_data="teacher:services")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def service_types_pick_kb(subject_id: int, service_types: Iterable[ServiceType]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=st.title,
                callback_data=f"teacher:service_add_type:{st.id}:{subject_id}",
            )
        ]
        for st in service_types
    ]
    rows.append([InlineKeyboardButton(text="Назад", callback_data=f"teacher:service_add")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_add_service_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Отмена", callback_data="teacher:services")]]
    )
