# Brainstorm pt 2

At this point, I'd shift your focus from adding functionality to **measuring and improving detection accuracy**.

## **Language scanning**

I'd evaluate the following upgrades, in roughly this order:

| Enhancement                   | Potential benefit                              |
| ----------------------------- | ---------------------------------------------- |
| Whisper `medium.en`           | Improved transcription accuracy                |
| Whisper `large-v3-turbo`      | Alternative balance of speed and accuracy      |
| Whisper `large-v3`            | Higher accuracy potential                      |
| WhisperX                      | More precise word boundaries                   |
| Subtitle cross-referencing    | Catch missed dialogue                          |
| Dialogue isolation            | Improve recognition amid background noise      |
| Local LLM transcript analysis | Detect inappropriate dialogue beyond profanity |

Rather than immediately replacing `small.en`, I'd expose model selection in the application's settings.

The biggest distinction is that **transcription accuracy and timestamp accuracy are separate problems**. A model can correctly recognize a swear word but still provide timestamps that leave part of it audible.

## **Visual scanning**

NudeNet is a reasonable starting point, but I'd eventually want multiple independent visual detectors.

| Detector              | Responsibility                                   |
| --------------------- | ------------------------------------------------ |
| NudeNet               | Nudity and exposed body parts                    |
| Violence classifier   | Graphic violence and gore                        |
| Gesture detector      | Obscene gestures                                 |
| Vision-language model | Suggestive or otherwise inappropriate situations |
| Scene detector        | Determine appropriate editing boundaries         |

NudeNet alone won't reliably detect things such as sexual situations without nudity, provocative dancing, or inappropriate gestures.

## **Build a detection workbench**

Similar to the development workbenches you've built for Stacks, I'd consider adding a dedicated **Detection Workbench** to this application.

It could allow you to:

- Run different models against the same video.
- Compare detection results side by side.
- Experiment with confidence thresholds.
- Adjust frame sampling frequency.
- Measure processing time.
- Record false positives and missed detections.
- Evaluate timestamp accuracy.
- Compare CPU and GPU performance.

This would also give Codex a way to objectively evaluate model upgrades instead of relying solely on claims about model quality.

## **Recommended next priorities**

| Priority | Enhancement                                                             |
| -------- | ----------------------------------------------------------------------- |
| 1        | Language detection benchmarking                                         |
| 2        | Configurable Whisper model selection                                    |
| 3        | Word timestamp refinement                                               |
| 4        | Visual detection benchmarking                                           |
| 5        | Additional visual classifiers                                           |
| 6        | Context-aware filtering using local language and vision-language models |

I would especially prioritize **recall over precision** for your use case. I'd rather have the application flag five harmless instances that you can quickly dismiss than miss one objectionable instance during a family movie night.

You've reached the point where the application could evolve into a genuinely useful personal content-filtering platform rather than simply a video editor with a profanity scanner.
