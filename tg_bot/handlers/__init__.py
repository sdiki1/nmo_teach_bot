from tg_bot.handlers.common.start import register_common_handlers
from tg_bot.handlers.common.menu import register_common_menu_handlers
from tg_bot.handlers.student import register_all_student_handlers
from tg_bot.handlers.teacher import register_all_teacher_handlers


def register_handlers(dp) -> None:
    register_common_handlers(dp)
    register_common_menu_handlers(dp)
    register_all_student_handlers(dp)
    register_all_teacher_handlers(dp)
