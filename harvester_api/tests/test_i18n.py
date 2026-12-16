import re

import pytest

from harvester_api.web.i18n import DEFAULT_LANG, JS_KEYS, LOCALES, SUPPORTED_LANGS, Lang, catalog_for_js, translator

PLACEHOLDER = re.compile(r"\{\w+\}")
TRANSLATIONS = [lang for lang in SUPPORTED_LANGS if lang != DEFAULT_LANG]


def test_every_language_is_present() -> None:
    assert set(LOCALES) == set(SUPPORTED_LANGS)


def test_no_empty_translations() -> None:
    blank = [
        f"{lang}:{key}" for lang, catalog in LOCALES.items() for key, value in catalog.items() if not value.strip()
    ]
    assert not blank


@pytest.mark.parametrize("lang", TRANSLATIONS)
def test_a_translation_has_every_english_string(lang: Lang) -> None:
    assert not set(LOCALES[DEFAULT_LANG]) - set(LOCALES[lang])


@pytest.mark.parametrize("lang", TRANSLATIONS)
def test_a_translation_keeps_the_english_placeholders(lang: Lang) -> None:
    english = LOCALES[DEFAULT_LANG]
    changed = [
        key
        for key, value in LOCALES[lang].items()
        if key in english and set(PLACEHOLDER.findall(value)) != set(PLACEHOLDER.findall(english[key]))
    ]
    assert not changed


def test_js_catalog_keys_all_resolve() -> None:
    for lang in SUPPORTED_LANGS:
        catalog = catalog_for_js(lang)
        assert set(catalog) == set(JS_KEYS)
        assert all(value != key for key, value in catalog.items())


def test_unknown_key_falls_back_to_itself() -> None:
    assert translator("en")("no.such.key") == "no.such.key"
