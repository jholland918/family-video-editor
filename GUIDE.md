# Family Video Editor guide

## Quick start

**Try a single mute first.** You can check the result without exporting the whole movie.

1. Click **Open movie** and select an MP4 or MKV file, or drop it onto the editor.
2. Press **Space** to play. Press **I** just before the word and **O** just after it. Press **Space** to pause.
3. Choose **Mute** and click **Add edit**. Check the times in the dialog and click **Save**.
4. Press **R** to hear a short preview. Press **Esc** to return to the movie.
5. When you're happy with the edits, choose **Export copy** and give the new MP4 a different name.

**Want help finding words?** Choose **Scan language**. You can listen to each suggestion before approving it.

**Mask words** in the top toolbar keeps the first letter of each phrase and replaces the remaining letters with asterisks in **Edits** and **Review**. Spaces stay visible. In Review, the masked phrase replaces the dialogue excerpt, including in tooltips. In Edits, Language labels are masked and their notes are hidden. Labels for other categories stay readable. The editor remembers this setting. Saved words, playback and export are unchanged. Scan settings and Workbench can still show full words.

**Returning to a project?** Open the original movie. The editor loads saved changes and pending suggestions from the matching project file.

## Choose an edit

**Mute** silences everything in the selected interval, including music and background sound. The picture continues. Mutes appear in teal on the timeline.

**Blackout** hides the picture and keeps the sound. It appears in purple. To hide both while keeping the movie the same length, add a mute and a blackout with the same start and end times.

**Blur** softens the whole picture. **Pixelate** divides it into large blocks. Both keep audio and timing. Live playback approximates these effects. Use the rendered preview to judge the result. Choose Blackout or Skip if the picture needs to be fully hidden.

**Skip** removes picture and sound together. It appears in coral. Filtered playback jumps over the scene. The exported movie is shorter. Overlapping skips merge.

**To mark a scene**, click **+ New edit** in **Edits** or press **Ctrl+N**. Playback pauses and the waveform centers on the playhead. The gold selection starts there and lasts up to one second. Drag the handles, select a range on the waveform or change **Start** and **End**. Choose an action, click **Add edit** and confirm with **Save**. **Cancel** leaves your selection in place. You can also press **I** for Start and **O** for End during playback.

To revise an edit, select it in **Edits**, click **Update edit**, make your changes and click **Save**. This also works for suggestions you have already approved. To inspect the original scene, uncheck **Apply edits**.

## Categories, labels and notes

**Category** describes why you made an edit. Pick any of the 14 categories with any action. For example, you can mute a threatening conversation or skip a fight and categorize both as **Violence**. Choose **Other** when none fits. The next new edit starts with the category you last saved on a new edit.

**Label** is an optional short name, such as *Schoolyard fight*. It appears beside the action in **Edits**. Without a label, a language edit can show its detected word or phrase.

**Notes** are optional details for your own reference. Hover over an edit to see its category, timestamps and notes. Labels and notes stay in the project file and never appear in the exported movie.

Leave **Missed by automatic scan** unchecked for ordinary edits. Adding a category, label or notes alone does not send an example to Workbench.

## Trim with the waveform

**Movie timeline.** The upper bar shows the whole movie and its saved edits. Hover to see a timestamp. Click to jump or drag the white playhead to preview frames silently. Playback resumes on release if it was playing. The waveform centers on the destination. Scrubbing leaves Start and End unchanged and exits Loop mode.

**Audio waveform.** The lower view shows a short section of the original audio. The white line shows playback position. Gold marks your selection.

1. Select an edit or a suggestion. Under **Audio detail**, choose **4 seconds** for a single word or up to **5 mins** for a longer scene.
2. Drag either gold handle to change just that boundary. Drag elsewhere to select a new range. A click seeks without making a range.
3. Use the time fields for precise adjustments. The last three digits are milliseconds. **Center** brings the waveform back to the playhead.
4. In **Edits**, press **L** to loop the draft before saving. In **Review**, click **Proposed** before approving it.

**If you can hear part of a word**, move the start a little earlier or the end a little later. Listen again to check that the neighboring words still sound natural.

## Scene checklist

Open a movie and click **Scene checklist** beside **Find dialogue**. Use it to keep a list of scenes to look for. It works offline without a transcript or a model.

