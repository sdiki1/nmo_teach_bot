from aiogram import Dispatcher, types
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb
from tg_bot.models import Booking, ChatSession, ChatStatus, UserRole
from tg_bot.services.users import ensure_student_profile, upsert_user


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


def _render_chat_line(chat: ChatSession) -> str:
    booking = chat.booking
    if not booking:
        return f"Чат #{chat.id}"
    start = booking.start_at.strftime("%d.%m %H:%M")
    teacher_name = (
        booking.teacher.display_name if booking.teacher else f"Преподаватель #{booking.teacher_id}"
    )
    return f"{teacher_name} • {start}"


async def on_student_chat(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        student_id = await _ensure_student_profile_id(session, callback_query.from_user)
        result = await session.execute(
            select(ChatSession)
            .options(
                selectinload(ChatSession.booking).selectinload(Booking.teacher),
            )
            .join(Booking)
            .where(
                Booking.student_id == student_id,
                ChatSession.status == ChatStatus.ACTIVE,
            )
            .order_by(ChatSession.opened_at.desc())
            .limit(10)
        )
        chats = list(result.scalars().all())

    if not chats:
        await callback_query.message.edit_text(
            "Чаты\n\nАктивных чатов пока нет.",
            reply_markup=back_kb("menu:student"),
        )
        return

    rows = [
        [
            types.InlineKeyboardButton(
                text=_render_chat_line(chat),
                callback_data=f"chat:open:student:{chat.id}",
            )
        ]
        for chat in chats
    ]
    rows.append([types.InlineKeyboardButton(text="Назад", callback_data="menu:student")])
    await callback_query.message.edit_text(
        "Выберите чат:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows),
    )


def register_student_chat_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_student_chat, lambda c: c.data == "student:chat", state="*")
