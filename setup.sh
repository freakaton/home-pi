#!/usr/bin/env bash
# Sets up home-pi and starts it. Run it again at any time to change a setting.
# Runs on bash 3.2 (macOS) as well as bash 5: no associative arrays, no ${var,,}, no mapfile.

HOME_PI_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${HOME_PI_DIR}/.env"
EXAMPLE_FILE="${HOME_PI_DIR}/.env.example"
LANGUAGES_JSON="${HOME_PI_DIR}/harvester_api/src/harvester_api/domain/languages.json"
LOCALES_DIR="${HOME_PI_DIR}/harvester_api/src/harvester_api/web/i18n/locales"
ISSUES_URL="https://github.com/freakaton/home-pi/issues"
API_IMAGE="media-harvester-harvester-api"
KB_PER_GB=1048576
LOW_SPACE_GB=20
LOG="/dev/null"
SAVED=0
BUILD_PID=""
UNKNOWN_ADDRESS="<this computer's address>"

log() {
	local now
	now="$(date '+%Y-%m-%d %H:%M:%S')"
	printf '%s %s\n' "${now}" "$*" >>"${LOG}"
}

say() {
	printf '%s\n' "$*"
	log "$*"
}

fail() {
	say "$*"
	exit 1
}

trim() {
	local text="$1"
	text="${text#"${text%%[![:space:]]*}"}"
	printf '%s\n' "${text%"${text##*[![:space:]]}"}"
}

ask() {
	local question="$1" default="${2:-}"
	if [[ -n "${default}" ]]; then
		printf '%s [%s]: ' "${question}" "${default}"
	else
		printf '%s: ' "${question}"
	fi
	if ! IFS= read -r REPLY; then
		printf '\n'
		fail "No answer, so nothing was changed."
	fi
	REPLY="$(trim "${REPLY}")"
	if [[ -z "${REPLY}" ]]; then
		REPLY="${default}"
	fi
}

ask_secret() {
	printf '%s: ' "$1"
	if ! IFS= read -r -s REPLY; then
		printf '\n'
		fail "No answer, so nothing was changed."
	fi
	printf '\n'
}

ask_yes_no() {
	local question="$1" default="$2" hint="y/N"
	if [[ "${default}" == "y" ]]; then
		hint="Y/n"
	fi
	while true; do
		ask "${question} (${hint})"
		case "$(printf '%s' "${REPLY:-${default}}" | tr '[:upper:]' '[:lower:]')" in
		y | yes) return 0 ;;
		n | no) return 1 ;;
		*) say "Type y or n." ;;
		esac
	done
}

choose() {
	local question="$1" default="$2" option number=0
	shift 2
	say "${question}"
	for option in "$@"; do
		number=$((number + 1))
		say "  ${number}) ${option}"
	done
	while true; do
		ask "Type a number" "${default}"
		if [[ "${REPLY}" =~ ^[1-9][0-9]*$ ]] && ((REPLY <= $#)); then
			return
		fi
		say "Type a number from 1 to $#."
	done
}


env_has() {
	grep -q "^$2=" "$1" 2>/dev/null
}

env_decode() {
	local raw="$1"
	case "${raw}" in
	\"*\")
		raw="${raw#\"}"
		printf '%s\n' "${raw%\"}" | sed -e 's/\\\(.\)/\1/g'
		;;
	\'*\')
		raw="${raw#\'}"
		printf '%s\n' "${raw%\'}"
		;;
	*)
		raw="${raw%%[[:space:]]#*}"
		trim "${raw}"
		;;
	esac
}

env_get() {
	local line
	line="$(grep "^$2=" "$1" 2>/dev/null | tail -n 1)"
	env_decode "${line#*=}"
}

env_encode() {
	local value="$1" plain='^[A-Za-z0-9_./:,@+%-]+( [A-Za-z0-9_./:,@+%-]+)*$'
	if [[ -z "${value}" || "${value}" =~ ${plain} ]]; then
		printf '%s\n' "${value}"
		return
	fi
	value="$(printf '%s\n' "${value}" | sed -e 's/[\\"$]/\\&/g')"
	printf '"%s"\n' "${value}"
}

# Rewrites the file in place, so its inode and permissions stay as they are.
env_set() {
	local file="$1" key="$2" line entry out="" found=0
	entry="$(env_encode "$3")"
	entry="${key}=${entry}"
	while IFS= read -r line || [[ -n "${line}" ]]; do
		if [[ "${line}" == "${key}="* ]]; then
			line="${entry}"
			found=1
		fi
		out+="${line}"$'\n'
	done <"${file}"
	if ((!found)); then
		out+="${entry}"$'\n'
	fi
	printf '%s' "${out}" >"${file}" 2>/dev/null
}


