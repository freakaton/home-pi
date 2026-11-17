#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PROWLARR_CONFIG="/mnt/external_ssd/.media-harvester/config/prowlarr/config.xml"
DESIRED_URLBASE="/prowlarr"

if [[ ! -f "${PROWLARR_CONFIG}" ]]; then
    echo "${PROWLARR_CONFIG} not found. Start the stack once so prowlarr generates it, then re-run." >&2
    exit 1
fi

current="$(grep -oE '<UrlBase>[^<]*</UrlBase>' "${PROWLARR_CONFIG}" || true)"

if [[ "${current}" == "<UrlBase>${DESIRED_URLBASE}</UrlBase>" ]]; then
    echo "prowlarr UrlBase already set to ${DESIRED_URLBASE} — nothing to do."
    exit 0
fi

running="$(docker inspect -f '{{.State.Running}}' prowlarr 2>/dev/null || echo false)"

if [[ "${running}" == "true" ]]; then
    echo "stopping prowlarr to safely edit config.xml..."
    docker compose stop prowlarr
fi

sed -i "s|<UrlBase>[^<]*</UrlBase>|<UrlBase>${DESIRED_URLBASE}</UrlBase>|" "${PROWLARR_CONFIG}"
echo "set prowlarr UrlBase to ${DESIRED_URLBASE}"

if [[ "${running}" == "true" ]]; then
    docker compose start prowlarr
fi
