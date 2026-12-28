from typing import Literal

from pydantic import BaseModel


class ManifestIcon(BaseModel):
    src: str
    sizes: str
    type: str = "image/png"
    purpose: Literal["any", "maskable"] = "any"


class Manifest(BaseModel):
    id: str = "/"
    name: str
    short_name: str
    start_url: str = "/"
    scope: str = "/"
    display: str = "standalone"
    background_color: str = "#FFF1A8"
    theme_color: str = "#FFF1A8"
    icons: list[ManifestIcon]
