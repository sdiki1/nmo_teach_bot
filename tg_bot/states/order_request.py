from aiogram.dispatcher.filters.state import State, StatesGroup


class OrderRequestStates(StatesGroup):
    comment = State()
