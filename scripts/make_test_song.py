"""Generate a synthetic test song (known chords + bass + drums) for pipeline smoke tests.

Am F C G, repeated, at 100 BPM. Usage: uv run python scripts/make_test_song.py tests/song.wav
"""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
BPM = 100.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT

# (root midi, intervals) — Am, F, C, G
PROGRESSION = [(57, (0, 3, 7)), (53, (0, 4, 7)), (48, (0, 4, 7)), (55, (0, 4, 7))]
REPEATS = 4  # 16 bars ≈ 38s


def midi_to_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def tone(freq, dur, kind="piano"):
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    if kind == "piano":
        y = sum(a * np.sin(2 * np.pi * freq * k * t) for k, a in
                [(1, 1.0), (2, 0.5), (3, 0.25), (4, 0.12)])
        env = np.exp(-2.2 * t)
    else:  # bass
        y = np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(2 * np.pi * 2 * freq * t)
        env = np.minimum(1, t * 80) * np.exp(-1.6 * t)
    return y * env


def main(dest: Path):
    total = REPEATS * len(PROGRESSION) * BAR + 2.0
    mix = np.zeros(int(SR * total))

    def add(sig, at):
        i = int(at * SR)
        mix[i : i + len(sig)] += sig[: len(mix) - i]

    t0 = 0.0
    for _ in range(REPEATS):
        for root, intervals in PROGRESSION:
            for iv in intervals:  # chords: one strum per half-bar
                for strum in (0.0, 2 * BEAT):
                    add(0.22 * tone(midi_to_hz(root + iv), 1.8), t0 + strum)
            # bass: root on beats 1 and 3, fifth on beat 3 alternation
            bass_root = root - 24
            add(0.5 * tone(midi_to_hz(bass_root), 0.9, "bass"), t0)
            add(0.5 * tone(midi_to_hz(bass_root), 0.9, "bass"), t0 + BEAT)
            add(0.5 * tone(midi_to_hz(bass_root + 7), 0.9, "bass"), t0 + 2 * BEAT)
            add(0.5 * tone(midi_to_hz(bass_root), 0.9, "bass"), t0 + 3 * BEAT)
            # drums: kick on every beat, hats on 8ths
            for b in range(4):
                tt = np.linspace(0, 0.12, int(SR * 0.12), endpoint=False)
                kick = np.sin(2 * np.pi * (70 - 220 * tt) * tt) * np.exp(-28 * tt)
                add(0.9 * kick, t0 + b * BEAT)
                for h in (0.0, 0.5):
                    n = int(SR * 0.04)
                    hat = np.random.default_rng(1).standard_normal(n) * np.exp(-np.linspace(0, 14, n))
                    add(0.12 * hat, t0 + (b + h) * BEAT)
            t0 += BAR

    mix /= np.max(np.abs(mix)) * 1.1
    dest.parent.mkdir(parents=True, exist_ok=True)
    sf.write(dest, np.column_stack([mix, mix]), SR)
    print(f"wrote {dest} ({total:.0f}s, {BPM:.0f} BPM, Am F C G x{REPEATS})")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "tests/song.wav"))
