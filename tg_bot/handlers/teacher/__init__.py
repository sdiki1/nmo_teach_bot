from aiogram import Dispatcher

from tg_bot.handlers.teacher.entry import register_teacher_handlers
from tg_bot.handlers.teacher.chat import register_teacher_chat_handlers
from tg_bot.handlers.teacher.onboarding import register_teacher_onboarding_handlers
from tg_bot.handlers.teacher.offer import register_teacher_offer_handlers
from tg_bot.handlers.teacher.profile import register_teacher_profile_handlers
from tg_bot.handlers.teacher.requests import register_teacher_requests_handlers
from tg_bot.handlers.teacher.restrictions import register_teacher_restrictions_handlers
from tg_bot.handlers.teacher.rules import register_teacher_rules_handlers
from tg_bot.handlers.teacher.schedule import register_teacher_schedule_handlers
from tg_bot.handlers.teacher.services import register_teacher_services_handlers
from tg_bot.handlers.teacher.stats import register_teacher_stats_handlers

__all__ = [
    "register_teacher_handlers",
    "register_teacher_chat_handlers",
    "register_teacher_onboarding_handlers",
    "register_teacher_offer_handlers",
    "register_teacher_profile_handlers",
    "register_teacher_requests_handlers",
    "register_teacher_restrictions_handlers",
    "register_teacher_rules_handlers",
    "register_teacher_schedule_handlers",
    "register_teacher_services_handlers",
    "register_teacher_stats_handlers",
]


def register_all_teacher_handlers(dp: Dispatcher) -> None:
    register_teacher_handlers(dp)
    register_teacher_chat_handlers(dp)
    register_teacher_onboarding_handlers(dp)
    register_teacher_requests_handlers(dp)
    register_teacher_offer_handlers(dp)
    register_teacher_rules_handlers(dp)
    register_teacher_profile_handlers(dp)
    register_teacher_schedule_handlers(dp)
    register_teacher_services_handlers(dp)
    register_teacher_stats_handlers(dp)
    register_teacher_restrictions_handlers(dp)