1. Paste one scene per line. Use plain lines or a bulleted or numbered list. If the text contains list markers, only the marked entries are imported so you can paste a response with an introduction.
2. Click **Add to list** to append the entries. Select a row to see the original line below it. Check the suggested times against your own copy.
3. Double-click a scene label, Start or End to change it. Leave both times blank for an untimed item, or enter just Start for a single timestamp.
4. Select a row and click **Save and go to scene** to start navigating. **Save checklist** saves and closes without jumping. **Cancel** lets you discard changes.

**Navigating scenes**

- Use **Previous**, **Next** or the scene dropdown above the movie. A blue marker on the movie timeline shows the search window. For a single timestamp the player pauses there and shows up to a minute on each side. A range starts at its first timestamp. The waveform fits the range, with a temporary **Scene** zoom for ranges longer than five minutes.
- An untimed scene leaves the playhead in place. Press **Ctrl+F** to search dialogue or scrub the movie timeline.
- Press **Space** to play or use fast-forward. Playback continues past the search window. **Go back to scene** returns to the timestamp and fits the waveform again. **Close** removes the bar and restores the previous Audio detail setting.
- Switching scenes opens **Edits** with a fresh selection. Save any draft before switching. Drag on the waveform and use **Add edit** as usual. Navigation leaves saved edits and Review decisions alone.
- Choose **Found**, **Dismissed** or **Still looking**. Changes in the navigation bar save immediately. Changes in the checklist dialog save with the checklist. All scenes remain available, including dismissed ones. Existing checked items open as Found.

**Browse original frames**

Choose **Thumbnails** on the navigation bar for a timed scene. The grid stays hidden until you open it. It shows the original video, including any material covered by a blackout, blur, pixelation or skip. Press **Esc** or **Close** to hide it without seeking.

- **Sample every** controls the spacing between frames. Start with 10 or 15 seconds for a broad search. Switch to 1 or 5 seconds for a brief moment. A 30-second option is also available. The editor remembers your interval.
- Use **Previous**, **Next** or the page number to browse up to 12 frames at a time. Each page loads locally in memory. No thumbnail files are saved.
- Click a frame to close the grid, pause at the displayed timestamp and center the waveform. The main player keeps your existing **Apply edits** setting. Your draft selection and scene status stay unchanged.
- If **Thumbnails** is disabled for an untimed scene, add a Start time in **Scene checklist** and choose **Save and go to scene**.

**Examples**

- Pirate town at 38:25
- Mermaids around 49-53 minutes
- 1:02:00 to 1:07:00 Sword fight
- Flowers in the jungle

Two-part times normally mean minutes and seconds. When a list moves from late in the first hour to a range like 1:02-1:07, the importer may infer hours and minutes. Use **1:02:00** for one hour and two minutes or **00:01:02** for one minute and two seconds to avoid ambiguity. Imported descriptions and original lines are visible as pasted.

## Find dialogue

Open a movie and press **Ctrl+F** or click **Find dialogue**. Playback pauses. Choose a cached Whisper transcript, the last subtitles scanned for this movie or **Open SRT**. Run **Scan language** once if you need a transcript. Searching works offline without Ollama.

- Leave the field blank to browse near the playhead. Type a word or part of a sentence to see every matching passage. Search ignores capitalization, punctuation and apostrophes. Brackets mark the matching words.
- Turn on **Similar words** to allow one similar spelling per phrase. Approximate matches have an ≈ symbol.
- Click a line or use **Up**, **Down** and **Enter** to jump. Press **Space** back in the editor to play. Press **Ctrl+F** again to return to the same query near the playhead. **Esc** closes search without jumping.
- Whisper results seek to the first matched word. Subtitle results seek to the start of the cue. **Last scanned subtitles** includes timing adjustments from Scan language. Files opened directly use their own timestamps.
- **Mask words** hides your search input and masks phrases in the active language filter. Other dialogue remains visible.

Search leaves selections, edits and review decisions unchanged. Existing playback filters and visual shields still apply.

## Scan language

1. Open a movie with audio. Choose **Scan language** and check the word list. Use one word, phrase or family per line. Choose **Speech model** above the tabs.
2. Start with **100 ms** of base padding and **Fixed** timing. Adjust them if part of a word slips through.
3. Choose **Save and scan**. The editor searches English dialogue on the first audio track. You can cancel a running scan and keep the previous review queue.
4. Open **Review** to check the matches. A suggestion only changes normal playback and export after you approve it.

**What gets matched?** The scan ignores case and punctuation, matches whole words and prefers the longest phrase starting at the same word. Group explicit variants with the | character, for example **color | colour | colors**. Put the preferred label first. The same format handles common mishearings and multi-word variants. The context shows what Whisper heard. Separate lines still work. Add only variants you want flagged. Overlapping voices and music can lead to missed words. For possible nudity, use Scan visuals.

