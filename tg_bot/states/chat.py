from aiogram.dispatcher.filters.state import State, StatesGroup


class ChatStates(StatesGroup):
    active = State()
