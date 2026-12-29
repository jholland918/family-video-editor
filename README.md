# Family Video Editor

A local Windows editor for finding language and manually muting or hiding parts of an MP4.

Double-click **Family Video Editor.cmd**. It uses the project's virtual environment.
A fresh setup needs uv, Python 3.13 and FFmpeg with ffprobe and libx264 on PATH.
The first launch runs `uv sync --locked` if the environment is missing.

## Edit a movie

1. Open an MP4 or drag it onto the window. **Apply edits** is on by default. Uncheck it to compare the original at the same playback position. Saved edits always apply to rendered previews and exports.
2. Click the timeline to seek. Press Space to play or pause. Drag across the timeline to select a range, or press I and O while watching. Refine either time in the fields.
3. Choose **Mute** for audio, **Blackout** for picture or **Skip** to cut both picture and audio. Click **Add edit**. To hide both, add both actions over the same times.
4. Press Play to hear saved mutes and see blackouts. Live playback follows the player clock and may be slightly early or late. For a closer timing check, click **Preview last saved edit**. The rendered clip includes up to two seconds on each side and all saved edits in that interval. Press Esc to return.
5. Select an edit in the list to revise it. Click **Update edit** before previewing or exporting changes. **Remove** deletes the selected edit immediately. **+ New** clears the selection for a separate edit.
6. Use **Export copy** and choose an unused filename. Check the result before relying on it.

Each add, update or removal saves to a matching `.family.json` beside the original. Reopen the original MP4 to resume. Keep the file names unchanged. Unsaved field changes are drafts.

## Fine-tune timing

The top timeline always covers the original movie. Teal marks mutes, purple marks blackouts and coral marks skips. The lower waveform reads a short section of the original audio on demand. Choose 4, 12, 30 or 60 seconds. Click **Center** to return to the playhead. Click to seek, drag to select a range, or drag a gold handle to change one boundary. Save or approve the selection to keep it.

**Skip** jumps over the scene during filtered playback and removes it from the rendered copy. Times in the editor always refer to the original. Overlapping cuts merge. Uncheck **Apply edits** to inspect a skipped scene. Allow a small safety margin and check the rendered transition, since live seeking and frame boundaries can vary.

**Undo** and **Redo** restore up to 100 project changes, including scan results, saved edits and review decisions. Each restoration is saved immediately. History resets when opening a movie. It does not modify exports, transcripts or filter profiles.

| Keys | Action |
| --- | --- |
| Space, F | Play or pause, toggle saved edits |
| I, O | Mark start, mark end |
| Ctrl+N | Start a new selection in Edits |
| M, B, S | Select mute, blackout or skip in Edits |
| Enter, Delete | Save or approve, remove or reject |
| R, Esc | Preview saved edit or proposal, return to movie |
| Ctrl+Z, Ctrl+Y | Undo, redo |

## Scan English dialogue

1. Open the original MP4 and choose **Scan language**. Edit the starter list, one word or phrase per line. Adjust the extra silence on both sides (default 100 ms). Select **Save and scan**.
2. The first speech scan uses faster-whisper small.en. With GPU enabled, it tries a compatible NVIDIA CUDA device and falls back to CPU. Uncheck the GPU option to force CPU. It downloads the model into `.models` if missing. Media stays local. A long movie may take considerable time and memory. Progress follows speech timestamps. Cancel stops the job and keeps the previous review queue.
3. In **Review**, select a suggestion to see it in context. **Play without proposal** plays the movie from two seconds earlier. **Preview proposed mute** renders a clip with the selected mute and all saved edits. Return with Esc. Adjust the time fields to refine the proposed mute before preview or approval.
4. **Approve** saves a mute and advances. **Reject** dismisses it. Normal playback and export use saved edits only. Pending suggestions and decisions survive reopening the movie. Select **Review** to continue.

**Profiles.** Your existing word list becomes the Family profile. Choose **Duplicate** to create a named copy with its own list and padding. **Save and scan** saves the profiles. Switching profiles keeps saved movie edits and past decisions. Use the review reset option if you want to reconsider previously dismissed matches.

**Subtitle scans.** Select an embedded text track or an accompanying .srt, .en.srt or .eng.srt file. Use **Open SRT** for another file. Combined scanning keeps Whisper word timings and adds subtitle matches missed in the corresponding interval. **Subtitles only** skips transcription. Each additional subtitle suggestion covers the entire caption plus padding. Review and trim it using the waveform. Image subtitles are unsupported. Subtitles are used for detection and are excluded from exports.

The dictionary matches whole words, ignoring case and punctuation. Include variants separately. For overlapping phrases starting at the same word, the longest wins. Recognition and timing can be wrong, especially with background music or overlapping voices. A scan cannot guarantee removal of every word.

Your list and padding are saved in `filters.local.json` in the app folder. The full transcript is stored beside the movie in `*.transcript.json`. The project file also contains matched words and nearby dialogue. Treat these files as private. Scanning again uses the cached transcript if the file name, size, modification time and model match. Remove the transcript to force fresh transcription. Rescanning replaces pending suggestions and keeps existing edits. To revisit past decisions, check the review reset option. Words already covered by a saved mute are skipped.

## Scope

- The first video and first audio track are used. Additional tracks, subtitles and chapters are excluded. Audio-free video supports blackout and skip.
- Mute-only exports copy the video stream. Blackouts and skips re-encode to H.264 8-bit 4:2:0, intended for standard SDR movies. Avoid HDR sources. Muted audio is encoded as AAC.
- Timing is limited by video frames and audio blocks. Leave a small margin around sensitive material. A seeked preview can differ slightly at edit boundaries.
- Very long selections take longer to preview. Projects must be under 24 hours.

## Development

Run `uv run python main.py` and `uv run pytest -q`. The tests generate temporary clips using FFmpeg.
