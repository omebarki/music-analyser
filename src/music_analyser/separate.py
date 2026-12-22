"""Source separation: isolate Stems (bass, drums, vocals, other) with Demucs."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MODEL = "htdemucs"


@dataclass
class Stems:
    bass: Path
    drums: Path
    vocals: Path
    other: Path


def separate(audio_path: Path, workdir: Path) -> Stems:
    """Run Demucs; returns paths to the four stem wav files."""
    out_dir = workdir / "demucs"
    cmd = [
        sys.executable, "-m", "demucs.separate",
        "-n", MODEL,
        "-o", str(out_dir),
        "--filename", "{stem}.{ext}",
        str(audio_path),
    ]
    subprocess.run(cmd, check=True)
    stem_dir = out_dir / MODEL
    stems = Stems(
        bass=stem_dir / "bass.wav",
        drums=stem_dir / "drums.wav",
        vocals=stem_dir / "vocals.wav",
        other=stem_dir / "other.wav",
    )
    for name in ("bass", "drums", "vocals", "other"):
        p = getattr(stems, name)
        if not p.exists():
            raise RuntimeError(f"Demucs did not produce the {name} stem at {p}")
    return stems
