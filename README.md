# home-pi

A small home media conveyor: search your torrent indexers, grab a release in one click, and have it
land in `Movies` or `TV_Shows`, checked and tidied up, ready to watch in Jellyfin.

**search → torrent list (size / seeds / quality) → grab → auto-route to `Movies` or `TV_Shows` → library doctor → Jellyfin**

Named after the Raspberry Pi it was born on. Developed privately since May 2026; public history
starts at this commit.

Only download content you have the right to.

## Stack

One `docker-compose.yml`. The core always runs:

- **caddy**: the single entry point on port 80, no app-level auth. Keep it on your LAN.
- **harvester-api**: FastAPI + Pydantic + Jinja/HTMX
- **prowlarr**: `lscr.io/linuxserver/prowlarr`, where you add your own indexers
- **transmission**: `lscr.io/linuxserver/transmission`

The rest is opt-in. List what you want in `COMPOSE_PROFILES` in `.env`, e.g.
`COMPOSE_PROFILES=jellyfin,doctor`; the app hides what is off.

| Profile | Adds |
| --- | --- |
| `jellyfin` | **jellyfin** (`lscr.io/linuxserver/jellyfin`) and the library rescan button |
| `doctor` | the Library Doctor page; the worker itself is set up on the host, see below |
| `flaresolverr` | **flaresolverr** (`ghcr.io/flaresolverr/flaresolverr`), for Prowlarr indexers behind a Cloudflare challenge (tag them `flaresolverr` in Prowlarr) |

Search goes through the Prowlarr API and streams back over SSE, so a slow indexer can't block the
page. Grabs go to Transmission RPC with the download directory picked from the Movie / TV toggle.

Finished downloads are checked and, where safe, repaired by the `media-doctor` skill running as
headless Claude Code on the host; `/library/health` shows the findings. It is optional and needs a
Claude account. See `docs/media-doctor-automation.md`.

## Running it

Today the compose file expects the library at `/mnt/external_ssd/{Movies,TV_Shows}`, service state
in `/mnt/external_ssd/.media-harvester`, and uid/gid 1000. Configurable paths are next.

1. Install Docker and clone this repo to `/opt/media-harvester`.
2. `cp .env.example .env`, set `TZ` and pick the optional parts in `COMPOSE_PROFILES`.
3. `docker compose up -d --build`, then `./bootstrap.sh` to put Prowlarr under `/prowlarr`.
4. Open Prowlarr at `http://<host>/prowlarr/`, copy its API key into `.env` as `PROWLARR_API_KEY`,
   add your indexers, then `docker compose up -d`.
5. With `jellyfin` on: create a Jellyfin API key, set `JELLYFIN_API_KEY`, and add the two libraries. To
   rescan Jellyfin and queue the doctor after each download, point Transmission's
   `script-torrent-done-filename` at `/scripts/torrent-done.sh`.
6. With `doctor` on: `sudo deploy/install-media-doctor.sh` for the library doctor.

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup,
checks and how PRs are merged, and [SECURITY.md](SECURITY.md) to report a vulnerability privately.
