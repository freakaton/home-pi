import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from install import Answers, SetupError, run_setup

REPO = Path(__file__).resolve().parents[1]
LOGS = REPO / ".artifacts" / "e2e"
HOME_PI_PROJECT = "media-harvester"
PROJECT = "home-pi-e2e"
COMPOSE_FILE = "docker-compose.yml:e2e/docker-compose.yml"
PORT = int(os.environ.get("E2E_PORT", "8080"))
ANSWERS = Answers(user="admin", password="night-of-the-e2e", port=PORT)


@dataclass(frozen=True)
class Stack:
    home_pi: Path
    answers: Answers

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.answers.port}"

    def key(self, name: str) -> str:
        return (self.home_pi / "data" / "data" / "keys" / name).read_text().strip()


def stack_env() -> dict[str, str]:
    settings = (REPO / ".env.example").read_text().splitlines()
    names = {line.split("=", 1)[0] for line in settings if "=" in line and not line.startswith("#")}
    env = {name: value for name, value in os.environ.items() if name not in names and name != "SUDO_USER"}
    return env | {"COMPOSE_FILE": COMPOSE_FILE, "COMPOSE_PROJECT_NAME": PROJECT}


def _compose(home_pi: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed docker compose commands
        ["docker", "compose", *args],  # noqa: S607 - docker comes from PATH, as setup.sh expects
        cwd=home_pi,
        env=stack_env(),
        capture_output=True,
        text=True,
        check=False,
    )


def _containers(project: str) -> str:
    return subprocess.run(  # noqa: S603 - a fixed docker command
        ["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}"],  # noqa: S607 - docker from PATH
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _refuse_a_running_stack() -> None:
    if _containers(HOME_PI_PROJECT):
        pytest.exit("home-pi containers already exist here; stop them (docker compose down) before the end-to-end test")
    if _containers(PROJECT):
        pytest.exit(f"an earlier end-to-end run left containers behind; run docker compose -p {PROJECT} down")


def _copy_checkout(target: Path) -> None:
    files = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607 - git from PATH
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\0")
    for name in filter(None, files):
        source = REPO / name
        if source.is_file() and not name.startswith("tasks/"):
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target / name)


def _keep_logs(home_pi: Path, transcript: str) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "setup-transcript.txt").write_text(transcript)
    setup_log = home_pi / "data" / "setup.log"
    if setup_log.exists():
        shutil.copy(setup_log, LOGS / "setup.log")
    (LOGS / "compose.log").write_text(_compose(home_pi, "logs", "--no-color", "--timestamps").stdout)


@pytest.fixture(scope="session")
def stack() -> Iterator[Stack]:
    _refuse_a_running_stack()
    home_pi = Path(tempfile.mkdtemp(prefix="home-pi-e2e-")).resolve()
    _copy_checkout(home_pi)
    transcript = ""
    try:
        transcript = run_setup(home_pi, ANSWERS, stack_env())
        yield Stack(home_pi=home_pi, answers=ANSWERS)
    except SetupError as exc:
        transcript = str(exc)
        raise
    finally:
        _keep_logs(home_pi, transcript)
        _compose(home_pi, "down", "--volumes", "--remove-orphans")
        shutil.rmtree(home_pi, ignore_errors=True)


@pytest.fixture(scope="session")
def base_url(stack: Stack) -> str:
    return stack.base_url


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any]) -> dict[str, Any]:
    return {**browser_context_args, "viewport": {"width": 1280, "height": 800}, "device_scale_factor": 2}
