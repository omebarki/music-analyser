"""Percussion transcription: band-split onset detection on the drums Stem,
mapped to General MIDI drum notes (kick / snare / hi-hat), quantized to the
Beat Grid. The three voices land on one channel-10 "Drums" track in the MIDI.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np
from scipy.signal import butter, sosfiltfilt

SR = 22050

# General MIDI percussion notes (channel 10).
KICK = 36    # Bass Drum 1
SNARE = 38   # Acoustic Snare
HIHAT = 42   # Closed Hi-Hat

# (GM note, band low Hz, band high Hz, sustain window s after onset, floor,
# min share) — bands chosen so each voice dominates its own. Energy is
# measured after the attack: late enough that another voice's broadband attack
# click has died, early enough to catch the body of the hit. A hit must reach
# `floor` x the band's strong-hit level (p90); weaker candidates are bleed,
# not real hits. It must also carry `min share` of the whole stem's energy in
# that window, or the band holds only bleed (p90 is then self-referential: a
# song with no snare still has mid-band candidates). The closed hi-hat decays
# in tens of ms, so its window is earlier and its floor lower; it gets no
# share gate because it rings quietly under much louder kicks and snares.
BANDS = [
    (KICK, 30.0, 140.0, (0.015, 0.075), 0.3, 0.1),
    (SNARE, 200.0, 2500.0, (0.015, 0.075), 0.3, 0.18),
    (HIHAT, 6000.0, 10000.0, (0.005, 0.045), 0.12, 0.0),
]

MIN_VELOCITY = 40


@dataclass
class DrumHit:
    start: float          # real seconds, snapped to 16th grid
    pitch: int            # GM drum note
    velocity: int
    start_pos: float      # beat position (for the MIDI timeline)


def transcribe_drums(drums_stem: Path | None, grid) -> list[DrumHit]:
    if drums_stem is None or not drums_stem.exists():
        return []
    y, _ = librosa.load(str(drums_stem), sr=SR, mono=True)
    if len(y) < SR or _rms(y) < 1e-4:  # silent or sub-second stem: no percussion
        return []

    hits: list[DrumHit] = []
    for pitch, lo, hi, window, floor, min_share in BANDS:
        hits.extend(_band_hits(y, pitch, lo, hi, window, floor, min_share, grid))
    return _dedupe(hits)


def _band_hits(y: np.ndarray, pitch: int, lo: float, hi: float,
               window: tuple[float, float], floor: float, min_share: float,
               grid) -> list[DrumHit]:
    sos = butter(4, [lo, hi], btype="bandpass", fs=SR, output="sos")
    band = sosfiltfilt(sos, y)

    env = librosa.onset.onset_strength(y=band, sr=SR)
    onsets = librosa.onset.onset_detect(
        onset_envelope=env, sr=SR, units="frames", backtrack=False)
    if not len(onsets):
        return []

    times = librosa.frames_to_time(onsets, sr=SR)
    sustains = np.array([_sustain_rms(band, t, window) for t in times])
    # Normalize against the band's strong hits, not its single loudest peak,
    # so one accent doesn't mute the rest of the song.
    ref = float(np.percentile(sustains, 90))
    if ref <= 0:
        return []

    hits = []
    for t, sustain in zip(times, sustains):
        rel = float(sustain) / ref
        if rel < floor:
            continue
        if min_share > 0:
            full = _sustain_rms(y, float(t), window)
            if sustain < min_share * full:
                continue
        snapped, pos = grid.snap_time(float(t), subdivision=4)
        velocity = max(MIN_VELOCITY, min(127, int(rel * 112)))
        hits.append(DrumHit(start=round(snapped, 4), pitch=pitch,
                            velocity=velocity, start_pos=pos))
    return hits


def _sustain_rms(band: np.ndarray, onset_time: float,
                 window: tuple[float, float]) -> float:
    i0 = int((onset_time + window[0]) * SR)
    i1 = int((onset_time + window[1]) * SR)
    return _rms(band[i0:i1])


def _dedupe(hits: list[DrumHit]) -> list[DrumHit]:
    """One hit per (grid slot, drum voice): keep the loudest."""
    best: dict[tuple[float, int], DrumHit] = {}
    for h in hits:
        key = (h.start_pos, h.pitch)
        if key not in best or h.velocity > best[key].velocity:
            best[key] = h
    return sorted(best.values(), key=lambda h: (h.start_pos, h.pitch))


def _rms(y: np.ndarray) -> float:
    return float(np.sqrt(np.mean(y**2))) if len(y) else 0.0
