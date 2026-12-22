# Music Analyser

Give it a song — an audio file or a YouTube link — and it produces, fully locally:

- a **MIDI file** (chords + bass line, tempo-aligned) you can import straight into GarageBand
- **`chords.html`** — an interactive chord-progression player: big current chord in English
  and French notation (`Am7` / `La m7`), piano-keyboard animation, bar timeline, beat pulse
- **`bass.html`** — an interactive bass player: piano keyboard, piano-roll and 4-string
  fretboard animations

Both pages play the original recording (or the isolated bass stem) in sync with the
animations, or a sampled-instrument synth of exactly what was detected.

See [DESIGN.md](./DESIGN.md) for the full design and [GLOSSARY.md](./GLOSSARY.md) for
the vocabulary.

## Requirements

- macOS (tested) or Linux, with [uv](https://docs.astral.sh/uv/) and `ffmpeg` installed
- A few GB free for ML model downloads on first run (RoFormer, Demucs, Beat This!,
  chord model, Basic Pitch, soundfonts)

## Usage

```sh
uv run analyse "https://www.youtube.com/watch?v=..."   # single video, personal use
uv run analyse ~/Music/song.mp3
uv run analyse song.wav -o ~/Desktop --title "My Song"
```

Output lands in `./output/<song title>/`:

```
output/My Song/
├── My Song.mid     ← drag into GarageBand
├── chords.html     ← double-click to open
├── bass.html
└── assets/
```

The folder is self-contained: zip it, share it, it works offline.

## How it works

1. **yt-dlp** downloads the audio (YouTube input only)
2. Separation in two passes: **Mel-Band RoFormer** (state of the art) removes the vocals,
   then **htdemucs_ft** splits the vocal-free instrumental into bass / drums / other
3. **Beat This!** (CPJKU, ISMIR 2024) detects tempo, beats and downbeats on the full mix;
   everything is quantized to that grid (librosa fallback if the model can't load)
4. Chords: the vocal-free instrumental goes through the **ISMIR 2019 large-vocabulary
   chord model** (5-CNN ensemble + HMM), then labels — including inversions like `C/E`
   and extended chords — are snapped to beats
5. **Basic Pitch** transcribes the bass stem to notes
6. **pretty_midi** writes the 2-track MIDI; static HTML/JS players are assembled with the data inlined

## Development

```sh
uv run python scripts/make_test_song.py tests/song.wav   # synthetic Am-F-C-G test song
uv run analyse tests/song.wav --title "Test Song"
```
