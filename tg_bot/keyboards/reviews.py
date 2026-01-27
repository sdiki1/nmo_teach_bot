from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def lesson_confirmation_kb(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Да",
                    callback_data=f"review:confirm:{booking_id}:yes",
                ),
                InlineKeyboardButton(
                    text="❌ Нет",
                    callback_data=f"review:confirm:{booking_id}:no",
                ),
            ]
        ]
    )


def teacher_rating_kb(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1⭐", callback_data=f"review:rate:{booking_id}:1"),
                InlineKeyboardButton(text="2⭐", callback_data=f"review:rate:{booking_id}:2"),
                InlineKeyboardButton(text="3⭐", callback_data=f"review:rate:{booking_id}:3"),
                InlineKeyboardButton(text="4⭐", callback_data=f"review:rate:{booking_id}:4"),
                InlineKeyboardButton(text="5⭐", callback_data=f"review:rate:{booking_id}:5"),
            ]
        ]
    )

