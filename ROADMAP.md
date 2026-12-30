# Family Video Editor roadmap

**Phase 8 is complete.** Scene Finder includes dialogue search, a checklist, scene navigation and an optional thumbnail browser. Further Scan Themes evaluation is on hold.

Keep everyday editing simple, local and free to run. Put experiments in an optional workbench. Add dependencies when measurements show a benefit worth the installation and maintenance cost.

## Completed milestones

| Phase | Delivered |
| --- | --- |
| 1. Manual editor | MP4 playback, mute and blackout, saved projects, filtered previews and export |
| 2. Language scanning | Local Whisper transcription, custom word lists, cached transcripts and reviewable mute suggestions |
| 3. Editing and review | Waveform trimming, subtitle scanning, profiles, scene skipping, undo and redo, shortcuts and optional GPU transcription |
| 4. Visual scanning | Local NudeNet detection, adjustable sampling and sensitivity, hidden visual suggestions, blur and pixelation |
| 5. Detection Workbench | Reference events, verified speech intervals, local CLI, comparative playback and saved results |
| 6. Improved language detection | Four Whisper models, independent caches, subtitle alignment, word families and timing comparisons |
| 8. Scene Finder | Searchable dialogue, a local scene checklist, playback navigation and on-demand thumbnails |

The [offline guide](GUIDE.md) covers features available today. Unchecked items are planned work. Revisit their order as benchmark results come in.

## Phase 5. Detection Workbench (complete)

Establish a repeatable baseline for the current scanners and build reference data during normal editing.

- [x] Let users flag new and existing manual edits as **Missed by automatic scan** and record the example with its timing and context.
- [x] Let users optionally record why they rejected a suggestion. Distinguish false alarms from intentional exceptions. Record timing corrections on approval.
- [x] Add **Save as Benchmark Reference**. Save confirmed events, manually identified misses, categories, corrected boundaries and thoroughly reviewed intervals in a separate local `*.reference.json` file. Keep private reference data and results out of Git.
- [x] Build a Python command-line benchmark runner that can repeat the same scan against a reference without changing the editing project.
- [x] Add a separate workbench view to compare runs side by side, jump to disagreements, preview them and record corrections.
- [x] Save run settings, model versions, hardware, processing time, review time and results so changes can be compared over time.

**First milestone delivered.** The CPU baseline runs `small.en` on verified speech excerpts and scores multiple padding values against the same recognition pass. Compare results and listen to the original, A or B without changing movie edits. Visual examples can be recorded now. Visual scoring is planned for Phase 10.

### How to judge improvements

Prioritize recall while keeping the review queue manageable. Measure only verified portions of a reference. Approving every suggestion does not establish that a scanner found every event. Label partial results with the reviewed duration and report whole-movie totals only for fully reviewed movies.

| Measure | Question it answers |
| --- | --- |
| Missed events and recall | How many confirmed events did the scan miss? What fraction did it find? |
| Precision and false alarms per reviewed hour | How many suggestions were relevant, and how much unnecessary review did they create? |
| Start and end timing errors | How far did suggested boundaries fall from the verified boundaries? |
| Leakage and excess muting | What remained audible, and how much neighboring dialogue was lost? |
| Processing time and hands-on review time | How long did the computer work, and how long did the user spend reviewing? |

Count repeated occurrences separately. Track recognition and timing independently so a correctly recognized word with a clipped mute remains visible as a timing problem.

## Phase 6. Improved language detection (complete)

Identify which changes improve English dialogue coverage on this computer.

- [x] Compare `medium.en`, `large-v3-turbo` and `large-v3` with the `small.en` baseline. Keep the current default until results justify a change.
- [x] Add model selection, downloads, installed sizes and removal controls.
- [x] Cache each model's transcript separately. Preserve access to existing caches and keep visual results for different sampling rates.
- [x] Reconcile repeated words within a subtitle, detect subtitle offsets and use nearby dialogue to refine caption-only matches.
- [x] Support word families, alternate spellings and known transcription errors.
- [x] Compare padding and timestamp refinement strategies. Evaluate WhisperX if boundary errors remain a significant source of leakage.

**Check.** A repeat scan can switch models without losing previous transcripts. A test caption containing the same flagged word twice still produces a second candidate when Whisper detects only one occurrence.

