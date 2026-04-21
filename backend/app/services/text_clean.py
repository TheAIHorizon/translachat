"""Post-process LLM translation output to strip common preambles and notes.

Models like aya-expanse, qwen3.5, and glm-4.7 sometimes ignore the "output
only the translation" instruction and append a parenthetical note or a
"Note:" / "Translation:" preamble. We strip those so the chat shows a clean
translation.
"""
from __future__ import annotations

import re

# Trailing parenthetical or bracketed note that mentions "translation", "note",
# or "literal". Handles both () and [] and Chinese parens （）.
_TRAILING_NOTE = re.compile(
    r"""
    \s*                                  # leading whitespace
    [（(\[]                              # open paren
    [^）)\]]{0,200}?                    # short content
    (?:translat(?:ion|ed)|note|literal|explan) # marker word
    [^）)\]]{0,400}                     # rest
    [）)\]]                              # close
    \s*$                                 # end
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Leading "Note:" / "Translation:" preamble on its own line.
_LEADING_LABEL = re.compile(
    r"^\s*(?:translation|note|translated text|translated)\s*[:：]\s*",
    re.IGNORECASE,
)

# Verbose preambles like:
#   "The translation of 'X' from Spanish to English is:\n\n"
#   "Here is the translation:\n"
#   "Translated to English:"
#   "Translation from Spanish to English:"
# Ends at the first colon/colon-newline and consumes trailing whitespace.
_VERBOSE_PREAMBLE = re.compile(
    r"""
    ^\s*
    (?:
        the\ translation\s+of\b[^:\n]{0,200}?              # "The translation of 'X' from Y to Z"
        | here\s+(?:is|are)\s+(?:the\s+)?(?:your\s+)?(?:requested\s+)?translations?  # "Here is the translation"
        | translation\s+(?:from|to|into)\b[^:\n]{0,100}?   # "Translation from Spanish to English"
        | translated\s+(?:from|to|into)\b[^:\n]{0,100}?    # "Translated to English"
        | \[[^\]]{0,40}translation[^\]]{0,40}\]            # "[English translation]"
    )
    \s*[:：]\s*
    """,
    re.IGNORECASE | re.VERBOSE,
)

# <think>…</think> from reasoning-capable models (qwen3.5, glm).
_THINK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)

# Markdown bold/italic fences added around single-line translations.
_WRAP_FENCES = [
    (re.compile(r"^\*\*(.*)\*\*$", re.DOTALL), r"\1"),
    (re.compile(r"^__(.*)__$", re.DOTALL), r"\1"),
    (re.compile(r"^`(.*)`$", re.DOTALL), r"\1"),
]


def clean_translation(text: str) -> str:
    """Remove preambles, trailing notes, thinking blocks, and wrapping fences."""
    t = _THINK.sub("", text).strip()
    t = _VERBOSE_PREAMBLE.sub("", t).strip()
    t = _LEADING_LABEL.sub("", t).strip()
    # Apply the trailing-note stripper until it stops changing.
    for _ in range(3):
        stripped = _TRAILING_NOTE.sub("", t).strip()
        if stripped == t:
            break
        t = stripped
    # Strip surrounding quotes some models wrap around the answer.
    if len(t) >= 2 and t[0] == t[-1] and t[0] in ('"', "'", "“", "「"):
        # Don't strip if there are other matching quotes inside (multi-line quote).
        inner = t[1:-1]
        if t[0] not in inner:
            t = inner.strip()
    for pattern, repl in _WRAP_FENCES:
        t = pattern.sub(repl, t).strip()
    return t
