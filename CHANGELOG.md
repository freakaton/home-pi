# Changelog

All notable changes to this project will be documented in this file.
Please follow [the Keep a Changelog standard](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

### Changed

- Every Docker image is pinned to an exact version and digest, so `docker compose pull` gives the same stack
  until a Dependabot update is merged.
- Containers now use the host's DNS; forcing public resolvers is opt-in via `docker-compose.override.yml` (see README).
- Every setting now lives in `.env`, grouped by the service that uses it; see `.env.example`. A
  fresh clone keeps the library in `./media` and service state in `./data`.
- Transmission and Jellyfin see the library at `/media`, whatever `MEDIA_ROOT` is on the host.
- The media doctor reads its settings (`MEDIA_DOCTOR_MODEL`, `MEDIA_DOCTOR_FIX_TIMEOUT`, …) and its
  `CLAUDE_CODE_OAUTH_TOKEN` from `.env`; `/etc/media-doctor/env` is no longer used.
- The media doctor works without AI. With no `CLAUDE_CODE_OAUTH_TOKEN` it fixes the default audio
  track, misnamed extras folders and series filed under `Movies` with plain scripts, and leaves the
  rest marked "needs AI" on the health page. With the token it runs the AI doctor as before.
- The media doctor no longer keeps torrents seeding: renames and moves are plain `mv`, and before each
  fix the item's finished torrent is removed from Transmission, files kept.
- The media doctor never asks. It names an item Jellyfin could not identify itself and shows how sure
  it is; fixes every subtitle sync problem, a different cut included; and lists what the owner should
  know as warnings. An unusual video codec is shown as a warning and never re-encoded.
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

If the media doctor is installed, re-run `sudo deploy/install-media-doctor.sh` so its units pick up
the paths. Move `CLAUDE_CODE_OAUTH_TOKEN` from `/etc/media-doctor/env` into `.env` and run
`docker compose up -d`. Delete `/etc/media-doctor/env` only after the install script has run: the
old unit refuses to start without it.

The doctor no longer assumes Russian. To keep the old behaviour, add to `.env` and run
`docker compose up -d`:

```dotenv
AUDIO_LANGUAGES=rus,eng
SUBTITLE_LANGUAGES=rus,eng
LANGUAGE_MODE=dub
METADATA_LANGUAGE=ru
METADATA_COUNTRY=RU
```
