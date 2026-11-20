#!/usr/bin/env bash
set -euo pipefail

REPO=/opt/media-harvester
WORKER=mediadoctor
WORKER_HOME=/var/lib/media-doctor
LIBRARY_OWNER="$(id -nu 1000)"
LIBRARY_GROUP="$(id -ng 1000)"
ENV_FILE=/etc/media-doctor/env
VENV=/opt/media-doctor/venv
DATA=/mnt/external_ssd/.media-harvester/data/media-doctor
SCRATCH=/mnt/external_ssd/.media-doctor

if [[ ${EUID} -ne 0 ]]; then
	echo "run with sudo" >&2
	exit 1
fi

stack_key() {
	{ grep "^$1=" "${REPO}/.env" || true; } | cut -d= -f2-
}

if ! id "${WORKER}" >/dev/null 2>&1; then
	useradd --system --user-group --groups "${LIBRARY_GROUP}" \
		--home-dir "${WORKER_HOME}" --create-home --shell /usr/sbin/nologin "${WORKER}"
fi

install -d -o "${LIBRARY_OWNER}" -g "${LIBRARY_GROUP}" -m 2775 \
	"${DATA}" "${DATA}/running" "${SCRATCH}" "${SCRATCH}/work"

if [[ ! -e "${ENV_FILE}" ]]; then
	install -d -m 755 "$(dirname "${ENV_FILE}")"
	install -m 600 /dev/null "${ENV_FILE}"
	jellyfin_key="$(stack_key JELLYFIN_API_KEY)"
	tmdb_key="$(stack_key TMDB_API_KEY)"
	cat >"${ENV_FILE}" <<-ENV
		CLAUDE_CODE_OAUTH_TOKEN=
		JELLYFIN_API_KEY=${jellyfin_key}
		TMDB_API_KEY=${tmdb_key}
		MEDIA_DOCTOR_MODEL=sonnet
	ENV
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
	sed "s/@LIBRARY_GROUP@/${LIBRARY_GROUP}/" "${unit}" >"/etc/systemd/system/$(basename "${unit}")"
	chmod 644 "/etc/systemd/system/$(basename "${unit}")"
done
systemctl daemon-reload
systemctl enable --now media-doctor.path media-doctor-audit.timer

claude_version="$(sudo -u "${WORKER}" -H "${WORKER_HOME}/.local/bin/claude" --version)" || true
echo "media doctor installed. claude: ${claude_version}"
if ! grep -q '^CLAUDE_CODE_OAUTH_TOKEN=.' "${ENV_FILE}"; then
	echo "fixes stay off until ${ENV_FILE} has CLAUDE_CODE_OAUTH_TOKEN (from: claude setup-token)"
fi
