My question to ChatGPT: Is it feasible to vibe code an app that'll filter videos for language and sometimes visual content? Provided I have the mp4 available?

ChatGPT Response:

For this particular application, I'd recommend a **Python-powered processing backend with a React/TypeScript desktop interface**, packaged using Electron.

Although you're experienced with C# and .NET, most of the AI and media analysis ecosystem you would need is already readily accessible in Python. I'd prioritize compatibility with those tools over keeping everything in .NET.

## **Recommended tech stack**

| Component                 | Technology                   |
| ------------------------- | ---------------------------- |
| Desktop application       | Electron                     |
| User interface            | React + TypeScript           |
| UI components             | shadcn/ui + Tailwind CSS     |
| Backend                   | Python + FastAPI             |
| Speech recognition        | faster-whisper               |
| Word timestamp refinement | WhisperX (optional)          |
| Video processing          | FFmpeg + FFprobe             |
| Video playback            | HTML5 video, initially       |
| Audio waveform            | WaveSurfer.js                |
| Visual analysis           | OpenCV + ONNX Runtime        |
| Nudity detection          | NudeNet                      |
| Scene detection           | PySceneDetect                |
| Persistence               | SQLite + JSON edit manifests |
| Background processing     | Python worker processes      |
| Testing                   | Pytest + Vitest + Playwright |

## **Architecture**

**Electron Desktop Application**

React · TypeScript · Tailwind

Video player

Review timeline

Filter settings

Local REST API

**Python / FastAPI**

Project management · Job orchestration · SQLite

**Language**

Whisper

**Visuals**

AI classifiers

**Media**

FFmpeg

**Filtered MP4**

Everything runs locally on your computer.

## **Why Electron and React?**

The most complicated part of your frontend will likely be creating an intuitive video editing interface.

React's ecosystem lends itself well to building:

- Interactive, zoomable timelines
- Draggable editing regions
- Audio waveforms
- Video previews
- Searchable transcripts
- Keyboard shortcuts
- Content filtering controls

Electron provides access to the local filesystem and native desktop capabilities while letting you build the interface using web technologies.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.electronjs.org\&sz=32)

Electron



WaveSurfer.js is particularly promising for this application.

[@wavesurfer/react の TimelinePlugin・RegionsPlugin について #wavesurfer.js - Qiita](https://images.openai.com/static-rsc-4/FTTMJL9ipOf2gJflIDffyk-soIgTItOCcWCvSDIwSFw6EqYYUk3RUAN2HhOdTSSefrnP-6wAMiUKvRqovQjA7ycRkoZEwTnya9K7qNbvFz2ZY-FZf4_D0HrD86aq4RY75P90h2BYqg8aZ7z7T1RUUxwy8Qlpv3IUm2Mwy6tbgfo?purpose=inline)

[rulerGrid + regions - CodeSandbox](https://images.openai.com/static-rsc-4/xRIlJkDN-AMGiSWvzkmvWdEH4Vuouiuml2OYdnnoc2zd2PPQFkPGE64hj7P5M166XjUhq0SGAKiE4tZSHuABWn1Aaw3InJ9RHiDraqG2AteEMT2stn2mIL3qiJecgIp0Mo6AMH04Ur6IM19UEr-TVxokH87Tqm6V47a8KbsAvfQ?purpose=inline)

[Wavesurfer Spectrogram - front-end - Prodigy Support](https://images.openai.com/static-rsc-4/v0KLUiG2Rpn78XLjT8o6THDODPI0KbvtN427VlWmExeEH9NjYOKYJ0WBDXC6FF5Di4SQrEhQOa0yjre2p4KtFj4vdwZV1d9IirQ0VSrfFmuZU-boD01yEffiAQseMX2l3095ingvjJR8_Jw3Hg4UHstyRg7RigrNGiMCxwY164U?purpose=inline)

7

You'd want to precompute waveform peaks rather than decode a two-hour movie's entire audio track into browser memory. WaveSurfer supports this approach.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://wavesurfer-js.pages.dev\&sz=32)

wavesurfer-js.pages.dev



## **Alternative stacks worth considering**

| Stack                         | Vibe coding suitability | Media ecosystem | UI flexibility |
| ----------------------------- | ----------------------- | --------------- | -------------- |
| **Electron + React + Python** | Excellent               | Excellent       | Excellent      |
| Tauri + React + Python        | Very good               | Good            | Excellent      |
| Python + PySide6 (Qt)         | Very good               | Excellent       | Good           |
| C# WPF + Python               | Very good               | Excellent       | Good           |
| C# Avalonia + Python          | Very good               | Good            | Very good      |
| Local web app + Python        | Excellent               | Good            | Excellent      |

If you wanted to stick with C#, I'd choose **WPF + LibVLCSharp + a Python processing backend**. LibVLCSharp offers extensive media format support and hardware-accelerated playback.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://docs.videolan.me\&sz=32)

libvlcsharp



However, given that you're vibe coding, I'd give more weight to ecosystem maturity and how easily Codex can implement and test features than to your personal language familiarity.

## **Suggested repository structure**

```plaintext
family-video-editor/
├── AGENTS.md
├── README.md
├── docs/
│   ├── architecture.md
│   └── roadmap.md
├── desktop/
│   ├── electron/
│   └── src/
│       ├── components/
│       ├── timeline/
│       ├── player/
│       └── api/
├── backend/
│   ├── api/
│   ├── transcription/
│   ├── detection/
│   │   ├── language/
│   │   └── visual/
│   ├── media/
│   ├── projects/
│   └── tests/
└── schemas/
```

I'd keep the detection modules independent so you could experiment with different AI models without changing the rest of the application.

## **Important architectural decisions**

- **Cache transcripts.** Changing your profanity dictionary shouldn't require retranscribing the movie.
- **Separate detection from editing.** AI models suggest edits; the export engine applies approved edits.
- **Use integer milliseconds** for timestamps in your domain model.
- **Support GPU acceleration with CPU fallback.**
- **Use background worker processes.** Scanning and exporting should never freeze the interface.
- **Support resumable scans.** You don't want to restart a two-hour movie analysis after encountering an error.
- **Generate preview proxies when necessary.** Not every codec contained in an MP4 will be supported by the browser-based player.
- **Keep everything local.** No cloud infrastructure, paid AI APIs, authentication, Redis or external database required.

## **What I'd actually start with**

I wouldn't implement Electron immediately. I'd build the first proof of concept with just:

- Python
- `uv` for Python dependency management
- faster-whisper
- FFmpeg
- Pydantic
- Pytest

Have Codex implement a CLI that takes an MP4 and a custom profanity dictionary, generates a timestamped transcript and edit manifest, and exports a muted copy.

Once you've validated the detection accuracy and quality of the edits on a few movies, introduce FastAPI and the React interface. Add Electron packaging after that.

**The media processing engine should be the foundation of the project, not the application shell.**
