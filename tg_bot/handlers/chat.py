from __future__ import annotations

from aiogram import Dispatcher, types
from aiogram.dispatcher import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tg_bot.keyboards import back_kb
from tg_bot.models import (
    Booking,
    BookingStatus,
    ChatSession,
    ChatStatus,
    StudentProfile,
    TeacherProfile,
)
from tg_bot.states.chat import ChatStates


def _participant_name(profile_user) -> str:
    if profile_user is None:
        return "Пользователь"
    name = f"{(profile_user.first_name or '').strip()} {(profile_user.last_name or '').strip()}".strip()
    return name or (profile_user.username or "Пользователь")


async def on_chat_open(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 4:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    role = parts[2]
    try:
        chat_id = int(parts[3])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(ChatSession)
            .options(
                selectinload(ChatSession.booking)
                .selectinload(Booking.student)
                .selectinload(StudentProfile.user),
                selectinload(ChatSession.booking)
                .selectinload(Booking.teacher)
                .selectinload(TeacherProfile.user),
            )
            .where(ChatSession.id == chat_id)
        )
        chat = result.scalar_one_or_none()
        if chat is None or chat.status != ChatStatus.ACTIVE or chat.booking is None:
            await callback_query.message.edit_text("Чат недоступен.")
            return

        student_user = chat.booking.student.user if chat.booking.student else None
        teacher_user = chat.booking.teacher.user if chat.booking.teacher else None
        user_id = callback_query.from_user.id
        if not student_user or not teacher_user:
            await callback_query.message.edit_text("Чат недоступен.")
            return
        if user_id not in (student_user.tg_user_id, teacher_user.tg_user_id):
            await callback_query.message.edit_text("Чат недоступен.")
            return

    back_callback = "menu:student" if role == "student" else "menu:teacher"
    await state.update_data(chat_id=chat_id, back_callback=back_callback)
    await ChatStates.active.set()
    await callback_query.message.edit_text(
        "Чат открыт. Пишите сообщения, они будут пересланы собеседнику.",
        reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[[types.InlineKeyboardButton(text="Закрыть чат", callback_data="chat:close")]]
        ),
    )


async def on_chat_close(callback_query: types.CallbackQuery, state: FSMContext) -> None:
    await callback_query.answer()
    data = await state.get_data()
    back_callback = data.get("back_callback", "menu:student")
    await state.finish()
    await callback_query.message.edit_text("Чат закрыт.", reply_markup=back_kb(back_callback))


async def on_chat_message(message: types.Message, state: FSMContext) -> None:
    data = await state.get_data()
    chat_id = data.get("chat_id")
    if not isinstance(chat_id, int):
        await state.finish()
        await message.answer("Чат не выбран.")
        return

    sessionmaker = message.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(ChatSession)
            .options(
                selectinload(ChatSession.booking)
                .selectinload(Booking.student)
                .selectinload(StudentProfile.user),
                selectinload(ChatSession.booking)
                .selectinload(Booking.teacher)
                .selectinload(TeacherProfile.user),
            )
            .where(ChatSession.id == chat_id)
        )
        chat = result.scalar_one_or_none()
        if chat is None or chat.booking is None or chat.status != ChatStatus.ACTIVE:
            await state.finish()
            await message.answer("Чат недоступен.")
            return

        booking = chat.booking
        if booking.status not in (BookingStatus.PAID, BookingStatus.IN_PROGRESS):
            await state.finish()
            await message.answer("Чат закрыт.")
            return

        student_user = booking.student.user if booking.student else None
        teacher_user = booking.teacher.user if booking.teacher else None
        if not student_user or not teacher_user:
            await state.finish()
            await message.answer("Чат недоступен.")
            return

        sender_id = message.from_user.id
        if sender_id == student_user.tg_user_id:
            receiver_id = teacher_user.tg_user_id
            sender_name = _participant_name(student_user)
        elif sender_id == teacher_user.tg_user_id:
            receiver_id = student_user.tg_user_id
            sender_name = _participant_name(teacher_user)
        else:
            await message.answer("Чат недоступен.")
            return

    if message.text:
        try:
            await message.bot.send_message(receiver_id, f"Сообщение от {sender_name}:\n{message.text}")
        except Exception:
            await message.answer("Не удалось доставить сообщение.")
    else:
        try:
            await message.bot.send_message(receiver_id, f"Сообщение от {sender_name}:")
            await message.bot.copy_message(
                chat_id=receiver_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
        except Exception:
            await message.answer("Не удалось доставить сообщение.")


def register_chat_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(
        on_chat_open, lambda c: (c.data or "").startswith("chat:open:"), state="*"
    )
    dp.register_callback_query_handler(on_chat_close, lambda c: c.data == "chat:close", state="*")
    dp.register_message_handler(on_chat_message, state=ChatStates.active, content_types=types.ContentTypes.ANY)
