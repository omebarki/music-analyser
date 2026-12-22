"""Chord Progression detection.

The vocal-free instrumental mix is transcribed by the large-vocabulary
chord model of Jiang et al. (ISMIR 2019), packaged as lv-chordia: a 5-model
CNN ensemble over CQT features decoded with an HMM. Its Harte-syntax labels
(e.g. "A:min7", "C:maj/3") are parsed into root / quality / bass and snapped
to the Beat Grid (each beat takes the chord active at its midpoint).
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

NOTE_NAMES_EN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_NAMES_FR = ["Do", "Do#", "Ré", "Ré#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]

# quality -> (intervals in semitones from the root, english suffix, french suffix)
QUALITIES = {
    "maj":     ((0, 4, 7), "", ""),
    "min":     ((0, 3, 7), "m", "m"),
    "7":       ((0, 4, 7, 10), "7", "7"),
    "maj7":    ((0, 4, 7, 11), "maj7", "maj7"),
    "min7":    ((0, 3, 7, 10), "m7", "m7"),
    "9":       ((0, 4, 7, 10, 14), "9", "9"),
    "maj9":    ((0, 4, 7, 11, 14), "maj9", "maj9"),
    "min9":    ((0, 3, 7, 10, 14), "m9", "m9"),
    "11":      ((0, 7, 10, 14, 17), "11", "11"),
    "13":      ((0, 4, 7, 10, 14, 21), "13", "13"),
    "maj6":    ((0, 4, 7, 9), "6", "6"),
    "min6":    ((0, 3, 7, 9), "m6", "m6"),
    "dim":     ((0, 3, 6), "dim", "dim"),
    "dim7":    ((0, 3, 6, 9), "dim7", "dim7"),
    "hdim7":   ((0, 3, 6, 10), "m7b5", "m7b5"),
    "aug":     ((0, 4, 8), "aug", "aug"),
    "sus2":    ((0, 2, 7), "sus2", "sus2"),
    "sus4":    ((0, 5, 7), "sus4", "sus4"),
    "sus4(b7)": ((0, 5, 7, 10), "7sus4", "7sus4"),
    "minmaj7": ((0, 3, 7, 11), "mMaj7", "mMaj7"),
}

_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_DEGREE_SEMITONES = {
    "1": 0, "b2": 1, "2": 2, "b3": 3, "3": 4, "4": 5, "#4": 6,
    "b5": 6, "5": 7, "#5": 8, "b6": 8, "6": 9, "b7": 10, "7": 11,
    "b9": 1, "9": 2, "11": 5, "13": 9,
}


@dataclass
class ChordSegment:
    start_beat: int              # inclusive, beat index
    end_beat: int                # exclusive
    start: float                 # real seconds (beat-aligned)
    end: float
    root: int | None             # 0-11, None for N.C.
    quality: str | None
    confidence: float
    low_confidence: bool
    bass: int | None = None      # bass pitch class for inversions (slash chords)

    @property
    def label_en(self) -> str:
        return self._label(NOTE_NAMES_EN, 1)

    @property
    def label_fr(self) -> str:
        return self._label(NOTE_NAMES_FR, 2, separate_suffix=True)

    def _label(self, names: list[str], suffix_idx: int, separate_suffix: bool = False) -> str:
        if self.root is None:
            return "N.C."
        suffix = QUALITIES[self.quality][suffix_idx]
        label = names[self.root] + ((" " + suffix) if suffix and separate_suffix else suffix)
        if self.bass is not None and self.bass != self.root:
            label += "/" + names[self.bass]
        return label

    @property
    def chord_midi_notes(self) -> list[int]:
        """Voicing for the MIDI chords track: bass note (octave 1-2) + chord
        tones stacked from C3; inversions put the actual bass at the bottom."""
        if self.root is None:
            return []
        bottom_pc = self.bass if self.bass is not None else self.root
        root = 48 + self.root  # C3..B3
        return [36 + bottom_pc] + [root + i for i in QUALITIES[self.quality][0]]


def detect_chords(instrumental_path: Path, grid) -> list[ChordSegment]:
    """Neural chord transcription of the vocal-free mix, snapped to beats."""
    raw = _transcribe(instrumental_path)

    # Chord active at each beat's midpoint.
    n_beats = len(grid.beats)
    step = float(np.median(np.diff(grid.beats))) if n_beats > 1 else 0.5
    per_beat: list[tuple[int, str, int] | None] = []
    for i in range(n_beats):
        nxt = grid.beats[i + 1] if i + 1 < n_beats else grid.beats[i] + step
        per_beat.append(_chord_at(raw, (grid.beats[i] + nxt) / 2))

    # Merge consecutive identical chords into segments.
    segments: list[ChordSegment] = []
    i = 0
    while i < n_beats:
        j = i
        while j < n_beats and per_beat[j] == per_beat[i]:
            j += 1
        chord = per_beat[i]
        end_beat = min(j, n_beats - 1)
        segments.append(ChordSegment(
            start_beat=i,
            end_beat=j,
            start=float(grid.beats[i]),
            end=float(grid.beats[end_beat]) if j < n_beats else grid.duration,
            root=chord[0] if chord else None,
            quality=chord[1] if chord else None,
            confidence=1.0 if chord else 0.0,
            low_confidence=False,
            bass=chord[2] if chord else None,
        ))
        i = j
    return segments


def _transcribe(audio_path: Path) -> list[tuple[float, float, int, str, int]]:
    """Run lv-chordia; returns (start, end, root, quality, bass_pc) tuples,
    N.C. spans omitted."""
    from lv_chordia.chord_recognition import chord_recognition

    with _legacy_torch_load():
        # lv-chordia resolves relative paths against its own package dir.
        raw = chord_recognition(str(audio_path.resolve()))

    out = []
    for seg in raw:
        parsed = _parse_label(seg["chord"])
        if parsed is not None:
            out.append((float(seg["start_time"]), float(seg["end_time"]), *parsed))
    return out


def _chord_at(raw: list[tuple[float, float, int, str, int]],
              t: float) -> tuple[int, str, int] | None:
    for start, end, root, quality, bass in raw:
        if start <= t < end:
            return (root, quality, bass)
    return None


def _parse_label(label: str) -> tuple[int, str, int] | None:
    """Harte syntax ("A:min7/b7", "N") -> (root_pc, quality, bass_pc) or None."""
    if label == "N" or ":" not in label:
        return None
    note, quality = label.split(":", 1)
    root = _PC[note[0]] + note.count("#") - note.count("b")
    bass_degree = "1"
    if "/" in quality:
        quality, bass_degree = quality.split("/", 1)
    if quality not in QUALITIES:
        return None
    bass = (root + _DEGREE_SEMITONES.get(bass_degree, 0)) % 12
    return (root % 12, quality, bass)


@contextlib.contextmanager
def _legacy_torch_load():
    """lv-chordia's checkpoints (shipped inside its own wheel) predate the
    zipfile format, which torch>=2.6 refuses to load with weights_only=True."""
    import torch

    original = torch.load

    def patched(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return original(*args, **kwargs)

    torch.load = patched
    try:
        yield
    finally:
        torch.load = original
