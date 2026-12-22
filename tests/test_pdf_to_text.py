from ecs.parse.pdf_to_text import clean_pages


def test_clean_pages_strips_headers_and_page_numbers_only():
    pages = [
        f"Acme Ltd\nJan 2020\nbody {w}\nmore\ntext\nPage {i} of 4" for i, w in enumerate("abcd")
    ]
    text = clean_pages(pages)
    assert "Acme" not in text and "Page" not in text
    assert all(f"body {w}" in text for w in "abcd")
