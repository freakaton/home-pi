# Contributing to home-pi

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Reporting a bug or asking for a feature

Open an issue with the **Bug report** or **Feature request** form. Search the existing issues
first; a thumbs-up on one that already exists helps more than a duplicate.

Security problems are the exception: report them privately, as described in
[SECURITY.md](.github/SECURITY.md).

Never name or link specific trackers or indexers in issues, pull requests, code, tests, docs or
screenshots. Say "an indexer" or "a private tracker" instead.

## Before you write code

For anything bigger than a small fix, comment on the issue (or open one) and say how you plan to do
it. It saves you from building something that won't be merged.

## Setting up

You need [uv](https://docs.astral.sh/uv/) and Docker with the Compose plugin.

```shell
git clone https://github.com/freakaton/home-pi.git
cd home-pi
uv sync
```

The layout and code conventions are in [AGENTS.md](AGENTS.md). Read it before your first change.

## Registering a dashboard plugin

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

## Checks

CI runs four stages on every pull request: linters, pyright, tests, and coverage (100%).
A pull request can merge only when every stage and the `CI passed` check, which sums them up, are green.
Run the same checks locally before you push. From the repo root:

```shell
uvx pre-commit run --all-files
```

This runs ruff (lint and format) on all Python, shellcheck on shell scripts,
checks that `uv.lock` matches `pyproject.toml`, and checks YAML, GitHub workflows, whitespace and
accidentally committed keys. Most problems are fixed in place; run
it again to confirm. `uvx pre-commit install` makes it run on every commit.

Then:

```shell
uv run pyright
uv run coverage run -m pytest && uv run coverage report
```

If you changed `docker-compose.yml` or a `Dockerfile`, also run:

```shell
docker compose config -q
docker compose build
```

Add a test for behaviour that could break later. Tests use made-up indexer names and public-domain
films.

## Pull requests

- **Title:** plain English describing the change for a user, for example "Show the file size in
  search results". No `feat:` / `fix:` prefixes. The title becomes the commit message.
- **Description:** fill in the template: what changed in behaviour, a before/after example, anything
  notable, and how you tested it. Add `Closes #<issue>` so the PR links to its issue.
- **Changelog:** add a line under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) for every change
  a user would notice, in the right section (`Added`, `Changed`, `Fixed`, `Removed`). Internal
  changes such as refactoring, tests or CI need no line.
- **One topic per PR.** Small PRs get reviewed sooner.

Nobody pushes to `main` directly, the maintainer included: every change lands through a pull
request. Only the maintainer (@freakaton) can approve pull requests; [CODEOWNERS](.github/CODEOWNERS)
makes their review required, and approvals from anyone else don't count.

Pull requests are squash-merged, so the branch history doesn't matter: commit however you like.

Issues stay open after their PR merges and are closed when the change ships in a release.

## Code of conduct

Everyone taking part is expected to follow the [Code of Conduct](.github/CODE_OF_CONDUCT.md).
