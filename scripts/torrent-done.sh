#!/bin/sh
set -eu

ENDPOINT="${HARVESTER_RESCAN_URL:-http://harvester-api:8000/library/rescan}"
DOCTOR_ENDPOINT="${HARVESTER_DOCTOR_URL:-http://harvester-api:8000/library/doctor}"
NAME="${TR_TORRENT_NAME:-unknown}"
DIR="${TR_TORRENT_DIR:-}"

if curl -fsS -m 30 -X POST "${ENDPOINT}" >/dev/null 2>&1; then
	echo "torrent-done: requested jellyfin rescan after '${NAME}'"
else
	echo "torrent-done: rescan request failed after '${NAME}'" >&2
fi

if curl -fsS -m 30 -X POST -d source=download --data-urlencode "path=${DIR%/}/${NAME}" \
	"${DOCTOR_ENDPOINT}" >/dev/null 2>&1; then
	echo "torrent-done: queued media doctor for '${NAME}'"
else
	echo "torrent-done: media doctor did not take '${NAME}'" >&2
fi
