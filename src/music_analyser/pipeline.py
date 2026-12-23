"""Orchestrates one Analysis: input -> stems -> beats -> chords -> bass -> MIDI -> players."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from . import (bassline, beatgrid, chords as chords_mod, drums as drums_mod,
               midifile, players, separate, source)


def run(input_arg: str, out_root: Path, title_override: str | None = None) -> Path:
    t0 = time.time()
    steps = 8

    with tempfile.TemporaryDirectory(prefix="music-analyser-") as tmp:
        workdir = Path(tmp)

        _step(1, steps, "Resolving source")
        src = source.resolve_source(input_arg, workdir / "download", title_override)
        print(f"  title: {src.title}")

        out_dir = out_root / source.safe_folder_name(src.title)
        assets = out_dir / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        original_m4a = source.transcode_to_m4a(src.audio_path, assets / "original.m4a")

        _step(2, steps, "Separating stems (RoFormer + Demucs — slowest step, "
                        "models download on first run)")
        stems = separate.separate(src.audio_path, workdir)
        bass_m4a = source.transcode_to_m4a(stems.bass, assets / "bass.m4a")

        _step(3, steps, "Detecting tempo, beats and downbeats (Beat This!)")
        grid = beatgrid.detect_beats(src.audio_path, stems.drums)
        print(f"  tempo: {grid.bpm} BPM, {len(grid.beats)} beats over {grid.duration:.1f}s")

        _step(4, steps, "Detecting chord progression (ISMIR 2019 neural ensemble)")
        chords = chords_mod.detect_chords(stems.instrumental, grid)
        beatgrid.choose_downbeat_phase(
            grid, [seg.start_beat for seg in chords if seg.root is not None])
        played = [c for c in chords if c.root is not None]
        print(f"  {len(played)} chord segments; e.g. " +
              " | ".join(f"{c.label_en}" for c in played[:8]))

        _step(5, steps, "Transcribing bass line (Basic Pitch)")
        bass_notes = bassline.transcribe_bass(stems.bass, grid)
        print(f"  {len(bass_notes)} bass notes")

        _step(6, steps, "Transcribing percussion (kick / snare / hi-hat)")
        drum_hits = drums_mod.transcribe_drums(stems.drums, grid)
        print(f"  {len(drum_hits)} drum hits")

        _step(7, steps, "Writing MIDI file")
        midi_path = midifile.write_midi(
            out_dir / f"{source.safe_folder_name(src.title)}.mid", grid, chords,
            bass_notes, drum_hits)
        print(f"  {midi_path.name} (import into GarageBand)")

        _step(8, steps, "Building player pages")
        players.build_output(out_dir, src.title, grid, chords, bass_notes, drum_hits,
                             original_m4a, bass_m4a)

    print(f"\nDone in {time.time() - t0:.0f}s -> {out_dir}")
    print(f"  open '{out_dir / 'chords.html'}' and '{out_dir / 'bass.html'}'")
    return out_dir


def _step(i: int, n: int, label: str) -> None:
    print(f"\n[{i}/{n}] {label}", flush=True)
