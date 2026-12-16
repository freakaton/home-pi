# Dashboard plugins

A plugin is a Python module with an `APIRouter` named `router` and a sequence of `Tool` entries
named `tools`. Save this example as `notes.py` in the repository root.

```python
from fastapi import APIRouter

from harvester_api.web.nav import Tool

router = APIRouter()
tools = (Tool(slug="notes", href="/notes", icon="star", name="Notes", description="Read your notes"),)


@router.get("/notes")
def notes() -> dict[str, str]:
    return {"note": "Hello"}
```

Create `dashboard.py` beside it and register the module explicitly.

```python
import notes
from harvester_api.app import create_app

app = create_app(plugins=[notes])
```

Run `uv run uvicorn dashboard:app` and open [the dashboard](http://127.0.0.1:8000/).
The Notes tile opens `/notes`. Calling `create_app()` keeps only the built-in routes and tiles.

Use distinct paths and slugs. Plugins appear after the built-ins in registration order.
Choose an icon from `harvester_api/src/harvester_api/templates/_glyphs.html`. If omitted,
the name and description use the existing `tool.<slug>.name` and `tool.<slug>.desc` translation keys.