platform() {
	local kernel
	kernel="$(uname -s)"
	case "${kernel}" in
	Darwin) echo mac ;;
	Linux)
		if grep -qi microsoft /proc/version 2>/dev/null; then
			echo wsl
		else
			echo linux
		fi
		;;
	*) echo other ;;
	esac
}

detect_timezone() {
	local zone="" link
	if command -v timedatectl >/dev/null 2>&1; then
		zone="$(timedatectl show -p Timezone --value 2>/dev/null || true)"
	fi
	if [[ -z "${zone}" && -L /etc/localtime ]]; then
		link="$(readlink /etc/localtime)"
		if [[ "${link}" == *zoneinfo/* ]]; then
			zone="${link#*zoneinfo/}"
		fi
	fi
	if [[ -z "${zone}" && -r /etc/timezone ]]; then
		zone="$(head -n 1 /etc/timezone)"
	fi
	echo "${zone:-Etc/UTC}"
}

port_in_use() {
	(exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
}

# Docker Desktop on macOS serves ports below 1024 only to this computer, not to the rest of the network.
free_web_port() {
	local port ports="80 8080 8081 8888" os
	os="$(platform)"
	if [[ "${os}" == mac ]]; then
		ports="8080 8081 8888"
	fi
	for port in ${ports}; do
		if ! port_in_use "${port}"; then
			echo "${port}"
			return
		fi
	done
	echo 8080
}

detect_lan_ip() {
	local os="$1" address="" interface
	if [[ "${os}" == mac ]]; then
		interface="$(route -n get default 2>/dev/null | awk '/interface:/ { print $2 }' || true)"
		if [[ -n "${interface}" ]]; then
			address="$(ipconfig getifaddr "${interface}" 2>/dev/null || true)"
		fi
	fi
	if [[ "${os}" == wsl ]] && command -v powershell.exe >/dev/null 2>&1; then
		address="$(powershell.exe -NoProfile -Command \
			"(Get-NetIPConfiguration | Where-Object { \$_.IPv4DefaultGateway }).IPv4Address.IPAddress" \
			2>/dev/null | head -n 1 | tr -d '\r' || true)"
	fi
	if [[ -z "${address}" ]] && command -v ip >/dev/null 2>&1; then
		address="$(ip -4 route get 1.1.1.1 2>/dev/null |
			awk '{ for (i = 1; i < NF; i++) if ($i == "src") { print $(i + 1); exit } }' || true)"
	fi
	echo "${address:-${UNKNOWN_ADDRESS}}"
}

# A locale such as ru_RU, from the environment or, on macOS, the system settings.
detect_locale() {
	local locale="${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" shape='^[a-z]{2}_[A-Z]{2}$' kernel
	kernel="$(uname -s)"
	if [[ "${kernel}" == Darwin ]]; then
		locale="$(defaults read -g AppleLocale 2>/dev/null || echo "${locale}")"
	fi
	locale="${locale%%.*}"
	locale="${locale%%@*}"
	if [[ "${locale}" =~ ${shape} ]]; then
		echo "${locale}"
	fi
}

existing_parent() {
	local path="$1"
	while [[ ! -e "${path}" ]]; do
		path="$(dirname "${path}")"
	done
	echo "${path}"
}

free_gb() {
	local parent free
	parent="$(existing_parent "$1")"
	free="$(df -Pk "${parent}" | awk 'NR == 2 { print $4 }')"
	echo $((free / KB_PER_GB))
}

mount_point() {
	local parent
	parent="$(existing_parent "$1")"
	df -Pk "${parent}" | awk 'NR == 2 { m = $6; for (i = 7; i <= NF; i++) m = m " " $i; print m }'
}

# Drives other than the one home-pi is on, as "mount point<TAB>free KB", skipping system and tiny ones.
list_drives() {
	local own
	own="$(mount_point "${HOME_PI_DIR}")"
	df -Pk 2>/dev/null | awk -v own="${own}" -v min_kb=$((4 * KB_PER_GB)) '
		NR > 1 {
			mount = $6
			for (i = 7; i <= NF; i++) mount = mount " " $i
			if ($1 !~ /^\/dev\// && mount !~ /^\/mnt\/[a-z]$/) next
			if ($1 ~ /^\/dev\/loop/ || mount == "/" || mount == own || $2 < min_kb) next
			if (mount ~ /^\/(boot|efi|snap|System|private|dev|usr|var|etc|nix|mnt\/wsl|Volumes\/Recovery)(\/|$)/) next
			print mount "\t" $4
		}'
}

absolute_path() {
	local path="$1"
	case "${path}" in
	/*) ;;
	*) path="${HOME_PI_DIR}/${path#./}" ;;
	esac
	echo "${path}"
}

# Compose reads a bare relative path such as "films" as a named volume, so it gets a "./".
library_path() {
	case "$1" in
	\~) echo "${HOME}" ;;
	\~/*) echo "${HOME}/${1#\~/}" ;;
	/* | ./* | ../*) echo "$1" ;;
	*) echo "./$1" ;;
	esac
}

can_write() {
	local path parent
	path="$(absolute_path "$1")"
	if [[ -e "${path}" ]]; then
		[[ -d "${path}" && -w "${path}" ]]
	else
		parent="$(existing_parent "${path}")"
		[[ -w "${parent}" ]]
	fi
}

say_chown_hint() {
	local path user group
	path="$(absolute_path "$1")"
	user="$(id -u)"
	group="$(id -g)"
	if [[ -e "${path}" ]]; then
		say "  sudo chown ${user}:${group} \"${path}\""
	else
		say "  sudo mkdir -p \"${path}\" && sudo chown ${user}:${group} \"${path}\""
	fi
}

jellyfin_ready() {
	local data
	data="$(absolute_path "${DATA_ROOT}")"
	[[ -s "${data}/data/keys/jellyfin-api-key" ]]
}


# One line per language, in picker order: "<ISO 639-2 codes, space-separated>|<ISO 639-1>|<English name>".
language_table() {
	sed -n -E 's/.*"iso639_2": \[([^]]*)\], "iso639_1": "([a-z]+)", "names": \{"en": "([^"]*)".*/\1|\2|\3/p' \
		"${LANGUAGES_JSON}" | sed -e 's/"//g' -e 's/, / /g'
}

# Finds a language by any of its codes or its English name; prints "<ISO 639-2>|<ISO 639-1>|<name>".
find_language() {
	local wanted
	wanted="$(trim "$1" | tr '[:upper:]' '[:lower:]')"
	language_table | awk -F '|' -v wanted="${wanted}" '{
		n = split($1, codes, " ")
		for (i = 1; i <= n; i++) if (codes[i] == wanted) found = 1
		if ($2 == wanted || tolower($3) == wanted) found = 1
		if (found) { print codes[1] "|" $2 "|" $3; exit }
	}'
}

language_names() {
	local code names="" found
	local -a listed
	if [[ -z "$1" ]]; then
		return
	fi
	IFS=',' read -r -a listed <<<"$1"
	for code in "${listed[@]}"; do
		found="$(find_language "${code}")"
		found="${found:-${code}}"
		names+="${names:+, }${found##*|}"
	done
	echo "${names}"
}

# Sets REPLY to comma-separated ISO 639-2 codes, or says what it could not read and returns 1.
parse_languages() {
	local item found picked=""
	local -a items
	if [[ -z "$1" ]]; then
		say "Name at least one language."
		return 1
	fi
	IFS=',' read -r -a items <<<"$1"
	for item in "${items[@]}"; do
		item="$(trim "${item}")"
		if [[ -z "${item}" ]]; then
			continue
		fi
		found="$(find_language "${item}")"
		if [[ -z "${found}" ]]; then
			say "\"${item}\" isn't a language home-pi knows. Type ? to see them all."
			return 1
		fi
		if [[ ",${picked}," != *",${found%%|*},"* ]]; then
			picked+="${picked:+,}${found%%|*}"
		fi
	done
	if [[ -z "${picked}" ]]; then
		say "Name at least one language."
		return 1
	fi
	REPLY="${picked}"
}

print_languages() {
	language_table | cut -d '|' -f 3 | paste -s -d ',' - | sed -e 's/,/, /g' | fold -s -w 100
}

locale_languages() {
	local locale found
	locale="$(detect_locale)"
	found="$(find_language "${locale%_*}")"
	if [[ -z "${found}" || "${found%%|*}" == eng ]]; then
		echo eng
	else
		echo "${found%%|*},eng"
	fi
}

# The ISO 639-1 codes the web page can be shown in: one file each in the app's locales folder.
page_languages() {
	local file
	for file in "${LOCALES_DIR}"/*.py; do
		file="${file##*/}"
		if [[ "${file}" != __init__.py ]]; then
			echo "${file%.py}"
		fi
	done
}

