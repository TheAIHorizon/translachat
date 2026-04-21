from app.services.text_clean import clean_translation


def test_strip_trailing_note():
    out = clean_translation('¡Hola, cómo estás, amigo! (Note: This is the translation of "Hey" into Spanish.)')
    assert out == "¡Hola, cómo estás, amigo!"


def test_strip_parenthetical_translation_marker():
    out = clean_translation("早上好，很高兴见到你。 (Translation of 'Good morning')")
    assert out == "早上好，很高兴见到你。"


def test_strip_leading_label():
    assert clean_translation("Translation: Bonjour le monde") == "Bonjour le monde"
    assert clean_translation("Note: Hola amigo") == "Hola amigo"


def test_strip_think_block():
    raw = "<think>Let me think...</think>\n\nBonjour tout le monde"
    assert clean_translation(raw) == "Bonjour tout le monde"


def test_strip_surrounding_quotes():
    assert clean_translation('"Bonjour le monde"') == "Bonjour le monde"
    assert clean_translation("'Hola amigo'") == "Hola amigo"


def test_passthrough_clean_text():
    assert clean_translation("Hola, cómo estás") == "Hola, cómo estás"
    assert clean_translation("早上好") == "早上好"


def test_does_not_strip_inline_parens():
    # A legitimate parenthetical inside the translation should be kept.
    assert clean_translation("Hola (amigo), ¿cómo estás?") == "Hola (amigo), ¿cómo estás?"


def test_strip_verbose_preamble_from_aya():
    # Aya-expanse 8B sometimes emits this shape.
    raw = 'The translation of "Hola senior, como estas usted?" from Spanish to English is:\n\n"Hello senior, how are you?"'
    assert clean_translation(raw) == "Hello senior, how are you?"


def test_strip_here_is_the_translation():
    raw = "Here is the translation:\n\nBonjour tout le monde"
    assert clean_translation(raw) == "Bonjour tout le monde"


def test_strip_translated_to():
    raw = "Translated to English:\nHello there"
    assert clean_translation(raw) == "Hello there"


def test_strip_bracketed_translation_label():
    raw = "[English translation]: Hello there"
    assert clean_translation(raw) == "Hello there"
