# Running media-doctor unattended on the Pi

The `media-doctor` skill (`.claude/skills/media-doctor/`) checks and repairs library items. On the
Pi it runs without the laptop:

1. **After every download** — the torrent-done hook queues a fix job for the finished item.
2. **After every check** — a full check runs nightly at 04:30 and from the "Check the library now"
   button on `/library/health` ("Library Doctor"). When it finishes, every item the doctor can fix
   losslessly is queued on its own.
3. **By hand** — the page lists what the last check found; "Fix this" asks the doctor to try an
   item it would not touch on its own. An item the doctor could not finish shows what it needs to
   know and a one-line box for the answer, which goes back to it with a new run.

Fixes run headless Claude Code on the **Claude subscription**, never the API key.

## The shape

```text
torrent finishes ─► scripts/torrent-done.sh ─┐
"Fix this" on /library/health ───────────────┼─► harvester-api adds a row to the jobs table
media-doctor-audit.timer (nightly check) ────┤   in data/media-doctor/doctor.db and touches
a finished check (POST /library/autofix) ────┘   data/media-doctor/wake
                                                                       │
                                                     media-doctor.path (systemd, on the host)
                                                                       │
                              media-doctor.service ─► scripts/media-doctor-worker.sh, one job at a time
                                 audit job: audit.py --json            fix job: claude -p "/media-doctor …"
                                                                       │
                              scripts/media-doctor-queue.py writes the result back to doctor.db
                                                                       │
                                              /library/health reads doctor.db
```

The app never runs ffmpeg and never mounts the library. It and the worker share one SQLite file
through `$DATA_ROOT/data` (`/data` in the container). All work on media happens on the host.

The containers see the library at `/media`, the host at `MEDIA_ROOT`. The app stores `/media/…`
paths; the worker turns a job's path into the host one before the fix and the audit's host paths
into `/media/…` ones before saving them.

## The database

`data/media-doctor/doctor.db`, schema in
`harvester_api/src/harvester_api/features/library/schema.sql`. Nothing is pruned.

| Table | Holds |
| --- | --- |
| `jobs` | every check and fix: status, timestamps, exit code, error, the owner's note, the report, and for fixes the tokens used and their price |
| `audits` | every library check as the JSON `audit.py` printed; the page shows the newest |

```shell
sqlite3 "$DATA_ROOT/data/media-doctor/doctor.db" \
  "SELECT finished_at, status, path, cost_usd FROM jobs WHERE kind = 'fix' ORDER BY finished_at DESC LIMIT 20"
```

The file is written by two users: the container (`PUID`) and `mediadoctor`, both in the `PGID`
group, so it has to stay group-writable. SQLite creates files as 644 whatever the umask, so
the app sets the mode when it creates the file and the install script sets it again.

## What gets fixed without asking

After a check the app queues a fix for every item that has a `fix` finding, or one of the lossless
`review` ones (`default-audio`, `untagged-audio`, `untagged-subs`, `extras-folder`). Items that are
still downloading or gone are skipped.

Each job remembers which problems the item had. The same item with the same problems is not queued
again once a fix has finished, or after two failed runs, so a problem the doctor cannot solve costs
one run and not one a night. The button ignores that rule.

## The report and the owner's note

The worker passes `scripts/media-doctor-report.schema.json` to `claude -p --json-schema`, so a fix
ends in structured fields (outcome, what was wrong, what changed, what is needed from the owner)
and not prose. They are stored in `jobs.report_json` and the page renders them; `Report` in
`models.py` is the same shape and a test keeps the two in step.

`needs_you` is how the doctor asks. The page shows it on the item with a text box. What is typed
there is stored as the `note` of a new fix job and reaches the agent through the job file.

Findings marked `info` (old containers, unusual codecs, junk files, season-named folders, no
Russian track) never reach the page. They are for an interactive run of the skill.

## What a fix costs

`claude -p --output-format json` reports the tokens used and what they would cost at API list
prices. The worker stores both with the job and the page shows them per run and for the last 30
days. The runs are on the subscription, so the price is an estimate of value and not a bill.

## Pieces

| Piece | Path |
| --- | --- |
| Page, endpoints, queue | `harvester_api/src/harvester_api/features/library/` |
| Worker | `scripts/media-doctor-worker.sh` |
| Worker's side of the queue | `scripts/media-doctor-queue.py` |
| systemd units | `deploy/systemd/media-doctor*.{path,service,timer}` |
| Host setup, safe to re-run | `deploy/install-media-doctor.sh` |
| Download hook | `scripts/torrent-done.sh` |
| Worker's settings | the stack's `.env`, under "Media doctor" |
| Worker's Claude token, outside git | `/etc/media-doctor/env` (root, mode 600) |

