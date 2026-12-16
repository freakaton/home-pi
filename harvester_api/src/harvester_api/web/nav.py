from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    slug: str
    href: str
    icon: str
    external: bool = False
    name: str | None = None
    description: str | None = None


TOOLS: tuple[Tool, ...] = (
    Tool(slug="media", href="/media", icon="stalk"),
    Tool(slug="health", href="/library/health", icon="doctor"),
    Tool(slug="system", href="/system", icon="pulse"),
    Tool(slug="transmission", href="/transmission/", icon="down", external=True),
    Tool(slug="jellyfin", href="/jellyfin/", icon="play", external=True),
)
