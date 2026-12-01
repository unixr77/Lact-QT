"""Basit çeviri altyapısı.

Kaynak metinler Türkçedir; İngilizce çeviriler lang_en.py içindedir. Dil uygulama başlarken
belirlenir (LACT_QT_LANG ortam değişkeni, yoksa tercih dosyası, yoksa Türkçe). Dil değişince
uygulama kendini yeniden başlatır; böylece modül düzeyindeki metinler de güncellenir.
"""
import json
import os

from lang_en import EN

LANGUAGES = [("tr", "Türkçe"), ("en", "English")]
_CODES = {code for code, _name in LANGUAGES}


def _initial_language():
    code = os.environ.get("LACT_QT_LANG", "").strip().lower()
    if code in _CODES:
        return code
    try:
        from prefs import default_path
        with open(default_path(), encoding="utf-8") as handle:
            code = json.load(handle).get("language")
    except (OSError, ValueError, AttributeError):
        code = None
    return code if code in _CODES else "tr"


_language = _initial_language()


def language():
    return _language


def set_language(code):
    global _language
    if code in _CODES:
        _language = code


def tr(text):
    """Metni seçili dile çevirir; çeviri yoksa (ya da dil Türkçeyse) olduğu gibi döndürür."""
    return EN.get(text, text) if _language == "en" else text
