from aiogram.dispatcher.filters.state import State, StatesGroup


class TeacherOnboardingStates(StatesGroup):
    activity = State()
    kind = State()
    education = State()
    subject = State()
    service_type = State()
    price = State()
    schedule = State()