locale_page_language() {
	local locale
	locale="$(detect_locale)"
	if [[ -n "${locale}" ]] && page_languages | grep -qx "${locale%_*}"; then
		echo "${locale%_*}"
	else
		env_get "${EXAMPLE_FILE}" UI_LANGUAGE
	fi
}

locale_metadata() {
	local locale found
	locale="$(detect_locale)"
	found="$(find_language "${locale%_*}")"
	if [[ -z "${locale}" || -z "${found}" ]]; then
		env_get "${EXAMPLE_FILE}" "$1"
	elif [[ "$1" == METADATA_COUNTRY ]]; then
		echo "${locale#*_}"
	else
		found="${found#*|}"
		echo "${found%%|*}"
	fi
}


# The value in .env, or on a first run what this computer suggests, or the .env.example default.
current() {
	local key="$1"
	if env_has "${ENV_FILE}" "${key}"; then
		env_get "${ENV_FILE}" "${key}"
		return
	fi
	case "${key}" in
	PUID) id -u ;;
	PGID) id -g ;;
	TZ) detect_timezone ;;
	HTTP_PORT) free_web_port ;;
	UI_LANGUAGE) locale_page_language ;;
	AUDIO_LANGUAGES | SUBTITLE_LANGUAGES) locale_languages ;;
	METADATA_LANGUAGE | METADATA_COUNTRY) locale_metadata "${key}" ;;
	*) env_get "${EXAMPLE_FILE}" "${key}" ;;
	esac
}

