from pathlib import Path

import pytest

from ecs.parse.sections import tag_sections
from ecs.parse.speakers import LABEL, parse_call

TEXT = (Path(__file__).parent / "fixtures" / "synthetic_call.txt").read_text()


@pytest.fixture
def tagged():
    return tag_sections(parse_call(TEXT))


def test_turns_and_roles():
    turns = parse_call(TEXT).turns
    assert [t.role[:3] for t in turns] == (
        ["mod", "man", "man", "mod", "ana", "man", "man", "mod", "ana", "man", "mod"]
    )
    assert turns[0].text.endswith("I now hand over to Mr. Rao.")


def test_colon_inside_a_remark_does_not_start_a_turn():
    rao = parse_call(TEXT).turns[1]
    assert "three priorities: growth" in rao.text
    assert "Note: figures are in crore." in rao.text


def test_unlisted_speakers_are_unknown_without_a_qa_prompt():
    text = TEXT.replace("first question", "query").replace("next question", "query")
    call = parse_call(text)
    assert call.qa_start is None
    assert {t.speaker: t.role for t in call.turns}["Dev Mehta"] == "unknown"


def test_trailing_disclaimer_is_dropped():
    call = parse_call(TEXT + "Disclaimer: This transcript has been edited.\n")
    assert "edited" not in call.turns[-1].text


@pytest.mark.parametrize(
    "line", ["Moderator:", "Dev Mehta: Hi", "Mr. A. B. Rao – CEO:", "Lina Roy, Test Capital: Hi"]
)
def test_labels(line):
    assert LABEL.match(line)


@pytest.mark.parametrize("line", ["we had two goals: growth", "At 10:30 we begin", "https://x.in"])
def test_not_labels(line):
    assert not LABEL.match(line)


def test_qa_starts_at_first_question_not_at_greeting(tagged):
    assert [t.section for t in tagged] == ["prepared"] * 3 + ["qa"] * 8


def test_answers_link_to_question(tagged):
    links = {t.turn.seq_no: t.answers_turn for t in tagged if t.kind == "answer"}
    assert links == {6: 5, 7: 5, 10: 9}


def test_names_alone_on_a_line():
    text = """Press conference
A. B. Rao
Earlier remarks.
CORPORATE PARTICIPANTS:
A. B. Rao
Chief Executive Officer
ANALYSTS
Dev Mehta
Sample Securities
Moderator
Welcome.
A. B. Rao
Good quarter.
Moderator
The first question is from Dev Mehta.
Dev Mehta
Why?
A. B. Rao
Costs."""
    turns = parse_call(text).turns
    assert [(t.role, t.text) for t in turns][1:] == [
        ("management", "Good quarter."),
        ("moderator", "The first question is from Dev Mehta."),
        ("analyst", "Why?"),
        ("management", "Costs."),
    ]


def test_bulleted_layout_with_wrapped_labels():
    text = """MANAGEMENT: DR. A. B. RAO - CEO
− Moderator:
− Welcome.
− Dr. A. B. Rao – MD & CEO, Example
Group:
− Good quarter.
Question & Answer Session:
− Participant:
− Why?
− Dr. A. B. Rao – MD & CEO, Example Group:
− Costs."""
    call = parse_call(text)
    assert call.qa_start == 2
    assert [(t.role, t.text) for t in call.turns] == [
        ("moderator", "Welcome."),
        ("management", "Good quarter."),
        ("analyst", "Why?"),
        ("management", "Costs."),
    ]


def test_broker_host_is_not_management():
    text = """MANAGEMENT: MR. A. B. RAO - CEO
MODERATOR: MR. SAM HOST - SAMPLE SECURITIES
- Ms. Nidhi - Moderator:
- Welcome.
- Mr. Sam Host - Sample Securities:
- Thank you Nidhi.
- Mr. A. B. Rao - CEO:
- Good quarter.
Q&A
- Mr. Dev Mehta - Test Capital:
- Why?"""
    roles = [t.role for t in parse_call(text).turns]
    assert roles == ["moderator", "moderator", "management", "analyst"]


def test_name_and_firm_alone_on_a_line():
    text = """CORPORATE PARTICIPANTS
Mr. A. B. Rao
CEO, Example Limited
Asha Host – Moderator
Welcome.
A. B. Rao – Example Limited
Good quarter.
Asha Host – Moderator
The first question is from Dev Mehta.
Dev Mehta – Sample Securities
Why?
A. B. Rao – Example Limited
Costs.
Dev Mehta – Sample Securities
Thanks."""
    roles = [t.role for t in parse_call(text).turns]
    assert roles == ["moderator", "management", "moderator", "analyst", "management", "analyst"]


def test_company_host_instead_of_a_moderator():
    text = """Speakers
A. B. Rao – CEO
Iris Host: Welcome.
A. B. Rao: Good quarter.
Iris Host: The first question is from Dev Mehta.
Dev Mehta: Why?
A. B. Rao: Costs."""
    call = parse_call(text)
    assert call.qa_start == 2
    assert [t.role for t in call.turns] == [
        "management",
        "management",
        "management",
        "analyst",
        "management",
    ]


def test_broker_named_as_moderator_on_the_cover_runs_the_call():
    text = """MANAGEMENT: MR. A. B. RAO - CEO
MODERATOR: MR. SAM HOST - B&K SECURITIES
Sam Host: Welcome.
A. B. Rao: Good quarter.
Sam Host: The first question is from Dev Mehta.
Dev Mehta: Why?
A. B. Rao: Costs.
Sam Host: Thank you."""
    roles = [t.role for t in parse_call(text).turns]
    assert roles == ["moderator", "management", "moderator", "analyst", "management", "moderator"]


def test_executive_missing_from_the_participant_list():
    text = """MANAGEMENT: MR. A. B. RAO - CEO
Moderator: Welcome.
A. B. Rao: Good quarter.
On Costs: these were flat.
Moderator: The first question is from the line of Dev Mehta from Sample Securities.
Dev Mehta: Why?
Tara Iyer: Costs.
Moderator: The next question is from Lina Roy.
Lina Roy: And demand?
Tara Iyer: Fine.
Moderator: I hand the call over to Omar Khan for closing comments.
Omar Khan: Thank you."""
    roles = {t.speaker: t.role for t in parse_call(text).turns}
    assert roles == {
        "Moderator": "moderator",
        "A. B. Rao": "management",
        "Dev Mehta": "analyst",
        "Tara Iyer": "management",
        "Lina Roy": "analyst",
        "Omar Khan": "management",
    }
