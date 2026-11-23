# Tracks, containers and playback

Contents: inspect · mux loose subtitles and audio · a season with per-episode sidecars · subtitle
text encoding · flags and tags without remuxing · films that arrived in parts · containers · "it will not play".

## Inspect

```bash
mkvmerge -J "$FILE" |
  jq -r '.tracks[] | [.id, .type, .codec, .properties.language, .properties.track_name, .properties.default_track] | @tsv'
```

mkvmerge reads AVI, MP4 and most other containers too, so this works before a remux. For anything
it cannot open use `ffprobe -v error -show_streams`. Note that `ffprobe` has no `-t`; limit it with
`-read_intervals "<seconds>%+#<packets>"`. With `-v error` a bad option fails silently and returns
zero packets, which looks exactly like "this file has no subtitles".

## Mux loose subtitles and audio

Releases often ship a dub as `.mka`/`.ac3`/`.dts` and subtitles as `.srt`/`.ass` beside the
video, sometimes in folders named after the language (`Rus sound/`, `sub/rus/`, `sub/eng/`). Players only find them by
luck. Put them inside. The example is a Russian owner in `dub` mode (`AUDIO_LANGUAGES=rus`,
`SUBTITLE_LANGUAGES=rus,eng`); order and flag tracks by the owner's own settings (SKILL.md):

```bash
mkvmerge -o "$WORK/Title (Year).mkv" \
  --track-order 1:0,0:1,0:0,2:0,3:0 \
  --default-track-flag 1:no "$DIR/film.mkv" \
  --language 0:rus --track-name 0:"Дубляж" --default-track-flag 0:yes "$DIR/film - Rus.dts" \
  --language 0:rus --track-name 0:"Русские" --sub-charset 0:windows-1251 "$DIR/sub/rus/film.srt" \
  --language 0:eng --track-name 0:"English" "$DIR/sub/eng/film.srt"
```

- Options apply to the file that follows them. `--track-order` is `fileIndex:trackId`, files
  numbered from 0 in command order; video first, then the audio that should play first, then the rest.
- Only one audio track should carry the default flag. Clear it on the track that had it
  (`--default-track-flag ID:no` on the main file) when another one takes over.
- Name tracks for a person choosing from a menu: the studio or voice for dubs ("Дубляж ОРТ",
  "VO Гаврилов"), the language for originals. File names like `Noch_zhivykh_…_Original_eng.ac3` tell
  you what each one is.
- Choosing among loose subtitles: when the same text ships as both `.srt` and `.ass`, mux one — the
  `.ass` if it carries real styling (anime typesetting), otherwise the `.srt`. A folder called
  `Надписи` (signs) holds translations of on-screen text only; mux it as its own track named
  "Надписи", and set `--forced-display-flag 0:yes` on it when the default audio is in the same
  language. Other languages have the same thing as "Signs", "Forced" or "Schilder".
- Measure sync before muxing a subtitle that did not come embedded in this exact file — see
  `subtitle-sync.md`. Loose subtitles are the usual source of "embedded but out of sync".