load_answers() {
	DATA_ROOT="$(current DATA_ROOT)"
	PUID="$(current PUID)"
	PGID="$(current PGID)"
	MEDIA_ROOT="$(current MEDIA_ROOT)"
	UI_LANGUAGE="$(current UI_LANGUAGE)"
	AUDIO_LANGUAGES="$(current AUDIO_LANGUAGES)"
	SUBTITLE_LANGUAGES="$(current SUBTITLE_LANGUAGES)"
	LANGUAGE_MODE="$(current LANGUAGE_MODE)"
	METADATA_LANGUAGE="$(current METADATA_LANGUAGE)"
	METADATA_COUNTRY="$(current METADATA_COUNTRY)"
	JELLYFIN_ADMIN_USER="$(current JELLYFIN_ADMIN_USER)"
	JELLYFIN_ADMIN_PASSWORD="$(current JELLYFIN_ADMIN_PASSWORD)"
	DOCTOR_AUTH="$(current DOCTOR_AUTH)"
	CLAUDE_CODE_OAUTH_TOKEN="$(current CLAUDE_CODE_OAUTH_TOKEN)"
	ANTHROPIC_API_KEY="$(current ANTHROPIC_API_KEY)"
	BRAND="$(current BRAND)"
	TIME_ZONE="$(current TZ)"
	HTTP_PORT="$(current HTTP_PORT)"
	TRANSMISSION_PEER_PORT="$(current TRANSMISSION_PEER_PORT)"
	MEDIA_DOCTOR_MODEL="$(current MEDIA_DOCTOR_MODEL)"
	MEDIA_DOCTOR_FIX_TIMEOUT="$(current MEDIA_DOCTOR_FIX_TIMEOUT)"
	if [[ "${JELLYFIN_ADMIN_PASSWORD}" == change-me ]]; then
		JELLYFIN_ADMIN_PASSWORD=""
	fi
}

library_is_usable() {
	local path free
	path="$(absolute_path "$1")"
	if ! can_write "${path}"; then
		say "home-pi can't write to ${path}. Pick another folder, or make it yours with:"
		say_chown_hint "${path}"
		return 1
	fi
	free="$(free_gb "${path}")"
	if ((free < LOW_SPACE_GB)) && ! ask_yes_no "Only ${free} GB is free there, and a film takes 2–20 GB. Use it anyway?" n; then
		say "Then type a folder on a drive with more space, or the same folder again and answer y."
		return 1
	fi
}

