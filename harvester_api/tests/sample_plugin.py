from fastapi import APIRouter

from harvester_api.features.system.models import Service
from harvester_api.web.nav import Tool

router = APIRouter()
tools = (Tool(slug="notes", href="/notes", icon="star", name="Notes", description="Read your notes"),)
services = (
    Service(
        slug="notes",
        check="http://notes:8000/healthz",
        name="Notes",
        does="Keeps your notes.",
        down="Notes do not open.",
    ),
)


@router.get("/notes")
def notes() -> dict[str, str]:
    return {"note": "Hello"}
