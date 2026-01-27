from __future__ import annotations

from typing import Optional, Tuple

from tg_bot.models import ServiceKind, ServiceType, TeacherLevel, TeacherProfile


MIN_RATING_FOR_PROMOTION = 4.5
LEVEL2_MIN_ORDERS = 20
LEVEL3_MIN_ORDERS = 40

LEVEL_LABELS = {
    TeacherLevel.TEACHER: "Преподаватель",
    TeacherLevel.LEAD: "Ведущий преподаватель",
    TeacherLevel.EXPERT: "Эксперт-преподаватель",
}

LEVEL_ORDER = {
    TeacherLevel.TEACHER: 1,
    TeacherLevel.LEAD: 2,
    TeacherLevel.EXPERT: 3,
}

PRICE_CAPS = {
    TeacherLevel.TEACHER: {
        30: 250,
        40: 250,
        60: 400,
        90: 550,
    },
    TeacherLevel.LEAD: {
        30: 400,
        40: 400,
        60: 650,
        90: 900,
    },
}


def teacher_level_label(level: Optional[TeacherLevel]) -> str:
    level = level or TeacherLevel.TEACHER
    return LEVEL_LABELS.get(level, level.value)


def next_level_requirements(
    level: Optional[TeacherLevel],
) -> Optional[Tuple[TeacherLevel, int, float]]:
    level = level or TeacherLevel.TEACHER
    if level == TeacherLevel.TEACHER:
        return TeacherLevel.LEAD, LEVEL2_MIN_ORDERS, MIN_RATING_FOR_PROMOTION
    if level == TeacherLevel.LEAD:
        return TeacherLevel.EXPERT, LEVEL3_MIN_ORDERS, MIN_RATING_FOR_PROMOTION
    return None


def compute_teacher_level(completed_orders: int, rating_average: float) -> TeacherLevel:
    if rating_average >= MIN_RATING_FOR_PROMOTION and completed_orders >= LEVEL3_MIN_ORDERS:
        return TeacherLevel.EXPERT
    if rating_average >= MIN_RATING_FOR_PROMOTION and completed_orders >= LEVEL2_MIN_ORDERS:
        return TeacherLevel.LEAD
    return TeacherLevel.TEACHER


def maybe_upgrade_teacher_level(profile: TeacherProfile) -> bool:
    current_level = profile.level or TeacherLevel.TEACHER
    target_level = compute_teacher_level(profile.completed_orders_count, profile.rating_average)
    if LEVEL_ORDER.get(target_level, 1) > LEVEL_ORDER.get(current_level, 1):
        profile.level = target_level
        return True
    return False


def price_cap_for_service(level: Optional[TeacherLevel], service_type: ServiceType) -> Optional[int]:
    if service_type.kind != ServiceKind.LESSON:
        return None
    caps = PRICE_CAPS.get(level or TeacherLevel.TEACHER)
    if not caps:
        return None
    return caps.get(service_type.duration_minutes)

