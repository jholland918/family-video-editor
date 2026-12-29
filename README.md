# Family Video Editor

A local Windows editor for manually muting or hiding parts of an MP4.

Double-click **Family Video Editor.cmd**. It uses the project's virtual environment.
A fresh setup needs uv, Python 3.13 and FFmpeg with ffprobe and libx264 on PATH.
The first launch runs `uv sync --locked` if the environment is missing.

## Edit a movie

1. Open an MP4 or drag it onto the window. **Apply edits** is on by default. Uncheck it to compare the original at the same playback position. Saved edits always apply to rendered previews and exports.
2. Click the timeline to seek. Press Space to play or pause. Drag across the timeline to select a range, or press I and O while watching. Refine either time in the fields.
3. Choose **Mute** for audio or **Blackout** for picture. Click **Add edit**. To hide both, add both actions over the same times.
4. Press Play to hear saved mutes and see blackouts. Live playback follows the player clock and may be slightly early or late. For a closer timing check, click **Preview last saved edit**. The rendered clip includes up to two seconds on each side and all saved edits in that interval. Press Esc to return.
5. Select an edit in the list to revise it. Click **Update edit** before previewing or exporting changes. **Remove** deletes the selected edit immediately. **+ New** clears the selection for a separate edit.
6. Use **Export copy** and choose an unused filename. Check the result before relying on it.

Each add, update or removal saves to a matching `.family.json` beside the original. Reopen the original MP4 to resume. Keep the file names unchanged. Unsaved field changes are drafts.

## Scope

- The first video and first audio track are used. Additional tracks, subtitles and chapters are excluded. Audio-free video supports blackout.
- Mute-only exports copy the video stream. Blackouts re-encode to H.264 8-bit 4:2:0, intended for standard SDR movies. Avoid HDR sources. Muted audio is encoded as AAC.
- Timing is limited by video frames and audio blocks. Leave a small margin around sensitive material. A seeked preview can differ slightly at edit boundaries.
- Very long selections take longer to preview. Projects must be under 24 hours. Automatic detection is outside this first version.

## Development

Run `uv run python main.py` and `uv run pytest -q`. The tests generate temporary clips using FFmpeg.
