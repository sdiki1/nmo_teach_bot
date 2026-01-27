from __future__ import annotations

from typing import Iterable

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from tg_bot.models import ServiceType, Subject


def teacher_onboarding_kind_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎯 Занятия", callback_data="teacher:onboard_kind:lesson"
                )
            ],
            [
                InlineKeyboardButton(
                    text="📘 Проверка ДЗ", callback_data="teacher:onboard_kind:homework_review"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔥 Оба типа", callback_data="teacher:onboard_kind:both"
                )
            ],
        ]
    )


def teacher_onboarding_subjects_kb(subjects: Iterable[Subject]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=s.title, callback_data=f"teacher:onboard_subject:{s.id}")]
        for s in subjects
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def teacher_onboarding_service_types_kb(
    subject_id: int, service_types: Iterable[ServiceType]
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=st.title,
                callback_data=f"teacher:onboard_type:{st.id}:{subject_id}",
            )
        ]
        for st in service_types
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)
