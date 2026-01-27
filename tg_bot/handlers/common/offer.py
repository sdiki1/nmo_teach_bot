from __future__ import annotations

from aiogram import types
from sqlalchemy import select

from tg_bot.keyboards import offer_start_kb
from tg_bot.models import LegalAcceptance, LegalDocType, LegalDocument, User, UserRole
from tg_bot.services.users import get_user_by_tg_user_id


async def get_latest_offer(session) -> LegalDocument | None:
    result = await session.execute(
        select(LegalDocument)
        .where(LegalDocument.doc_type == LegalDocType.OFFER)
        .order_by(LegalDocument.published_at.desc())
    )
    return result.scalars().first()


async def ensure_offer_accepted(event) -> bool:
    sessionmaker = event.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        doc = await get_latest_offer(session)
        if doc is None:
            return True

        user = await get_user_by_tg_user_id(session, event.from_user.id)
        if user is not None:
            result = await session.execute(
                select(LegalAcceptance).where(
                    LegalAcceptance.user_id == user.id,
                    LegalAcceptance.document_id == doc.id,
                )
            )
            if result.scalar_one_or_none() is not None:
                return True

    await _send(
        event,
        f"🧾 {doc.title} (версия {doc.version})\n\n{doc.body}\n\n"
        "Чтобы продолжить, примите оферту.",
        reply_markup=offer_start_kb(doc.id),
    )
    return False


async def accept_offer(event, doc_id: int) -> bool:
    sessionmaker = event.bot["db_sessionmaker"]
    async with sessionmaker() as session:
        result = await session.execute(
            select(LegalDocument).where(LegalDocument.id == doc_id)
        )
        doc = result.scalar_one_or_none()
        if doc is None:
            return False

        user = await get_user_by_tg_user_id(session, event.from_user.id)
        if user is None:
            user = User(
                tg_user_id=event.from_user.id,
                role=UserRole.STUDENT,
                username=event.from_user.username,
                first_name=event.from_user.first_name,
                last_name=event.from_user.last_name,
            )
            session.add(user)
            await session.flush()

        result = await session.execute(
            select(LegalAcceptance).where(
                LegalAcceptance.user_id == user.id,
                LegalAcceptance.document_id == doc.id,
            )
        )
        if result.scalar_one_or_none() is None:
            session.add(LegalAcceptance(user_id=user.id, document_id=doc.id))
            await session.commit()
        return True


async def _send(event, text: str, reply_markup=None) -> None:
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=reply_markup)
    else:
        await event.answer(text, reply_markup=reply_markup)
