"""Chord Progression detection.

Beat-synchronous chroma (from the harmonic Stems: other + bass) matched against
chord templates (maj, min, 7, maj7, m7 for all 12 roots, plus N.C.), decoded
with Viterbi smoothing. Each segment carries a confidence; weak ones are
flagged low-confidence (greyed + "?" in the Player Page, kept in the MIDI).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np

from .beatgrid import SR, BeatGrid

NOTE_NAMES_EN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_NAMES_FR = ["Do", "Do#", "Ré", "Ré#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]

# quality -> (intervals, english suffix, french suffix, prior weight)
QUALITIES = {
    "maj":  ((0, 4, 7), "", "", 1.00),
    "min":  ((0, 3, 7), "m", "m", 1.00),
    "7":    ((0, 4, 7, 10), "7", "7", 0.97),
    "maj7": ((0, 4, 7, 11), "maj7", "maj7", 0.97),
    "m7":   ((0, 3, 7, 10), "m7", "m7", 0.97),
}

SELF_TRANSITION = 0.90          # Viterbi stickiness
EMISSION_TEMPERATURE = 0.08     # sharpens similarity differences for the Viterbi
LOW_CONFIDENCE_MARGIN = 0.04    # best-vs-second similarity margin per segment
SILENCE_FRACTION = 0.06         # of median chroma energy -> N.C.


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

    @property
    def label_en(self) -> str:
        if self.root is None:
            return "N.C."
        return NOTE_NAMES_EN[self.root] + QUALITIES[self.quality][1]

    @property
    def label_fr(self) -> str:
        if self.root is None:
            return "N.C."
        suffix = QUALITIES[self.quality][2]
        return NOTE_NAMES_FR[self.root] + (" " + suffix if suffix else "")

    @property
    def chord_midi_notes(self) -> list[int]:
        """Voicing for the MIDI chords track: root around C3 + chord tones."""
        if self.root is None:
            return []
        root = 48 + self.root  # C3..B3
        return [root - 12] + [root + i for i in QUALITIES[self.quality][0]]


def _templates() -> tuple[np.ndarray, list[tuple[int, str]], np.ndarray]:
    mats, meta, priors = [], [], []
    for root in range(12):
        for q, (intervals, _, _, prior) in QUALITIES.items():
            v = np.zeros(12)
            weights = [1.0, 0.9, 0.8, 0.9]  # root, 3rd, 5th, 7th
            for i, interval in enumerate(intervals):
                v[(root + interval) % 12] = weights[i]
            mats.append(v / np.linalg.norm(v))
            meta.append((root, q))
            priors.append(prior)
    return np.array(mats), meta, np.array(priors)


def detect_chords(other_path: Path, bass_path: Path, grid: BeatGrid) -> list[ChordSegment]:
    y_other, _ = librosa.load(str(other_path), sr=SR, mono=True)
    y_bass, _ = librosa.load(str(bass_path), sr=SR, mono=True)
    n = max(len(y_other), len(y_bass))
    y = np.zeros(n)
    y[: len(y_other)] += y_other
    y[: len(y_bass)] += 0.7 * y_bass

    hop = 512
    chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=hop)
    beat_frames = librosa.time_to_frames(grid.beats, sr=SR, hop_length=hop)
    beat_frames = np.clip(beat_frames, 0, chroma.shape[1] - 1)
    # One median chroma vector per beat interval [beat_i, beat_i+1).
    n_beats = len(grid.beats)
    sync = np.zeros((12, n_beats))
    for i in range(n_beats):
        a = beat_frames[i]
        b = beat_frames[i + 1] if i + 1 < n_beats else chroma.shape[1]
        if b > a:
            sync[:, i] = np.median(chroma[:, a:b], axis=1)
        elif i > 0:
            sync[:, i] = sync[:, i - 1]

    energies = np.linalg.norm(sync, axis=0)
    median_energy = np.median(energies[energies > 0]) if np.any(energies > 0) else 0.0
    silent = energies < SILENCE_FRACTION * median_energy

    unit = sync / np.maximum(energies, 1e-9)
    templates, meta, priors = _templates()
    sims = (templates @ unit) * priors[:, None]   # (60, n_beats)

    path = _viterbi(sims)

    # Per-beat confidence margin: best vs second-best similarity.
    sorted_sims = np.sort(sims, axis=0)
    margins = sorted_sims[-1] - sorted_sims[-2]

    # Merge consecutive identical states into segments.
    segments: list[ChordSegment] = []
    i = 0
    while i < n_beats:
        j = i
        while j < n_beats and path[j] == path[i] and silent[j] == silent[i]:
            j += 1
        if silent[i]:
            root, quality = None, None
            conf, low = 0.0, True
        else:
            root, quality = meta[path[i]]
            conf = float(np.mean(margins[i:j]))
            low = conf < LOW_CONFIDENCE_MARGIN
        end_beat = min(j, len(grid.beats) - 1)
        segments.append(ChordSegment(
            start_beat=i,
            end_beat=j,
            start=float(grid.beats[i]),
            end=float(grid.beats[end_beat]) if j < n_beats else grid.duration,
            root=root, quality=quality,
            confidence=round(conf, 4), low_confidence=low,
        ))
        i = j

    return _merge_short(segments)


def _viterbi(sims: np.ndarray) -> np.ndarray:
    """Max-product decoding with sticky self-transitions over similarity scores."""
    n_states, n_frames = sims.shape
    # Temperature softmax: cosine similarities live in a narrow band, so raw
    # log-sims can never outweigh the transition penalty; sharpen them first.
    logits = sims / EMISSION_TEMPERATURE
    log_emit = logits - np.log(np.sum(np.exp(logits - logits.max(axis=0)), axis=0)) - logits.max(axis=0)
    stay = np.log(SELF_TRANSITION)
    switch = np.log((1.0 - SELF_TRANSITION) / (n_states - 1))
    dp = log_emit[:, 0].copy()
    back = np.zeros((n_states, n_frames), dtype=int)
    for t in range(1, n_frames):
        best_prev = int(np.argmax(dp))
        cand_switch = dp[best_prev] + switch
        cand_stay = dp + stay
        choose_stay = cand_stay >= cand_switch
        back[:, t] = np.where(choose_stay, np.arange(n_states), best_prev)
        dp = np.where(choose_stay, cand_stay, cand_switch) + log_emit[:, t]
    path = np.zeros(n_frames, dtype=int)
    path[-1] = int(np.argmax(dp))
    for t in range(n_frames - 1, 0, -1):
        path[t - 1] = back[path[t], t]
    return path


def _merge_short(segments: list[ChordSegment]) -> list[ChordSegment]:
    """Absorb 1-beat blips into the previous segment."""
    out: list[ChordSegment] = []
    for seg in segments:
        if out and (seg.end_beat - seg.start_beat) < 2 and seg.root is not None \
                and out[-1].root is not None:
            out[-1].end_beat = seg.end_beat
            out[-1].end = seg.end
        elif out and out[-1].root == seg.root and out[-1].quality == seg.quality:
            out[-1].end_beat = seg.end_beat
            out[-1].end = seg.end
            out[-1].confidence = max(out[-1].confidence, seg.confidence)
            out[-1].low_confidence = out[-1].low_confidence and seg.low_confidence
        else:
            out.append(seg)
    return out
