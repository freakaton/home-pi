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
- The media doctor reads its settings (`MEDIA_DOCTOR_MODEL`, `MEDIA_DOCTOR_FIX_TIMEOUT`, …) from
  `.env`; `/etc/media-doctor/env` only needs `CLAUDE_CODE_OAUTH_TOKEN`.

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
the paths, and drop everything but `CLAUDE_CODE_OAUTH_TOKEN` from `/etc/media-doctor/env`.
