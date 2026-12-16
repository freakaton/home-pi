from collections.abc import Callable

from .langs import DEFAULT_LANG, SUPPORTED_LANGS, Lang
from .locales import en, ru

__all__ = [
    "DEFAULT_LANG",
    "SUPPORTED_LANGS",
    "Lang",
    "catalog_for_js",
    "translator",
]

LOCALES: dict[Lang, dict[str, str]] = {"en": en.STRINGS, "ru": ru.STRINGS}

JS_KEYS: tuple[str, ...] = (
    "stream.streaming",
    "stream.complete",
    "stream.error",
    "media.movie",
    "media.tv_series",
    "chip.audio",
    "chip.subs",
    "chip.parsing",
    "stream.loadmore",
)


def translator(lang: Lang) -> Callable[[str], str]:
    catalog = LOCALES.get(lang) or LOCALES[DEFAULT_LANG]
    fallback = LOCALES[DEFAULT_LANG]

    def t(key: str) -> str:
        return catalog.get(key) or fallback.get(key) or key

    return t


def catalog_for_js(lang: Lang) -> dict[str, str]:
    t = translator(lang)
    return {key: t(key) for key in JS_KEYS}
