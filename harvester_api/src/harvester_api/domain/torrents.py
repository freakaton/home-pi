from datetime import datetime

from pydantic import BaseModel, Field


class Indexer(BaseModel):
    id: int
    name: str
    enabled: bool
    url: str | None = None


class IndexerStatus(BaseModel):
    indexer_id: int = Field(alias="indexerId")
    disabled_till: datetime | None = Field(None, alias="disabledTill")
    initial_failure: datetime | None = Field(None, alias="initialFailure")

    model_config = {"populate_by_name": True, "extra": "ignore"}


class SearchResult(BaseModel):
    guid: str
    title: str
    indexer: str
    size_bytes: int = Field(0, alias="size")
    seeders: int = 0
    leechers: int = 0
    download_url: str | None = Field(None, alias="downloadUrl")
    magnet_url: str | None = Field(None, alias="magnetUrl")
    info_url: str | None = Field(None, alias="infoUrl")

    model_config = {"populate_by_name": True, "extra": "ignore"}

    @property
    def grab_url(self) -> str | None:
        if self.magnet_url and self.magnet_url.startswith("magnet:"):
            return self.magnet_url
        if self.guid.startswith("magnet:"):
            return self.guid
        return self.download_url or self.magnet_url


class TorrentMeta(BaseModel):
    resolution: str = ""
    audio_tracks: list[str] = Field(default_factory=list)
    subtitle_tracks: list[str] = Field(default_factory=list)
