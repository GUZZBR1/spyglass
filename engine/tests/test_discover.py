from spyglass_engine.discover import parse_phrases

ANSWER = (
    "<p>Two tabby cats</p><|mt_start|><|mt_0123|><|mt_0456|><|mt_end|> "
    "are sleeping side-by-side on <p>a bright pink couch</p>"
    "<|mt_start|><|mt_0789|><|mt_0011|><|mt_end|>. "
    "<p>its striped tail</p><|mt_start|><|mt_0222|><|mt_0333|><|mt_end|>"
)


def test_parse_phrases_keeps_phrases_drops_mask_tokens():
    assert parse_phrases(ANSWER) == [
        "Two tabby cats", "a bright pink couch", "its striped tail",
    ]


def test_parse_phrases_empty_answer():
    assert parse_phrases("A plain caption with no grounding.") == []
