"""Conversation rules independent of HTTP and storage."""

from enum import Enum, StrEnum


class Operator(Enum):
    ADMIN = "admin"


Identity = str | Operator


class State(StrEnum):
    AI = "AI_ACTIVE"
    WAIT = "WAITING_HUMAN"
    HUMAN = "HUMAN_ACTIVE"


class ConversationError(Exception):
    def __init__(self, code: str, detail: str):
        self.code = code
        super().__init__(detail)


def check_transition(current: str, target: State) -> None:
    sources = {
        State.WAIT: {State.AI},
        State.HUMAN: {State.AI, State.WAIT},
        State.AI: {State.HUMAN, State.WAIT},
    }
    if current not in sources[target]:
        raise ConversationError("STATE_CONFLICT", "会话状态已改变，请刷新")
