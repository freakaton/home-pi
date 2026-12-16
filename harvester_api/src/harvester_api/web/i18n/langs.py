from typing import Literal

Lang = Literal["en", "ru"]

DEFAULT_LANG: Lang = "en"
SUPPORTED_LANGS: tuple[Lang, ...] = ("en", "ru")
