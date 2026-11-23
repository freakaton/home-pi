from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from harvester_api.domain.languages import language
from harvester_api.web.i18n.langs import DEFAULT_LANG, Lang

LanguageMode = Literal["dub", "original"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    brand: str = "Home Pi"
    ui_language: Lang = DEFAULT_LANG

    prowlarr_url: str = "http://prowlarr:9696/prowlarr"
    prowlarr_api_key: str

    transmission_url: str = "http://transmission:9091/transmission/rpc"

    jellyfin_url: str = "http://jellyfin:8096/jellyfin"
    jellyfin_api_key: str = ""

    movies_dir: str = "/media/Movies"
    tv_dir: str = "/media/TV_Shows"

    data_dir: str = "/data"

    doctor_ai: bool = False

    audio_languages: Annotated[list[str], NoDecode] = ["eng"]
    subtitle_languages: Annotated[list[str], NoDecode] = ["eng"]
    language_mode: LanguageMode = "original"
    metadata_language: str = "en"
    metadata_country: str = "US"

    @field_validator("audio_languages", "subtitle_languages", mode="before")
    @classmethod
    def known_languages(cls, value: str | list[str]) -> list[str]:
        codes = value.split(",") if isinstance(value, str) else value
        return [language(code).code for code in codes if code.strip()]

    @field_validator("doctor_ai", mode="before")
    @classmethod
    def unset_means_off(cls, value: object) -> object:
        return value or False


settings = Settings()  # type: ignore[call-arg]
