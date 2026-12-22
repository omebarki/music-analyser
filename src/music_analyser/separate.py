"""Source separation: isolate Stems (bass, drums, vocals, other) with a
two-pass ensemble.

Pass 1: Mel-Band RoFormer (state of the art for vocals) splits the mix into
vocals + instrumental. Pass 2: htdemucs_ft splits the vocal-free instrumental
into bass / drums / other. Removing vocals with the stronger model first keeps
vocal bleed out of the "other" stem, which feeds chord detection.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

VOCALS_MODEL = "vocals_mel_band_roformer.ckpt"   # Kimberley Jensen, vocals SDR 12.6
INSTRUMENTAL_MODEL = "htdemucs_ft.yaml"          # Demucs v4 fine-tuned, 4 stems
MODEL_CACHE = Path.home() / ".cache" / "music-analyser" / "models"


@dataclass
class Stems:
    bass: Path
    drums: Path
    vocals: Path
    other: Path
    instrumental: Path   # full mix minus vocals (RoFormer output)


def separate(audio_path: Path, workdir: Path) -> Stems:
    """Run the two separation passes; returns paths to the stem wav files."""
    from audio_separator.separator import Separator

    out_dir = workdir / "stems"
    out_dir.mkdir(parents=True, exist_ok=True)
    sep = Separator(
        log_level=logging.WARNING,
        model_file_dir=str(MODEL_CACHE),
        output_dir=str(out_dir),
        output_format="wav",
    )

    print("  pass 1/2: vocals (Mel-Band RoFormer)")
    sep.load_model(VOCALS_MODEL)
    produced = _paths(out_dir, sep.separate(str(audio_path)))
    # Canonical names, so pass 2's "(Stem)" tags stay unambiguous.
    vocals = _pick(produced, "vocals").rename(out_dir / "vocals.wav")
    instrumental = next(p for p in produced if "(vocals)" not in p.name.lower())
    instrumental = instrumental.rename(out_dir / "instrumental.wav")

    print("  pass 2/2: bass / drums / other (htdemucs_ft)")
    sep.load_model(INSTRUMENTAL_MODEL)
    # This pass's residual "vocals" output is near-silence (pass 1 removed them).
    produced = _paths(out_dir, sep.separate(str(instrumental)))

    return Stems(
        bass=_pick(produced, "bass"),
        drums=_pick(produced, "drums"),
        vocals=vocals,
        other=_pick(produced, "other"),
        instrumental=instrumental,
    )


def _paths(out_dir: Path, filenames: list[str]) -> list[Path]:
    return [out_dir / Path(f).name for f in filenames]


def _pick(produced: list[Path], stem: str) -> Path:
    """Find the output file for a stem by the '(Stem)' tag in its filename."""
    matches = [p for p in produced if f"({stem})" in p.name.lower()]
    if len(matches) != 1:
        raise RuntimeError(
            f"expected exactly one {stem!r} stem among {[p.name for p in produced]}")
    return matches[0]
