#!/usr/bin/env bash
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORKER=mediadoctor
WORKER_HOME=/var/lib/media-doctor
ENV_FILE=/etc/media-doctor/env
VENV=/opt/media-doctor/venv

if [[ ${EUID} -ne 0 ]]; then
	echo "run with sudo" >&2
	exit 1
fi

stack_value() {
	local file value=""
	for file in "${REPO}/.env" "${REPO}/.env.example"; do
		value="$({ grep "^$1=" "${file}" 2>/dev/null || true; } | tail -n 1 | cut -d= -f2-)"
		[[ -z "${value}" ]] || break
	done
	echo "${value}"
}

stack_path() {
	local value
	value="$(stack_value "$1")"
	(cd "${REPO}" && realpath -m "${value}")
}

MEDIA_ROOT="$(stack_path MEDIA_ROOT)"
DATA_ROOT="$(stack_path DATA_ROOT)"
HTTP_PORT="$(stack_value HTTP_PORT)"
AUDIT_AT="$(stack_value MEDIA_DOCTOR_AUDIT_AT)"
PUID="$(stack_value PUID)"
PGID="$(stack_value PGID)"
LIBRARY_OWNER="$(id -nu "${PUID}")"
LIBRARY_GROUP="$(getent group "${PGID}" | cut -d: -f1)"
DATA="${DATA_ROOT}/data/media-doctor"
SCRATCH="${MEDIA_ROOT}/.media-doctor"

if [[ -z "${LIBRARY_GROUP}" ]]; then
	echo "PGID ${PGID} is not a group on this machine" >&2
	exit 1
fi

for path in "${REPO}" "${MEDIA_ROOT}" "${DATA_ROOT}"; do
	if [[ "${path}/" == /home/* || "${path}/" == /root/* ]]; then
		echo "${path} is under /home or /root, which the worker's sandbox hides. Move it elsewhere." >&2
		exit 1
	fi
done

if ! id "${WORKER}" >/dev/null 2>&1; then
	useradd --system --user-group --groups "${LIBRARY_GROUP}" \
		--home-dir "${WORKER_HOME}" --create-home --shell /usr/sbin/nologin "${WORKER}"
fi

install -d -o "${LIBRARY_OWNER}" -g "${LIBRARY_GROUP}" -m 2775 \
	"${DATA}" "${DATA}/running" "${SCRATCH}" "${SCRATCH}/work"

if [[ ! -e "${ENV_FILE}" ]]; then
	install -d -m 755 "$(dirname "${ENV_FILE}")"
	install -m 600 /dev/null "${ENV_FILE}"
	echo "CLAUDE_CODE_OAUTH_TOKEN=" >"${ENV_FILE}"
fi

if [[ -e "${DATA}/doctor.db" ]]; then
	chmod 664 "${DATA}/doctor.db"
fi

if ! command -v transmission-remote >/dev/null; then
	apt-get install -y --no-install-recommends transmission-cli
fi

if ! command -v sqlite3 >/dev/null; then
	apt-get install -y --no-install-recommends sqlite3
fi

if [[ ! -x "${VENV}/bin/ffs" ]]; then
	python3 -m venv "${VENV}"
	"${VENV}/bin/pip" install --quiet ffsubsync
fi

if [[ ! -x "${WORKER_HOME}/.local/bin/claude" ]]; then
	sudo -u "${WORKER}" -H bash -c 'curl -fsSL https://claude.ai/install.sh | bash'
fi

for unit in "${REPO}"/deploy/systemd/media-doctor*.{path,service,timer}; do
	sed -e "s|@REPO@|${REPO}|g" \
		-e "s|@MEDIA_ROOT@|${MEDIA_ROOT}|g" \
		-e "s|@DATA_ROOT@|${DATA_ROOT}|g" \
		-e "s|@LIBRARY_GROUP@|${LIBRARY_GROUP}|g" \
		-e "s|@HTTP_PORT@|${HTTP_PORT}|g" \
		-e "s|@AUDIT_AT@|${AUDIT_AT}|g" \
		"${unit}" >"/etc/systemd/system/$(basename "${unit}")"
	chmod 644 "/etc/systemd/system/$(basename "${unit}")"
done
systemctl daemon-reload
systemctl enable media-doctor.path media-doctor-audit.timer
systemctl restart media-doctor.path media-doctor-audit.timer

claude_version="$(sudo -u "${WORKER}" -H "${WORKER_HOME}/.local/bin/claude" --version)" || true
echo "media doctor installed. claude: ${claude_version}"
if ! grep -q '^CLAUDE_CODE_OAUTH_TOKEN=.' "${ENV_FILE}"; then
	echo "fixes stay off until ${ENV_FILE} has CLAUDE_CODE_OAUTH_TOKEN (from: claude setup-token)"
fi