ask_library() {
	local mount free drives choice suggested="${MEDIA_ROOT}"
	local -a paths=("./media")
	free="$(free_gb "${HOME_PI_DIR}")"
	drives="$(list_drives)"
	say ""
	say "Where should films and series go? Movies/ and TV_Shows/ are made inside."
	say "  1) The home-pi folder: ${HOME_PI_DIR}/media (${free} GB free)"
	while IFS=$'\t' read -r mount free; do
		if [[ -n "${mount}" ]]; then
			paths+=("${mount}")
			say "  ${#paths[@]}) ${mount} ($((free / KB_PER_GB)) GB free)"
		fi
	done <<<"${drives}"
	while true; do
		ask "Type a number or a folder" "${suggested}"
		if [[ "${REPLY}" =~ ^[1-9][0-9]*$ ]] && ((REPLY <= ${#paths[@]})); then
			REPLY="${paths[REPLY - 1]}"
		fi
		choice="$(library_path "${REPLY}")"
		if library_is_usable "${choice}"; then
			MEDIA_ROOT="${choice}"
			return
		fi
		suggested="${choice}"
	done
}

ask_page_language() {
	local code found default=1 languages
	local -a codes names
	languages="$(page_languages)"
	while IFS= read -r code; do
		codes+=("${code}")
		found="$(find_language "${code}")"
		names+=("${found##*|}")
		if [[ "${code}" == "${UI_LANGUAGE}" ]]; then
			default="${#codes[@]}"
		fi
	done <<<"${languages}"
	say ""
	choose "Show the web page in:" "${default}" "${names[@]}"
	UI_LANGUAGE="${codes[REPLY - 1]}"
}

ask_language_list() {
	local question="$1" names
	names="$(language_names "$2")"
	while true; do
		ask "${question}" "${names}"
		if [[ "${REPLY}" == "?" ]]; then
			print_languages
		elif parse_languages "${REPLY}"; then
			return
		fi
	done
}

ask_languages() {
	local subtitles_follow=0 found mode=1
	if [[ "${SUBTITLE_LANGUAGES}" == "${AUDIO_LANGUAGES}" ]]; then
		subtitles_follow=1
	fi
	say ""
	say "Languages. Type names or codes, most preferred first, separated by commas; ? lists them all."
	ask_language_list "Which languages do you watch in?" "${AUDIO_LANGUAGES}"
	AUDIO_LANGUAGES="${REPLY}"
	if ((subtitles_follow)); then
		SUBTITLE_LANGUAGES="${AUDIO_LANGUAGES}"
	fi
	ask_language_list "Subtitles in?" "${SUBTITLE_LANGUAGES}"
	SUBTITLE_LANGUAGES="${REPLY}"
	if [[ "${LANGUAGE_MODE}" == dub ]]; then
		mode=2
	fi
	choose "When a film has a dub in your language, start it:" "${mode}" \
		"in the original language, with subtitles" "in your language"
	LANGUAGE_MODE=original
	if [[ "${REPLY}" == 2 ]]; then
		LANGUAGE_MODE=dub
	fi
	while true; do
		found="$(find_language "${METADATA_LANGUAGE}")"
		ask "Titles, descriptions and posters in?" "${found##*|}"
		found="$(find_language "${REPLY}")"
		found="${found#*|}"
		if [[ -n "${found}" ]]; then
			METADATA_LANGUAGE="${found%%|*}"
			break
		fi
		say "\"${REPLY}\" isn't a language home-pi knows. Type a name such as English."
	done
	while true; do
		ask "And the country for ratings and release dates? Two letters, such as US, GB or DE" "${METADATA_COUNTRY}"
		if [[ "${REPLY}" =~ ^[A-Za-z]{2}$ ]]; then
			METADATA_COUNTRY="$(printf '%s' "${REPLY}" | tr '[:lower:]' '[:upper:]')"
			return
		fi
		say "Type two letters, such as US."
	done
}

ask_account() {
	local again
	say ""
	if jellyfin_ready; then
		say "Watching account: ${JELLYFIN_ADMIN_USER}. Jellyfin already has it; change its password in Jellyfin."
		return
	fi
	say "Watching account: the name and password you sign in with in Jellyfin, Infuse and on the TV."
	ask "Name" "${JELLYFIN_ADMIN_USER}"
	JELLYFIN_ADMIN_USER="${REPLY}"
	while true; do
		if [[ -n "${JELLYFIN_ADMIN_PASSWORD}" ]]; then
			ask_secret "Password (it is set; press Enter to keep it)"
			if [[ -z "${REPLY}" ]]; then
				return
			fi
		else
			ask_secret "Password"
			if [[ -z "${REPLY}" ]]; then
				say "The account needs a password."
				continue
			fi
		fi
		again="${REPLY}"
		ask_secret "The same password again"
		if [[ "${REPLY}" == "${again}" ]]; then
			JELLYFIN_ADMIN_PASSWORD="${REPLY}"
			return
		fi
		say "The two passwords don't match. Try again."
	done
}

ask_credential() {
	local question="$1" saved="$2"
	while true; do
		if [[ -n "${saved}" ]]; then
			ask_secret "${question} (it is set; press Enter to keep it)"
			REPLY="${REPLY:-${saved}}"
		else
			ask_secret "${question}"
		fi
		if [[ -n "${REPLY}" ]]; then
			return
		fi
		say "The AI doctor needs it. Paste it, or press Ctrl+C and run ./setup.sh again later."
	done
}

ask_doctor() {
	local choice=1
	case "${DOCTOR_AUTH}" in
	subscription) choice=2 ;;
	api_key) choice=3 ;;
	*) ;;
	esac
	say ""
	choose "Media doctor: it checks new downloads and fixes subtitles, audio tracks and names. Use AI for it?" \
		"${choice}" "No, only the basic fixes (free)" "With a Claude subscription (counts against your plan)" \
		"With a Claude API key (you pay for each fix)"
	case "${REPLY}" in
	2)
		DOCTOR_AUTH=subscription
		ask_credential "Paste the token that \`claude setup-token\` prints" "${CLAUDE_CODE_OAUTH_TOKEN}"
		CLAUDE_CODE_OAUTH_TOKEN="${REPLY}"
		;;
	3)
		DOCTOR_AUTH=api_key
		ask_credential "Paste an API key from https://console.anthropic.com/settings/keys" "${ANTHROPIC_API_KEY}"
		ANTHROPIC_API_KEY="${REPLY}"
		;;
	*) DOCTOR_AUTH=off ;;
	esac
}

