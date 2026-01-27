from aiogram.dispatcher.filters.state import State, StatesGroup


class AdminStates(StatesGroup):
    block_user = State()
    unblock_user = State()
    subscription = State()
