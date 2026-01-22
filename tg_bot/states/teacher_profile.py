from aiogram.dispatcher.filters.state import State, StatesGroup


class TeacherProfileStates(StatesGroup):
    value = State()