- Loose audio can be off too, cut for another release. Do not judge that from the loose file:
  for a raw `.dts`/`.ac3` ffprobe's `format=duration` is a guess from the nominal bitrate and has
  been two minutes short on a track that was exactly right. Mux first, then compare the per-track
  durations mkvmerge wrote into the result:

  ```bash
  ffprobe -v error -show_entries stream=index,codec_name:stream_tags=language,DURATION -of csv=p=0 "$OUT" < /dev/null
  ```

  Tracks within a second or two of the video are fine. A larger gap means the track comes from
  another cut or frame rate: measure and shift it as in `subtitle-sync.md` ("Audio that is out of
  sync"). If only a re-encode would fix it, leave that track out and say so in the warnings.

Afterwards the track list must show every track you intended and nothing dropped, and the durations
must match the source.

## A season with per-episode sidecars

Anime releases in particular ship every episode's dub and subtitles as separate files that share
the episode's exact base name, grouped by who made them:

```text
Show 01 [BDRip].mkv
RUS Sound/StudioA/Show 01 [BDRip].mka
RUS Sound/StudioB/Show 01 [BDRip].mka
RUS Subs/Show 01 [BDRip].ass
```

Pair files by base name, and take the track name from the folder ("StudioA", "StudioB"). Work out
the mkvmerge command on one episode, check the result, then run the same command over the season in
a loop — every episode must come out with the same track layout. Before the loop, confirm each
episode has all of its sidecars; a dub that covers only some episodes is common, and a season where
track 1 is a dub in some episodes and the original in others is worse than no default at all. Fonts
shipped beside `.ass` subtitles (`Fonts/*.ttf`, `*.otf`) go in with `--attach-file`, or the
typesetting falls back to a default font.

This is a long job on the Pi's disk: run it detached and name the outputs `Show Name S01E01.mkv`
as you go, so the season does not need a second pass for naming.

## Subtitle text encoding

Text subtitles that are not UTF-8 turn into garbage in the player. The common case is Cyrillic:
Russian, Ukrainian and Bulgarian `.srt` files are usually Windows-1251, which `file -i` wrongly calls
iso-8859-1. Other scripts have their own legacy encodings (Windows-1250 for Central European,
Windows-1253 for Greek, Shift-JIS for Japanese). Decide by test, not by guess; for Cyrillic:

```bash
iconv -f utf-8 -t utf-8 "$SUB" > /dev/null 2>&1 && echo utf-8 || iconv -f cp1251 -t utf-8 "$SUB" | head -20
```

Valid UTF-8 essentially never happens by accident, so if the first command succeeds it is UTF-8
(a BOM is fine). Otherwise read the cp1251 conversion — readable Cyrillic confirms it — and pass
`--sub-charset 0:windows-1251` for that file. Check each file separately; one release can mix both.

To repair garbled subtitles already inside a file: `mkvextract` the track, find the encoding the
same way (for Cyrillic try `cp1251`, then `koi8-r`, `cp866`), convert with `iconv`, and replace the track as
shown in `subtitle-sync.md` under "Apply".

## Flags and tags without remuxing

When only metadata is wrong — default flags, a missing language, an ugly track name — edit in place.
It takes a second regardless of file size:

```bash
mkvpropedit "$FILE" \
  --edit track:a2 --set language=rus --set flag-default=1 --set name="Дубляж" \
  --edit track:a1 --set flag-default=0
```

`track:a2` is the second audio track, `track:s1` the first subtitle track (1-based, per type).
Setting `language` updates the IETF language tag as well. Only for MKV. Batch every metadata fix
for a file into one edit. Untagged tracks need you to find out
what they are first: listen to ten seconds (`ffmpeg -ss 600 -t 10 -map 0:a:N`) or read the subtitle
text; do not guess from track order.

## Films that arrived in parts

A film or OVA split into several files is one film. Give every part the same track layout first
(mux each part's loose audio and subtitles into it, same order, same codecs), then append:

```bash
mkvmerge -o "$WORK/Title (Year).mkv" part1.mkv + part2.mkv + part3.mkv
```

Appending is lossless and chapters carry through, but mkvmerge refuses or misbehaves when the track
layouts differ — fix the parts, not the append.

## Containers

`.mkv`, `.mp4` and `.m4v` are fine as they are. Do not remux an MP4 just to make it an MKV. Remux
when something has to be added (MP4 and AVI cannot hold the tracks properly) or when the container
itself is the problem.

```bash
mkvmerge -o "$WORK/out.mkv" "$IN"
```

- Compare track counts and durations before and after. mkvmerge drops what it cannot carry instead
  of failing; MP4 timed-text subtitles are the usual casualty. If something is dropped, extract it
  with ffmpeg (`-map 0:s:0 sub.srt`) and mux it in as a separate file.
- AVI with VBR MP3 audio can drift after a remux; check that audio and video durations still agree.
- When mkvmerge cannot read a container at all (`.wmv`, `.rm`, `.flv`), try
  `ffmpeg -fflags +genpts -i "$IN" -map 0 -c copy "$WORK/out.mkv"`. If the codec inside is one MKV
  cannot hold, it is a re-encode, which is the next section.

`.avi` with MPEG-4 (XviD/DivX) video plays everywhere this library is watched. The audit lists old
containers and unusual codecs as `info`, for when something will not play, not as work to do.

## "It will not play"

First find out where and how it fails, because the answer decides the fix: which device (Infuse on
Apple TV / iPhone, or a Jellyfin client), and whether it is no picture, no sound, stutter, wrong colours,
or the item not opening at all. Ask if the user did not say. An unattended run has nobody to ask
and never re-encodes: an unusual codec goes in the warnings and stays as it is.

What is known about Infuse:

- **Infuse** decodes almost everything in software, including MPEG-2, VC-1, XviD, DTS and TrueHD.
  Its weak spots are AV1 and 10-bit H.264 at high resolution on devices without hardware support
  (stutter), Dolby Vision profiles it cannot map (purple/green picture), and disc structures or ISO
  images served through Jellyfin (item will not open — convert per `dvd.md`).

Check whether the host can decode it at all:

```bash
ffmpeg -v error -stats -benchmark -t 60 -i "$FILE" -map 0:v:0 -f null - 2>&1 | tr '\r' '\n' | tail -2
```

`speed=` comfortably above 1.5x means the Pi decodes it in real time. Errors in the output mean a
damaged file — check whether Transmission still has the torrent and run a verify
(`transmission-remote … -t ID -v`) before anything else; re-downloading the bad pieces is the fix.

If the stream really is the problem, the choices are a different release of the title (usually
better, and the harvester search is right there) or a re-encode. Re-encoding is lossy and slow —
the Pi has no hardware encoder, and software x264 at 1080p runs around real time or slower — so
propose it and wait for a yes. When agreed:

```bash
ffmpeg -i "$IN" -map 0 -c copy -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p "$WORK/out.mkv"
```

Everything but the video is copied. Run it detached (see SKILL.md).
