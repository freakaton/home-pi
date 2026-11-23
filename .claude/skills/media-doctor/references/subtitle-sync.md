# Subtitle sync

Out-of-sync subtitles almost always mean the subtitle was made for a different release of the same
film. The three causes look different and are fixed differently, so measure before touching
anything.

| What the user sees | Cause | Measured as |
| --- | --- | --- |
| Always early or late by the same amount | Different intro/logo length | offset ≠ 0, scale 1.000 |
| Fine at the start, steadily worse | Subtitle timed for another frame rate (PAL 25 fps vs film 23.976) | scale ≈ 1.043 or 0.959 |
| Fine, then suddenly off after some scene | Different cut (extended, censored, ad breaks) | nothing consistent — see "Different cut" |

## Measure

`ffsubsync` listens for speech in the audio and lines the subtitle timings up against it. It is
language-independent, so a subtitle in any language can be measured against any audio track.

```bash
FFS=/opt/media-doctor/venv/bin/ffs
mkvmerge -J "$FILM" | jq -r '.tracks[] | [.id, .type, .codec, .properties.language, .properties.track_name] | @tsv'
mkvextract "$FILM" tracks 9:"$WORK/sub.srt"          # embedded text track → file; skip for a sidecar
$FFS "$FILM" --vad webrtc -i "$WORK/sub.srt" -o "$WORK/sub.synced.srt" 2>&1 | tee "$WORK/ffs.log"
grep -E "score|offset seconds|framerate scale" "$WORK/ffs.log"
```

About a minute per two-hour film on a Raspberry Pi 5.

**Always pass `--vad webrtc`.** The default mode (`subs_then_webrtc`) uses a subtitle track embedded
in the video as its reference if one exists. Checking an embedded subtitle that way compares the
file against itself and reports a perfect 0.000 no matter how far off it is.

Reading the result:

- `offset seconds` within ±0.3 and `framerate scale factor: 1.000` → in sync. Change nothing.
  A fresh speech-detection run wobbles by about a tenth of a second; do not "fix" that.
- A larger offset with scale 1.000 → constant shift.
- Scale 1.043 (subtitle from a 25 fps source, film at 23.976), 0.959 (the reverse), 1.001 / 0.999
  (24 vs 23.976) → frame-rate mismatch. ffsubsync corrects it together with the offset.
- Offset near ±60 (the search limit) or a scale that is not one of the standard ratios → do not
  trust it. See "Different cut".

`ffs` is part of the `media-doctor` image; if it is missing, the image needs rebuilding
(`docker compose build media-doctor`), which is the owner's job.

### A more exact reference

Speech detection is noisy in action- or music-heavy films. When the file already has a subtitle
track that measures in sync (often the English one from the same release), align against that
instead — text-to-text alignment is much tighter:

```bash
$FFS "$WORK/eng.srt" -i "$WORK/rus.srt" -o "$WORK/rus.synced.srt"
```

Measure the reference track against the audio first; a reference that is itself off just copies the
error.

A dubbed audio track can be the wrong reference: if the dub was itself laid in slightly
off, measure against the original-language track with `--reference-stream a:N` (ffmpeg numbering,
zero-based among audio streams) and against the dub, and compare. The subtitle should follow the
track the user actually listens to, which is the default audio track (`LANGUAGE_MODE`, SKILL.md).
When the two differ by more than half a second, align to the default track and mention it in the
warnings.

## Verify the correction before using it

1. Re-measure the output: `$FFS "$FILM" --vad webrtc -i sub.synced.srt -o "$WORK/recheck.srt"`
   should now report an offset within ±0.3 and scale 1.000.
2. Check both ends, because a wrong scale or a different cut shows up as drift: split the corrected
   subtitle at its midpoint into two files and measure each with `--no-fix-framerate`. Both halves
   should land within ±0.3. If they disagree, see "Different cut".
3. Check the text survived: same number of cues as the input, the text still readable
   (`head -20`). ffsubsync writes UTF-8; if it guessed the input encoding wrong the text is
   mojibake — rerun with `--encoding` set to the real one (`cp1251` for Cyrillic, see `tracks.md`).

## Apply

Replace the track rather than adding a second one, and carry its language, name and flags over
(read them from `mkvmerge -J`; here a Russian track):

```bash
mkvmerge -o "$WORK/out.mkv" \
  --subtitle-tracks '!9' "$FILM" \
  --language 0:rus --track-name 0:"Русские" --default-track-flag 0:yes "$WORK/sub.synced.srt" \
  --track-order 0:0,0:1,0:2,1:0,0:10
```

`--track-order` (fileIndex:trackId) puts the new track back where the old one sat. For an `.ass`
subtitle use `.ass` in and out — ffsubsync keeps the styling.

This writes a new file, so the rules for replaced files in SKILL.md apply. A sidecar
subtitle that is being muxed for the first time should simply be measured first and muxed in its
corrected form.

**Image subtitles** (PGS from Blu-ray, VobSub from DVD) have no text to analyse. If a text track of
the same release was measured, apply its offset with mkvmerge's `--sync TID:<milliseconds>` on the
image track (negative = earlier). A frame-rate mismatch is applied the same way, with the ratio the
text track measured: `--sync TID:<ms>,<num>/<den>`. With no text track of the same release to
measure, leave the image track as it is and say so in the warnings.

## Different cut

When the film has scenes the subtitle does not know about, no single offset works: the subtitle is
right up to the extra scene and wrong after it. ffsubsync cannot split a subtitle, and `alass`,
which can, is not installed (no arm64 build, no Rust toolchain in the image).

Confirm it by measuring halves: split the subtitle file at its midpoint, run each half through
ffsubsync with `--no-fix-framerate`. Two clearly different offsets mean a different cut.

Do not apply a compromise shift — it makes the whole film slightly wrong instead of half of it
badly wrong. Re-time it in segments instead:

1. Find the break. Keep halving the part whose two halves disagree until the window is a few
   minutes long; the break is the first cue in that window whose offset matches the later half.
2. Shift the cues before the break by the first offset and the cues after it by the second
   (a short Python script over the `.srt` is enough). Two or more breaks are handled the same way,
   one segment at a time.
3. Verify every segment as in "Verify the correction" (each lands within ±0.3, cue count
   unchanged), then apply as usual.

If a segment will not measure at all (no speech, music only), keep the neighbouring segment's
offset for it and say so in the warnings.

## Audio that is out of sync

A dub track muxed from another release can be off in the same three ways. mkvmerge's
`--sync TID:<ms>[,<num>/<den>]` shifts and stretches an audio track's timestamps without
re-encoding. Measure it with ffsubsync, using a subtitle that is in sync with the picture as the
yardstick: measure that subtitle against the original track and against the dub
(`--reference-stream a:N`); the difference between the two offsets is the dub's offset. Do it at two
points far apart, apply a constant shift, and measure again. A stretch (PAL dub on a 23.976 picture)
only rewrites timestamps, so the audio frames no longer butt up against each other and players may
click or drop out — the real fix is re-encoding that track with ffmpeg's `atempo`, which is never
done unattended. Leave such a track as it is and say so in the warnings.
