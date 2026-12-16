import os
import select
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

SETUP_TIMEOUT_SECONDS = 40 * 60


@dataclass(frozen=True)
class Answers:
    user: str
    password: str
    port: int

    def reply(self, prompt: str) -> str | None:
        replies = (
            ("Type a number or a folder", ""),
            ("Only ", "y"),
            ("Type a number", "1"),
            ("Which languages do you watch in?", "English"),
            ("Subtitles in?", "English"),
            ("Titles, descriptions and posters in?", "English"),
            ("And the country", "US"),
            ("Name", self.user),
            ("Password", self.password),
            ("The same password again", self.password),
            ("Change advanced settings", "y"),
            ("Page name", ""),
            ("Time zone", ""),
            ("Web page port", str(self.port)),
            ("Port other peers reach downloads on", ""),
            ("AI model for the media doctor", ""),
            ("Longest a single fix may run", ""),
            ("Save these settings and start home-pi?", "y"),
        )
        return next((reply for start, reply in replies if prompt.startswith(start)), None)


class SetupError(RuntimeError):
    pass


def _stop(process: subprocess.Popen[bytes]) -> None:
    os.killpg(process.pid, signal.SIGKILL)


def _converse(process: subprocess.Popen[bytes], answers: Answers) -> str:
    assert process.stdin
    assert process.stdout
    transcript = ""
    deadline = time.monotonic() + SETUP_TIMEOUT_SECONDS
    while True:
        if time.monotonic() > deadline:
            _stop(process)
            raise SetupError(f"setup.sh took too long:\n{transcript}")
        if not select.select([process.stdout], [], [], 1)[0]:
            continue
        chunk = os.read(process.stdout.fileno(), 4096).decode(errors="replace")
        if not chunk:
            return transcript
        transcript += chunk
        prompt = transcript.rsplit("\n", 1)[-1]
        if not prompt.endswith(": "):
            continue
        reply = answers.reply(prompt)
        if reply is None:
            _stop(process)
            raise SetupError(f"setup.sh asked something the test doesn't know:\n{transcript}")
        process.stdin.write(f"{reply}\n".encode())
        process.stdin.flush()
        transcript += "\n"


def run_setup(home_pi: Path, answers: Answers, env: dict[str, str]) -> str:
    with subprocess.Popen(  # noqa: S603 - runs our own setup script
        ["bash", str(home_pi / "setup.sh")],  # noqa: S607 - bash from PATH, as a user would run it
        cwd=home_pi,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as process:
        transcript = _converse(process, answers)
        if process.wait() != 0:
            raise SetupError(f"setup.sh failed:\n{transcript}")
    return transcript
