#!/bin/sh
set -eu

KEY=/keys/prowlarr-api-key

chown "${PUID:?}:${PGID:?}" /keys
if [ ! -s "${KEY}" ]; then
	(umask 027 && od -An -N16 -tx1 /dev/urandom | tr -d ' \n' >"${KEY}")
	chown "${PUID:?}:${PGID:?}" "${KEY}"
fi

PROWLARR__AUTH__APIKEY="$(cat "${KEY}")"
export PROWLARR__AUTH__APIKEY
exec /init
