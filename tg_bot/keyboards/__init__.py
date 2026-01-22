from tg_bot.keyboards.menus import (
    main_menu_kb,
    student_back_kb,
    student_menu_kb,
    teacher_back_kb,
    teacher_menu_kb,
)
from tg_bot.keyboards.catalog import (
    after_request_created_kb,
    request_confirm_kb,
    service_kind_kb,
    subjects_kb,
    teacher_services_kb,
    teachers_kb,
)
from tg_bot.keyboards.common import back_kb, cancel_kb
from tg_bot.keyboards.profile import student_profile_kb, teacher_profile_kb
from tg_bot.keyboards.teacher_services import (
    cancel_add_service_kb,
    service_types_pick_kb,
    subjects_pick_kb,
    teacher_services_manage_kb,
)

__all__ = [
    "after_request_created_kb",
    "back_kb",
    "cancel_add_service_kb",
    "cancel_kb",
    "main_menu_kb",
    "request_confirm_kb",
    "service_kind_kb",
    "service_types_pick_kb",
    "student_back_kb",
    "student_menu_kb",
    "student_profile_kb",
    "subjects_kb",
    "subjects_pick_kb",
    "teacher_profile_kb",
    "teacher_back_kb",
    "teacher_menu_kb",
    "teacher_services_kb",
    "teacher_services_manage_kb",
    "teachers_kb",
]