ask_port() {
	local question="$1" default="$2"
	while true; do
		ask "${question}" "${default}"
		if [[ "${REPLY}" =~ ^[1-9][0-9]*$ ]] && ((REPLY <= 65535)); then
			return
		fi
		say "Type a port number from 1 to 65535."
	done
}

ask_advanced() {
	say ""
	if ! ask_yes_no "Change advanced settings (page name, time zone, ports, AI model)?" n; then
		return
	fi
	ask "Page name" "${BRAND}"
	BRAND="${REPLY}"
	while true; do
		ask "Time zone, such as Europe/Berlin" "${TIME_ZONE}"
		if [[ ! -d /usr/share/zoneinfo || -f "/usr/share/zoneinfo/${REPLY}" ]]; then
			TIME_ZONE="${REPLY}"
			break
		fi
		say "\"${REPLY}\" isn't a time zone. Type one such as Europe/London or America/New_York."
	done
	ask_port "Web page port" "${HTTP_PORT}"
	HTTP_PORT="${REPLY}"
	ask_port "Port other peers reach downloads on" "${TRANSMISSION_PEER_PORT}"
	TRANSMISSION_PEER_PORT="${REPLY}"
	ask "AI model for the media doctor" "${MEDIA_DOCTOR_MODEL}"
	MEDIA_DOCTOR_MODEL="${REPLY}"
	while true; do
		ask "Longest a single fix may run, such as 30m or 2h" "${MEDIA_DOCTOR_FIX_TIMEOUT}"
		if [[ "${REPLY}" =~ ^[1-9][0-9]*[smhd]?$ ]]; then
			MEDIA_DOCTOR_FIX_TIMEOUT="${REPLY}"
			return
		fi
		say "Type a number with s, m, h or d, such as 30m."
	done
}

web_address() {
	local address="http://$1"
	if [[ "${HTTP_PORT}" != 80 ]]; then
		address+=":${HTTP_PORT}"
	fi
	echo "${address}"
}

doctor_summary() {
	case "${DOCTOR_AUTH}" in
	subscription) echo "with AI, on a Claude subscription" ;;
	api_key) echo "with AI, on a Claude API key" ;;
	*) echo "basic fixes only, no AI" ;;
	esac
}

confirm() {
	local library audio subtitles metadata page doctor mode="in the original language, with subtitles"
	if [[ "${LANGUAGE_MODE}" == dub ]]; then
		mode="in your language when there's a dub"
	fi
	library="$(absolute_path "${MEDIA_ROOT}")"
	audio="$(language_names "${AUDIO_LANGUAGES}")"
	subtitles="$(language_names "${SUBTITLE_LANGUAGES}")"
	metadata="$(find_language "${METADATA_LANGUAGE}")"
	page="$(find_language "${UI_LANGUAGE}")"
	doctor="$(doctor_summary)"
	say ""
	say "Ready to save:"
	say "  Library:           ${library}"
	say "  Web page in:       ${page##*|}"
	say "  Audio:             ${audio}"
	say "  Subtitles:         ${subtitles}"
	say "  Films start:       ${mode}"
	say "  Titles, posters:   ${metadata##*|}, ${METADATA_COUNTRY}"
	say "  Watching account:  ${JELLYFIN_ADMIN_USER}"
	say "  Media doctor:      ${doctor}"
	say "  Page name:         ${BRAND}"
	say "  Time zone:         ${TIME_ZONE}"
	say "  Web page port:     ${HTTP_PORT}"
	say ""
	ask_yes_no "Save these settings and start home-pi?" y
}


save_setting() {
	local key="$1" value="$2" saved
	if env_has "${ENV_FILE}" "${key}"; then
		saved="$(env_get "${ENV_FILE}" "${key}")"
		if [[ "${saved}" == "${value}" ]]; then
			return
		fi
	fi
	env_set "${ENV_FILE}" "${key}" "${value}" || fail "home-pi can't write to ${ENV_FILE}. Make it yours, then run ./setup.sh again."
}