**How long does it take?** A first scan can take a while. Whisper runs locally and downloads its model if missing. The NVIDIA option tries a compatible GPU and falls back to the CPU. Rescans reuse the transcript when the movie and model match.

## Speech models and timing

In **Scan language**, choose **small.en** (the default), **medium.en**, **large-v3-turbo** or **large-v3**. All four scan English dialogue. **Save and scan** remembers your model. Each movie keeps a transcript per model. Changing the word list or timing can reuse the matching transcript.

**Manage models** shows the disk space used locally. Select a model to download or remove its files. Downloads require internet access and can take several GB. A scan that needs an absent model downloads it automatically. Removing the model leaves cached transcripts, edits and references intact.

**Words and timing** lets you save a timing strategy in each profile. For 100 ms of base padding, the options work as follows.

- **Fixed** adds 100 ms before and after the word.
- **Limit at words** stops extra silence at the adjacent recognized words. This can spare nearby dialogue but can leave no padding for closely spaced words.
- **Favor ending** adds 50 ms before and 150 ms after the word. Try it if you hear the ends of words.

Use **Proposed** to check the result. To compare models in Workbench, set the same padding and timing in both columns and change only the model. To test timing, keep the model fixed.

## Scan themes

Build a local parents’ guide from dialogue. This is optional. Normal editing and the other scans work without Ollama.

1. Install Ollama for Windows and start it. In PowerShell run `ollama pull qwen3:4b` once. Allow several GB for the model. Click **Refresh** in Scan themes after adding models.
2. Open the original movie. Run **Scan language** once to create a timed transcript, or choose **Open SRT** inside **Scan themes**. Check that the subtitles match your copy of the movie.
3. Choose **Family preferences**. Select **Off**, **Strong only**, **Standard** or **Sensitive** for each topic. Keep **Custom** enabled to add a concern like “Flag dialogue that reveals the secret about Santa.” Save, choose the dialogue source and local model, then click **Scan**.
4. Start with the overview. Select a category to see its scenes. Severity describes intensity. Recurrence counts visible findings. Central means the model thinks the topic matters to the plot. **Reveal details** shows explanations and cited dialogue. **Mask words** hides all free-form report text even when details are enabled.
5. **Preview scene** plays the original image and audio with two seconds of context on each side. Saved filters and text masking do not protect this preview. **Reviewed** marks a scene as checked. **Dismiss** hides it. Use **Show dismissed** and **Restore** to bring it back.
6. **Create edit** opens Add edit. Check the range and action before saving. The explanation fills Notes only when visible. Saving adds an edit. Cancel leaves the project alone. Findings never enter Review automatically.

Each movie keeps one local `Movie.themes.json` report including unmasked dialogue and review decisions. You can read it with Ollama closed. Scan checks the dialogue, model and settings before reusing it. Changed inputs or **Rescan** replace that report and its decisions on success. Canceling a scan keeps the last completed report. Preferences live in `themes.local.json`.

The report covers the supplied text only. Check the dialogue times for partial subtitles. Gaps, transcription errors, silent events, tone and sarcasm can mislead the model. An excluded finding had an invalid response or citation. Even valid citations can be misinterpreted. Preview important scenes yourself.

## Scan visuals

1. Open a movie and click **Scan visuals**. Start with two frames per second, a minimum score of 60% and 500 ms extra on each side. Choose **Start scan**.
2. In **Review**, select a purple visual suggestion. Its picture starts hidden. **Show original** plays from shortly before the range. Choose **Hide original** to cover it again. Existing saved edits still follow **Apply edits**.
3. Choose **Blackout**, **Skip**, **Blur** or **Pixelate**. Adjust the gold boundaries or time fields. **Proposed** renders the result with surrounding footage. The footage outside the selected interval may still contain sensitive imagery.
4. Press **Esc** to return. **Approve** saves the edit. **Reject** opens the decision dialog. Pending scenes are outside normal filtering and export.

**What the score means.** NudeNet looks for visible breasts, buttocks, genitals and anus. The percentage is the strongest model score in the group. A lower threshold returns more candidates. This scan can miss nudity and flag harmless shots. It does not detect violence or reliably identify suggestive scenes.

