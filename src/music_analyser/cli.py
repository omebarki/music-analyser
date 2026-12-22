"""CLI: uv run analyse <file-or-youtube-url> [-o DIR] [--title NAME]"""

from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path


def main() -> None:
    warnings.filterwarnings("ignore")  # librosa/coremltools noise

    parser = argparse.ArgumentParser(
        prog="analyse",
        description="Analyse a song (file or YouTube link): GarageBand MIDI + chord & bass HTML players.",
    )
    parser.add_argument("input", help="audio file path or single-video YouTube URL")
    parser.add_argument("-o", "--output", default="output",
                        help="output root directory (default: ./output)")
    parser.add_argument("--title", default=None, help="override the song title")
    args = parser.parse_args()

    from . import pipeline

    try:
        pipeline.run(args.input, Path(args.output).expanduser(), args.title)
    except KeyboardInterrupt:
        sys.exit(130)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
