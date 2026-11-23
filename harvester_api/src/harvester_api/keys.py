from pathlib import Path

from harvester_api.settings import settings

PROWLARR = "prowlarr-api-key"
JELLYFIN = "jellyfin-api-key"


def _path(name: str) -> Path:
    return Path(settings.data_dir) / "keys" / name


def read_key(name: str) -> str:
    path = _path(name)
    return path.read_text().strip() if path.exists() else ""


def write_key(name: str, value: str) -> None:
    path = _path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o640)
    path.chmod(0o640)
    path.write_text(value)