**Adjust a scan.** The editor groups nearby hits, includes half a sample interval on both sides and adds your extra time. More frames per second can catch shorter shots and take longer. A scan at the same rate reuses local scores. Each rate has a separate cache. Switching back reuses earlier results, including compatible older caches. **Revisit visual decisions** brings back dismissed matches. Saved visual edits covering a whole suggestion stay in effect.

**Keep reviewing.** Language and visual scans share one chronological list. A new scan replaces pending results only for its own type. Cancel preserves the old list. No scan guarantees that a movie is suitable for your family.

## Review suggestions

Click the buttons beneath the list or press their letter keys. Use **Up** and **Down** in the list to move between suggestions.

Edit **Start** or **End** and press **Tab** or click away to save the timing. End must be later than Start. **Ctrl+Z** undoes a saved timing change.

**Q · Original** lets you hear the dialogue starting about two seconds before the match. Existing saved edits still follow the **Apply edits** setting.

**W · Proposed** normally renders a short clip with the proposed timing and saved edits. When it ends, you return to the same suggestion. Press **Esc** to return early. Drag the waveform handles and preview again as needed.

- **A · Approve** saves the selected edit and advances to the next suggestion.
- **D · Reject** opens the decision dialog. Press **Enter** to reject with **No reason**, or choose a reason first. **Esc** cancels.
- **Undo** reverses a decision. Reopen the original movie and select **Review** to resume later.

**Scanning language again** replaces pending language suggestions and keeps saved edits. To reconsider dismissed matches, check **Review previously dismissed matches again** in the scan dialog. Words already covered by saved mutes or skips are excluded.

## Loop an edit

In **Edits**, select a saved edit or start a new one. Click **Loop** beside **Audio detail** or press **L** to repeat the selection with the chosen amount of context on each side. This works for Mute, Blackout, Skip, Blur and Pixelate. In **Review**, Loop is available for language suggestions.

- Drag a gold waveform handle to pause. Release it to replay the revised timing. Changing the action or leaving a changed **Start** or **End** field also restarts playback.
- **Q** plays without the selected edit. Other saved edits follow **Apply edits**. **W** plays the draft with the other saved edits. When you shorten a mute, the old boundaries no longer silence the parts you trimmed away.
- **Gap** sets the pause between plays from 0 to 5 seconds in 0.1-second steps. The editor remembers your choice. The default is 0.5 seconds.
- **Context** sets how much plays on each side of the edit, from 0 to 30 seconds in 0.1-second steps. The editor remembers your choice. The default is 2 seconds before and 2 seconds after. Use a value above zero to preview a skip.
- **Space** pauses or resumes. **L** or **Esc** exits. Selecting another item or opening the save dialog stops the loop.

**R** exits the loop and renders a one-time preview of the draft with the export filters. This is useful for checking precise timing and visual effects. Visual suggestions in Review always use rendered previews.

Looping in Edits leaves your project unchanged. Choose **Add edit** or **Update edit** and click **Save** when you are ready.

## Filter profiles

Use profiles to keep different word lists and amounts of extra silence. Your original list appears under **Family**.

1. Open **Scan language** and choose the profile you want to start from.
2. Click **Duplicate** and give the copy a name.
3. Edit its words and padding. **Restore starter list** resets the current list and padding.
4. Choose **Save and scan** to keep your profiles and run the selected one. **Cancel** discards changes made in this dialog.

**Switching profiles preserves the movie's saved edits and review decisions.** To remove a previously approved mute, select it in **Edits** and choose **Remove**. To reconsider dismissed words, use the review reset checkbox.

## Use subtitles

In **Scan language**, open the **Subtitles** tab and choose an embedded text track or a matching subtitle file under **Optional subtitles**. The editor looks beside the movie for .srt, .en.srt and .eng.srt files. Use **Open SRT** to pick another file.

**Speech and subtitles** work together by default when you select subtitles. The editor keeps Whisper's word timings and adds matches it finds only in the subtitles.

**Subtitles only** skips speech recognition. This is a quick way to search captions, but the captions may differ from what you hear.

**Synchronize captions.** With speech enabled, the editor looks for a consistent offset across at least three unique phrases. It leaves captions in place if the evidence is weak. The scan summary shows any applied shift. Use **Additional subtitle shift** to fine-tune the offset in milliseconds. Positive values move captions later. Turn off automatic estimation for a purely manual correction. A constant offset cannot correct changing drift.

**Check the gold selection.** Repeated words in a caption are matched individually. For a missing occurrence, the editor estimates the interval using nearby dialogue or the word's position within a repeated caption. When it lacks useful anchors it can suggest the whole caption. Check the timing on the waveform before approving. Image-based subtitle tracks are unsupported. Exports omit subtitles.

