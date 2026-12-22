# Naming and Jellyfin identity

Jellyfin decides what a film or series is from its path, and Infuse shows that decision. Names
matter only as far as they change it. The audit prints Jellyfin's verdict beside each item
(`jellyfin: Nosferatu (1922) tmdb:653`); read it against the folder name — a confident match to the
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

- The title is what Jellyfin's lookup calls it. Transliterated Russian (`Noch.zhivykh.mertvetsov`,
  `Bronenosets.Potemkin`) and abbreviations (`NOTLD`, `ЧСК_Вертов`) are what Jellyfin fails on;
  release tags and dots are mostly harmless.
- The year disambiguates remakes and same-named titles. Always include it when you rename.
- `[tmdbid-653]` anywhere in a film's file name or a show's folder name forces the match. Use it
  when the right title still mismatches — a remake, a title shared by several works.
- A season folder may keep its release name (`Sherlock.Holmes.1954.S01.1080p…`); Jellyfin takes the
  season from the `SxxEyy` in the episode files. The top-level folder is the one that counts.

Look a title up through Jellyfin, which searches TMDB with its own key, so no TMDB account is
needed. The Jellyfin URL and key are in the container's environment:

```bash
JF=${JELLYFIN_URL:-http://jellyfin:8096/jellyfin}
JK=${JELLYFIN_API_KEY:-$(cat "${DATA_DIR:-/data}/keys/jellyfin-api-key")}
JA="Authorization: MediaBrowser Token=\"$JK\""
curl -s -X POST -H "$JA" -H 'Content-Type: application/json' "$JF/Items/RemoteSearch/Movie" \
  -d '{"SearchInfo":{"Name":"Night of the Living Dead","Year":1968}}' \
  | jq -r '.[:5][] | [.ProviderIds.Tmdb, .Name, .ProductionYear, .Overview[:80]] | @tsv'
```

