"""Write the GarageBand-importable MIDI file: Chords (piano) + Bass Line (fingered
bass) + Drums (channel 10), quantized to the Beat Grid, tempo embedded."""

from __future__ import annotations

import random
from pathlib import Path

import pretty_midi

from . import comping

CHORD_PROGRAM = 0    # Acoustic Grand Piano
BASS_PROGRAM = 33    # Electric Bass (finger)


DRUM_HIT_BEATS = 0.125  # note length for percussion hits (note-off is cosmetic)

# Piano humanization (all seconds unless noted)
ROLL_MIN, ROLL_MAX = 0.008, 0.020   # per-note stagger of a rolled chord, bottom-up
STAB_ROLL_MIN, STAB_ROLL_MAX = 0.003, 0.008   # rhythmic stabs stay tight
ONSET_JITTER = 0.006                # +/- random offset of each strike
LIFT = 0.045                        # hands-off gap before the next strike
VEL_JITTER = 4                      # +/- per note
_RNG_SEED = 20241222                # deterministic output for identical input


def write_midi(dest: Path, grid, chords, bass_notes, drum_hits=()) -> Path:
    pm = pretty_midi.PrettyMIDI(initial_tempo=grid.bpm)

    chord_inst = pretty_midi.Instrument(program=CHORD_PROGRAM, name="Chords")
    strikes = comping.plan(grid, chords, drum_hits, bass_notes)
    chord_inst.notes.extend(_piano_chord_notes(grid, strikes))

    bass_inst = pretty_midi.Instrument(program=BASS_PROGRAM, name="Bass Line")
    for n in bass_notes:
        start = grid.position_to_midi_seconds(n.start_pos)
        end = grid.position_to_midi_seconds(n.end_pos)
        if end <= start:
            continue
        bass_inst.notes.append(pretty_midi.Note(
            velocity=n.velocity, pitch=n.pitch, start=start, end=end))

    drum_inst = pretty_midi.Instrument(program=0, is_drum=True, name="Drums")
    for h in drum_hits:
        start = grid.position_to_midi_seconds(h.start_pos)
        drum_inst.notes.append(pretty_midi.Note(
            velocity=h.velocity, pitch=h.pitch, start=start,
            end=grid.position_to_midi_seconds(h.start_pos + DRUM_HIT_BEATS)))

    pm.instruments.extend([chord_inst, bass_inst])
    if drum_inst.notes:
        pm.instruments.append(drum_inst)
    dest.parent.mkdir(parents=True, exist_ok=True)
    pm.write(str(dest))
    return dest


def _piano_chord_notes(grid, strikes: list[comping.CompStrike]) -> list[pretty_midi.Note]:
    """Render the Comping Plan the way a pianist's hands land: each strike
    slightly rolled bottom-up (tighter on rhythmic stabs), bass and top
    voices brought out over the inner voices, a touch of random timing and
    velocity (seeded, so identical input gives identical MIDI), and a small
    lift before the next strike instead of a mechanical legato."""
    rng = random.Random(_RNG_SEED)
    notes: list[pretty_midi.Note] = []
    for strike in strikes:
        start = grid.position_to_midi_seconds(strike.pos)
        release = grid.position_to_midi_seconds(strike.end_pos)

        start = max(0.0, start + rng.uniform(-ONSET_JITTER, ONSET_JITTER))
        release -= min(LIFT, max(0.0, (release - start) * 0.25))

        roll = (rng.uniform(STAB_ROLL_MIN, STAB_ROLL_MAX) if strike.stab
                else rng.uniform(ROLL_MIN, ROLL_MAX))
        for i, pitch in enumerate(strike.pitches):
            onset = start + i * roll
            if release - onset < 0.02:
                continue
            if i == 0:                              # left-hand bass note leads
                vel = strike.velocity + 5
            elif i == len(strike.pitches) - 1:      # melody-side top voice
                vel = strike.velocity + 2
            else:                                   # inner voices sit back
                vel = strike.velocity - 4
            vel += rng.randint(-VEL_JITTER, VEL_JITTER)
            notes.append(pretty_midi.Note(
                velocity=max(1, min(127, vel)), pitch=pitch,
                start=onset, end=release))
    return notes
