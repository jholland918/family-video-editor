# Family Video Editor

A local Windows editor for finding language and possible nudity, then editing parts of an MP4.

Double-click **Family Video Editor.cmd**. It uses the project's virtual environment.
A fresh setup needs uv, Python 3.13 and FFmpeg with ffprobe and libx264 on PATH.
The first launch runs `uv sync --locked` if the environment is missing.

After updating an existing installation, run `uv sync --locked` to install new dependencies. The NudeNet package includes the local model for visual scans.

## Using the editor

Press **F1** or click **Help** for the searchable offline [user guide](GUIDE.md).
The guide covers manual editing, language and visual scans, reviewing suggestions, shortcuts and exporting.

## Development

See the [project roadmap](ROADMAP.md) for completed milestones, the planned Detection Workbench and priorities for improving scan accuracy.

Run `uv run python main.py` and `uv run pytest -q`. The tests generate temporary clips using FFmpeg.

Update `GUIDE.md` alongside user-facing changes. Each second-level heading becomes a help topic.