Use `Items/RemoteSearch/Series` for series. Leave `Year` out when you do not know it. The API lives
under the `/jellyfin` prefix and only accepts the key in that `Authorization` header —
`X-Emby-Token` and `?api_key=` get a 401 on Jellyfin 12. When the file name does not say what the
title is, look inside before searching: the `title` tag (`ffprobe -show_entries format_tags=title`),
the duration, the audio languages, the episode count. If it is still not clear, take the most likely
match, give it `low` confidence and say in the warnings what makes you unsure (SKILL.md, "Identity
is yours to decide").

## Renaming

Plain `mv`. Nothing is kept seeding (SKILL.md, "Torrents"), so there is nothing to keep in step
with Transmission.

A film in its own folder with nothing else worth keeping becomes a flat file: move the video up to
`Movies/Title (Year).mkv`.

## In the wrong library

`misplaced`: a series sitting in `Movies`, or a film in `TV_Shows`. It happens because the
harvester files a grab by the film/series choice on its search page, which is easy to leave on the
wrong one, and because anything added to Transmission by hand lands in its default directory,
`TV_Shows`. The two folders are separate
Jellyfin libraries with fixed types, so nothing inside the item can fix it — it has to move.

The audit marks it `fix` when the evidence is plain (numbered episode files, or four or more
videos in one folder, under `Movies`) and
`review` when it is a guess: a single unnumbered video in `TV_Shows` is usually a film, but can be
a one-off special or the first episode of something. Settle a `review` by looking the title up with
both `Items/RemoteSearch/Movie` and `Items/RemoteSearch/Series` and by the runtime. If both come
back plausible, go by the runtime and the episode count and mark the title `medium` or `low`.

Moving is lossless:

```bash
mv "$MEDIA_ROOT/Movies/Item" "$MEDIA_ROOT/TV_Shows/"
```

Both libraries are on the same disk, so this is instant. Then give it the shape its new library
expects, because a bare move only trades one problem for another:

- Series arriving in `TV_Shows`: a top-level `Show Name (Year)/` folder with the episodes under
  it. If the show already has a folder there, move this season into it rather than creating a
  second one (see "One show in several folders").
- Film arriving in `Movies`: a flat `Title (Year).mkv`.

After the rescan the item should appear in the right library, and its stale entry in the other one
should be gone — check both with the audit.

## Wrong or missing match

In order of preference:

1. **Rename to the title and year the lookup found.** It survives a Jellyfin rebuild, and it fixes
   the cause.
2. **Add `[tmdbid-N]`** when the correct name still mismatches.
3. **Set the identity through the API** when the path must not change:

   ```bash
   curl -s -H "$JA" "$JF/Items?recursive=true&includeItemTypes=Movie,Series&fields=Path,ProviderIds" \
     | jq -r '.Items[] | [.Id, .Name, .ProviderIds.Tmdb, .Path] | @tsv' | grep -F "Noch.zhivykh.mertvetsov"
   curl -s -X POST -H "$JA" -H 'Content-Type: application/json' \
     "$JF/Items/RemoteSearch/Apply/$ITEM_ID?replaceAllImages=true" \
     -d '{"Name":"Night of the Living Dead","ProductionYear":1968,"ProviderIds":{"Tmdb":"10331"}}'
   ```

   Apply what the lookup returned. Use `RemoteSearch/Apply`, not a plain item update: updating
   `ProviderIds` alone sets the id but tends to leave the old display name and artwork. Jellyfin
   sees the library under `/media/…`, not `$MEDIA_ROOT/…`.

`jellyfin-missing` on something that finished downloading minutes ago just means the scan has not
run — trigger it and re-audit. On an older item it means Jellyfin cannot treat it as media at all
(disc image, unreadable file, no video); fix that, the name is not the issue.

## One show in several folders

`series-split`: each top-level folder under `TV_Shows` becomes its own series record, and no TMDB
id merges them. Only the directory layout does.

Make one `TV_Shows/Show Name (Year)/` and move every season under it with `mv`, renamed to
`Season NN`. A season pack of loose episode files with no folder of its own goes into a new
`Season NN` folder.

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
then rescan and check it against what Jellyfin pulled for each episode:

```bash
curl -s -H "$JA" "$JF/Shows/$SERIES_ID/Episodes?fields=Path,ProviderIds,Overview" \
  | jq -r '.Items[] | [.ParentIndexNumber, .IndexNumber, .ProviderIds.Tmdb // "-", .Name, .Path] | @tsv'
```

An episode without a TMDB id is a number TMDB does not have for that season: the count or the
order is off (double episodes, a different broadcast order, specials mixed in). Read it only once
the series itself has a TMDB id and the rescan has finished; before that every episode lacks one.
Compare the episode titles and overviews with what the files hold, renumber, file specials under
`Season 00`, rescan and check again. Say in the warnings which episodes you were unsure of.

Two traps:

- A season that starts at `1x00` with the pilot is shifted by one: the pilot is `S01E01` on TMDB and
  every later episode of that season moves up. The audit calls `1x00` numbered, and each shifted
  episode still gets a TMDB id, so only the titles give it away. Compare them for every season.
- One file with two episodes (`17-18`, `9x19-20`) is `Show Name S06E17-E18.mkv`.

A film inside a show's folder goes to `Movies` as its own `Title (Year).mkv`. When two cuts of it are
there, keep both: `Title (Year)/Title (Year) - Director's Cut.mkv` and `… - Theatrical Cut.mkv`. A
folder of bonus clips stays with what it belongs to, renamed to `extras`: a season's in its own
`Season NN/extras/`, a film's in `extras/` inside a `Movies/Title (Year)/` folder.

Many renames: generate the full old → new list, show it, then apply it with a loop. Do not hand-type
dozens of commands.

## Extras

Jellyfin treats every video in a show folder as an episode unless it sits in a folder named
`extras`, `specials`, `featurettes`, `trailers`, `interviews`, `shorts`, `scenes`,
`behind the scenes` or `deleted scenes`. `extras-folder` flags near-misses like `Extra/` or
`Bonus/`: rename the folder to `extras`. Loose openings, endings
and samples in the season folder go into `extras/` too.

## After any rename

Trigger the rescan, wait for it, re-run the audit on the item, and confirm Jellyfin's name and, for a
series, that its seasons are still there.
