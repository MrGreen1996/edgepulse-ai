from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class OnboardingStates(StatesGroup):
    awaiting_contact = State()


class JournalStates(StatesGroup):
    awaiting_custom_exit_reason = State()
