# home-pi

A small home media conveyor: search your torrent indexers, grab a release in one click, and have it
land in `Movies` or `TV_Shows`, checked and tidied up, ready to watch in Jellyfin.

**search → torrent list (size / seeds / quality) → grab → auto-route to `Movies` or `TV_Shows` → library doctor → Jellyfin**

Named after the Raspberry Pi it was born on. Developed privately since May 2026; public history
starts at this commit.

Only download content you have the right to.

**Docs: [freakaton.github.io/home-pi](https://freakaton.github.io/home-pi/)**: which computer to use,
how to install it, ports and watching away from home.

![Search results in home-pi: three releases of Night of the Living Dead with size, seeders and quality](docs/images/search.png)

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
`docs/media-doctor.md`.

`/system` shows whether each service answers, refreshed every few seconds. The app pings Prowlarr,
FlareSolverr, Transmission and Jellyfin over the compose network and reads the heartbeat file the
media doctor touches in the data folder, so it needs no Docker socket.

## Running it

1. Install Docker: [Docker Desktop](https://docs.docker.com/desktop/) on macOS or Windows (on
   Windows, run home-pi inside WSL), or [Docker Engine](https://docs.docker.com/engine/install/) on
   Linux and Raspberry Pi OS.
2. Download home-pi: `git clone https://github.com/freakaton/home-pi.git`, or download the ZIP from
   GitHub and unpack it.
3. In that folder, run `./setup.sh` (or `bash setup.sh`).

The script asks where to keep the library, which languages you watch in, a name and password for
Jellyfin and Infuse, and whether the media doctor should use AI; Enter keeps the suggested answer.
Then it saves `.env`, creates the folders, starts everything and prints the addresses to open on a
phone, laptop or TV. The first build takes 10–20 minutes on a Raspberry Pi. On first start the app
connects Prowlarr, Transmission and Jellyfin itself: no keys to copy, and Jellyfin already has its
Movies and TV Shows libraries. Add your indexers in Prowlarr at `http://<host>/prowlarr/`.

Run `./setup.sh` again to change any of it. Every setting lives in `.env`, and `.env.example` lists
them all with their defaults; after editing `.env` by hand, run `docker compose up -d`. If something
goes wrong, `DATA_ROOT/setup.log` (`./data/setup.log` by default) has the details for a bug report.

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

## Issues

Bug reports and ideas are welcome as issues. Report a vulnerability privately, as described in
[SECURITY.md](.github/SECURITY.md).
