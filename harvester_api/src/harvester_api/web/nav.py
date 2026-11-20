from dataclasses import dataclass

from harvester_api.settings import settings


@dataclass(frozen=True)
class Tool:
    slug: str
    href: str
    icon: str
    external: bool = False
    profile: str | None = None


TOOLS: tuple[Tool, ...] = (
    Tool(slug="media", href="/media", icon="stalk"),
    Tool(slug="health", href="/library/health", icon="doctor", profile="doctor"),
    Tool(slug="transmission", href="/transmission/", icon="down", external=True),
    Tool(slug="jellyfin", href="/jellyfin/", icon="play", external=True, profile="jellyfin"),
)


def enabled_tools() -> tuple[Tool, ...]:
    return tuple(tool for tool in TOOLS if tool.profile is None or settings.profile_enabled(tool.profile))
