from aiogram.dispatcher.filters.state import State, StatesGroup


class TeacherServiceAddStates(StatesGroup):
    price = State()
