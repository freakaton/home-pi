import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from harvester_api.web.i18n import SUPPORTED_LANGS

REPO = Path(__file__).resolve().parents[2]
LANGUAGES = Path("harvester_api/src/harvester_api/domain/languages.json")
LOCALES = Path("harvester_api/src/harvester_api/web/i18n/locales")
BASH = shutil.which("bash") or "/bin/bash"
TRICKY = "p@$$w\"or'd #1 \\x\\\\$HOME"

FAKE_DOCKER = """#!/bin/sh
echo "$*" >>"$FAKE_CALLS"
case "$*" in
info) [ -z "$FAKE_DOCKER_INFO_ERROR" ] || { echo "$FAKE_DOCKER_INFO_ERROR" >&2; exit 1; } ;;
"image inspect"*) exit 1 ;;
"compose up"*) mkdir -p data/data/keys && echo key >data/data/keys/jellyfin-api-key ;;
esac
exit 0
"""
FAKE_DF = """#!/bin/sh
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/disk1 999999999 1 ${FAKE_FREE_KB:-999999998} 1% /"
"""
FIRST_RUN = [
    "",  # library: the home-pi folder
    "2",  # the web page in Russian
    "Russian, English",
    "",  # subtitles follow the audio languages
    "2",  # start in the dubbed language
    "Russian",
    "ru",
    "",  # account name: admin
    TRICKY,
    TRICKY,
    "1",  # media doctor without AI
    "",  # no advanced settings
    "",  # save and start
]
RERUN = ["", "", "", "", "", "", "", "", "", ""]


