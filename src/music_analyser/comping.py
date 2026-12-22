"""Comping Plan: derive the piano's rhythm from the song itself.

A pianist comping a song does not restrike mechanically on every barline:
they lock onto the groove. Here the percussion transcription provides that
groove — kick and snare, its skeleton, are folded into one histogram of
accent positions within the bar (8th-note slots), and the strongest slots
become the piano's comping pattern. Per-bar percussion energy drives the
dynamics; a bar with no percussion is played as one sustained chord
(ballad touch); an off-beat hit that lands an 8th before a chord change
becomes a push (the new chord anticipated, held through the barline).
When the song has no usable percussion, bass-note onsets stand in as the
groove source; with no groove at all, every bar is a ballad bar.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

import numpy as np

MAX_HITS_PER_BAR = 4       # a comping hand stays sparser than the drummer
SLOT_WEIGHT_FLOOR = 0.35   # slot kept if it carries >= this share of the peak
SYNCOPATION_BONUS = 1.5    # a pianist favours the groove's off-beat accents;
                           # straight quarter notes are the drummer's job
STAB_MAX_BEATS = 0.5       # off-beat stabs in energetic bars last an 8th
VEL_SOFT, VEL_SPAN = 56, 30   # base velocity = VEL_SOFT + VEL_SPAN * energy
ACCENT_CHANGE = 8          # chord-change strike
ACCENT_DOWNBEAT = 3


@dataclass
class CompStrike:
    pos: float             # beat position of the strike
    end_pos: float         # beat position of the release
    pitches: list[int]     # voicing, bottom-up
    velocity: int          # base velocity (voicing/humanization applied later)
    stab: bool             # short rhythmic hit (tighter roll, shorter ring)


def plan(grid, chords, drum_hits, bass_notes) -> list[CompStrike]:
    bars = _bar_starts(grid)
    if not bars:
        return []
    bar_len = float(np.median(np.diff(bars))) if len(bars) > 1 else 4.0
    slots_per_bar = max(2, int(round(bar_len * 2)))

    events = _groove_events(drum_hits, bass_notes, len(bars))
    slots = _comp_slots(events, bars, slots_per_bar)
    energy = _bar_energy(drum_hits or bass_notes, bars)

    positions = _strike_positions(chords, bars, slots, energy)
    return _assign_chords(chords, positions, energy, bars)


def _bar_starts(grid) -> list[float]:
    starts = sorted({float(round(grid.time_to_position(t))) for t in grid.downbeats})
    if starts and starts[0] > 0:
        starts.insert(0, 0.0)   # pickup bar before the first downbeat
    return starts or [0.0]


def _groove_events(drum_hits, bass_notes, n_bars) -> list[tuple[float, int]]:
    """(beat position, velocity) of the groove skeleton: kick + snare if the
    song carries real percussion, bass onsets otherwise."""
    skeleton = [(h.start_pos, h.velocity) for h in drum_hits if h.pitch in (36, 38)]
    if len(skeleton) >= n_bars:
        return skeleton
    return [(n.start_pos, n.velocity) for n in bass_notes]


def _comp_slots(events, bars, slots_per_bar) -> set[int]:
    """The bar-relative 8th-note slots the piano comps on, learned from where
    the song itself puts its accents. Slot 0 (the downbeat) is always played."""
    hist = np.zeros(slots_per_bar)
    for pos, vel in events:
        i = bisect_right(bars, pos) - 1
        slot = int(round((pos - bars[i]) * 2))
        if 0 <= slot < slots_per_bar:
            hist[slot] += vel
    hist[1::2] *= SYNCOPATION_BONUS
    selected = {0}
    if hist.max() > 0:
        for s in np.argsort(hist)[::-1]:
            if len(selected) >= MAX_HITS_PER_BAR:
                break
            if hist[s] >= SLOT_WEIGHT_FLOOR * hist.max():
                selected.add(int(s))
    return selected


def _bar_energy(hits, bars) -> np.ndarray:
    """How hard the song plays in each bar, 0..1, from percussion (or bass)
    velocity. 0 = silent bar, played as a sustained ballad chord."""
    sums = np.zeros(len(bars))
    for h in hits:
        sums[bisect_right(bars, h.start_pos) - 1] += h.velocity
    nonzero = sums[sums > 0]
    if not len(nonzero):
        return sums
    return np.clip(sums / np.percentile(nonzero, 85), 0.0, 1.0)


def _strike_positions(chords, bars, slots, energy) -> list[float]:
    positions: set[float] = set()
    for i, bar in enumerate(bars):
        bar_slots = slots if energy[i] > 0 else {0}
        positions.update(bar + s / 2 for s in bar_slots)
    positions.update(float(seg.start_beat) for seg in chords if seg.chord_midi_notes)
    return sorted(positions)


def _assign_chords(chords, positions, energy,
                   bars) -> list[CompStrike]:
    segs = [s for s in chords if s.chord_midi_notes and s.end_beat > s.start_beat]
    starts = [s.start_beat for s in segs]
    strikes: list[CompStrike] = []
    consumed: set[float] = set()   # chord-change strikes replaced by a push

    for k, pos in enumerate(positions):
        if pos in consumed:
            continue
        i = bisect_right(starts, pos) - 1
        seg = segs[i] if i >= 0 and pos < segs[i].end_beat else None

        # Push: an off-beat hit an 8th before a chord change anticipates the
        # new chord and holds it through the barline.
        pushed = None
        if pos % 1 == 0.5:
            j = bisect_right(starts, pos + 0.5) - 1
            if (j >= 0 and segs[j].start_beat == pos + 0.5
                    and _energy_at(energy, bars, pos) >= 0.3):
                pushed = segs[j]
        if pushed is not None:
            seg, is_change = pushed, True
            consumed.add(pos + 0.5)
        elif seg is None:
            continue
        else:
            is_change = pos == seg.start_beat

        nxt = next((p for p in positions[k + 1:] if p not in consumed),
                   float(seg.end_beat))
        end = min(nxt, float(seg.end_beat))
        e = _energy_at(energy, bars, pos)
        stab = pos % 1 != 0 and not pushed and e >= 0.4
        if stab:
            end = min(end, pos + STAB_MAX_BEATS)
        if end <= pos:
            continue

        vel = VEL_SOFT + round(VEL_SPAN * e)
        if is_change:
            vel += ACCENT_CHANGE
        elif pos % 1 == 0 and pos in bars:
            vel += ACCENT_DOWNBEAT
        strikes.append(CompStrike(pos=pos, end_pos=end, pitches=sorted(seg.chord_midi_notes),
                                  velocity=vel, stab=stab))
    return strikes


def _energy_at(energy: np.ndarray, bars, pos: float) -> float:
    return float(energy[bisect_right(bars, pos) - 1])
