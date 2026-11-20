# Naming and Jellyfin identity

Jellyfin decides what a film or series is from its path, and Infuse shows that decision. Names
matter only as far as they change it. The audit prints Jellyfin's verdict beside each item
(`jellyfin: Easy A (2010) tmdb:37735`); read it against the folder name — a confident match to the
wrong title is as bad as no match and only a reader can spot it.

Contents: what Jellyfin wants · renaming · in the wrong library · wrong or missing match · one show
in several folders ·
episode numbers · extras · after any rename.

## What Jellyfin wants

```text
Movies/Title (Year).mkv
TV_Shows/Show Name (Year)/Season 01/Show Name S01E01.mkv
TV_Shows/Show Name (Year)/Season 00/Show Name S00E01.mkv        specials
TV_Shows/Show Name (Year)/extras/Opening.mkv                    not an episode
```

- The title is what TMDB calls it. Transliterated Russian (`Shou.Trumana`, `Superperchi`) and
  abbreviations (`HB`, `ПМ_Противостояние`) are what Jellyfin fails on; release tags and dots are
  mostly harmless.
- The year disambiguates remakes and same-named titles. Always include it when you rename.
- `[tmdbid-37165]` anywhere in a film's file name or a show's folder name forces the match. Use it
  when the right title still mismatches — a remake, a title shared by several works.
- A season folder may keep its release name (`Parks.and.Recreation.S03.1080p…`); Jellyfin takes the
  season from the `SxxEyy` in the episode files. The top-level folder is the one that counts.

