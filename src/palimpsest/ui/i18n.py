"""Tiny translation layer: English source strings, Portuguese (pt-BR) catalog.

The UI is built once per language (switching rebuilds the window), so `tr` is called at
construction time and needs no signals. Core error messages stay English in core and are
translated here by pattern."""
import re

from .i18n_pt import ERRORS, PT

LANGUAGES = ("pt", "en")
_lang = "en"           # the app sets pt from the saved preference; tests run in English


def set_language(lang: str) -> None:
    global _lang
    if lang not in LANGUAGES:
        raise ValueError(lang)
    _lang = lang


def language() -> str:
    return _lang


def tr(text: str) -> str:
    return PT.get(text, text) if _lang == "pt" else text


def tr_error(text: str) -> str:
    """Translate a message that came from core (they carry file names and numbers)."""
    if _lang != "pt":
        return text
    for pattern, template in ERRORS:
        m = re.fullmatch(pattern, text, flags=re.S)
        if m:
            return template.format(*m.groups())
    return PT.get(text, text)
