#!/usr/bin/env bash
set -u

ROOT="${DATA_DIR:-/data}/media-doctor"
WORKER="$(dirname "$0")/media-doctor-worker.sh"
POLL_SECONDS=5

heartbeat() {
	while true; do
		touch "${ROOT}/heartbeat"
		sleep "${POLL_SECONDS}"
	done
}

mkdir -p "${ROOT}" "${HOME}"
# A fix can run for an hour, so the heartbeat the system page reads runs beside the worker.
heartbeat &
"${WORKER}"
while true; do
	if [[ -e "${ROOT}/wake" ]]; then
		"${WORKER}"
	fi
	sleep "${POLL_SECONDS}"
done
