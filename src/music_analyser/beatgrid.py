"""Beat Grid: tempo, beat and downbeat detection, plus the quantization helpers.

Beats and downbeats come from the Beat This! transformer (CPJKU, ISMIR 2024)
run on the full mix. If its checkpoint cannot be loaded (e.g. offline first
run), we fall back to librosa beat tracking on the drums Stem, with downbeats
inferred later (4/4 assumed) from chord changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np

SR = 22050


@dataclass
class BeatGrid:
    bpm: float
    beats: np.ndarray            # beat times in seconds, ascending
    downbeat_phase: int = 0      # fallback only: index of the first downbeat (0..3)
    duration: float = 0.0
    downbeat_times: np.ndarray | None = None   # detected downbeats (Beat This!)

    @property
    def downbeats(self) -> np.ndarray:
        if self.downbeat_times is not None and len(self.downbeat_times):
            return self.downbeat_times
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

    beats: np.ndarray | None = None
    downbeats: np.ndarray | None = None
    try:
        beats, downbeats = _beat_this(y_mix)
        if len(beats) < 8:
            beats, downbeats = None, None
    except Exception as exc:
        print(f"  warning: Beat This! unavailable ({exc}); falling back to librosa")

    if beats is None:
        beats = _librosa_beats(y_mix, drums_path, duration)
        downbeats = None

    if len(beats) < 8:
        # Degenerate (very short / beatless audio): synthesize an even grid.
        beats = np.arange(0.0, duration, 60.0 / 120.0)
        downbeats = None

    # Extend the grid to cover the full duration so nothing falls off the end.
    step = float(np.median(np.diff(beats)))
    while beats[-1] + step < duration:
        beats = np.append(beats, beats[-1] + step)

    bpm = 60.0 / step
    return BeatGrid(bpm=round(bpm, 2), beats=beats, duration=duration,
                    downbeat_times=downbeats)


def _beat_this(y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Beats + downbeats from the Beat This! transformer, on CPU or Apple GPU."""
    import torch
    from beat_this.inference import Audio2Beats

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    try:
        a2b = Audio2Beats(checkpoint_path="final0", device=device, dbn=False)
        beats, downbeats = a2b(y, SR)
    except Exception:
        if device == "cpu":
            raise
        a2b = Audio2Beats(checkpoint_path="final0", device="cpu", dbn=False)
        beats, downbeats = a2b(y, SR)
    return np.asarray(beats, dtype=float), np.asarray(downbeats, dtype=float)


def _librosa_beats(y_mix: np.ndarray, drums_path: Path | None,
                   duration: float) -> np.ndarray:
    y = y_mix
    if drums_path is not None and drums_path.exists():
        y_drums, _ = librosa.load(str(drums_path), sr=SR, mono=True)
        # Use drums only if they carry real energy (>= 2% of mix RMS).
        if _rms(y_drums) >= 0.02 * max(_rms(y_mix), 1e-9):
            y = y_drums
    _tempo, beat_times = librosa.beat.beat_track(y=y, sr=SR, units="time", trim=False)
    return np.asarray(beat_times, dtype=float)


def choose_downbeat_phase(grid: BeatGrid, chord_change_beats: list[int]) -> None:
    """Fallback when no downbeats were detected: pick the 4/4 phase whose
    downbeats catch the most chord changes."""
    if grid.downbeat_times is not None and len(grid.downbeat_times):
        return
    if not chord_change_beats:
        return
    counts = [0, 0, 0, 0]
    for b in chord_change_beats:
        counts[b % 4] += 1
    grid.downbeat_phase = int(np.argmax(counts))


def _rms(y: np.ndarray) -> float:
    return float(np.sqrt(np.mean(y**2))) if len(y) else 0.0