@pytest.fixture
def home_pi(tmp_path: Path) -> Path:
    root = tmp_path / "home-pi"
    (root / LANGUAGES).parent.mkdir(parents=True)
    for name in ("setup.sh", ".env.example", str(LANGUAGES)):
        shutil.copy(REPO / name, root / name)
    shutil.copytree(REPO / LOCALES, root / LOCALES, ignore=shutil.ignore_patterns("__pycache__"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fakes = (
        ("docker", FAKE_DOCKER),
        ("df", FAKE_DF),
        ("curl", "#!/bin/sh\nexit 0\n"),
        ("ip", "#!/bin/sh\necho 1.1.1.1 via 10.0.0.1 dev eth0 src 10.0.0.5\n"),
    )
    for name, body in fakes:
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    return root


def run_setup(home_pi: Path, answers: list[str], **env: str) -> subprocess.CompletedProcess[str]:
    environment = {
        **os.environ,
        "PATH": f"{home_pi.parent / 'bin'}:{os.environ['PATH']}",
        "FAKE_CALLS": str(home_pi.parent / "docker-calls"),
        "FAKE_DOCKER_INFO_ERROR": "",
        "FAKE_FREE_KB": "999999998",
        **env,
    }
    if "SUDO_USER" not in env:
        environment.pop("SUDO_USER", None)
    return subprocess.run(  # noqa: S603 - runs our own setup script
        [BASH, str(home_pi / "setup.sh")],
        input="\n".join(answers) + "\n",
        cwd=home_pi,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def call(home_pi: Path, script: str, **env: str) -> str:
    done = subprocess.run(  # noqa: S603 - sources our own setup script
        [BASH, "-c", f'source "{home_pi / "setup.sh"}" && {script}'],
        cwd=home_pi,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def env_lines(home_pi: Path) -> dict[str, str]:
    lines = (home_pi / ".env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


@pytest.mark.parametrize("value", [TRICKY, "Home Pi", "a # b", "", "${HOME}", "`date`", "30m"])
def test_a_saved_value_reads_back_unchanged(home_pi: Path, value: str) -> None:
    (home_pi / ".env").write_text("")
    call(home_pi, 'env_set .env KEY "$VALUE"', VALUE=value)

    assert call(home_pi, "env_get .env KEY") == f"{value}\n"


def test_values_compose_would_change_are_double_quoted_and_escaped(home_pi: Path) -> None:
    (home_pi / ".env").write_text("")

    call(home_pi, "env_set .env PASSWORD 'pa$s\"'")

    assert (home_pi / ".env").read_text() == 'PASSWORD="pa\\$s\\""\n'


def test_saving_a_value_keeps_comments_order_and_other_values(home_pi: Path) -> None:
    (home_pi / ".env").write_text("# Storage\nMEDIA_ROOT=./media\n\nBRAND='Home Pi'\n# end")

    call(home_pi, "env_set .env MEDIA_ROOT /mnt/films && env_set .env NEW 1")

    assert (home_pi / ".env").read_text() == "# Storage\nMEDIA_ROOT=/mnt/films\n\nBRAND='Home Pi'\n# end\nNEW=1\n"


@pytest.mark.parametrize(
    ("folder", "hint"),
    [
        ("/films/new", 'sudo mkdir -p "/films/new" && sudo chown'),
        ("/", 'sudo chown {user} "/"'),
    ],
)
def test_the_ownership_hint_names_only_the_folder_itself(home_pi: Path, folder: str, hint: str) -> None:
    user = f"{os.getuid()}:{os.getgid()}"

    said = call(home_pi, f'say_chown_hint "{folder}"')

    assert hint.format(user=user) in said
    assert "-R" not in said


def test_every_language_the_app_knows_is_offered(home_pi: Path) -> None:
    known = json.loads((REPO / LANGUAGES).read_text())

    table = call(home_pi, "language_table").splitlines()

    assert table == [f"{' '.join(entry['iso639_2'])}|{entry['iso639_1']}|{entry['names']['en']}" for entry in known]


def test_the_page_is_offered_in_every_language_the_app_has(home_pi: Path) -> None:
    assert call(home_pi, "page_languages").split() == list(SUPPORTED_LANGS)


def test_languages_are_read_from_names_and_any_of_their_codes(home_pi: Path) -> None:
    assert call(home_pi, 'parse_languages "Russian, ger,FRA, en ,eng" && echo "$REPLY"') == "rus,ger,fre,eng\n"


def test_an_empty_language_list_is_refused(home_pi: Path) -> None:
    with pytest.raises(subprocess.CalledProcessError) as failed:
        call(home_pi, "set -u && parse_languages ''")

    assert "Name at least one language" in failed.value.stdout


def test_an_unknown_language_is_refused(home_pi: Path) -> None:
    with pytest.raises(subprocess.CalledProcessError) as failed:
        call(home_pi, 'parse_languages "English, Klingon"')

    assert '"Klingon" isn\'t a language' in failed.value.stdout


def test_first_run_saves_the_answers_and_starts_home_pi(home_pi: Path) -> None:
    done = run_setup(home_pi, FIRST_RUN)

    assert done.returncode == 0, done.stdout + done.stderr
    saved = env_lines(home_pi)
    assert saved["PUID"] == str(os.getuid())
    assert saved["UI_LANGUAGE"] == "ru"
    assert saved["AUDIO_LANGUAGES"] == saved["SUBTITLE_LANGUAGES"] == "rus,eng"
    assert (saved["LANGUAGE_MODE"], saved["METADATA_LANGUAGE"], saved["METADATA_COUNTRY"]) == ("dub", "ru", "RU")
    assert call(home_pi, "env_get .env JELLYFIN_ADMIN_PASSWORD").removesuffix("\n") == TRICKY
    assert TRICKY not in done.stdout
    assert (home_pi / "media/Movies").is_dir()
    assert (home_pi / "media/TV_Shows").is_dir()
    assert "compose up -d --build" in (home_pi.parent / "docker-calls").read_text()
    assert "All set" in done.stdout


def test_running_it_again_with_every_default_changes_nothing(home_pi: Path) -> None:
    run_setup(home_pi, FIRST_RUN)
    before = (home_pi / ".env").read_text()

    done = run_setup(home_pi, RERUN)

    assert done.returncode == 0, done.stdout + done.stderr
    assert "Jellyfin already has it" in done.stdout
    assert (home_pi / ".env").read_text() == before


def test_declining_the_summary_writes_nothing(home_pi: Path) -> None:
    done = run_setup(home_pi, [*FIRST_RUN[:-1], "n"])

    assert done.returncode == 0
    assert "Nothing was changed" in done.stdout
    assert not (home_pi / ".env").exists()


@pytest.mark.parametrize(
    ("error", "advice"),
    [
        ("Cannot connect to the Docker daemon. Is the docker daemon running?", "Docker isn't running"),
        ("permission denied while trying to connect to the Docker daemon socket", "linux-postinstall"),
    ],
)
def test_docker_problems_stop_with_one_line_of_advice(home_pi: Path, error: str, advice: str) -> None:
    done = run_setup(home_pi, [], FAKE_DOCKER_INFO_ERROR=error)

    assert done.returncode == 1
    assert advice in done.stdout
    assert not (home_pi / ".env").exists()


def test_running_it_with_sudo_stops_before_making_anything(home_pi: Path) -> None:
    done = run_setup(home_pi, [], SUDO_USER="someone")

    assert done.returncode == 1
    assert "without sudo" in done.stdout
    assert not (home_pi / "data").exists()
    assert not (home_pi / ".env").exists()


def test_agreeing_to_a_nearly_full_drive_keeps_the_chosen_folder(home_pi: Path) -> None:
    done = run_setup(home_pi, [FIRST_RUN[0], "y", *FIRST_RUN[1:]], FAKE_FREE_KB=str(5 * 1024 * 1024))

    assert done.returncode == 0, done.stdout + done.stderr
    assert "Only 5 GB is free there" in done.stdout
    assert env_lines(home_pi)["MEDIA_ROOT"] == "./media"


def test_a_relative_library_folder_is_saved_as_a_path_compose_mounts(home_pi: Path) -> None:
    done = run_setup(home_pi, ["films", *FIRST_RUN[1:]])

    assert done.returncode == 0, done.stdout + done.stderr
    assert env_lines(home_pi)["MEDIA_ROOT"] == "./films"
    assert (home_pi / "films/Movies").is_dir()


def test_refusing_a_nearly_full_drive_offers_that_folder_again(home_pi: Path) -> None:
    films = str(home_pi.parent / "films")
    answers = [films, "", "", "y", *FIRST_RUN[1:]]

    done = run_setup(home_pi, answers, FAKE_FREE_KB=str(5 * 1024 * 1024))

    assert done.returncode == 0, done.stdout + done.stderr
    assert f"Type a number or a folder [{films}]" in done.stdout
    assert env_lines(home_pi)["MEDIA_ROOT"] == films


def test_a_page_other_devices_cannot_open_is_reported(home_pi: Path) -> None:
    curl = home_pi.parent / "bin/curl"
    curl.write_text('#!/bin/sh\ncase "$*" in *127.0.0.1*) exit 0 ;; esac\nexit 7\n')
    (home_pi / ".env").write_text("HTTP_PORT=80\n")

    done = run_setup(home_pi, FIRST_RUN)

    assert done.returncode == 0, done.stdout + done.stderr
    assert "other devices can't reach it" in done.stdout
