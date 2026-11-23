import hashlib
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.templating import Jinja2Templates

from harvester_api.settings import settings
from harvester_api.web.i18n import DEFAULT_LANG, Lang, translator

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
CENT = 0.01

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def static_url(path: str) -> str:
    digest = hashlib.sha256((STATIC_DIR / path).read_bytes()).hexdigest()[:10]
    return f"/static/{path}?v={digest}"


def local_time(moment: datetime) -> str:
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")


def short_duration(value: timedelta) -> str:
    minutes, seconds = divmod(int(value.total_seconds()), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    if minutes:
        return f"{minutes}m {seconds:02d}s"
    return f"{seconds}s"


def compact_number(value: int) -> str:
    for size, suffix in ((1_000_000, "M"), (1_000, "k")):
        if value >= size:
            return f"{value / size:.1f}{suffix}"
    return str(value)


def approx_usd(value: float) -> str:
    return f"< ${CENT}" if 0 < value < CENT else f"${value:.2f}"


def language_names(codes: list[str], t: Callable[[str], str]) -> str:
    names = [t(f"language.{code}") for code in codes]
    return ", ".join(name if name != f"language.{code}" else code for code, name in zip(codes, names, strict=True))


templates.env.globals["static_url"] = static_url  # pyright: ignore[reportArgumentType]
templates.env.filters["local_time"] = local_time
templates.env.filters["short_duration"] = short_duration
templates.env.filters["compact_number"] = compact_number
templates.env.filters["approx_usd"] = approx_usd
templates.env.filters["language_names"] = language_names  # pyright: ignore[reportArgumentType]


@dataclass(frozen=True)
class TemplateContext:
    lang: Lang
    brand: str
    section: str | None
    t: Callable[[str], str]

    def merge(self, **extra: object) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)} | extra


def base_context(section_key: str | None = None) -> TemplateContext:
    t = translator(DEFAULT_LANG)
    return TemplateContext(
        lang=DEFAULT_LANG,
        brand=settings.brand,
        section=t(section_key) if section_key else None,
        t=t,
    )
