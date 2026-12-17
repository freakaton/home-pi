from pathlib import Path

from pydantic import BaseModel, TypeAdapter

CATALOG = Path(__file__).with_name("languages.json")
FALLBACK_NAMES = "en"


class Language(BaseModel):
    iso639_2: list[str]
    iso639_1: str
    names: dict[str, str]

    @property
    def code(self) -> str:
        return self.iso639_2[0]

    def name(self, ui_language: str) -> str:
        return self.names.get(ui_language) or self.names[FALLBACK_NAMES]


class UnknownLanguageError(ValueError):
    pass


LANGUAGES = TypeAdapter(list[Language]).validate_json(CATALOG.read_bytes())
BY_CODE = {code: language for language in LANGUAGES for code in language.iso639_2}
BY_ISO639_1 = {language.iso639_1: language for language in LANGUAGES}


def language(code: str) -> Language:
    found = BY_CODE.get(code.strip().lower())
    if found is None:
        raise UnknownLanguageError(f"'{code}' is not a language in {CATALOG.name}")
    return found


def native_name(iso639_1: str) -> str:
    return BY_ISO639_1[iso639_1].name(iso639_1)
