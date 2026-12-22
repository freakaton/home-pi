# Running media-doctor unattended

The `media-doctor` skill (`.claude/skills/media-doctor/`) checks and repairs library items. It runs
in its own container, `media-doctor`, next to the rest of the stack:

1. **After every download** — the torrent-done hook queues a fix job for the finished item.
2. **After every check** — a full check runs from the "Check the library now" button on
   `/library/health` ("Library Doctor"). When it finishes, every item the doctor can fix
   losslessly is queued on its own.
3. **By hand** — the page lists what the last check found; "Fix this" asks the doctor to try an
   item it would not touch on its own. An item the doctor could not finish, or whose title it
   guessed, shows its warnings. Every item has a box to say what is wrong, and a form at the top
   takes the same for anything in the library, clean or not; what is typed goes back to it with a
   new run.

A fix runs in one of two modes, picked by `DOCTOR_AUTH` in `.env`: **basic** (`off`, plain
scripts, no account needed) or **AI** (headless Claude Code, signed in with a Claude subscription
token or an API key). See [Basic and AI doctor](#basic-and-ai-doctor) and
[Signing in](#signing-in).

Either way the doctor does not keep anything seeding: before every fix the worker removes the
item's finished torrents from Transmission and keeps the files, so peers never get pieces of a file
the fix changes.

## The shape

```text
torrent finishes ─► scripts/torrent-done.sh ─┐
"Fix this" on /library/health ───────────────┼─► harvester-api adds a row to the jobs table
"Check the library now" ─────────────────────┤   in data/media-doctor/doctor.db and touches
a finished check (POST /library/autofix) ────┘   data/media-doctor/wake
                                                                       │
                        media-doctor container: scripts/media-doctor-watch.sh sees `wake`
                                                                       │
                                           scripts/media-doctor-worker.sh, one job at a time
          audit job: audit.py --json      fix job: fix.py drop-torrent, then
                                                   fix.py run (basic) or claude -p "/media-doctor …" (AI)
                                                                       │
                              scripts/media-doctor-queue.py writes the result back to doctor.db
                                                                       │
                                              /library/health reads doctor.db
```

The app never runs ffmpeg and never mounts the library. It and the doctor share one SQLite file
through `$DATA_ROOT/data` (`/data` in both containers). All work on media happens in the doctor's
container, which sees the library at `/media` like Transmission and Jellyfin, so a path means the
same thing everywhere.

The watch loop checks for `wake` every few seconds and runs the worker, which removes `wake` and
works through the queue until it is empty. On start it runs the worker once, so jobs queued while
the container was down are not lost, and a job it was killed in the middle of is marked failed.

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

Both containers run as `PUID:PGID`, so they write the file as the same user.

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

| Problem | Basic (`off`) | AI (`subscription`, `api_key`) |
| --- | --- | --- |
| `default-audio` (`LANGUAGE_MODE=dub` only) | marks the first of `AUDIO_LANGUAGES` the file has as default with `mkvpropedit` (MKV only) | the same, other containers too |
| `extras-folder` | renames `Extra/`, `Bonus/`… to `extras` | the same |
| `misplaced` marked `fix` | moves the series from `Movies` to `TV_Shows` when its files carry episode numbers | also names it `Show Name (Year)` and merges it into a show already there; tells a film collection from a series |
| junk (`._*`, `.DS_Store`), `part-leftovers` (`.part` files of parts a finished torrent skipped) | deleted while the item is fixed | the same |
| `sidecar-subs`, `sidecar-audio` | needs AI | muxed in after a language, charset and sync check |
| `untagged-audio`, `untagged-subs` | needs AI | language found by listening or reading |
| `dvd-structure`, `bluray-structure` | needs AI | converted to one MKV; an episode disc is split in disc order and its numbering checked against Jellyfin's episode list |
| `disc-image` | needs AI | unpacked with 7-Zip and converted like a DVD or Blu-ray folder |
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
| the owner's note on the page | not offered | what is wrong or what to do, in the owner's words |

An item is `incomplete` while a torrent that owns it is still downloading, going by Transmission's
progress on the files it wants. `.part` files alone don't make it incomplete: a finished torrent
leaves them for files it skipped. Only when Transmission can't be read, or no complete video is
there, do `.part` files keep the item `incomplete`.

Nothing ever waits for an answer: the AI doctor decides and says how sure it is, and anything the
owner should know is a warning on the item.

The app keeps the same list as `BASIC_FIXES` in `features/library/models.py`, and a test keeps the
two in step. The health page marks each problem in its guide as automatic or "needs AI", and
with `DOCTOR_AUTH=off` it offers "Fix this" only where the scripts can help and hides the note
box and the token spend.

## What gets fixed without asking

After a check the app queues a fix for every item the current mode fixes on its own. With AI, that
is every item with a `fix` finding or one of the lossless `review` ones (`default-audio`,
`untagged-audio`, `untagged-subs`, `extras-folder`); without, every item with a basic problem.
Items that are still downloading or gone are skipped.

Each job remembers which problems the item had. The same item with the same problems is not queued
again once a fix has finished, or after two failed runs, so a problem the doctor cannot solve costs
one run and not one after every check. The button ignores that rule.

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
item. The owner can say what is wrong in three places: the box on a listed item, the box under a
run's report in the history when the item is no longer listed, and the form at the top of the page,
which takes any item of the last check. The text is stored as the `note` of a new fix job and
reaches the agent through the job file, together with the item's last report (`previous`), so a short
answer to that report makes sense. A note written while the item is being fixed queues another run.

When a run fails, the page shows the real error: the end of `claude`'s or `fix.py`'s stderr, or the
error the agent reported with the command and path it came from.

Findings marked `info` (old containers and codecs that play everywhere, junk files, season-named
folders, nothing in the owner's languages) never reach the page. They are for an interactive run of the skill.

## What a fix costs

`claude -p --output-format json` reports the tokens used and what they cost at API list prices.
The worker stores both with the job and the page shows them per run and for the last 30 days.
Basic runs cost nothing and show no tokens.

What that price means depends on how the doctor signs in:

| `DOCTOR_AUTH` | What a fix costs |
| --- | --- |
| `subscription` | Nothing extra. Runs count against the plan's usage limits like any other Claude Code use, and the price on the page is only what the same tokens would cost on the API. |
| `api_key` | About the price on the page, billed to the API key's Console account. Remuxing a disc or syncing subtitles takes many more turns than flipping a default track, so a busy night of downloads costs more than a quiet one. Set a spend limit in the Console. |

## Pieces

| Piece | Path |
| --- | --- |
| Page, endpoints, queue | `harvester_api/src/harvester_api/features/library/` |
| Image | `harvester_api/Dockerfile`, target `doctor` |
| Container | `media-doctor` in `docker-compose.yml` |
| Watch loop, the container's command | `scripts/media-doctor-watch.sh` |
| Worker | `scripts/media-doctor-worker.sh` |
| Basic fixes and torrent removal | `.claude/skills/media-doctor/scripts/fix.py` |
| Worker's side of the queue | `scripts/media-doctor-queue.py` |
| Download hook | `scripts/torrent-done.sh` |
| Worker's settings and Claude credential | the stack's `.env`, under "Media doctor" |

A job goes `queued` → `running` → `done` or `failed`. A job the worker was killed in the middle of
is marked failed on the next start. Asking for the same item twice while it waits keeps one job.

## Setting it up

Nothing to install: `docker compose up -d --build` builds and starts `media-doctor` with the rest
of the stack. Its image is the app's Python base plus ffmpeg, mkvtoolnix, ffsubsync (in
`/opt/media-doctor/venv`), 7-Zip, jq, sqlite3, transmission-remote and Claude Code. Claude Code and
ffsubsync are pinned by `CLAUDE_CODE_VERSION` and `FFSUBSYNC_VERSION` in the Dockerfile.

That is enough for the basic doctor. For the AI doctor, see [Signing in](#signing-in).

## Signing in

`DOCTOR_AUTH` in `.env` picks the one credential the AI doctor uses:

| `DOCTOR_AUTH` | Credential | Where it comes from |
| --- | --- | --- |
| `off` (default) | none: basic scripts only | |
| `subscription` | `CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token` on any machine with a browser and a Claude plan; lasts a year |
| `api_key` | `ANTHROPIC_API_KEY` | an API key from the Claude Console; billed per token |

For example, with an API key:

```dotenv
DOCTOR_AUTH=api_key
ANTHROPIC_API_KEY=sk-ant-api03-…
```

Then run `docker compose up -d`. Only `media-doctor` gets the credential. The app gets only
`DOCTOR_AUTH`, so the page knows whether AI is on and whether fixes are billed.

If the chosen credential is empty, or `DOCTOR_AUTH` holds anything else, every fix job fails with
that reason on the health page and in `docker compose logs media-doctor`. The worker never falls
back to the basic scripts or to the other credential. Checks still run, and these failures do not
count toward the two tries an item gets, so the fixes come back once the credential is set.

Whether a plan's or the API's terms allow this kind of unattended use is for each user to check
against Anthropic's current terms; this project does not decide it for you.

## Billing guard

`ANTHROPIC_API_KEY` outranks the subscription token, and in `-p` mode Claude Code uses it without
asking. So before any job the worker unsets every credential `DOCTOR_AUTH` did not pick, and
`ANTHROPIC_AUTH_TOKEN` always: an API key left in `.env` never bills a `subscription` run, and with
`off` Claude is never called. Do not add `--bare` to the worker's command: bare mode ignores the
subscription token and does not load skills. Auto-update is off in the image
(`DISABLE_AUTOUPDATER=1`), so Claude Code changes only when `CLAUDE_CODE_VERSION` in the Dockerfile
does.

## What the worker may do

Fix jobs run with permission prompts off, so the limits come from the container:

- It runs as `PUID:PGID`, the library owner, at half the CPU weight of the other services, with every capability dropped, `no-new-privileges`, no
  docker socket and no published ports.
- Its root filesystem is read-only. It can write only to the library (`/media`), the app's data
  folder (`/data`, which holds `media-doctor/` and Claude Code's home in `media-doctor/home`) and a
  `/tmp` in memory. It cannot edit the scripts, the skill or the hook.
- It gets only the `.env` values it uses: the Claude token and the `MEDIA_DOCTOR_*` settings. It
  reads the Jellyfin key the app generated from `/data/keys`, which also holds the Prowlarr key.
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
| See what the worker did | `docker compose logs media-doctor`, or the reports on `/library/health` |
| Run a check now | the button, or `curl -X POST http://127.0.0.1:$HTTP_PORT/library/audit` |
| Change the model | `MEDIA_DOCTOR_MODEL=` in `.env` (default `sonnet`), then `docker compose up -d` |
| Change the per-fix time limit | `MEDIA_DOCTOR_FIX_TIMEOUT=` in `.env` (default `30m`), then `docker compose up -d` |
| Stop the worker, checks and fixes alike | `docker compose stop media-doctor`; jobs wait in the queue |
| Run the skill by hand | `docker exec -it media-doctor claude`, or see "Running commands" in the skill |

## What has been run for real

Done by hand on 2026-10-07, as `mediadoctor` inside the unit's sandbox where it mattered: a full
check through the queue; muxing loose audio into a seeded film, dropping its torrent with
`transmission-remote -r`; moving a series from `Movies` to `TV_Shows` with
`--move` and renaming its folder and episodes with `tr-rename.sh`, still seeding. That way of keeping
torrents seeding has since been dropped (see the top of this page and #45).

Not yet run: a fix job with Claude itself (needs a credential), the skill's Jellyfin
`RemoteSearch/Apply` recipe, and the basic worker path (`fix.py`) against a real Transmission.

## Still open

- **Being told**: results show only on the health page; nothing pushes a notification.
