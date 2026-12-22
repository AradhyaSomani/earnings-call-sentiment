"""Split a call into prepared remarks and Q&A, and link answers to questions."""

from dataclasses import dataclass

from ecs.parse.speakers import Call, Turn


@dataclass
class TaggedTurn:
    turn: Turn
    section: str  # 'prepared' or 'qa'
    kind: str  # 'remark', 'question' or 'answer'
    answers_turn: int | None  # seq_no of the question


def tag_sections(call: Call) -> list[TaggedTurn]:
    turns = call.turns
    start = len(turns) if call.qa_start is None else call.qa_start
    tagged, question = [], None
    for i, turn in enumerate(turns):
        if i < start:
            tagged.append(TaggedTurn(turn, "prepared", "remark", None))
        elif turn.role == "analyst":
            question = turn.seq_no
            tagged.append(TaggedTurn(turn, "qa", "question", None))
        elif turn.role == "management" and question is not None:
            tagged.append(TaggedTurn(turn, "qa", "answer", question))
        else:
            if turn.role == "moderator":
                question = None  # the next analyst starts a new exchange
            tagged.append(TaggedTurn(turn, "qa", "remark", None))
    return tagged
