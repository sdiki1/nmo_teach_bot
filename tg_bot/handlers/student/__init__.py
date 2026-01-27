from aiogram import Dispatcher

from tg_bot.handlers.student.booking import register_student_booking_handlers
from tg_bot.handlers.student.browse import register_student_browse_handlers
from tg_bot.handlers.student.chat import register_student_chat_handlers
from tg_bot.handlers.student.entry import register_student_handlers
from tg_bot.handlers.student.payment import register_student_payment_handlers
from tg_bot.handlers.student.profile import register_student_profile_handlers
from tg_bot.handlers.student.reviews import register_student_review_handlers
from tg_bot.handlers.student.requests import register_student_requests_handlers

__all__ = [
    "register_student_handlers",
    "register_student_profile_handlers",
    "register_student_browse_handlers",
    "register_student_requests_handlers",
    "register_student_booking_handlers",
    "register_student_payment_handlers",
    "register_student_chat_handlers",
    "register_student_review_handlers",
]


def register_all_student_handlers(dp: Dispatcher) -> None:
    register_student_handlers(dp)
    register_student_profile_handlers(dp)
    register_student_browse_handlers(dp)
    register_student_requests_handlers(dp)
    register_student_booking_handlers(dp)
    register_student_payment_handlers(dp)
    register_student_chat_handlers(dp)
    register_student_review_handlers(dp)
