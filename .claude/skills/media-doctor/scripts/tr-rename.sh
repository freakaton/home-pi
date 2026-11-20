#!/usr/bin/env bash
set -euo pipefail

RPC="${TRANSMISSION_RPC:-http://127.0.0.1:9091/transmission/rpc}"

if [[ $# -ne 3 || ! "$1" =~ ^[0-9]+$ ]]; then
	echo "usage: tr-rename.sh TORRENT_ID PATH_INSIDE_TORRENT NEW_NAME" >&2
	exit 2
fi

session="$(curl -s -o /dev/null -D - "${RPC}" | tr -d '\r' | sed -n 's/^X-Transmission-Session-Id: //Ip')"
request="$(jq -nc --argjson id "$1" --arg path "$2" --arg name "$3" \
	'{method: "torrent-rename-path", arguments: {ids: [$id], path: $path, name: $name}}')"
result="$(curl -fsS -H "X-Transmission-Session-Id: ${session}" -d "${request}" "${RPC}" | jq -r '.result')"

echo "$2 -> $3: ${result}"
[[ "${result}" == "success" ]]
