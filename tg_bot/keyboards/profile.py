from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def student_profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Изменить класс", callback_data="student:profile_edit_grade")],
            [InlineKeyboardButton(text="🔄 Сменить роль", callback_data="role:select")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:student")],
        ]
    )


def teacher_profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Изменить имя", callback_data="teacher:profile_edit:display_name")],
            [InlineKeyboardButton(text="📝 Изменить био", callback_data="teacher:profile_edit:bio")],
            [InlineKeyboardButton(text="🎓 Изменить образование", callback_data="teacher:profile_edit:education")],
            [InlineKeyboardButton(text="🕒 Изменить часовой пояс", callback_data="teacher:profile_edit:timezone")],
            [InlineKeyboardButton(text="🔄 Сменить роль", callback_data="role:select")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:teacher")],
        ]
    )
