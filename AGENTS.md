# home-pi: contributor notes

## Layout

- `pyproject.toml`, `uv.lock`: the one Python project for the repo, with all tool settings.
- `harvester_api/`: the web app (FastAPI, Jinja/HTMX). Its Dockerfile also builds the media-doctor
  image (`target: doctor`). Code is split into layers that only import
  downwards: `domain` at the bottom, `integrations` and `web` beside each other above it, `features`
  on top. `tests/test_layering.py` enforces it.
- `harvester_api/src/harvester_api/features/<name>/`: one folder per feature (`search`, `library`,
  `home`), each with its own router.
- `.claude/skills/media-doctor/`: the skill that checks and repairs library items, plus
  `scripts/audit.py`, its read-only checker.
- `setup.sh`: the terminal wizard that writes `.env` and starts the stack. It must run on bash 3.2
  (macOS); `harvester_api/tests/test_setup_script.py` drives it with a fake `docker`.
- `docs/plugins.md`: how to add routes and dashboard tiles with `create_app(plugins=[...])`.
- `e2e/`: the end-to-end test. It copies the checkout to a temporary folder, runs `setup.sh` there
  with the compose file `e2e/docker-compose.yml` added (a made-up indexer with one public-domain
  film, web-seeded so it downloads with no peers), then drives search → grab → Jellyfin in Playwright
  and writes the docs screenshots to `docs/images/`.
- `scripts/`: the Transmission download hook and the media-doctor worker, its watch loop and queue.
- `docs/`, `zensical.toml`: the docs site, built with Zensical and published to GitHub Pages on every
  push to `main`. Pages are written for people who have never used a terminal. Preview with
  `uv run --group docs zensical serve`.

## Checks

CI runs them as stages: linters → pyright → tests → coverage (100%), with the end-to-end test beside
them, all summed up by the `CI passed` check. `main` requires every stage and `CI passed`. The linters run
through pre-commit over the whole repo: ruff, shellcheck, yamllint, actionlint and file
hygiene. Before opening a PR, from the repo root:

```shell
uvx pre-commit run --all-files
uv run pyright
uv run coverage run -m pytest && uv run coverage report
```

`docker compose config -q` and `uv run --group docs zensical build --strict` must pass (CI runs both with
the linters), and `docker compose build` must succeed.

When a change touches setup, search, grabbing or a page in the screenshots, run the end-to-end test and
commit the screenshots it rewrites. It needs Docker, port 8080 free and no home-pi containers running:

```shell
uv run playwright install chromium   # once
uv run pytest e2e
```

## Conventions

- Type-hint every function's inputs and output.
- No docstrings, and comments only where the code would otherwise surprise a reader.
- Pass Pydantic models or dataclasses around, not plain dicts.
- UI strings live in `web/i18n/locales/<lang>.py`, one file per UI language. `UI_LANGUAGE` is the
  default; the footer's language link stores a visitor's choice in the `lang` cookie. Routes build
  their context with `base_context(request)`;
  templates call `t("key")`, and a key missing from a locale falls back to `en.py`. A new locale is
  a file there, an entry in `LOCALES`, `Lang` and `SUPPORTED_LANGS`, and its language's name in each
  UI language in `languages.json`; `setup.sh` offers every file there.
- Languages (codes and names) live in one file, `domain/languages.json`, read by the app and by the
  doctor's `audit.py`, in the order a picker should list them: English, Russian, then the most
  widely used. Language names in a UI language go in its `names`, not in the locale files.
- Add a behaviour test for logic that could regress. Don't test framework boilerplate.
- Never name, rank or recommend specific trackers in code, tests, docs or screenshots. Tests use
  made-up indexer names; demos use public-domain films.
