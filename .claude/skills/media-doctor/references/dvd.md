# DVD rips: VIDEO_TS, ISO → one lossless MKV

A DVD rip is a folder of `VTS_nn_m.VOB` files plus `.IFO` indexes, or an image of one. Jellyfin and
Infuse handle it badly or not at all. The goal is one MKV per film (or per episode) with the
original MPEG-2 video and AC-3/DTS audio copied untouched, subtitles with correct colours, chapters
and language tags.

The doctor's container has ffmpeg 7.1, mkvtoolnix and 7-Zip, and nothing DVD-specific (`lsdvd`, `dvdbackup`, `mplayer` are
absent), so the disc's own index is read by hand.

## Disc images

Nothing can be mounted (no root), so unpack the image with 7-Zip into the work directory and treat
the copy as a `VIDEO_TS` (or `BDMV`) folder. 7-Zip reads ISO 9660 and UDF, so DVD and Blu-ray
images both work. Look inside first, and check the free space: the copy is as big as what you
extract.

```bash
7z l "$IMAGE" < /dev/null | tail -n 30
df -h "$WORK"
7z x -y -o"$WORK/disc" "$IMAGE" VIDEO_TS < /dev/null && ls -la "$WORK/disc/VIDEO_TS"
```

An `.iso` is not necessarily a DVD-Video. A small image may be a data disc of ordinary video
files, in which case extract them and handle them as normal files. Once the converted file is
verified, the image is what it replaces: delete it, and the unpacked copy with the work directory.
`.mdf` and `.nrg` images may not open; then leave them and say so in the warnings.

## Recipe

1. **Find the main title.** It is the `VTS_nn` whose `VTS_nn_1.VOB … VTS_nn_k.VOB` set is by far the
   largest. `VTS_nn_0.VOB` is that title's menu — leave it out.

2. **Read all its VOBs as one stream** with ffmpeg's `concat:` protocol and copy everything into an
   intermediate MKV, mapping by stream id so track order is deterministic:

   ```bash
   ffmpeg -fflags +genpts -i "concat:VTS_01_1.VOB|VTS_01_2.VOB|VTS_01_3.VOB" \
     -map 0:i:0x1e0 -map 0:i:0x80 -map 0:i:0x81 -map 0:i:0x20 -map 0:i:0x21 \
     -c copy "$WORK/intermediate.mkv"
   ```

   Stream ids: `0x1e0` video, `0x80`+ AC-3 audio, `0x88`+ DTS, `0xa0`+ LPCM, `0xc0`+ MPEG audio,
   `0x20`+ subtitles. ffmpeg's own discovery order is scrambled, which is why you map by id.
   `concat:` keeps a single continuous timeline across the 1 GB file boundaries; appending the VOBs
   with `mkvmerge a.VOB + b.VOB` recomputes offsets per part and is the worse choice.

3. **Read languages, the subtitle palette and chapters from the IFO** (`VTS_nn_0.IFO`) — offsets
   below.

4. **Fix the subtitle colours.** `mkvextract` each VobSub track from the intermediate file, write
   the palette into each extracted `.idx`, and let mkvmerge build the tracks from those.

5. **Final mux** with mkvmerge: video and audio from the intermediate file (`--no-subtitles`), the
   patched `.idx` files, `--chapters`, languages, track names, `--track-order`. Tracks ordered and flagged by the owner's languages (SKILL.md, "What a finished
   item looks like").

## The three things that go wrong

**`-fflags +genpts` is mandatory.** Without it the Matroska muxer dies with "Timestamps are unset
in a packet for stream 0" / "Can't write packet with unknown timestamp", never writes the trailer,
and the subtitle tracks then extract as 0-byte files with no further error. If extracted subtitles
are empty, this is why.

**The subtitle palette is not in the video stream.** DVD subtitles are 4-colour bitmaps whose
actual colours live in the disc's program chain. ffmpeg copies the subtitle packets with an empty
CodecPrivate, so players fall back to a default palette and the text comes out in wrong, often
unreadable colours. Read the 16 palette entries from the IFO, convert them to RGB, and put them in
the `palette:` line of each `.idx` (together with `size: 720x576` for PAL, `720x480` for NTSC).
mkvmerge then writes a proper CodecPrivate (about 348 bytes). Verify by actually looking — burn a
few frames and Read the PNGs:

```bash
ffmpeg -v error -ss 600 -t 60 -i out.mkv -filter_complex "[0:v][0:s:0]overlay,fps=1/2" "$WORK/frame_%02d.png"
```

**This ffmpeg has no `vobsub` muxer** ("not a suitable output format"), so `.idx/.sub` cannot be
written directly. The route is always VOB → MKV → `mkvextract`.

## IFO layout

All multi-byte values are big-endian; parse `VTS_nn_0.IFO` with a few lines of Python.

| Offset | Meaning |
| --- | --- |
| `0x203` | number of audio streams |
| `0x204` | audio attributes, 8 bytes each; language as two ASCII letters at `+2` |
| `0x254` | number of subtitle streams (u16) |
| `0x256` | subtitle attributes, 6 bytes each; `byte0 & 0x3` = language type, language ASCII at `+2` |
| `0xCC` | sector of VTS_PGCIT (multiply by 2048 for the byte offset) |

Inside a program chain (PGC):

| Offset | Meaning |
| --- | --- |
| `+0x02` | number of programs |
| `+0x03` | number of cells |
| `+0x04` | playback time, BCD `hh mm ss ff` |
| `+0xA4` | palette, 16 entries × 4 bytes `[0, Y, Cr, Cb]` |
| `+0xE6` | offset of the program map (entry cell of each program) |
| `+0xE8` | offset of the cell playback table, 24 bytes per cell, BCD time at `+4` |

Chapter starts are the cumulative cell times at each program's entry cell. Write them as a simple
chapter file (`CHAPTER01=00:00:00.000` / `CHAPTER01NAME=Chapter 1`) for `--chapters`.

Palette conversion (BT.601): `R = Y + 1.402(Cr−128)`, `G = Y − 0.344(Cb−128) − 0.714(Cr−128)`,
`B = Y + 1.772(Cb−128)`, clamped to 0–255, written as six hex digits per entry.

## Series on DVD

A disc of episodes usually has one title set with several program chains, or one PGC per episode in
separate title sets. Check how many `VTS_nn` sets are substantial and how many PGCs the IFO lists;
do not assume the largest set is "the film". Convert each episode to its own file named per
`naming.md`, cutting by the PGC's cells. Number them in the disc's PGC order, then check the
numbering against Jellyfin's episode list as `naming.md` ("Episode numbers") describes, and say in
the warnings when a disc does not line up one to one.

## Verify

Duration matches the PGC playback time; video and audio end within a few tens of milliseconds of
each other; every subtitle track is non-empty and renders in the right colours; chapters land on
scene changes. Then name the result `Movies/Title (Year).mkv` and park the DVD folder.