save_answers() {
	SAVED=1
	if [[ ! -f "${ENV_FILE}" ]]; then
		(umask 077 && cat "${EXAMPLE_FILE}" >"${ENV_FILE}") || fail "home-pi can't create ${ENV_FILE}."
	fi
	save_setting PUID "${PUID}"
	save_setting PGID "${PGID}"
	save_setting TZ "${TIME_ZONE}"
	save_setting MEDIA_ROOT "${MEDIA_ROOT}"
	save_setting DATA_ROOT "${DATA_ROOT}"
	save_setting HTTP_PORT "${HTTP_PORT}"
	save_setting BRAND "${BRAND}"
	save_setting UI_LANGUAGE "${UI_LANGUAGE}"
	save_setting AUDIO_LANGUAGES "${AUDIO_LANGUAGES}"
	save_setting SUBTITLE_LANGUAGES "${SUBTITLE_LANGUAGES}"
	save_setting LANGUAGE_MODE "${LANGUAGE_MODE}"
	save_setting METADATA_LANGUAGE "${METADATA_LANGUAGE}"
	save_setting METADATA_COUNTRY "${METADATA_COUNTRY}"
	save_setting TRANSMISSION_PEER_PORT "${TRANSMISSION_PEER_PORT}"
	save_setting JELLYFIN_ADMIN_USER "${JELLYFIN_ADMIN_USER}"
	save_setting JELLYFIN_ADMIN_PASSWORD "${JELLYFIN_ADMIN_PASSWORD}"
	save_setting DOCTOR_AUTH "${DOCTOR_AUTH}"
	save_setting CLAUDE_CODE_OAUTH_TOKEN "${CLAUDE_CODE_OAUTH_TOKEN}"
	save_setting ANTHROPIC_API_KEY "${ANTHROPIC_API_KEY}"
	save_setting MEDIA_DOCTOR_MODEL "${MEDIA_DOCTOR_MODEL}"
	save_setting MEDIA_DOCTOR_FIX_TIMEOUT "${MEDIA_DOCTOR_FIX_TIMEOUT}"
	say "Settings saved to ${ENV_FILE}."
}

make_folder() {
	local path="$1"
	if mkdir -p "${path}" 2>>"${LOG}" && [[ -w "${path}" ]]; then
		return
	fi
	say "home-pi can't write to ${path}. Make it yours with:"
	say_chown_hint "${path}"
	exit 1
}

make_folders() {
	local media data
	media="$(absolute_path "${MEDIA_ROOT}")"
	data="$(absolute_path "${DATA_ROOT}")"
	make_folder "${media}/Movies"
	make_folder "${media}/TV_Shows"
	make_folder "${data}/config"
	make_folder "${data}/data/keys"
}

wait_for() {
	local deadline=$((SECONDS + $1))
	shift
	until "$@"; do
		if ((SECONDS >= deadline)); then
			return 1
		fi
		sleep 2
	done
}

web_page_up() {
	curl -fsS -m 5 -o /dev/null "http://127.0.0.1:${HTTP_PORT}/healthz" 2>/dev/null
}

compose_up() {
	local started=${SECONDS} report=60 status
	log "$ docker compose up -d --build"
	docker compose up -d --build >>"${LOG}" 2>&1 &
	BUILD_PID=$!
	while kill -0 "${BUILD_PID}" 2>/dev/null; do
		sleep 2
		if ((SECONDS - started >= report)); then
			say "  still working, $((report / 60)) min so far"
			report=$((report + 60))
		fi
	done
	wait "${BUILD_PID}"
	status=$?
	BUILD_PID=""
	return "${status}"
}

start_home_pi() {
	say ""
	if docker image inspect "${API_IMAGE}" >/dev/null 2>&1; then
		say "Starting home-pi…"
	else
		say "Building home-pi for the first time. On a Raspberry Pi this takes 10–20 minutes, on a computer a few."
	fi
	say "Docker's own output goes to ${LOG}."
	if ! compose_up; then
		docker compose ps -a >>"${LOG}" 2>&1
		fail "home-pi didn't start. The details are in ${LOG}; please attach it to a bug report at ${ISSUES_URL}"
	fi
	if ! wait_for 300 web_page_up; then
		docker compose ps -a >>"${LOG}" 2>&1
		docker compose logs --tail 200 >>"${LOG}" 2>&1
		fail "The web page didn't come up. The details are in ${LOG}; please attach it to a bug report at ${ISSUES_URL}"
	fi
	say "The web page is up."
	if wait_for 300 jellyfin_ready; then
		say "Jellyfin has your account and the Movies and TV Shows libraries."
	else
		docker compose logs --tail 200 jellyfin harvester-api >>"${LOG}" 2>&1
		say "Jellyfin is still getting ready. If your library doesn't show up there in a few minutes,"
		say "send ${LOG} with a bug report at ${ISSUES_URL}"
	fi
}

