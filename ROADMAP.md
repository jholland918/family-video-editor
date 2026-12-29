# Family Video Editor roadmap

**Next up is Phase 7, advanced scanning.** Compare combined scans with the individual models in the Workbench.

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

The [offline guide](GUIDE.md) covers features available today. The remaining phases are planned work. Revisit their order as benchmark results come in.

## Phase 5. Detection Workbench (complete)

Establish a repeatable baseline for the current scanners and build reference data during normal editing.

- [x] Add **Report missed detection** to the editor. Use the selected range, let the user classify the miss and create an edit, then record the example with its timing and context.
- [x] Let users optionally record why they rejected a suggestion. Distinguish false alarms from intentional exceptions. Record timing corrections on approval.
- [x] Add **Save as Benchmark Reference**. Save confirmed events, manually identified misses, categories, corrected boundaries and thoroughly reviewed intervals in a separate local `*.reference.json` file. Keep private reference data and results out of Git.
- [x] Build a Python command-line benchmark runner that can repeat the same scan against a reference without changing the editing project.
- [x] Add a separate workbench view to compare runs side by side, jump to disagreements, preview them and record corrections.
- [x] Save run settings, model versions, hardware, processing time, review time and results so changes can be compared over time.

**First milestone delivered.** The CPU baseline runs `small.en` on verified speech excerpts and scores multiple padding values against the same recognition pass. Compare results and listen to the original, A or B without changing movie edits. Visual examples can be recorded now. Visual scoring is planned for Phase 8.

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

## Phase 7. Advanced scanning

Offer a simple choice between shorter scans and more thorough coverage.

- [ ] Offer **Quick** for a lightweight speech model, **Balanced** for a selected model plus subtitles and **Thorough** for multiple models plus subtitles.
- [ ] Combine overlapping detections without collapsing distinct events. Show which sources found each match and allow review by confidence or disagreement.
- [ ] Add optional verification of the exported copy, preferably with a different recognizer. Treat a clean rescan as an extra check because recognizers can share blind spots.

**Check.** Compare all three modes on the same references. Show any reduction in misses alongside extra processing time, false alarms and review time.

## Phase 8. Improved visual detection

Make visual boundaries easier to review and measure coverage beyond nudity.

- [ ] Extend the workbench with visual references. Compare sampling rates, confidence thresholds, missed scenes and false alarms.
- [ ] Evaluate shot detection with PySceneDetect. Offer the detected interval, expansion to the surrounding shot and navigation between nearby boundaries.
- [ ] Try higher-frequency sampling around initial hits to refine boundaries. Separately measure brief events missed by the first pass.
- [ ] Evaluate additional classifiers individually for graphic violence, gore, obscene gestures and suggestive imagery.

**Check.** Compare each change against the existing NudeNet workflow by category. Measure how often a user has to correct the proposed scene boundaries.

## Phase 9. Experimental intelligence

Investigate persistent misses that simpler methods have not resolved.

- [ ] Test dialogue isolation on examples with music, background noise or overlapping voices.
- [ ] Evaluate local language models for context-dependent dialogue beyond dictionary matches.
- [ ] Evaluate local vision-language models for situations that require context across frames and for additional content categories.

**Check.** Keep experiments optional. Compare each against the best simpler approach and record disk space, memory, runtime and review burden before adopting it.

## Background

The [original brainstorm](brainstorm.md) covers the initial editor design. The [second brainstorm](brainstorm2.md) explores detection accuracy and model comparisons.
