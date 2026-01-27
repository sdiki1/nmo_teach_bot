from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def legal_doc_kb(callback_prefix: str, doc_id: int, accepted: bool) -> InlineKeyboardMarkup:
    rows = []
    if not accepted:
        rows.append(
            [InlineKeyboardButton(text="Принять", callback_data=f"{callback_prefix}:accept:{doc_id}")]
        )
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:teacher")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def offer_start_kb(doc_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Принять оферту", callback_data=f"start:offer_accept:{doc_id}")],
        ]
    )