say_if_unreachable() {
	local os="$1" lan="$2" address="$3"
	if [[ "${lan}" == "${UNKNOWN_ADDRESS}" ]] || curl -fsS -m 5 -o /dev/null "${address}/healthz" 2>/dev/null; then
		return
	fi
	say ""
	say "The page opens on this computer but not at ${address}/, so other devices can't reach it."
	if [[ "${os}" == mac ]] && ((HTTP_PORT < 1024)); then
		say "Docker Desktop on macOS serves ports below 1024 only to this computer. Run ./setup.sh again,"
		say "answer y to the advanced settings and set the web page port to 8080."
	else
		say "Check that no firewall on this computer blocks port ${HTTP_PORT}."
	fi
}

finish() {
	local lan address
	lan="$(detect_lan_ip "$1")"
	address="$(web_address "${lan}")"
	say_if_unreachable "$1" "${lan}" "${address}"
	say ""
	say "All set. On a phone, laptop or TV on your home network, open ${address}/"
	say "  Watch in Jellyfin at ${address}/jellyfin/ and sign in as ${JELLYFIN_ADMIN_USER}."
	say "  In Infuse, add a Jellyfin share with the address ${address}/jellyfin and the same account."
	say "  Add your own indexers in Prowlarr: ${address}/prowlarr/"
	say "  For faster downloads, forward port ${TRANSMISSION_PEER_PORT} on your router to this computer."
	say "To change anything, run ./setup.sh again."
}


fail_no_docker() {
	case "$1" in
	mac) fail "Install Docker Desktop first: https://docs.docker.com/desktop/setup/install/mac-install/" ;;
	wsl) fail "Install Docker Desktop on Windows and turn on its WSL integration: https://docs.docker.com/desktop/features/wsl/" ;;
	*) fail "Install Docker first: https://docs.docker.com/engine/install/" ;;
	esac
}

fail_docker_stopped() {
	case "$1" in
	mac | wsl) fail "Docker isn't running. Start Docker Desktop, wait until it says it's running, then run ./setup.sh again." ;;
	*) fail "Docker isn't running. Start it with \`sudo systemctl start docker\`, then run ./setup.sh again." ;;
	esac
}

check_host() {
	local os="$1" problem
	if [[ -n "${SUDO_USER:-}" ]]; then
		fail "Run ./setup.sh as yourself, without sudo, so the files it makes are yours."
	fi
	if ! command -v docker >/dev/null 2>&1; then
		fail_no_docker "${os}"
	fi
	if ! docker compose version >>"${LOG}" 2>&1; then
		fail "Docker Compose v2 is missing. Install it: https://docs.docker.com/compose/install/"
	fi
	if ! problem="$(docker info 2>&1)"; then
		printf '%s\n' "${problem}" >>"${LOG}"
		if [[ "${problem}" == *"permission denied"* ]]; then
			fail "Your user can't use Docker yet. Follow https://docs.docker.com/engine/install/linux-postinstall/, log out and back in, then run ./setup.sh again."
		fi
		fail_docker_stopped "${os}"
	fi
	if ! command -v curl >/dev/null 2>&1; then
		fail "curl is missing. Install it (on Debian or Ubuntu: sudo apt install curl), then run ./setup.sh again."
	fi
}

start_log() {
	local data system
	data="$(absolute_path "${DATA_ROOT}")"
	if ! mkdir -p "${data}" 2>/dev/null || [[ ! -w "${data}" ]]; then
		say "home-pi can't write to ${data}. Make it yours with:"
		say_chown_hint "${data}"
		exit 1
	fi
	LOG="${data}/setup.log"
	system="$(uname -a)"
	log "===== setup.sh on ${system}"
}

on_interrupt() {
	if [[ -t 0 ]]; then
		stty echo 2>/dev/null
	fi
	if [[ -n "${BUILD_PID}" ]]; then
		kill "${BUILD_PID}" 2>/dev/null
	fi
	printf '\n'
	if ((SAVED)); then
		say "Stopped. Your settings are saved; run ./setup.sh again to finish starting home-pi."
	else
		say "Stopped. Nothing was changed."
	fi
	exit 130
}

main() {
	local os
	set -uo pipefail
	trap on_interrupt INT
	cd "${HOME_PI_DIR}" || exit 1
	os="$(platform)"
	say "home-pi setup. Press Enter to keep the answer in [brackets]."
	DATA_ROOT="$(current DATA_ROOT)"
	check_host "${os}"
	start_log
	load_answers
	ask_library
	ask_page_language
	ask_languages
	ask_account
	ask_doctor
	ask_advanced
	if ! confirm; then
		say "Nothing was changed."
		exit 0
	fi
	save_answers
	make_folders
	start_home_pi
	finish "${os}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
	main "$@"
fi
