from aiogram.fsm.state import State, StatesGroup


class AddWatchState(StatesGroup):
    awaiting_input = State()

