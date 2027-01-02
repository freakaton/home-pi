# Dashboard plugins

A plugin is a Python module with an `APIRouter` named `router`, a sequence of `Tool` entries
named `tools` and a sequence of `Service` entries named `services`. Either sequence may be empty.
Save this example as `notes.py` in the repository root.

```python
from fastapi import APIRouter

from harvester_api.features.system.models import Service
from harvester_api.web.nav import Tool

router = APIRouter()
tools = (Tool(slug="notes", href="/notes", icon="star", name="Notes"),)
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
```

Create `dashboard.py` beside it and register the module explicitly.

```python
import notes
from harvester_api.app import create_app

app = create_app(plugins=[notes])
```

Run `uv run uvicorn dashboard:app` and open [the dashboard](http://127.0.0.1:8000/).
The Notes tile opens `/notes`. Calling `create_app()` keeps only the built-in routes and tiles.

Use distinct paths and slugs. Tiles of plugins appear after the built-in ones, in registration order.
Choose an icon from `harvester_api/src/harvester_api/templates/_glyphs.html`. If omitted,
the name uses the existing `tool.<slug>.name` translation key.

## Replacing a built-in page

A plugin's routes are matched before the built-in ones, so a plugin that serves a built-in path, such
as `/system`, replaces that page.

## Services on the System page

Each `Service` adds a row to `/system` after the built-in ones. `slug` is the service's name in
`docker-compose.yml`: a row that is down shows `docker compose logs <slug>`. `check` is either a URL
the app can reach on the compose network, where any 2xx answer means running, or an async function
that takes no arguments and raises `httpx.HTTPError`, `RuntimeError` or `TimeoutError` when the
service is down. Each check gets 5 seconds. If `name`, `does` or `down` is omitted, the row uses the
`system.<slug>.name`, `system.<slug>.does` and `system.<slug>.down` translation keys.
