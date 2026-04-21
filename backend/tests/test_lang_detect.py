from app.services.lang_detect import detect_lang, detect_lang_with_hint, lang_code, lang_label


def test_detect_english():
    assert detect_lang("Hello, how are you?") == "en"


def test_detect_chinese():
    assert detect_lang("你好世界，今天天气怎么样？") == "zh"


def test_detect_japanese():
    # Hiragana wins over any han characters
    assert detect_lang("こんにちは、世界") == "ja"


def test_detect_korean():
    assert detect_lang("안녕하세요, 반갑습니다") == "ko"


def test_detect_russian():
    assert detect_lang("Привет мир") == "ru"


def test_detect_empty():
    assert detect_lang("") == "en"
    assert detect_lang("   ") == "en"


def test_lang_label_known():
    assert lang_label("zh") == "Chinese"
    assert lang_label("en") == "English"


def test_lang_label_passthrough():
    assert lang_label("English") == "English"


def test_lang_code_inverse():
    assert lang_code("Spanish") == "es"
    assert lang_code("Chinese") == "zh"
    assert lang_code("English") == "en"


def test_detect_with_hint_latin_falls_back_to_reader():
    # Spanish text in Latin script — script detector sees "en"; reader_lang hint saves us
    assert detect_lang_with_hint("Hola, buenos dias", "Spanish") == "es"
    assert detect_lang_with_hint("Bonjour tout le monde", "French") == "fr"
    # English reader typing English — stay at "en"
    assert detect_lang_with_hint("Hello world", "English") == "en"
    # Non-Latin script — ignore the hint, trust the script
    assert detect_lang_with_hint("你好世界", "Spanish") == "zh"
