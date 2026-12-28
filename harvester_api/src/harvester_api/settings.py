from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from harvester_api.domain.languages import language
from harvester_api.web.i18n.langs import DEFAULT_LANG, Lang

LanguageMode = Literal["dub", "original"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    brand: str = "Home Pi"
    app_url: str = ""
    ui_language: Lang = DEFAULT_LANG

    prowlarr_url: str = "http://prowlarr:9696/prowlarr"

    flaresolverr_url: str = "http://flaresolverr:8191"

    transmission_url: str = "http://transmission:9091/transmission/rpc"

    jellyfin_url: str = "http://jellyfin:8096/jellyfin"
    jellyfin_admin_user: str = "admin"
    jellyfin_admin_password: str = "change-me"  # noqa: S105 - the documented default from .env.example

    movies_dir: str = "/media/Movies"
    tv_dir: str = "/media/TV_Shows"

    data_dir: str = "/data"

    doctor_auth: Literal["off", "subscription", "api_key"] = "off"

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

    @property
    def doctor_ai(self) -> bool:
        return self.doctor_auth != "off"


settings = Settings()
