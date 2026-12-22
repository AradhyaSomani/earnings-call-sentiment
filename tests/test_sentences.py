from ecs.parse.sentences import split_sentences


def test_split_sentences():
    text = 'Mr. A. B. Rao said Rs. 500 crores. Margins rose 3.5% in Q2. Why? "Costs fell." Good'
    assert split_sentences(text) == [
        "Mr. A. B. Rao said Rs. 500 crores.",
        "Margins rose 3.5% in Q2.",
        "Why?",
        '"Costs fell."',
        "Good",
    ]
