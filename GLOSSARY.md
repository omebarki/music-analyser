# Music Analyser

A local CLI tool that takes a song (audio file or YouTube link), analyses it, and produces a GarageBand-importable MIDI file plus interactive HTML player pages for the chords and the bass.

## Language

**Source**:
The song being analysed: a local audio file or the audio downloaded from a YouTube link.
_Avoid_: input, track (ambiguous with MIDI track)

**Stem**:
One instrument layer isolated from the **Source** by source separation (bass, drums, vocals, other).

**Chord Progression**:
The timed sequence of **Chord Labels** detected in the **Source** (e.g. `Am7` from 0:04 to 0:08).
_Avoid_: chord succession, chord sequence

**Chord Label**:
The name of one detected chord, from a vocabulary of major/minor triads and 7th chords, rendered in both English (`Am7`) and French solfège (`La m7`) notation.

**Bass Line**:
The timed sequence of individual notes detected in the bass **Stem**. Notes, never chords.

**Player Page**:
A standalone HTML page that plays sound in sync with an animation. The tool produces two: one for the **Chord Progression**, one for the **Bass Line**. Each can play either the original audio/**Stem** or a synthesized rendering of what was detected.
_Avoid_: html play, viewer

**Beat Grid**:
The detected tempo and beat/bar positions of the **Source**. **Chord Progression** changes and **Bass Line** notes are quantized to it, and it defines the MIDI file's tempo.

**Comping Plan**:
The rhythm the MIDI piano plays the **Chord Progression** with, derived from the **Source**'s own groove (percussion accents, or **Bass Line** onsets when there are no drums) instead of one strike per chord.
_Avoid_: humanization (that's only the rendering touch: roll, jitter, voicing), accompaniment pattern (a fixed style, see below)

**Accompaniment Pattern**:
A fixed, style-named way of playing the **Chord Progression** on the piano (Alberti, stride, maqsoum, kabyle 6/8…), chosen by toggle on the chords **Player Page** and heard in synth mode. Unlike the **Comping Plan**, it ignores the **Source**'s groove: the same figure repeats every bar. The **Comping Plan** itself is offered in the palette as the "groove" choice.
_Avoid_: style, rhythm preset

**Analysis**:
One run of the pipeline over one **Source**, producing one output folder containing the MIDI file and both **Player Pages**.
