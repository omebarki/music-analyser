"""Beat Grid: tempo and beat detection, plus the quantization helpers.

Beats are tracked on the drums Stem when it has energy (much more reliable),
falling back to the full mix. Downbeats are inferred later (4/4 assumed) by
picking the beat phase that best aligns with chord changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import librosa
import numpy as np

SR = 22050


@dataclass
class BeatGrid:
    bpm: float
    beats: np.ndarray            # beat times in seconds, ascending
    downbeat_phase: int = 0      # index into beats of the first downbeat (0..3)
    duration: float = 0.0

    @property
    def downbeats(self) -> np.ndarray:
        return self.beats[self.downbeat_phase :: 4]

    def time_to_position(self, t: float) -> float:
        """Map a real time to a fractional beat position (beat index units)."""
        return float(np.interp(t, self.beats, np.arange(len(self.beats))))

    def position_to_time(self, pos: float) -> float:
        """Inverse of time_to_position."""
        return float(np.interp(pos, np.arange(len(self.beats)), self.beats))

    def snap_time(self, t: float, subdivision: int = 4) -> tuple[float, float]:
        """Snap a time to the nearest 1/subdivision of a beat.

        Returns (snapped_real_time, snapped_beat_position)."""
        pos = self.time_to_position(t)
        snapped = round(pos * subdivision) / subdivision
        snapped = min(max(snapped, 0.0), len(self.beats) - 1)
        return self.position_to_time(snapped), snapped

    def position_to_midi_seconds(self, pos: float) -> float:
        """Beat position -> seconds on the fixed-tempo MIDI timeline."""
        return pos * 60.0 / self.bpm


def detect_beats(mix_path: Path, drums_path: Path | None) -> BeatGrid:
    y_mix, _ = librosa.load(str(mix_path), sr=SR, mono=True)
    duration = len(y_mix) / SR

    y = y_mix
    if drums_path is not None:
        y_drums, _ = librosa.load(str(drums_path), sr=SR, mono=True)
        # Use drums only if they carry real energy (>= 2% of mix RMS).
        if _rms(y_drums) >= 0.02 * max(_rms(y_mix), 1e-9):
            y = y_drums

    tempo, beat_times = librosa.beat.beat_track(y=y, sr=SR, units="time", trim=False)
    bpm = float(np.atleast_1d(tempo)[0])
    beats = np.asarray(beat_times, dtype=float)
    if len(beats) < 8:
        # Degenerate (very short / beatless audio): synthesize an even grid.
        bpm = bpm if bpm > 0 else 120.0
        step = 60.0 / bpm
        beats = np.arange(0.0, duration, step)

    # Extend the grid to cover the full duration so nothing falls off the end.
    step = float(np.median(np.diff(beats)))
    while beats[-1] + step < duration:
        beats = np.append(beats, beats[-1] + step)

    return BeatGrid(bpm=round(bpm, 2), beats=beats, duration=duration)


def choose_downbeat_phase(grid: BeatGrid, chord_change_beats: list[int]) -> None:
    """Pick the 4/4 phase whose downbeats catch the most chord changes."""
    if not chord_change_beats:
        return
    counts = [0, 0, 0, 0]
    for b in chord_change_beats:
        counts[b % 4] += 1
    grid.downbeat_phase = int(np.argmax(counts))


def _rms(y: np.ndarray) -> float:
    return float(np.sqrt(np.mean(y**2))) if len(y) else 0.0