A job goes `queued` → `running` → `done` or `failed`. A job the worker was killed in the middle of
is marked failed on the next start. Asking for the same item twice while it waits keeps one job.

## Setting it up

```shell
ssh <your-host>
cd <the repo> && sudo deploy/install-media-doctor.sh
```

The repo, `MEDIA_ROOT` and `DATA_ROOT` must be outside `/home` and `/root`: the worker's sandbox
hides both. The script reads paths, `PUID`/`PGID`, `HTTP_PORT` and `MEDIA_DOCTOR_AUDIT_AT` from
`.env` and writes them into the units, so re-run it after changing any of them.

That creates the `mediadoctor` user, the data folder, `/etc/media-doctor/env`, the shared
`ffsubsync` venv in `/opt/media-doctor/venv`, a host `transmission-remote`, Claude Code in the
worker's home, and enables `media-doctor.path` and `media-doctor-audit.timer`.

The one manual step is the subscription token. On any machine with a browser:

```shell
claude setup-token
```

Then on the Pi put it into the env file (`sudo nano /etc/media-doctor/env`):

```dotenv
CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-…
```

The token lasts a year. Until it is there, checks work and every fix job fails with
"no CLAUDE_CODE_OAUTH_TOKEN in the worker's env file".

## Billing guard

`ANTHROPIC_API_KEY` outranks the subscription token, and in `-p` mode Claude Code uses it without
asking. So the script unsets `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` whatever `.env` or
the env file holds, and it refuses to start a fix without
`CLAUDE_CODE_OAUTH_TOKEN`. Do not add `--bare` to the worker's command: bare mode ignores the
subscription token and does not load skills. Auto-update is off for the worker
(`DISABLE_AUTOUPDATER=1`) so its behaviour changes only when someone updates it on purpose:

```shell
sudo -u mediadoctor -H /var/lib/media-doctor/.local/bin/claude update
```

## What the worker may do

Fix jobs run with permission prompts off, so the limits come from the account and the unit:

- `mediadoctor` has no sudo and no docker, and is in the library owner's group only for
  library write access.
- The unit mounts everything read-only except `MEDIA_ROOT`, `DATA_ROOT` (which holds
  `data/media-doctor`) and the worker's home. It cannot edit the repo, the skill or the hook.
- The endpoint accepts only a top-level entry of `Movies` or `TV_Shows`; the button additionally
  requires the path to be in the latest check. The worker checks the shape again and that the path
  exists.
- A torrent or file name is never put into the prompt. The prompt names the job file and tells the
  agent to treat the path as data. The note in that file is the one thing it may take direction
  from, and anyone who can open the page can write one, the same people who can already queue a
  fix or add a torrent.
- In an unattended run the skill does only lossless fixes. Whatever a verified fix replaces is
  deleted; no copy is kept.

## Operating it

| To | Do |
| --- | --- |
| See what the worker did | `journalctl -u media-doctor -e`, or the reports on `/library/health` |
| Run a check now | the button, or `curl -X POST http://127.0.0.1:$HTTP_PORT/library/audit` |
| Change the model | `MEDIA_DOCTOR_MODEL=` in `.env` (default `sonnet`) |
| Change the per-fix time limit | `MEDIA_DOCTOR_FIX_TIMEOUT=` in `.env` (default `6h`) |
| Move the nightly check | `MEDIA_DOCTOR_AUDIT_AT=` in `.env` (default `04:30`), then re-run the install script |
| Stop the worker, checks and fixes alike | `sudo systemctl disable --now media-doctor.path` |
| Stop the nightly check | `sudo systemctl disable --now media-doctor-audit.timer` |
| Pick up changed unit files | re-run the install script |

## What has been run for real

Done by hand on 2026-10-07, as `mediadoctor` inside the unit's sandbox where it mattered: a full
check through the queue; muxing loose audio into a seeded film, dropping its torrent with
`transmission-remote -r`; moving a series from `Movies` to `TV_Shows` with
`--move` and renaming its folder and episodes with `tr-rename.sh`, still seeding.

Not yet run: a fix job with Claude itself (needs the token), and the skill's Jellyfin
`RemoteSearch/Apply` recipe.

## Still open

- **Being told**: results show only on the health page; nothing pushes a notification.
- Check that the plan's terms allow unattended `claude -p` use. As of October 2026 it counts
  against the plan's normal limits.