## Playback and preview

**Apply edits** is on by default. Press **F** to compare at the same position. **ORIGINAL** means you are watching the source. **FILTERED** means saved edits are active. Neither setting changes what gets exported.

**Fast forward.** Click the double arrow beside Play to start a silent visual search. Each click cycles through **2×**, **3×**, **5×**, **7×**, **10×**, **15×**, **20×** and back to **1×**. The teal button shows your current search speed. The **Right** and **Left** arrow keys step up and down. Timestamp fields keep their normal arrow controls.

Use **10×** through **20×** to find familiar scenes. Brief shots can be easy to miss. Slow down as you approach the scene.

Click **Play 1×** to keep watching at normal speed, or press **Space** to pause and reset speed. Jumping on the upper timeline also resets speed. Fast forwarding exits Loop mode. Saved visual edits still follow **Apply edits**, and saved mutes still apply when you return to normal speed. Fast forward is available for the movie only. Playback speed has no effect on exports.

**Normal playback** uses the player clock, so timing can vary slightly. The timeline always shows original movie times, even after a skip.

**Rendered preview** uses the export filters and includes up to two seconds of context on either side. Select an edit and press **R**. If none is selected, the editor previews the last saved edit. Press **Esc** to return.

**Still hearing the word?** Check that you saved the change with **Add edit** or **Update edit**, or approved it in **Review**. Check **Apply edits**, then use the rendered preview to verify the boundaries.

## Save, undo and reopen

Adding, updating, removing, approving or rejecting saves immediately. In Review, changing **Start** or **End** and leaving the field saves the timing on the pending suggestion. It still needs approval. In Edits, use **Add edit** or **Update edit** to save changes.

**Undo** and **Redo** cover up to 100 changes in the open movie, including review decisions and scan results. Restoring a change saves it immediately. Opening a movie resets this history. Exports, filter profiles and transcripts are outside the undo history.

**To resume or move a project**, keep these files together with their original names. Open the original movie to continue.

- **Movie.mp4** or **Movie.mkv** is the original video. Give each movie in a folder a unique base name because both formats use the same project filenames.
- **Movie.scenes.json** holds your private scene checklist, original pasted lines and scene statuses.
- **Movie.family.json** holds saved edits, review decisions and pending suggestions.
- **Movie.transcript.json** caches small.en dialogue. Other models have their own files, such as **Movie.medium.en.transcript.json**.
- **Movie.2fps.visual.json** stores scores at two samples per second. Other rates use separate files. The older **Movie.visual.json** remains readable.

The app stores word lists in **filters.local.json** in the app folder. Project and transcript files can contain private dialogue. Keep them private when sharing a finished copy.

## Export a copy

1. Check the **Review** tab. Only saved edits go into the export. Pending suggestions are left out.
2. Choose **Export copy** and pick an unused filename. The original movie stays intact. You can cancel a running export.
3. Open the new MP4 and check important transitions, especially very short mutes and skips.

**Export unavailable?** Save at least one edit and exit any rendered preview. The editor can export after a scan or render finishes.

**Video and audio quality.** Mute-only exports copy the original video stream. Blackouts, skips, blur and pixelation re-encode video as 8-bit H.264 for standard SDR movies. Avoid HDR for those edits. Muted or cut audio is encoded as AAC.

Exports use the first video and first audio track. They exclude alternate tracks, subtitles and chapters. Silent movies support visual scans and all picture edits. Movies must be shorter than 24 hours.

## Detection Workbench

**Start with a short, thoroughly checked excerpt.** The Workbench tests English speech on the first audio track. You can collect visual examples too, but only language events count toward these scores.

1. Turn off **Apply edits** and listen to the original. Choose a short passage with a few target words. Verify every occurrence, including anything the scanner missed.
2. Select the passage on the waveform or set Start and End with **I** and **O**. Open **Workbench** and click **Mark reviewed**. The selection supplies the start and end. Only mark time you have checked. Overlaps merge.
3. Check the word list. It starts with the active profile. Add variants you want to test. **Use active word list** replaces the draft list. The saved benchmark list stays independent of your profiles.
4. Check each imported example. Use **Add event** for missing occurrences or **Import saved edit** for older edits. Double-click a row to correct it. Use one event per occurrence with exact spoken times, without safety padding.
5. Choose **Save as Benchmark Reference**. Under **Run and compare**, try 0 and 100 ms. The editor runs each distinct model once on the verified audio and reuses that pass for its timing variations.

