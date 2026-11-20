from pydantic import BaseModel

from harvester_api.domain.media import MediaType


class GrabRequest(BaseModel):
    download_url: str
    media_type: MediaType
    display_title: str


class ChipItem(BaseModel):
    guid: str
    title: str


class ChipsRequest(BaseModel):
    items: list[ChipItem]
