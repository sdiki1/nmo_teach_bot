from aiogram.dispatcher.filters.state import State, StatesGroup


class TeacherScheduleStates(StatesGroup):
    slot = State()