Find the TMDB id with the key the stack already has (in the environment on an unattended run, in
the stack's `.env` otherwise):

```bash
KEY=${TMDB_API_KEY:-$(grep '^TMDB_API_KEY=' /opt/media-harvester/.env | cut -d= -f2)}
curl -sG "https://api.themoviedb.org/3/search/movie" --data-urlencode "query=The Truman Show" \
  -d "year=1998" -d "api_key=$KEY" | jq -r '.results[:5][] | [.id, .title, .release_date] | @tsv'
```

Use `search/tv` with `first_air_date_year` for series. When the file name does not say what the
title is, look inside before searching: the `title` tag (`ffprobe -show_entries format_tags=title`),
the duration, the audio languages, the episode count. If it is still not clear, ask — a confident
wrong rename is worse than an unmatched item.

## Renaming

Check the audit's torrent id first.

**Seeded** — let Transmission do it, so the torrent follows:

```bash
T="transmission-remote 127.0.0.1:9091"
R=/opt/media-harvester/.claude/skills/media-doctor/scripts/tr-rename.sh
$T -t ID -f                                            # the torrent's own file paths
$R ID "Old.Release.Name" "Title (Year)"                # rename the top folder or file
$R ID "Title (Year)/ep01.mkv" "Show S01E01.mkv"        # a file inside, after the folder rename
$T -t ID --move "/mnt/external_ssd/TV_Shows/Show Name (Year)"  # move the torrent under another folder
```

The host's `transmission-remote` is 3.00 and has no rename option, so `tr-rename.sh` calls the RPC
directly. Its second argument is the path inside the torrent, starting with the torrent's name; the
third is a bare name, not a path. It prints Transmission's verdict and fails on anything but
`success` (a wrong path comes back as `Invalid argument`). Rename the top folder first: the paths of
the files inside change with it. After each change confirm with `$T -t ID -f` and `ls` that both
Transmission and the disk agree, and that `$T -t ID -i` still says 100% — if it drops, run
`$T -t ID -v` to re-verify. Torrent ids are renumbered when Transmission restarts; take the id from
a fresh audit or `$T -l`, not from memory. Transmission runs in a container that sees the disk at the same
`/mnt/external_ssd` path as the host, so paths need no translation.

**Not seeded** — plain `mv`.

A film in its own folder with nothing else worth keeping becomes a flat file: move the video up to
`Movies/Title (Year).mkv`. For a seeded single-file-in-a-folder torrent, renaming the folder is
enough; do not flatten it, since the folder is part of the torrent.

## In the wrong library

`misplaced`: a series sitting in `Movies`, or a film in `TV_Shows`. It happens because the
harvester files a grab by the film/series choice on its search page, which is easy to leave on the
wrong one, and because anything added to Transmission by hand lands in its default directory,
`TV_Shows`. The two folders are separate
Jellyfin libraries with fixed types, so nothing inside the item can fix it — it has to move.

The audit marks it `fix` when the evidence is plain (numbered episode files, or four or more
videos in one folder, under `Movies`) and
`review` when it is a guess: a single unnumbered video in `TV_Shows` is usually a film, but can be
a one-off special or the first episode of something. Settle a `review` by looking the title up on
TMDB (`search/movie` and `search/tv`) and by the runtime; ask only if both come back plausible.

Moving is lossless and keeps seeding:

```bash
$T -t ID --move /mnt/external_ssd/TV_Shows        # seeded: Transmission moves its own data
mv "/mnt/external_ssd/Movies/Item" /mnt/external_ssd/TV_Shows/   # not seeded
```

Both libraries are on the same disk, so this is instant. Then give it the shape its new library
expects, because a bare move only trades one problem for another:

- Series arriving in `TV_Shows`: a top-level `Show Name (Year)/` folder with the episodes under
  it. If the show already has a folder there, move this season into it rather than creating a
  second one (see "One show in several folders").
- Film arriving in `Movies`: a flat `Title (Year).mkv`, or the renamed folder if it is seeded.

After the rescan the item should appear in the right library, and its stale entry in the other one
should be gone — check both with the audit.

## Wrong or missing match

In order of preference:

1. **Rename to the TMDB title and year.** It survives a Jellyfin rebuild, and it fixes the cause.
2. **Add `[tmdbid-N]`** when the correct name still mismatches.
3. **Set the identity through the API** when the path must not change:

   ```bash
   JF=http://127.0.0.1:8096/jellyfin
   JK=${JELLYFIN_API_KEY:-$(grep '^JELLYFIN_API_KEY=' /opt/media-harvester/.env | cut -d= -f2)}
   JA="Authorization: MediaBrowser Token=\"$JK\""
   curl -s -H "$JA" "$JF/Items?recursive=true&includeItemTypes=Movie,Series&fields=Path,ProviderIds" \
     | jq -r '.Items[] | [.Id, .Name, .ProviderIds.Tmdb, .Path] | @tsv' | grep -F "Shou.Trumana"
   curl -s -X POST -H "$JA" -H 'Content-Type: application/json' \
     "$JF/Items/RemoteSearch/Apply/$ITEM_ID?replaceAllImages=true" \
     -d '{"Name":"The Truman Show","ProductionYear":1998,"ProviderIds":{"Tmdb":"37165"}}'
   ```

   Use `RemoteSearch/Apply`, not a plain item update: updating `ProviderIds` alone sets the id but
   tends to leave the old display name and artwork. Jellyfin sees the library under `/media/…`, not
   `/mnt/external_ssd/…`. The API lives under the `/jellyfin` prefix and only accepts the key in
   that `Authorization` header — `X-Emby-Token` and `?api_key=` get a 401 on Jellyfin 12.

`jellyfin-missing` on something that finished downloading minutes ago just means the scan has not
run — trigger it and re-audit. On an older item it means Jellyfin cannot treat it as media at all
(disc image, unreadable file, no video); fix that, the name is not the issue.

## One show in several folders

`series-split`: each top-level folder under `TV_Shows` becomes its own series record, and no TMDB
id merges them. Only the directory layout does.

Make one `TV_Shows/Show Name (Year)/` and move every season under it. Seeded seasons move with
`--move` (their folder keeps its release name, which is fine); unseeded ones with `mv`, renamed to
`Season NN`. A season pack that is a torrent of loose episode files with no folder of its own
cannot be nested without renaming every file through Transmission — do it, or leave that torrent
and say why.

Afterwards check the series actually has seasons — a restructure can leave a record with
`ChildCount: 0` that Infuse reports as "unexpected server response":

```bash
curl -s -H "$JA" "$JF/Shows/$SERIES_ID/Seasons" | jq '.Items | length'
```

If it is 0 after a completed rescan, refresh that one item:
`curl -s -X POST -H "$JA" "$JF/Items/$SERIES_ID/Refresh?Recursive=true&MetadataRefreshMode=FullRefresh&ImageRefreshMode=FullRefresh"`
and check again. Old records for the folders that no longer exist disappear on the rescan.

## Episode numbers

`episode-unparsed` means a file has neither `S01E02` nor `1x02` in its name, so Jellyfin guesses or
skips it. Rename to `Show Name S01E02.mkv`, keeping any episode title after it. Work out the
numbering from what is there — a bare `02`, `Ep 2`, `Серия 2`, absolute numbering across seasons —
and check the episode count against TMDB's season
(`/3/tv/<id>/season/<n>` → `.episodes | length`). When the counts disagree (double episodes, a
different broadcast order, specials mixed in), ask rather than force a mapping.

Many renames: generate the full old → new list, show it, then apply it with a loop. Do not hand-type
dozens of commands.

## Extras

Jellyfin treats every video in a show folder as an episode unless it sits in a folder named
`extras`, `specials`, `featurettes`, `trailers`, `interviews`, `shorts`, `scenes`,
`behind the scenes` or `deleted scenes`. `extras-folder` flags near-misses like `Extra/` or
`Bonus/`: rename the folder to `extras` (through Transmission if seeded). Loose openings, endings
and samples in the season folder go into `extras/` too.

## After any rename

Trigger the rescan, wait for it, re-run the audit on the item, and confirm Jellyfin's name and, for a
series, that its seasons are still there.
