"""Write the GarageBand-importable MIDI file: Chords (piano) + Bass Line (fingered
bass) + Drums (channel 10), quantized to the Beat Grid, tempo embedded."""

from __future__ import annotations

from pathlib import Path

import pretty_midi

CHORD_PROGRAM = 0    # Acoustic Grand Piano
BASS_PROGRAM = 33    # Electric Bass (finger)


DRUM_HIT_BEATS = 0.125  # note length for percussion hits (note-off is cosmetic)


def write_midi(dest: Path, grid, chords, bass_notes, drum_hits=()) -> Path:
    pm = pretty_midi.PrettyMIDI(initial_tempo=grid.bpm)

    chord_inst = pretty_midi.Instrument(program=CHORD_PROGRAM, name="Chords")
    for seg in chords:
        start = grid.position_to_midi_seconds(seg.start_beat)
        end = grid.position_to_midi_seconds(seg.end_beat)
        if end <= start:
            continue
        for pitch in seg.chord_midi_notes:
            chord_inst.notes.append(pretty_midi.Note(
                velocity=78, pitch=pitch, start=start, end=end))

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
