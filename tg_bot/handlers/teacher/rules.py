from aiogram import Dispatcher, types
from sqlalchemy import select

from tg_bot.keyboards import legal_doc_kb
from tg_bot.models import LegalAcceptance, LegalDocType, LegalDocument, UserRole
from tg_bot.services.users import upsert_user


async def on_teacher_rules(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=callback_query.from_user.id,
            role=UserRole.TEACHER,
            username=callback_query.from_user.username,
            first_name=callback_query.from_user.first_name,
            last_name=callback_query.from_user.last_name,
        )
        result = await session.execute(
            select(LegalDocument)
            .where(LegalDocument.doc_type == LegalDocType.RULES)
            .order_by(LegalDocument.published_at.desc())
        )
        doc = result.scalars().first()
        if doc is None:
            await callback_query.message.edit_text("Правила пока не опубликованы.")
            return

        acceptance_result = await session.execute(
            select(LegalAcceptance).where(
                LegalAcceptance.user_id == user.id, LegalAcceptance.document_id == doc.id
            )
        )
        accepted = acceptance_result.scalar_one_or_none() is not None

    status = "приняты" if accepted else "не приняты"
    await callback_query.message.edit_text(
        f"{doc.title} (версия {doc.version})\n\n{doc.body}\n\nСтатус: {status}",
        reply_markup=legal_doc_kb("teacher:rules", doc.id, accepted),
    )


async def on_teacher_rules_accept(callback_query: types.CallbackQuery) -> None:
    await callback_query.answer()

    parts = (callback_query.data or "").split(":")
    if len(parts) != 3:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    try:
        doc_id = int(parts[2])
    except ValueError:
        await callback_query.message.edit_text("Ошибка: некорректная команда.")
        return

    sessionmaker = callback_query.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        user = await upsert_user(
            session=session,
            tg_user_id=callback_query.from_user.id,
            role=UserRole.TEACHER,
            username=callback_query.from_user.username,
            first_name=callback_query.from_user.first_name,
            last_name=callback_query.from_user.last_name,
        )
        result = await session.execute(
            select(LegalAcceptance).where(
                LegalAcceptance.user_id == user.id, LegalAcceptance.document_id == doc_id
            )
        )
        acceptance = result.scalar_one_or_none()
        if acceptance is None:
            session.add(LegalAcceptance(user_id=user.id, document_id=doc_id))
            await session.commit()

    await on_teacher_rules(callback_query)


def register_teacher_rules_handlers(dp: Dispatcher) -> None:
    dp.register_callback_query_handler(on_teacher_rules, lambda c: c.data == "teacher:rules", state="*")
    dp.register_callback_query_handler(
        on_teacher_rules_accept, lambda c: (c.data or "").startswith("teacher:rules:accept:"), state="*"
    )
