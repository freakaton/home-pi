import pytest
from pydantic import ValidationError

from harvester_api.domain.languages import UnknownLanguageError, language
from harvester_api.settings import Settings


def test_both_iso_639_2_codes_name_one_language() -> None:
    assert language("deu") is language("GER")
    assert language("deu").code == "ger"


def test_a_language_is_named_in_the_ui_language_or_else_in_english() -> None:
    german = language("ger")
    names = (german.name("en"), german.name("de"), german.name("ru"), german.name("fr"))
    assert names == ("German", "Deutsch", "Немецкий", "German")


def test_an_unknown_code_is_refused() -> None:
    with pytest.raises(UnknownLanguageError):
        language("xyz")


def test_languages_in_env_are_a_comma_separated_list_of_known_codes() -> None:
    configured = Settings(audio_languages="RUS, deu,")  # pyright: ignore[reportArgumentType]
    assert configured.audio_languages == ["rus", "ger"]


@pytest.mark.parametrize("field", ["audio_languages", "subtitle_languages", "ui_language"])
def test_the_app_does_not_start_with_a_language_it_does_not_know(field: str) -> None:
    with pytest.raises(ValidationError):
        Settings(**{field: "xyz"})  # pyright: ignore[reportArgumentType]