### Phase 6 baseline check

All four CPU models found four target words with zero false alarms on a 12.6-second synthetic English clip containing one repeated word. Target times came from separately generated speech segments. The table gives total uncovered reference time across those four words at 100 ms base padding. These are interval estimates, not listening scores.

| Model | Fixed | Limit at words | Favor ending |
| --- | ---: | ---: | ---: |
| small.en | 220 ms | 604 ms | 85 ms |
| medium.en | 45 ms | 384 ms | 0 ms |
| large-v3-turbo | 184 ms | 584 ms | 65 ms |
| large-v3 | 764 ms | 1,064 ms | 564 ms |

Keep small.en and fixed padding as defaults. This short clip is a workflow check. Evaluate real movie excerpts and listen for leakage before changing defaults or adding WhisperX. The latter remains conditional because the simpler strategies achieved full interval coverage in this test.

## Phase 7. Scan Themes (evaluation paused)

Build a personal parents' guide that helps you decide what to watch, preview, discuss or edit. Keep findings separate from the Review queue. Only an explicit decision to save an edit changes the movie project.

### 7A. Try local models on familiar dialogue

- [x] Connect to an optional local Ollama installation from Python. List installed models and explain how to get started if Ollama or a model is missing. Keep the rest of the editor usable without either.
- [ ] Use the Workbench or a small command-line trial to compare Qwen3 4B and 8B on the same cached transcript excerpt, as hardware permits. Request structured JSON and validate it in Python.

**Check.** Try a known concern and a harmless exchange that uses similar words. Inspect the evidence, elapsed time and memory use before choosing a model or investing in a full scan.

**Local trial.** Ollama with Qwen3 4B reported 3.87 GB loaded. With the model loaded, the two-line trial took 7.1 seconds. The all-category test on four synthetic subtitle cues took 12 seconds including the summary. An early prompt flagged a harmless chess challenge. The revised prompt grouped the threat and response at 8?15 seconds and excluded the chess and dinner lines. The category changed from Bullying to Threats and peril when other categories were available. These are workflow checks. Full movie accuracy, runtime and the 8B comparison remain open.

### 7B. Find scenes and verify the evidence

- [x] Group timestamped Whisper words or subtitle cues into numbered segments. Analyze overlapping windows of roughly three to five minutes.
- [x] Require each finding to cite segment IDs from its window. Look up the actual dialogue and timestamps in Python. Reject invalid references and merge duplicate findings across windows.
- [x] Cache results in `Movie.themes.json`. Check the transcript, model, theme settings and prompt version before reuse. Keep private results out of Git.

**Check.** A conversation spanning two windows appears once with a playable time range. A made-up segment ID produces no finding. An unchanged repeat scan reuses the cache.

### 7C. Set family preferences

- [x] Offer theme categories with individual sensitivity settings, an off switch and custom instructions. Keep these independent of the manual edit categories.
- [x] Save preferences locally in `themes.local.json` and exclude it from Git. Allow specific requests such as “Flag dialogue that gives away the secret about Santa.”
- [x] Describe how the dialogue treats a topic, including when the meaning is unclear. Distinguish neutral mentions of beliefs, identities or relationships from hostility or explicit discussion.

**Check.** Changing a preference updates the relevant findings without rerunning Whisper or changing saved edits.

### 7D. Review findings and preview scenes

- [x] Add **Scan themes** with progress and cancellation. Show each finding's category, severity, explanation, supporting dialogue and uncertainty. Explain that silent events, tone and sarcasm can be missed.
- [x] Offer **Preview scene**, **Reviewed** and **Dismiss**. Respect **Mask words** when displaying dialogue.
- [x] Let **Create edit** open the existing Add edit dialog with suggested timing, category, label and notes. Let the user adjust everything before saving.

**Check.** Preview and dismiss a finding, then create an edit from another. Only the saved edit appears in Edits. Canceling the dialog leaves the project unchanged.

### 7E. Summarize the movie

- [x] Use a second pass over segment summaries and verified findings to distinguish isolated incidents, recurring themes and central plot elements. Report frequency separately from severity.
- [x] Start with a spoiler-safe overview. Let the user reveal details and jump from each summary to the supporting scenes. Clearly flag incomplete coverage.

