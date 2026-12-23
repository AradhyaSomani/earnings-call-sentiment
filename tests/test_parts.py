from ecs.parse.parts import analyst_call, only_press

FILLER = "\n".join(["Some answer about lending."] * 60)
PRESS = f"""Moderator: Good evening, everyone and welcome to the media conference of X Bank.
Moderator: The first question is from Asha of Reuters.
{FILLER}"""
ANALYSTS = f"""Moderator: Good evening, everyone and welcome to X Bank's results.
Moderator: The first question is from Vikram from Nomura.
{FILLER}"""


def test_press_call_is_dropped_wherever_it_stands():
    for text in (f"Cover\n{PRESS}\n{ANALYSTS}", f"Cover\n{ANALYSTS}\n{PRESS}"):
        kept = analyst_call(text)
        assert kept.startswith("Cover")
        assert "Nomura" in kept and "Reuters" not in kept


def test_second_copy_is_dropped_and_a_single_call_is_untouched():
    assert analyst_call(f"Cover\n{ANALYSTS}\n{ANALYSTS}").count("Nomura") == 1
    assert analyst_call(ANALYSTS) == ANALYSTS


def test_remarks_heading_becomes_a_speaker():
    remarks = f"Analyst call on July 22, 2023: opening remarks\nMr. Rao's opening remarks\n{FILLER}"
    kept = analyst_call(f"{PRESS}\n{remarks}\nModerator: A question from Vikram from Nomura.")
    assert "Moderator: Analyst call on July 22" in kept
    assert "\nMr. Rao:\n" in kept


def test_media_heading_ends_the_analyst_call():
    media = f"X Bank Media Meet for Quarter ended 30th June 2024\nModerator: Welcome.\n{FILLER}"
    kept = analyst_call(f"{ANALYSTS}\n{media}")
    assert "Nomura" in kept and "Media Meet" not in kept


def test_filing_with_a_press_call_alone_is_recognised():
    assert only_press("A warm welcome to the X media conference call. Asha from Reuters asks.")
    assert only_press("Next is Asha from Reuters. " * 5 + "Vikram from Nomura.")
    assert not only_press("Welcome to the earnings call. Asha from Reuters, Vikram from Nomura.")
