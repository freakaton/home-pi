# Running media-doctor unattended on the Pi

The `media-doctor` skill (`.claude/skills/media-doctor/`) checks and repairs library items. On the
Pi it runs without the laptop:

1. **After every download** — the torrent-done hook queues a fix job for the finished item.
2. **After every check** — a full check runs nightly at 04:30 and from the "Check the library now"
   button on `/library/health` ("Library Doctor"). When it finishes, every item the doctor can fix
   losslessly is queued on its own.
3. **By hand** — the page lists what the last check found; "Fix this" asks the doctor to try an
   item it would not touch on its own. An item the doctor could not finish, or whose title it
   guessed, shows its warnings and a one-line box for a correction, which goes back to it with a
   new run.

A fix runs in one of two modes, picked by whether `CLAUDE_CODE_OAUTH_TOKEN` is set in `.env`:
**basic** (plain scripts, no account needed) or **AI** (headless Claude Code on the Claude
subscription, never the API key). See [Basic and AI doctor](#basic-and-ai-doctor).

Either way the doctor does not keep anything seeding: before every fix the worker removes the
item's finished torrents from Transmission and keeps the files, so peers never get pieces of a file
the fix changes.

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
          audit job: audit.py --json      fix job: fix.py drop-torrent, then
                                                   fix.py run (basic) or claude -p "/media-doctor …" (AI)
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

## Languages

The doctor follows the languages in `.env`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `AUDIO_LANGUAGES` | `eng` | audio languages, ISO 639-2, most preferred first: `rus,eng` |
| `SUBTITLE_LANGUAGES` | `eng` | subtitle languages, the same way |
| `LANGUAGE_MODE` | `original` | `original`: playback starts on the film's own audio. `dub`: on the first of `AUDIO_LANGUAGES` the file has |
| `METADATA_LANGUAGE`, `METADATA_COUNTRY` | `en`, `US` | what Jellyfin fetches titles, overviews and ratings in |

Every language the doctor knows is in `harvester_api/src/harvester_api/domain/languages.json`:
its ISO 639-2 codes (`ger` and `deu` count as the same language, the first is the one written into
files), its ISO 639-1 code and its name in each UI language. The app refuses to start with a code
that is not there; to support another language, add a line to that file. The
audit can only check the default track in `dub` mode: which track is the original is not in the
tags, so in `original` mode the AI doctor works it out while it remuxes. An item with no audio in
`AUDIO_LANGUAGES` and no subtitles in `SUBTITLE_LANGUAGES` gets `no-preferred-language` (`info`).

The app writes the metadata language and country into Jellyfin's server settings and every library
before each rescan, and only when they differ. Items Jellyfin already has keep their old metadata
until you refresh them in Jellyfin with "Replace all metadata".

## Basic and AI doctor

The basic doctor (`.claude/skills/media-doctor/scripts/fix.py`) does only what has one right answer
and needs no judgment: a flag, a folder name, a move the evidence makes plain. Whatever needs
listening, reading, measuring or looking up a title is left to the AI doctor.

| Problem | Basic (no token) | AI (token) |
| --- | --- | --- |
| `default-audio` (`LANGUAGE_MODE=dub` only) | marks the first of `AUDIO_LANGUAGES` the file has as default with `mkvpropedit` (MKV only) | the same, other containers too |
| `extras-folder` | renames `Extra/`, `Bonus/`… to `extras` | the same |
| `misplaced` marked `fix` | moves the series from `Movies` to `TV_Shows` when its files carry episode numbers | also names it `Show Name (Year)` and merges it into a show already there; tells a film collection from a series |
| junk (`._*`, `.DS_Store`) | deleted while the item is fixed | the same |
| `sidecar-subs`, `sidecar-audio` | needs AI | muxed in after a language, charset and sync check |
| `untagged-audio`, `untagged-subs` | needs AI | language found by listening or reading |
| `dvd-structure`, `bluray-structure` | needs AI | converted to one MKV; an episode disc is split in disc order and its numbering checked against Jellyfin's episode list |
| `disc-image` | needs AI | left with a warning: mounting needs root. Converted once the doctor runs in its own container (#12) |
| `episode-unparsed` | needs AI | renumbered and checked against the episodes Jellyfin knows; specials go to `Season 00` |
| `jellyfin-unmatched`, `series-split`, `series-empty`, `misplaced` marked `review` | shown as a problem, needs AI | the title is worked out from names, tags, runtime, languages and a Jellyfin title lookup, renamed and matched, with a confidence |
| `jellyfin-missing` | shown, nothing to do | rescan; on an old item, the reason Jellyfin skips it is fixed |
| `video-codec` (AV1, Hi10P, anything unusual) | shown as a warning | the same: never re-encoded |
| `unreadable`, `no-audio` | needs AI | diagnosed; the cause goes in the report |
| `no-video`, `incomplete`, `missing` | shown, nothing to do | the same |
| `container`, old codecs that play, `no-preferred-language`, `season-as-series` | not shown (`info`) | the same |
| subtitles out of sync, a different cut included | needs AI | measured with ffsubsync and corrected, in segments for a different cut |
| a dub out of sync | needs AI | constant shift corrected; a stretch that needs a re-encode is left with a warning |
| garbled subtitle text (Cyrillic in Windows-1251 and other legacy encodings) | needs AI | converted to UTF-8 |
| a film that came in parts | needs AI | joined into one file |
| release-group track names, tracks not in the order of the owner's languages | needs AI | named and reordered while the file is remuxed anyway |
| a plausible but wrong Jellyfin match | needs AI | the audit cannot see it; checked while fixing |
| the owner's note on the page | not offered | a correction, usually the real title |

Nothing ever waits for an answer: the AI doctor decides and says how sure it is, and anything the
owner should know is a warning on the item.

The app keeps the same list as `BASIC_FIXES` in `features/library/models.py`, and a test keeps the
two in step. The health page marks each problem in its guide as automatic or "needs AI", and
without a token it offers "Fix this" only where the scripts can help and hides the note box and the
token spend.

## What gets fixed without asking

After a check the app queues a fix for every item the current mode fixes on its own. With AI, that
is every item with a `fix` finding or one of the lossless `review` ones (`default-audio`,
`untagged-audio`, `untagged-subs`, `extras-folder`); without, every item with a basic problem.
Items that are still downloading or gone are skipped.

Each job remembers which problems the item had. The same item with the same problems is not queued
again once a fix has finished, or after two failed runs, so a problem the doctor cannot solve costs
one run and not one a night. The button ignores that rule.

## The report and the owner's note

The worker passes `scripts/media-doctor-report.schema.json` to `claude -p --json-schema`, so a fix
ends in structured fields (outcome, what was wrong, what changed, warnings, how sure the doctor is
of the title, and the error that stopped it, if any) and not prose. The basic doctor prints the
same fields in the same JSON shape as `claude -p`. They are stored in `jobs.report_json` and the
page renders them; `Report` in `models.py` is the same shape and a test keeps the two in step. The
worker adds the torrents it removed to `torrents_dropped`. A report also says where the item is now
(`path`); when the doctor renamed or moved it, the queue files the job under the new path, so the
page and the "tried once" rule follow the item.

The doctor never asks. The page shows a `medium` or `low` title confidence and the warnings on the
item, with a text box. When the renamed item is clean and no longer listed, the box sits under that
run's report in the history. What is typed there, usually the real title, is stored as the `note`
of a new fix job and reaches the agent through the job file.

When a run fails, the page shows the real error: the end of `claude`'s or `fix.py`'s stderr, or the
error the agent reported with the command and path it came from.

Findings marked `info` (old containers and codecs that play everywhere, junk files, season-named
folders, nothing in the owner's languages) never reach the page. They are for an interactive run of the skill.

## What a fix costs

`claude -p --output-format json` reports the tokens used and what they would cost at API list
prices. The worker stores both with the job and the page shows them per run and for the last 30
days. The runs are on the subscription, so the price is an estimate of value and not a bill. Basic
runs cost nothing and show no tokens.

## Pieces

| Piece | Path |
| --- | --- |
| Page, endpoints, queue | `harvester_api/src/harvester_api/features/library/` |
| Worker | `scripts/media-doctor-worker.sh` |
| Basic fixes and torrent removal | `.claude/skills/media-doctor/scripts/fix.py` |
| Worker's side of the queue | `scripts/media-doctor-queue.py` |
| systemd units | `deploy/systemd/media-doctor*.{path,service,timer}` |
| Host setup, safe to re-run | `deploy/install-media-doctor.sh` |
| Download hook | `scripts/torrent-done.sh` |
| Worker's settings and Claude token | the stack's `.env`, under "Media doctor" |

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

That creates the `mediadoctor` user, the data folder, the shared `ffsubsync` venv in `/opt/media-doctor/venv`, a host `transmission-remote`, Claude Code in the
worker's home, and enables `media-doctor.path` and `media-doctor-audit.timer`.

That is enough for the basic doctor. For the AI doctor, make a subscription token on any machine
with a browser:

```shell
claude setup-token
```

Then put it into the stack's `.env` and run `docker compose up -d`, so the page knows AI is on:

```dotenv
CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-…
```

The worker reads `.env` on every run. The app gets only `DOCTOR_AI=true`, never the token. The
token lasts a year; without it, fix jobs run the basic scripts.

## Billing guard

`ANTHROPIC_API_KEY` outranks the subscription token, and in `-p` mode Claude Code uses it without
asking. So the script unsets `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` whatever `.env` holds,
and without `CLAUDE_CODE_OAUTH_TOKEN` it runs the basic scripts and never calls Claude. Do not add `--bare` to the worker's command: bare mode ignores the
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
- Before every fix the worker removes the item's finished torrents from Transmission
  (`torrent-remove` without deleting data). A torrent still downloading is left alone. After a
  basic fix that changed something it asks Jellyfin to rescan before the audit refresh.

## Operating it

| To | Do |
| --- | --- |
| See what the worker did | `journalctl -u media-doctor -e`, or the reports on `/library/health` |
| Run a check now | the button, or `curl -X POST http://127.0.0.1:$HTTP_PORT/library/audit` |
| Change the model | `MEDIA_DOCTOR_MODEL=` in `.env` (default `sonnet`) |
| Change the per-fix time limit | `MEDIA_DOCTOR_FIX_TIMEOUT=` in `.env` (default `30m`) |
| Move the nightly check | `MEDIA_DOCTOR_AUDIT_AT=` in `.env` (default `04:30`), then re-run the install script |
| Stop the worker, checks and fixes alike | `sudo systemctl disable --now media-doctor.path` |
| Stop the nightly check | `sudo systemctl disable --now media-doctor-audit.timer` |
| Pick up changed unit files | re-run the install script |

## What has been run for real

Done by hand on 2026-10-07, as `mediadoctor` inside the unit's sandbox where it mattered: a full
check through the queue; muxing loose audio into a seeded film, dropping its torrent with
`transmission-remote -r`; moving a series from `Movies` to `TV_Shows` with
`--move` and renaming its folder and episodes with `tr-rename.sh`, still seeding. That way of keeping
torrents seeding has since been dropped (see the top of this page and #45).

Not yet run: a fix job with Claude itself (needs the token), the skill's Jellyfin
`RemoteSearch/Apply` recipe, and the basic worker path (`fix.py`) against a real Transmission.

## Still open

- **Being told**: results show only on the health page; nothing pushes a notification.
- Check that the plan's terms allow unattended `claude -p` use. As of October 2026 it counts
  against the plan's normal limits.
