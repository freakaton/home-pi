# home-pi

A small home media conveyor: search your torrent indexers, grab a release in one click, and have it
land in `Movies` or `TV_Shows`, checked and tidied up, ready to watch in Jellyfin.

**search → torrent list (size / seeds / quality) → grab → auto-route to `Movies` or `TV_Shows` → library doctor → Jellyfin**

Named after the Raspberry Pi it was born on. Developed privately since May 2026; public history
starts at this commit.

Only download content you have the right to.

> [!WARNING]
> There is no login. home-pi is built for a home network you trust: anyone who can open the page
> can search, start downloads and reach the Transmission and Prowlarr pages. Don't forward
> `HTTP_PORT` on your router or run it on a public server. To use it away from home, connect to
> your home network over a VPN such as [Tailscale](https://tailscale.com) or WireGuard.

## Stack

One `docker-compose.yml`:

- **caddy**: the single entry point, on `HTTP_PORT` (80 by default), with no login.
- **harvester-api**: FastAPI + Pydantic + Jinja/HTMX
- **prowlarr**: `lscr.io/linuxserver/prowlarr`, where you add your own indexers
- **flaresolverr**: `ghcr.io/flaresolverr/flaresolverr`, for Prowlarr indexers that sit behind a
  Cloudflare challenge (tag them `flaresolverr` in Prowlarr)
- **transmission**: `lscr.io/linuxserver/transmission`
- **jellyfin**: `lscr.io/linuxserver/jellyfin`
- **media-doctor**: checks and repairs library items; built from the same Dockerfile as
  harvester-api, with ffmpeg, mkvtoolnix, ffsubsync, 7-Zip and Claude Code

Search goes through the Prowlarr API and streams back over SSE, so a slow indexer can't block the
page. Grabs go to Transmission RPC with the download directory picked from the Movie / TV toggle.

Finished downloads are checked and, where safe, repaired by the library doctor in its own container;
`/library/health` shows the findings. Without a Claude account it runs plain scripts for the simple
fixes (default audio track, extras folder, a series filed under films). With `DOCTOR_AUTH` set to
`subscription` (a Claude plan token) or `api_key` (billed per token) it runs the `media-doctor` skill
as headless Claude Code and handles the rest. An item the doctor works on stops seeding first. See
`docs/media-doctor-automation.md`.

## Running it

Every setting lives in `.env`, grouped by service; `.env.example` lists them all with their defaults.
Out of the box the library is `./media/{Movies,TV_Shows}` and service state is `./data`; set
`MEDIA_ROOT` and `DATA_ROOT` to put them elsewhere, such as an external drive.

1. Install Docker and clone this repo.
2. `cp .env.example .env`, then set `TZ`, `JELLYFIN_ADMIN_PASSWORD`, `PUID`/`PGID` if your user is
   not 1000, and your languages (`AUDIO_LANGUAGES`, `SUBTITLE_LANGUAGES`, `LANGUAGE_MODE`,
   `METADATA_LANGUAGE`).
3. Create the folders as that user: `mkdir -p media/Movies media/TV_Shows data/data` (or the same
   under your `MEDIA_ROOT` and `DATA_ROOT`).
4. `docker compose up -d --build`. On first start the app connects Prowlarr, Transmission and
   Jellyfin itself: no keys to copy, and Jellyfin already has its Movies and TV Shows libraries.
5. Open Prowlarr at `http://<host>/prowlarr/` and add your indexers. Sign in to Jellyfin at
   `http://<host>/jellyfin/` with `JELLYFIN_ADMIN_USER` and `JELLYFIN_ADMIN_PASSWORD`.
6. Optional: `DOCTOR_AUTH` with its credential in `.env` for the library doctor's AI mode, then
   `docker compose up -d`.

The generated API keys live in `DATA_ROOT/data/keys`. Prowlarr skips its login for local addresses,
so anyone on your network can read its key from the Prowlarr page; that fits the trusted-LAN stance
above.

### Forcing public DNS

Containers resolve names through the host's DNS. If your ISP's resolver blocks or hijacks lookups
for your indexers, add a `docker-compose.override.yml` next to `docker-compose.yml`; Compose merges
it automatically:

```yaml
x-public-dns: &public-dns
  dns:
    - 1.1.1.1
    - 8.8.8.8

services:
  prowlarr: *public-dns
  flaresolverr: *public-dns
  transmission: *public-dns
  jellyfin: *public-dns
  harvester-api: *public-dns
```

Then `docker compose up -d`. Leave it out if your router serves local names or blocks outbound DNS.

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup,
checks and how PRs are merged, and [SECURITY.md](.github/SECURITY.md) to report a vulnerability privately.
