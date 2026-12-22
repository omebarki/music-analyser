"""Resolve the Source: a local audio file or a YouTube link.

Produces a normalized m4a copy in the output assets folder (browsers play it,
and it keeps player pages consistent whatever the input format was).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

YOUTUBE_RE = re.compile(r"^https?://(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/")

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac", ".aiff", ".aif", ".wma"}


@dataclass
class Source:
    title: str
    audio_path: Path  # original-quality local audio file


def is_youtube_url(arg: str) -> bool:
    return bool(YOUTUBE_RE.match(arg))


def resolve_source(arg: str, workdir: Path, title_override: str | None = None) -> Source:
    if is_youtube_url(arg):
        src = _download_youtube(arg, workdir)
    else:
        path = Path(arg).expanduser()
        if not path.exists():
            raise FileNotFoundError(f"No such file: {path}")
        if path.suffix.lower() not in AUDIO_EXTENSIONS:
            raise ValueError(f"Not a recognized audio file: {path.name}")
        src = Source(title=path.stem, audio_path=path)
    if title_override:
        src.title = title_override
    return src


def _download_youtube(url: str, workdir: Path) -> Source:
    import yt_dlp

    if any(key in url for key in ("list=", "/playlist")):
        raise ValueError("Playlists are not supported: give a single-video URL.")

    workdir.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(workdir / "download.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    title = info.get("title") or "Untitled"
    downloads = sorted(workdir.glob("download.*"))
    if not downloads:
        raise RuntimeError("yt-dlp reported success but no file was downloaded.")
    return Source(title=title, audio_path=downloads[0])


def transcode_to_m4a(audio_path: Path, dest: Path) -> Path:
    """Copy/transcode any input audio to an .m4a the browser can play."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio_path),
         "-vn", "-c:a", "aac", "-b:a", "192k", str(dest)],
        check=True,
    )
    return dest


def safe_folder_name(title: str) -> str:
    name = re.sub(r'[\\/:*?"<>|]', "_", title).strip().strip(".")
    return name or "Untitled"
