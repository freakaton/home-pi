# Changelog

All notable changes to this project will be documented in this file.
Please follow [the Keep a Changelog standard](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

### Added

- A docs site at <https://freakaton.github.io/home-pi/>, published from `docs/` on every push to `main`.
  It starts with a page on picking the hardware (Raspberry Pi, used mini PC, a laptop or a NAS, which
  drive, and keeping the computer awake) and one on ports: forwarding 51413 and reaching home-pi from
  outside through Tailscale or a VPN. `docs/media-doctor-automation.md` is now `docs/media-doctor.md`.
- `./setup.sh` sets home-pi up in the terminal: it checks Docker, asks where the library goes, your
  languages, a Jellyfin name and password and whether the media doctor uses AI, writes `.env`, creates
  the folders, starts the stack and prints the addresses to open. Run it again to change anything; its
  log is in `DATA_ROOT/setup.log`. On macOS it picks port 8080, since Docker Desktop serves ports below
  1024 only to the Mac itself, and it warns when other devices can't open the page.
- The search page says when Prowlarr has no indexers switched on and links to Prowlarr to add one,
  instead of finishing an empty search without a word.
- Applications can register optional FastAPI routers and dashboard tiles with `create_app(plugins=[...])`.
- The stack connects itself on first start: Prowlarr gets a generated API key and opens under `/prowlarr`
  without a login dialog, Transmission runs `torrent-done.sh` after each download, and Jellyfin finishes
  its first-run wizard, gets Movies and TV Shows libraries, serves under `/jellyfin` and hands the app an
  API key. The keys live in `DATA_ROOT/data/keys`. Every start re-checks this and changes nothing already set.
- `JELLYFIN_ADMIN_USER` and `JELLYFIN_ADMIN_PASSWORD` in `.env` name the Jellyfin admin the first start
  creates (default `admin` / `change-me`).

### Changed

- The media doctor goes by Transmission's progress to tell a download still running. A finished
  torrent with skipped files no longer stays "still downloading" forever because of the `.part` files
  it left; the doctor deletes them while it fixes the item.
- The library is mounted into Transmission, Jellyfin and the media doctor without `rshared`/`rslave`, so the
  stack starts on Docker Desktop for macOS. A drive reconnected while the stack runs shows up after
  `docker compose up -d` or a reboot.
- Every Docker image is pinned to an exact version and digest, so `docker compose pull` gives the same stack
  until a Dependabot update is merged.
- Containers now use the host's DNS; forcing public resolvers is opt-in via `docker-compose.override.yml` (see README).
- Every setting now lives in `.env`, grouped by the service that uses it; see `.env.example`. A
  fresh clone keeps the library in `./media` and service state in `./data`.
- Transmission and Jellyfin see the library at `/media`, whatever `MEDIA_ROOT` is on the host.
- The media doctor reads its settings (`MEDIA_DOCTOR_MODEL`, `MEDIA_DOCTOR_FIX_TIMEOUT`, …) and its
  `CLAUDE_CODE_OAUTH_TOKEN` from `.env`; `/etc/media-doctor/env` is no longer used.
- The media doctor works without AI. With `DOCTOR_AUTH=off` it fixes the default audio track,
  misnamed extras folders and series filed under `Movies` with plain scripts, and leaves the rest
  marked "needs AI" on the health page. With a credential it runs the AI doctor as before.
- The media doctor no longer keeps torrents seeding: renames and moves are plain `mv`, and before each
  fix the item's finished torrent is removed from Transmission, files kept.
- The media doctor never asks. It names an item Jellyfin could not identify itself and shows how sure
  it is; fixes every subtitle sync problem, a different cut included; and lists what the owner should
  know as warnings. An unusual video codec is shown as a warning and never re-encoded.
- `DOCTOR_AUTH=off|subscription|api_key` in `.env` picks how the AI doctor signs in: a Claude plan
  token (`CLAUDE_CODE_OAUTH_TOKEN`) or an API key (`ANTHROPIC_API_KEY`, billed per token). The worker
  uses only that credential and fails fix jobs with the reason when it is missing.
- A failed doctor run shows the real error instead of a fixed phrase, and a fix stops after 30
  minutes by default (`MEDIA_DOCTOR_FIX_TIMEOUT`, was 6 hours).
- The media doctor follows the languages in `.env` instead of Russian: `AUDIO_LANGUAGES` and
  `SUBTITLE_LANGUAGES` (ISO 639-2, most preferred first, default `eng`) and `LANGUAGE_MODE`
  (`original`, the default, or `dub`). The `no-russian` finding is now `no-preferred-language`, and
  `default-audio` is checked in `dub` mode only.
- Jellyfin fetches metadata in `METADATA_LANGUAGE` and `METADATA_COUNTRY` (default `en`, `US`);
  the app sets them on the server and every library before each rescan.
- Every language the app and the doctor know is in one file, `domain/languages.json`: its codes and
  its name in each UI language. The app refuses to start with a language code that is not there.
- `UI_LANGUAGE` picks the page's language from `web/i18n/locales`; only `en` exists so far.
- The media doctor runs in its own container, `media-doctor`, built from the app's Dockerfile with
  ffmpeg, mkvtoolnix, ffsubsync, 7-Zip and Claude Code, so it works on any Docker host with no host
  setup. `deploy/install-media-doctor.sh` and the systemd units are gone. The container runs as the
  library owner with a read-only root filesystem, no capabilities and no docker socket.
- The media doctor converts disc images (ISO) by unpacking them with 7-Zip.

### Removed

- The nightly library check and `MEDIA_DOCTOR_AUDIT_AT`. The doctor runs on its own only after a
  download; a full check runs from "Check the library now".
- `bootstrap.sh`, and `PROWLARR_API_KEY` and `JELLYFIN_API_KEY` in `.env`: nothing needs copying any more.
- Transmission's separate incomplete folder is turned off; downloads go straight to `Movies` or `TV_Shows`.

### Migration

An install that used the old fixed paths keeps them with these lines in `.env`:

```dotenv
MEDIA_ROOT=/mnt/external_ssd
DATA_ROOT=/mnt/external_ssd/.media-harvester
PUID=1000
PGID=1000
```

Then point existing torrents at their new path, with the stack up:

```shell
docker exec transmission sh -c '
for id in $(transmission-remote -l | awk "NR>1 && \$1+0 {print \$1+0}"); do
  dir=$(transmission-remote -t "$id" -i | sed -n "s/^  Location: //p")
  case "$dir" in /mnt/external_ssd*) transmission-remote -t "$id" --find "/media${dir#/mnt/external_ssd}" ;; esac
done'
```

If the media doctor was installed on the host, move `CLAUDE_CODE_OAUTH_TOKEN` from
`/etc/media-doctor/env` into `.env` and add `DOCTOR_AUTH=subscription` (without it the doctor runs
only its basic scripts). Then turn off and delete its units and user, and start the
container:

```shell
sudo systemctl disable --now media-doctor.path media-doctor-audit.timer
sudo systemctl stop media-doctor.service
sudo rm /etc/systemd/system/media-doctor*.{path,service,timer}
sudo systemctl daemon-reload
sudo userdel mediadoctor
sudo rm -rf /var/lib/media-doctor /opt/media-doctor /etc/media-doctor
docker compose up -d --build
```

The doctor no longer assumes Russian. To keep the old behaviour, add to `.env` and run
`docker compose up -d`:

```dotenv
AUDIO_LANGUAGES=rus,eng
SUBTITLE_LANGUAGES=rus,eng
LANGUAGE_MODE=dub
METADATA_LANGUAGE=ru
METADATA_COUNTRY=RU
```

For an existing Jellyfin, set `JELLYFIN_ADMIN_USER` and `JELLYFIN_ADMIN_PASSWORD` to its admin
account so the app can make its own key, then drop `PROWLARR_API_KEY` and `JELLYFIN_API_KEY` from
`.env` and run `docker compose up -d`. Prowlarr switches to the generated key.
