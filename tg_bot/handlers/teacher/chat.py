from aiogram import Dispatcher, types
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb
from tg_bot.models import Booking, ChatSession, ChatStatus, StudentProfile, UserRole
from tg_bot.services.users import ensure_teacher_profile, upsert_user


async def _ensure_teacher_profile_id(session, tg_user: types.User, config) -> int:
    user = await upsert_user(
        session=session,
        tg_user_id=tg_user.id,
        role=UserRole.TEACHER,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
    )
    profile = await ensure_teacher_profile(
        session, user, subscription_default_days=config.subscription.default_days
    )
    await session.commit()
    return profile.id


def _render_chat_line(chat: ChatSession) -> str:
    booking = chat.booking
    if not booking:
        return f"Чат #{chat.id}"
    start = booking.start_at.strftime("%d.%m %H:%M")
    student_name = (
        f"{(booking.student.user.first_name or '').strip()} {(booking.student.user.last_name or '').strip()}".strip()
        if booking.student and booking.student.user
        else f"Ученик #{booking.student_id}"
    )
    return f"{student_name} • {start}"


async def on_teacher_chat(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    config = callback_query.bot["config"]
    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        teacher_id = await _ensure_teacher_profile_id(session, callback_query.from_user, config)
        result = await session.execute(
            select(ChatSession)
            .options(
                selectinload(ChatSession.booking)
                .selectinload(Booking.student)
                .selectinload(StudentProfile.user),
            )
            .join(Booking)
            .where(
                Booking.teacher_id == teacher_id,
                ChatSession.status == ChatStatus.ACTIVE,
            )
            .order_by(ChatSession.opened_at.desc())
            .limit(10)
        )
        chats = list(result.scalars().all())

    if not chats:
        await callback_query.message.edit_text(
            "Чаты\n\nАктивных чатов пока нет.",
            reply_markup=back_kb("menu:teacher"),
        )
        return

    rows = [
        [
            types.InlineKeyboardButton(
                text=_render_chat_line(chat),
                callback_data=f"chat:open:teacher:{chat.id}",
            )
        ]
        for chat in chats
    ]
    rows.append([types.InlineKeyboardButton(text="Назад", callback_data="menu:teacher")])
    await callback_query.message.edit_text(
        "Выберите чат:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows),
    )


def register_teacher_chat_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_chat, lambda c: c.data == "teacher:chat", state="*")
