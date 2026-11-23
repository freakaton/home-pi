#!/bin/sh
set -eu

CONFIG=/config/network.xml
BASE_URL=/jellyfin

if [ ! -f "${CONFIG}" ]; then
	printf '<?xml version="1.0" encoding="utf-8"?>\n<NetworkConfiguration>\n  <BaseUrl>%s</BaseUrl>\n</NetworkConfiguration>\n' \
		"${BASE_URL}" >"${CONFIG}"
	chown "${PUID:?}:${PGID:?}" "${CONFIG}"
elif ! grep -q "<BaseUrl>${BASE_URL}</BaseUrl>" "${CONFIG}"; then
	sed -i -e "s|<BaseUrl>[^<]*</BaseUrl>|<BaseUrl>${BASE_URL}</BaseUrl>|" \
		-e "s|<BaseUrl */>|<BaseUrl>${BASE_URL}</BaseUrl>|" "${CONFIG}"
fi

exec /init