**Check.** A parent can see whether bullying recurs without revealing the ending, then open the relevant scenes to judge the context.

### 7F. Check accuracy and performance

Use the [trial command](README.md#optional-scan-themes) to check familiar excerpts without replacing a saved report. The full report records elapsed scan time. Compare incidents against manually checked dialogue, including harmless exchanges with similar wording.

- [ ] Compare results on familiar movies with manually reviewed scenes. Record missed concerns, false alarms, unsupported interpretations and duplicates.
- [ ] Compare models, window sizes and prompts using scan time, peak memory and hands-on review time alongside accuracy.

**Check.** Choose defaults based on how reliably they surface known concerns and how much time the family spends reviewing them.

## Phase 8. Scene Finder (complete)

Help a parent locate scenes they already know they want to check. Keep searches local and leave edits and review decisions alone.

### 8A. Find dialogue

- [x] Search cached Whisper transcripts and timed subtitles with **Ctrl+F**. Show repeated occurrences in context, offer similar spellings and jump to the selected result.

**Check.** Find the second occurrence of a phrase, jump to it and reopen search without losing the query or changing the project.

### 8B. Scene checklist

- [x] Paste descriptions with optional approximate timestamps or ranges. Preserve untimed items and let the user correct parsed times and labels. Save progress with the movie.

**Check.** Paste point times, ranges and untimed scenes. Correct a time, check an item and reopen the movie. The checklist restores without changing the editing project.

### 8C. Scene navigation

- [x] Jump to each search window, fit the waveform to it and use existing playback, scrubbing and editing tools. Track Found, Dismissed and Still looking independently of saved edits.

**Check.** Jump to a range and a single timestamp, navigate to an untimed scene, change statuses and reopen the checklist. Confirm that scene navigation leaves saved edits and review decisions unchanged.

### 8D. Thumbnail browser

- [x] Generate optional, initially hidden thumbnails for the search window using FFmpeg. Choose a sampling interval and click a frame to seek.

**Check.** Change the interval and page while frames load. Click a frame and verify that the player pauses at the displayed time without changing the draft or scene status. Press Esc to cancel without seeking.

## Phase 9. Advanced language scanning

Offer a simple choice between shorter scans and more thorough coverage.

- [ ] Offer **Quick** for a lightweight speech model, **Balanced** for a selected model plus subtitles and **Thorough** for multiple models plus subtitles.
- [ ] Combine overlapping detections without collapsing distinct events. Show which sources found each match and allow review by confidence or disagreement.
- [ ] Add optional verification of the exported copy, preferably with a different recognizer. Treat a clean rescan as an extra check because recognizers can share blind spots.

**Check.** Compare all three modes on the same references. Show any reduction in misses alongside extra processing time, false alarms and review time.

## Phase 10. Improved visual detection

Make visual boundaries easier to review and measure coverage beyond nudity.

- [ ] Extend the workbench with visual references. Compare sampling rates, confidence thresholds, missed scenes and false alarms.
- [ ] Evaluate shot detection with PySceneDetect. Offer the detected interval, expansion to the surrounding shot and navigation between nearby boundaries.
- [ ] Try higher-frequency sampling around initial hits to refine boundaries. Separately measure brief events missed by the first pass.
- [ ] Evaluate additional classifiers individually for graphic violence, gore, obscene gestures and suggestive imagery.

**Check.** Compare each change against the existing NudeNet workflow by category. Measure how often a user has to correct the proposed scene boundaries.

## Phase 11. Experimental intelligence

Investigate persistent misses that simpler methods have not resolved.

- [ ] Test dialogue isolation on examples with music, background noise or overlapping voices.
- [ ] Evaluate local vision-language models for situations that require context across frames and for additional content categories.

**Check.** Keep experiments optional. Compare each against the best simpler approach and record disk space, memory, runtime and review burden before adopting it.

## Background

The [original brainstorm](brainstorm.md) covers the initial editor design. The [second brainstorm](brainstorm2.md) explores detection accuracy and model comparisons. The [third brainstorm](brainstorm3.md) outlines a personalized parents' guide based on movie dialogue.