**Privacy and scope.** The Workbench runs on CPU and excludes subtitles, existing edits and cached transcripts. Excerpts may transcribe differently from the whole movie. Private records stay beside the original in Movie.reference.json and Movie.benchmarks. Running a benchmark leaves the movie and editor project alone.

## Record missed detections

1. In **Edits**, click **+ New edit** or select an existing manual edit. Set the timing and choose an action.
2. Click **Add edit** or **Update edit**. Select a category and check **Missed by automatic scan**. For **Language**, enter the exact missed word or phrase separately from your label. For other categories, the example uses your label or the category name.
3. Check **Scan context**, filled from the cached transcript when available. This is separate from your personal notes. Click **Save** to save the edit and missed example together. **Undo** reverses both changes.

Updating a flagged edit updates its example. To keep the edit and remove its missed example, click **Update edit**, uncheck the box and click **Save**. Removing a flagged edit also removes its linked example from the project. A reference already saved in Workbench remains independent.

**Approve** saves the edit and records a Workbench example. If you changed Start or End using the fields, shortcuts or waveform, the example is a **Timing correction** with the exact times you approved. Keeping or restoring the suggested times records **Confirmed**. For unchanged speech suggestions, the example uses the timing before automatic padding. Check machine-generated labels and boundaries, especially for subtitle matches. An approval never marks a passage as thoroughly reviewed.

**Reject** opens a decision dialog. The default, **No reason**, dismisses the suggestion without saving feedback. Choose **False alarm** for an incorrect detection or **Intentional exception** for something you deliberately allow. These choices reveal the details to save as a Workbench example. Confirm with **Reject** to advance without creating an edit, or **Cancel** to keep the suggestion.

The Workbench imports new examples as drafts. Check them before saving a reference. The reference is independent of later changes or undo in the editor. Update it separately if you change your mind.

## Compare benchmark runs

Choose two saved runs under **Run and compare**. The summary shows verified duration. Partial coverage describes only the checked passages. The table pairs runs made from the same reference revision. **Differences only** hides shared outcomes, including shared misses.

- **Recall** is the fraction of reference targets found. **Precision** is the fraction of counted suggestions matched to targets. A dash means the denominator was zero. Intentional exceptions are counted separately.
- Repeated words count separately. A normalized phrase can match once if its unpadded interval overlaps the reference or the gap is at most 250 ms. Changing padding changes coverage without changing recognition.
- **Timing** shows signed start and end errors. A negative value means early. The summary averages absolute errors over matched targets.
- **Uncovered** estimates how much target time falls outside suggested mutes. **Excess** measures muted time outside targets. These are interval estimates. Listening is the way to check audible leakage and lost dialogue.

Select a row and use **Play original**, **Play A** or **Play B** for a short audio comparison. The original includes unfiltered audio. Select a run for **Record listening note** and the manual review timer. Pause the timer when taking a break. Runs using the same recognition pass show the same scan time.

**Correct reference** opens an event for editing. Check false alarms before adding a missing reference target. Save and rerun to score a correction. Historical results keep their original reference. **Jump to editor** closes the Workbench and selects the interval without creating an edit.

## Keyboard shortcuts

**Ctrl+F**  Find dialogue in the open movie.

**F1**  Open help. Use **Ctrl+F** inside help to search.

**Space**  Play or pause. **F** toggles saved edits.

**Right / Left**  Increase or decrease fast-forward speed. **Space** pauses and returns to 1×.

**I**  Mark the start. **O** marks the end.

**Ctrl+N**  Start a new selection in Edits.

**M**  Choose mute. **B** chooses blackout. **S** chooses skip.

**Review**  Use **Up / Down** in the list to select a suggestion. **Q** plays the original dialogue or toggles the original scene. **W** previews the proposal. **A** approves. **D**, **Shift+D** and **Delete** open the rejection dialog.

**Enter**  Open the edit dialog or approve a suggestion. Press **Esc** to cancel the dialog.

**Delete**  Remove an edit or open the rejection dialog in Review.

**L**  Toggle looping for an edit or language suggestion. **Q** plays without the current edit and **W** plays with it.

**R**  Render a one-time preview of the current loop draft, saved edit or proposal.

**Esc**  Close help or return from a rendered preview.

**Ctrl+Z**  Undo. **Ctrl+Y** or **Ctrl+Shift+Z** redoes a change.
