from ecs.parse.pdf_to_text import _document, clean_pages


def test_clean_pages_strips_headers_and_page_numbers_only():
    pages = [
        f"Acme Ltd\nJan 2020\nbody {w}\nmore\ntext\nPage {i} of 4" for i, w in enumerate("abcd")
    ]
    text = clean_pages(pages)
    assert "Acme" not in text and "Page" not in text
    assert all(f"body {w}" in text for w in "abcd")


def test_opening_keeps_a_date_that_repeats_as_a_header():
    pages = [f"Acme Limited\nAugust 05, 2022\npage {i} says something new {i}" for i in range(6)]
    doc = _document(pages)
    assert "August 05, 2022" not in doc.text
    assert "August 05, 2022" in doc.opening


def test_joined_letters_are_restored():
    page = "A be(cid:425)er ques(cid:415)on on ge(cid:427)ng e(cid:431)orts a(cid:332)er tax"
    assert _document([page]).text == "A better question on getting efforts after tax"
