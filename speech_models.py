"""Supported faster-whisper repositories and this editor's private model cache."""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent / ".models"
DEFAULT = "small.en"
REPOS = {
    DEFAULT: "Systran/faster-whisper-small.en",
    "medium.en": "Systran/faster-whisper-medium.en",
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "large-v3": "Systran/faster-whisper-large-v3",
}


def folder(name):
    if name not in REPOS:
        raise ValueError(f"Unsupported model: {name}")
    return ROOT / ("models--" + REPOS[name].replace("/", "--"))


def revision(name):
    ref = folder(name) / "refs" / "main"
    return ref.read_text().strip() if ref.is_file() else None


def installed(name):
    rev = revision(name)
    if not rev:
        return False
    path = folder(name) / "snapshots" / rev
    required = ["model.bin", "tokenizer.json", "config.json"]
    return all((path / file).is_file() for file in required) and any(path.glob("vocabulary.*"))


def size_mb(name):
    return sum(f.stat().st_size for f in folder(name).rglob("*")
               if f.is_file() and not f.is_symlink()) / 1_000_000


def remove(name):
    path = folder(name)
    if (ROOT.resolve() != ROOT.absolute() or path.resolve() != path.absolute()
            or path.resolve().parent != ROOT.resolve()):
        raise ValueError("Cannot remove a redirected model folder.")
    shutil.rmtree(path)


def download(name):
    from faster_whisper.utils import download_model
    folder(name)  # Validate before any network access.
    download_model(name, cache_dir=str(ROOT))
    if not installed(name):
        raise OSError("Incomplete download. Retry from Manage models.")


if __name__ == "__main__":
    download(sys.argv[1])
