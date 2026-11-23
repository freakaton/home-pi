#!/usr/bin/env bash
set -u

ROOT="${DATA_DIR:-/data}/media-doctor"
WORKER="$(dirname "$0")/media-doctor-worker.sh"
POLL_SECONDS=5

mkdir -p "${ROOT}" "${HOME}"
"${WORKER}"
while true; do
	if [[ -e "${ROOT}/wake" ]]; then
		"${WORKER}"
	fi
	sleep "${POLL_SECONDS}"
done
