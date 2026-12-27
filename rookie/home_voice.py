"""A natural voice that costs nothing and stays on this computer: Kokoro, an open model.

    python3 -m pip install "sherpa-onnx>=1.13,<2"     # runs it
    python3 -m rookie voice                           # gets it, once: 350 MB

It speaks English. A line in Hebrew goes to another service, or to the browser.
"""
from __future__ import annotations

import array
import calendar
import hashlib
import importlib.util
import os
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from functools import cache, lru_cache
from pathlib import Path

from .config import ROOT, WORLD_DIR

ENGINE = "sherpa-onnx>=1.13,<2"         # version 2 leaves out words it doesn't know, and says "thee bill" and "ay fee"
NEWEST_PYTHON = (3, 14)                 # version 1 has no package for a newer one
MODEL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2"
SHA256 = "60703707bc05ccd48d60e1eb723f38b07d6e474795a0b6a588d7220400e0f7a4"
SIZE = 349_886_476
NEEDED = ("model.onnx", "voices.bin", "tokens.txt", "espeak-ng-data/", "LICENSE")
FOLDER = ROOT / "state" / "voice"
MICHAEL = 16                            # one of its voices, the one of the recorded first day
RATE = 24000                            # samples a second
NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"


def installed() -> bool:
    return importlib.util.find_spec("sherpa_onnx") is not None


def fits() -> bool:
    """Can this Python run it at all?"""
    return installed() or sys.version_info[:2] <= NEWEST_PYTHON


def ready() -> bool:
    return (FOLDER / "model.onnx").exists() and installed()


def download(progress) -> None:
    """Everything happens in a folder of its own, so half a download never looks like a voice."""
    FOLDER.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=FOLDER.parent) as work:
        archive, new, checksum, done = Path(work, "voice.tar.bz2"), Path(work, "voice"), hashlib.sha256(), 0
        with urllib.request.urlopen(MODEL, timeout=60, context=_certificates()) as source, archive.open("wb") as out:
            for piece in iter(lambda: source.read(1 << 20), b""):
                checksum.update(piece)
                done += out.write(piece)
                progress(done, SIZE)
        if checksum.hexdigest() != SHA256:
            raise OSError("the file that arrived is not the one Rookie was tested with, so it was not opened")
        with tarfile.open(archive) as files:
            for file in files:
                name = file.name.partition("/")[2]
                if file.isfile() and name.startswith(NEEDED):
                    (new / name).parent.mkdir(parents=True, exist_ok=True)
                    with files.extractfile(file) as packed, (new / name).open("wb") as out:
                        shutil.copyfileobj(packed, out)
        shutil.rmtree(FOLDER, ignore_errors=True)
        new.rename(FOLDER)


def _certificates():
    """Python from python.org comes to a Mac without any. The AI packages bring their own."""
    paths = ssl.get_default_verify_paths()
    if sys.platform == "darwin" and not (paths.cafile or paths.capath) and importlib.util.find_spec("certifi"):
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    return None


@cache
def engine():
    """Takes about a second to start, so it starts once."""
    import sherpa_onnx
    kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
        model=str(FOLDER / "model.onnx"), voices=str(FOLDER / "voices.bin"), tokens=str(FOLDER / "tokens.txt"),
        data_dir=str(FOLDER / "espeak-ng-data"), lang="en-us")
    threads = max(1, min(4, os.cpu_count() or 1))
    return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(kokoro=kokoro, num_threads=threads), max_num_sentences=1))


@cache
def names() -> dict[str, str]:
    """Names as they sound. Without this, Tamar is "Tammer"."""
    return dict(line.split() for line in (WORLD_DIR / "say.txt").read_text(encoding="utf-8").splitlines())


def aloud(text: str) -> str:
    """The way a person reads it: ₪25 is "25 shekels"."""
    text = re.sub(rf"₪\s?({NUMBER})|({NUMBER})\s?(?:₪|NIS\b)",
                  lambda m: f"{m[1] or m[2]} shekel{'' if (m[1] or m[2]) == '1' else 's'}", text)
    text = re.sub(r"(\d)\s?GB\b", r"\1 gigabytes", text)
    text = re.sub(r"\b\d{4}-(\d\d)-(\d\d)\b",
                  lambda m: f"{calendar.month_name[int(m[1])]} {int(m[2])}" if 1 <= int(m[1]) <= 12 else m[0], text)
    return re.sub(r"[A-Za-z]+", lambda m: names().get(m[0].lower(), m[0]), text)


@lru_cache(maxsize=50)                  # it says some lines again and again
def speak(text: str) -> bytes:
    """Raw 16-bit samples. The voice is quiet, so they come out twice as loud, if there is room for that."""
    sound = engine().generate(aloud(text), sid=MICHAEL).samples
    louder = 32767 * min(2, 0.9 / max((abs(s) for s in sound), default=1))
    samples = array.array("h", (round(louder * s) for s in sound))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples.tobytes()


def play(path: Path) -> None:
    """Out loud, if this computer has a player for it. A server has none, and that is fine."""
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME)
        return
    player = next(filter(shutil.which, ("afplay", "paplay", "aplay")), None)
    if player:
        subprocess.run([player, str(path)], stderr=subprocess.DEVNULL, check=False)
