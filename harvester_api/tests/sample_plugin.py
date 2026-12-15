from fastapi import APIRouter

from harvester_api.web.nav import Tool

router = APIRouter()
tools = (Tool(slug="notes", href="/notes", icon="star", name="Notes", description="Read your notes"),)


@router.get("/notes")
def notes() -> dict[str, str]:
    return {"note": "Hello"}
