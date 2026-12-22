"""Write the GarageBand-importable MIDI file: Chords (piano) + Bass Line (fingered bass),
quantized to the Beat Grid, tempo embedded."""

from __future__ import annotations

from pathlib import Path

import pretty_midi

CHORD_PROGRAM = 0    # Acoustic Grand Piano
BASS_PROGRAM = 33    # Electric Bass (finger)


def write_midi(dest: Path, grid, chords, bass_notes) -> Path:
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

    pm.instruments.extend([chord_inst, bass_inst])
    dest.parent.mkdir(parents=True, exist_ok=True)
    pm.write(str(dest))
    return dest
