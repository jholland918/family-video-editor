# Family Video Editor

A local Windows editor for finding language and possible nudity, then editing MP4 or MKV videos. Edited copies are exported as MP4.

Double-click **Family Video Editor.cmd**. It uses the project's virtual environment.
A fresh setup needs uv, Python 3.13 and FFmpeg with ffprobe and libx264 on PATH.
The first launch runs `uv sync --locked` if the environment is missing.

After updating an existing installation, run `uv sync --locked` to install new dependencies. The NudeNet package includes the local model for visual scans.

## Using the editor

Press **F1** or click **Help** for the searchable offline [user guide](GUIDE.md).
The guide covers manual editing, language, visual and theme scans, reviewing suggestions, shortcuts and exporting.

### Optional Scan themes

Install [Ollama for Windows](https://ollama.com/download/windows), run `ollama pull qwen3:4b` and follow [Scan themes](GUIDE.md#scan-themes). The editor uses the local API at 127.0.0.1 on port 11434. No additional Python packages are needed.

Run `.venv\Scripts\python themes.py trial qwen3:4b` to compare a harmless chess challenge with a threat. Append another installed model name to compare the same examples. The output includes elapsed seconds and Ollama's loaded model and VRAM sizes in bytes. These sizes do not measure total system memory use.

To try up to four minutes of cached Whisper dialogue starting ten minutes into a movie, run the following command. This prints unmasked evidence to the terminal and leaves the movie report and edits alone.

```powershell
.venv\Scripts\python themes.py trial qwen3:4b --movie "E:\Movies\Movie.mp4" --start 600 --track small.en
```

## Benchmark a reviewed excerpt

Open the original movie and select **Workbench**. Check the reference events and word list, mark only thoroughly reviewed speech intervals, then choose **Save as Benchmark Reference**. Use **Run and compare** or run the same benchmark from PowerShell.

```powershell
uv run python benchmark.py "E:\Movies\Movie.mp4" --padding 0 100 200
```

The CLI reads the matching `Movie.reference.json`, runs each selected Whisper model on CPU once for all timing settings and saves separate JSON reports in `Movie.benchmarks`. It ignores the editing project, subtitle matches and transcript cache. Reference files and reports contain private text and are excluded from Git. See [Detection Workbench](GUIDE.md#detection-workbench) for scope and scoring.

To compare models and padding strategies, use the A/B controls in Workbench or run the full set of combinations.

```powershell
uv run python benchmark.py "E:\Movies\Movie.mp4" --models small.en medium.en large-v3-turbo large-v3 --padding 100 200 --timing fixed limit tail
```

Choose **Scan language** and **Manage models** for local downloads, sizes and removal. All four models together take about 6.7 GB. The editor keeps the original small.en cache format and stores additional transcripts and visual sampling rates separately.

## Development

See the [project roadmap](ROADMAP.md) for completed milestones, the Detection Workbench and priorities for improving scan accuracy.

Run `uv run python main.py` and `uv run pytest -q`. The tests generate temporary clips using FFmpeg.

Update `GUIDE.md` alongside user-facing changes. Each second-level heading becomes a help topic.
