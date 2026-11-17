from harvester_api.web.i18n import JS_KEYS, LOCALES, SUPPORTED_LANGS, catalog_for_js, translator


def test_every_language_is_present() -> None:
    assert set(LOCALES) == set(SUPPORTED_LANGS)


def test_no_empty_translations() -> None:
    blank = [
        f"{lang}:{key}"
        for lang, catalog in LOCALES.items()
        for key, value in catalog.items()
        if not value.strip()
    ]
    assert not blank


def test_js_catalog_keys_all_resolve() -> None:
    for lang in SUPPORTED_LANGS:
        catalog = catalog_for_js(lang)
        assert set(catalog) == set(JS_KEYS)
        assert all(value != key for key, value in catalog.items())


def test_unknown_key_falls_back_to_itself() -> None:
    assert translator("en")("no.such.key") == "no.such.key"
