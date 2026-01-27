from aiogram.dispatcher.filters.state import State, StatesGroup


class OrderRequestStates(StatesGroup):
    topic = State()
    desired_datetime = State()
    comment = State()
