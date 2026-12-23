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


def _roles(text):
    return {t.speaker.split(" –")[0].split(",")[0]: t.role for t in parse_call(text).turns}


def test_meeting_without_a_moderator_uses_the_firm_in_each_label():
    text = (
        """Example Limited Analyst Meet
Management: Mr. A Rao, Chairman
- Mr. A Rao – Chairman, Example Limited:
- Welcome to the meeting.
- Ms. B Iyer – Head, Investor Relations, Example Limited:
- Please ask your questions.
"""
        + """- Mr. C Shah – Managing Director, Indus Equity:
- What is the outlook for margins?
- Mr. A Rao – Chairman, Example Limited:
- Margins should hold.
- Ms. B Iyer – Head, Investor Relations, Example Limited:
- Next, please.
""" * 3
    )
    call = parse_call(text)
    assert _roles(text) == {
        "Mr. A Rao": "management",
        "Ms. B Iyer": "management",
        "Mr. C Shah": "analyst",
    }
    assert call.qa_start == 2
    assert call.turns[0].text == "Welcome to the meeting."


def test_management_as_a_speaker_name():
    text = """Example Limited
Management: Mr. A Rao, Chairman
Moderator: Welcome. The first question is from the line of Amit Shah.
Amit Shah: What is the outlook?
Management: It is good.
"""
    assert [t.role for t in parse_call(text).turns] == ["moderator", "analyst", "management"]


def test_time_stamps_and_bracketed_names():
    text = """Call Participants:
Sh V Srikanth, CFO
Sh V Srikanth 00:00:01 – 00:06:32 (Group Performance)
Revenue grew.
Q&A Session (01:20:17 – 01:47:40)
Questioner (Probal Sen, ICICI Securities)
Why?
Company Speaker (V Srikanth)
Because of volumes.
"""
    call = parse_call(text)
    assert [t.speaker for t in call.turns] == [
        "Sh V Srikanth",
        "Probal Sen, ICICI Securities",
        "V Srikanth",
    ]
    assert [t.role for t in call.turns] == ["management", "analyst", "management"]


def test_standalone_names_with_a_separate_analyst_list():
    text = """CORPORATE PARTICIPANTS:
Mr. Pavan Agarwal
ED- Chief Corporate Planning
Q&A PARTICIPANTS:
1. Sabri Hazarika : Emkay Global
2 Mr. Probal Sen ICICI Securities
Moderator
Welcome. The first question is from Sabri Hazarika.
Sabri Hazarika
Is there a pipeline?
Pavan Agarwal
Yes, there is.
Probal Sen
Thank you.
"""
    roles = [(t.speaker, t.role) for t in parse_call(text).turns]
    assert roles == [
        ("Moderator", "moderator"),
        ("Sabri Hazarika", "analyst"),
        ("Pavan Agarwal", "management"),
        ("Probal Sen", "analyst"),
    ]


def test_missing_colon_after_a_known_speaker():
    text = """Moderator: Welcome to the call.
Asha Rao: Good evening.
Moderator Thank you. The first question is from Vikram Shah.
Vikram Shah: How were margins?
Asha Rao: They rose, as our chief executive
Asha Rao Said they would.
Moderator: That was the last question.
"""
    turns = parse_call(text).turns
    assert [t.role for t in turns] == [
        "moderator",
        "management",
        "moderator",
        "analyst",
        "management",
        "moderator",
    ]


def test_greeting_that_mentions_the_qa_does_not_open_it():
    remarks = "Sales rose. " * 120
    text = f"""Moderator: Welcome. After the remarks we will begin the Q&A session.
Asha Rao: {remarks}
Moderator: We will now begin the question-and-answer session.
Vikram Shah: My question is on margins.
Asha Rao: They rose.
"""
    assert parse_call(text).qa_start == 2


def test_long_speech_that_ends_with_the_first_question_is_a_remark():
    text = f"""Asha Rao: {"Sales rose. " * 300} Now the first question please.
Mihir: Hello. My question is on prices.
Asha Rao: They will hold.
"""
    call = parse_call(text)
    assert call.qa_start == 1
    assert [t.role for t in call.turns] == ["management", "analyst", "management"]


def test_host_who_asks_and_misspelt_analyst_are_analysts():
    text = """MODERATOR: MR. JAY DOSHI - KOTAK SECURITIES
Moderator: Welcome.
Jay Doshi: Thank you, over to the management.
Asha Rao: Good evening.
Moderator: The first question is from Abneesh Roy.
Abneesh Roy: How were margins?
Asha Rao: They rose.
Abneesh Roy: And prices?
Asha Rao: They held.
Avneesh Roy: Thanks.
Moderator: The next question is from the line of Jay Doshi.
Jay Doshi: How is demand?
Moderator: Thank you. That was the last question.
Safe Harbor: Statements may differ.
"""
    turns = parse_call(text).turns
    assert [t.role for t in turns if t.speaker == "Jay Doshi"] == ["moderator", "analyst"]
    assert turns[8].speaker == "Avneesh Roy" and turns[8].role == "analyst"
    assert "Safe Harbor" not in [t.speaker for t in turns]
