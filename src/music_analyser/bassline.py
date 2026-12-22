"""Bass Line transcription: Basic Pitch on the bass Stem, quantized to the Beat Grid,
with a 4-string fretboard position assigned to every note."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# 4-string bass, standard tuning: open-string MIDI pitches (E1 A1 D2 G2).
OPEN_STRINGS = [28, 33, 38, 43]
MAX_FRET = 20
BASS_MIN, BASS_MAX = 24, 60  # C1..C4 plausibility window


@dataclass
class BassNote:
    start: float          # real seconds, snapped to 16th grid
    end: float
    pitch: int            # MIDI
    velocity: int
    start_pos: float      # beat position (for the MIDI timeline)
    end_pos: float
    string: int           # 0=E .. 3=G
    fret: int


def transcribe_bass(bass_stem: Path, grid) -> list[BassNote]:
    import contextlib
    import io

    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    # basic-pitch / coremltools print per-chunk tensor shapes; keep the CLI clean.
    with contextlib.redirect_stdout(io.StringIO()):
        _, _, note_events = _predict(predict, bass_stem, ICASSP_2022_MODEL_PATH)

    notes: list[BassNote] = []
    prev_fret = 0
    for start, end, pitch, amplitude, _bends in sorted(note_events, key=lambda e: e[0]):
        pitch = int(pitch)
        # Fold outliers into the plausible bass register.
        while pitch < BASS_MIN:
            pitch += 12
        while pitch > BASS_MAX:
            pitch -= 12
        snapped_start, start_pos = grid.snap_time(float(start), subdivision=4)
        snapped_end, end_pos = grid.snap_time(float(end), subdivision=4)
        if end_pos <= start_pos:  # too short after snapping: keep a 16th
            end_pos = start_pos + 0.25
            snapped_end = grid.position_to_time(min(end_pos, len(grid.beats) - 1))
        string, fret = _fretboard_position(pitch, prev_fret)
        prev_fret = fret
        notes.append(BassNote(
            start=round(snapped_start, 4), end=round(snapped_end, 4),
            pitch=pitch,
            velocity=max(30, min(127, int(amplitude * 127))),
            start_pos=start_pos, end_pos=end_pos,
            string=string, fret=fret,
        ))

    return _dedupe(notes)


def _predict(predict, bass_stem: Path, model_path):
    return predict(
        str(bass_stem),
        model_path,
        onset_threshold=0.5,
        frame_threshold=0.3,
        minimum_note_length=80.0,     # ms
        minimum_frequency=30.0,
        maximum_frequency=400.0,
        melodia_trick=True,
    )


def _fretboard_position(pitch: int, prev_fret: int) -> tuple[int, int]:
    """Choose the playable (string, fret) closest to the previous hand position."""
    candidates = [
        (s, pitch - open_pitch)
        for s, open_pitch in enumerate(OPEN_STRINGS)
        if 0 <= pitch - open_pitch <= MAX_FRET
    ]
    if not candidates:
        return 0, 0
    return min(candidates, key=lambda c: (abs(c[1] - prev_fret), c[1]))


def _dedupe(notes: list[BassNote]) -> list[BassNote]:
    """Drop notes that quantized onto the same grid slot and pitch."""
    seen: set[tuple[float, int]] = set()
    out = []
    for n in notes:
        key = (n.start_pos, n.pitch)
        if key in seen:
            continue
        seen.add(key)
        out.append(n)
    return out
