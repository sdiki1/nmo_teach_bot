from aiogram.dispatcher.filters.state import State, StatesGroup


class StudentProfileStates(StatesGroup):
    grade = State()
