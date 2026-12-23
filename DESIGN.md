# Music Analyser — Design

Agreed 2025-12-22 after a grilling session. Vocabulary: see [GLOSSARY.md](./GLOSSARY.md).

## What it is

A **fully local CLI tool** (no cloud APIs, no accounts). You give it an audio file or a
YouTube link; it produces one self-contained output folder per Analysis containing a
GarageBand-importable MIDI file and two interactive HTML Player Pages.

## Pipeline

Python project managed by `uv` (modern Python, independent of the system 3.9).
Progress is printed per step.

1. **Input** — a local audio file, or a single-video YouTube URL (no playlists)
   downloaded audio-only at best quality via `yt-dlp`. Downloads are for personal
   use and kept locally in the output folder.
2. **Source separation** — two-pass ensemble: a
   [Mel-Band RoFormer](https://arxiv.org/abs/2310.01809) checkpoint (via
   `audio-separator`) removes the vocals, then
   [htdemucs_ft](https://github.com/facebookresearch/demucs) splits the vocal-free
   instrumental into the remaining Stems: bass, drums, other. Expect several minutes
   per song on this Mac; model weights (a few GB) download on first run.
3. **Beat Grid** — tempo + beat/downbeat detection with
   [Beat This!](https://github.com/CPJKU/beat_this) (CPJKU, ISMIR 2024); librosa
   fallback when the checkpoint can't load. Chord changes and bass notes are
   quantized to it; it also defines the MIDI tempo so GarageBand imports on-grid.
4. **Chord Progression** — the vocal-free instrumental is transcribed by the
   [ISMIR 2019 large-vocabulary chord model](https://github.com/music-x-lab/ISMIR2019-Large-Vocabulary-Chord-Recognition)
   (`lv-chordia`: 5-CNN ensemble + HMM decoding). Vocabulary: triads, 6/7/9/11/13,
   sus, dim/aug, and inversions (slash chords).
5. **Bass Line** — note transcription of the bass Stem via
   [Basic Pitch](https://github.com/spotify/basic-pitch) (Spotify).

## Outputs

```
output/<song title>/
├── <song title>.mid    ← import into GarageBand
├── chords.html         ← chord Player Page
├── bass.html           ← bass Player Page
└── assets/             ← original audio, bass stem, analysis JSON, synth samples
```

The HTML pages reference `assets/` relatively: the folder works offline,
double-clickable, and can be zipped and shared as a unit.

### MIDI file

- **Track 1 — Chords**: GM piano, played like a pianist comping *with the
  song* rather than frozen blocks. A Comping Plan (`comping.py`) learns the
  groove from the percussion transcription — kick/snare accents become the
  bar's comping slots (syncopations favoured), per-bar percussion energy
  drives the dynamics, off-beat hits just before a chord change become
  pushes (anticipated chords), bars with no percussion are played as one
  sustained ballad chord, and bass onsets stand in when the song has no
  drums. Each strike is slightly rolled bottom-up (tighter on stabs),
  bass/top voices brought out, humanized timing & velocity (seeded,
  deterministic). Best-guess chords are included even where confidence
  is low.
- **Track 2 — Bass Line**: transcribed notes, GM fingered electric bass.
- Tempo map embedded; notes quantized to the Beat Grid.

### Chord Player Page (`chords.html`)

- Large "now playing" Chord Label in **dual notation**, both shown at once:
  English on top, French solfège beneath (e.g. **Am7** / *La m7*).
- Horizontal timeline of the whole progression laid out in bars; current chord
  highlighted, playhead sweeps, beat pulse, click-to-seek, play/pause.
- Piano keyboard (animation only, no sound of its own) lighting up, in real
  time, the notes the selected Accompaniment Pattern holds down (in both
  playback modes); its range fits the pattern's span.
- Low-confidence chords shown greyed with a "?".

### Bass Player Page (`bass.html`)

- **All three** visualizations on one page:
  - Piano keyboard (animation only) lighting up the sounding note(s).
  - Piano-roll: notes as horizontal blocks scrolling past a playhead.
  - 4-string bass fretboard: fretted position lights up on each note.
- Same transport controls as the chord page.

### Playback (both pages)

Toggleable sound source, **default = original audio** (full mix on the chord page,
bass stem on the bass page):

- *Original*: the real recording, animation overlaid in sync — best for verifying
  the analysis.
- *Synth*: sampled instruments (soundfont-based JS player, ~2 MB of piano/bass
  samples cached in `assets/`) rendering exactly what was detected.

On the chord page, synth mode plays the progression through an **Accompaniment
Pattern** picked from a toggle palette (`templates/patterns.js`, generated in the
browser from the chords and the Beat Grid, so it follows the real tempo):

- *Général*: groove (the Comping Plan, exported to `data.js`), plaqué, pompe,
  ballade 1·5·10, arpège, Alberti, stride/valse, Charleston, bossa nova, reggae.
- *Oriental · Maghreb*: maqsoum, baladi, saïdi, malfouf, ayoub, raï, kabyle 4/4,
  kabyle 6/8, guitare kabyle. Percussion rhythms are transposed to the keyboard:
  dum → left-hand bass, tak → right-hand chord. *Guitare kabyle* is the strummed
  guitar of Idir's "Zwit Rwit", read off its guitar Stem: a two-bar figure in
  16ths anchored on the chord change (3+3+2, then a syncopated answer whose
  downbeat stays tied), voiced like the guitar — open fifths below, third on
  top — with upstrokes rolled top-down.

Picking a pattern switches to synth mode; the choice is remembered per browser.

## CLI

```
uv run analyse "https://youtube.com/watch?v=..."
uv run analyse ~/Music/song.mp3 -o ~/Desktop --title "My Song"
```

- Default output: `./output/<song title>/`
- Title auto-derived from the YouTube title or the filename; `--title` overrides.

## Decisions log (from the grilling rounds)

| # | Decision |
|---|----------|
| Q1 | CLI producing an output folder (web UI possible later) |
| Q2 | Heavyweight local ML accepted (Demucs + Basic Pitch) for quality |
| Q3 | MIDI = 3 tracks: Bass Line + Chords + Drums on channel 10 (melody later, maybe) |
| Q4 | Players toggle original audio ↔ synth; default original |
| Q5 | Chord vocabulary: triads + 7ths; labels in English **and** French notation |
| Q6 | Fully local, no cloud APIs |
| Q7 | Folder-with-assets layout (no base64 single-file pages) |
| Q8 | Chord page: big current chord + bar timeline + playhead + beat pulse |
| Q9 | Bass page: piano-roll **and** fretboard |
| Q10 | Beat detection + quantization + tempo written into MIDI |
| Q11 | Dual notation shown simultaneously, no toggle |
| Q12 | yt-dlp, single videos, audio-only, kept in assets/ |
| Q13 | Low-confidence chords greyed + "?" in players, best guess kept in MIDI |
| Q14 | `uv`-managed Python; `uv run analyse <input> [-o DIR] [--title NAME]` |
| Q15 | Synth mode uses sampled instruments (soundfont), not oscillators |
| +1 | (mid-build request) Both Player Pages also show a piano-keyboard animation — visual only, no extra sound |
