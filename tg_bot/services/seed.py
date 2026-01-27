from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tg_bot.models import LegalDocType, LegalDocument, ServiceKind, ServiceType, Subject


DEFAULT_SUBJECTS: list[tuple[str, str]] = [
    ("primary", "Преподаватель начальных классов"),
    ("english", "Английский"),
    ("french", "Французский"),
    ("algebra", "Алгебра"),
]

DEFAULT_SERVICE_TYPES: list[tuple[str, str, int, ServiceKind]] = [
    ("lesson_40", "Занятие 40 мин", 40, ServiceKind.LESSON),
    ("lesson_60", "Занятие 60 мин", 60, ServiceKind.LESSON),
    ("lesson_90", "Занятие 90 мин", 90, ServiceKind.LESSON),
    ("hw_20", "Проверка ДЗ 20 мин", 20, ServiceKind.HOMEWORK_REVIEW),
]

DEFAULT_LEGAL_DOCS: list[tuple[LegalDocType, str, str, str]] = [
    (
        LegalDocType.OFFER,
        "v1",
        "Публичная оферта",
        "Текст публичной оферты. Ознакомьтесь перед началом работы.",
    ),
    (
        LegalDocType.RULES,
        "v1",
        "Правила работы",
        "Правила работы на платформе. Соблюдайте требования к коммуникации и срокам.",
    ),
]


async def ensure_seed_data(session: AsyncSession) -> None:
    for code, title in DEFAULT_SUBJECTS:
        result = await session.execute(select(Subject).where(Subject.code == code))
        if result.scalar_one_or_none() is None:
            session.add(Subject(code=code, title=title))

    for code, title, duration_minutes, kind in DEFAULT_SERVICE_TYPES:
        result = await session.execute(select(ServiceType).where(ServiceType.code == code))
        if result.scalar_one_or_none() is None:
            session.add(
                ServiceType(
                    code=code,
                    title=title,
                    duration_minutes=duration_minutes,
                    kind=kind,
                )
            )

    for doc_type, version, title, body in DEFAULT_LEGAL_DOCS:
        result = await session.execute(
            select(LegalDocument).where(
                LegalDocument.doc_type == doc_type, LegalDocument.version == version
            )
        )
        if result.scalar_one_or_none() is None:
            session.add(
                LegalDocument(
                    doc_type=doc_type,
                    version=version,
                    title=title,
                    body=body,
                )
            )

    await session.commit()
