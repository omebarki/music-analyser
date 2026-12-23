"""Assemble the output folder: Player Pages, assets/data.js, audio, synth soundfonts.

Everything is loaded via <script src> / <audio src> so the pages work when
double-clicked (file:// blocks fetch/XHR, but not script and audio tags).
"""

from __future__ import annotations

import json
import shutil
import urllib.request
from dataclasses import asdict
from pathlib import Path

from . import comping

TEMPLATES = Path(__file__).parent / "templates"
SOUNDFONT_CACHE = Path.home() / ".cache" / "music-analyser" / "soundfonts"
SOUNDFONT_BASE = "https://raw.githubusercontent.com/gleitz/midi-js-soundfonts/gh-pages/FluidR3_GM"
SOUNDFONTS = ["acoustic_grand_piano-mp3.js", "electric_bass_finger-mp3.js"]


def build_output(out_dir: Path, title: str, grid, chords, bass_notes, drum_hits,
                 original_m4a: Path, bass_m4a: Path) -> None:
    assets = out_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    strikes = comping.plan(grid, chords, drum_hits, bass_notes)

    data = {
        "title": title,
        "bpm": grid.bpm,
        "duration": grid.duration,
        "beats": [round(float(b), 4) for b in grid.beats],
        "downbeats": [round(float(b), 4) for b in grid.downbeats],
        "chords": [
            {
                "start": round(seg.start, 4), "end": round(seg.end, 4),
                "en": seg.label_en, "fr": seg.label_fr,
                "notes": seg.chord_midi_notes,
                "low": seg.low_confidence,
            }
            for seg in chords
        ],
        "bass": [
            {k: v for k, v in asdict(n).items() if k not in ("start_pos", "end_pos")}
            for n in bass_notes
        ],
        # Comping Plan on the real-audio timeline: the "groove" pattern.
        "comp": [
            {
                "s": round(grid.position_to_time(st.pos), 4),
                "e": round(grid.position_to_time(st.end_pos), 4),
                "p": st.pitches, "v": st.velocity, "st": int(st.stab),
            }
            for st in strikes
        ],
    }
    (assets / "data.js").write_text(
        "window.ANALYSIS = " + json.dumps(data, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    shutil.copy2(TEMPLATES / "chords.html", out_dir / "chords.html")
    shutil.copy2(TEMPLATES / "bass.html", out_dir / "bass.html")
    shutil.copy2(TEMPLATES / "player.js", assets / "player.js")
    shutil.copy2(TEMPLATES / "patterns.js", assets / "patterns.js")

    for name in SOUNDFONTS:
        cached = _soundfont(name)
        if cached is not None:
            shutil.copy2(cached, assets / name)
        else:
            # Player JS falls back to oscillators when the soundfont is absent.
            (assets / name).write_text("// soundfont unavailable\n")

    # original_m4a / bass_m4a are produced straight into assets by the pipeline;
    # tolerate being handed outside paths too.
    for src, dest_name in ((original_m4a, "original.m4a"), (bass_m4a, "bass.m4a")):
        dest = assets / dest_name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)


def _soundfont(name: str) -> Path | None:
    SOUNDFONT_CACHE.mkdir(parents=True, exist_ok=True)
    cached = SOUNDFONT_CACHE / name
    if cached.exists() and cached.stat().st_size > 10000:
        return cached
    try:
        print(f"  downloading soundfont {name} (one-time)...")
        urllib.request.urlretrieve(f"{SOUNDFONT_BASE}/{name}", cached)
        return cached
    except Exception as exc:  # offline: degrade gracefully
        print(f"  warning: could not download {name} ({exc}); synth mode will use plain tones.")
        if cached.exists():
            cached.unlink()
        return None
