Me: This family video editor is really good at language filtering. I'm not trying to watch horror movies with the kids or movies with sex scenes that need filtered, so I'm not that concerned with visual edits at the moment. However, I am interested in learning about potentially problematic themes a video might contain. Any ideas for automating problematic themes for me to review?

---

ChatGPT:

Absolutely. I think **thematic content analysis** is a natural next step for your Family Video Editor, and potentially more useful for your family than automated visual filtering.

Rather than identifying individual words or images to censor, the application would identify dialogue, situations, and story elements that might warrant parental review.

The goal wouldn't necessarily be to edit the movie. It would be to help you make an informed decision about watching it with your daughters.

## **Potential content categories**

| Category           | Examples                                                    |
| ------------------ | ----------------------------------------------------------- |
| Sexual references  | Innuendo, suggestive jokes, conversations about sex         |
| Romantic themes    | Relationships, infidelity, references to sexual orientation |
| Religious themes   | Mockery of religion, occult practices, religious commentary |
| Substance use      | Drinking, smoking, drug references                          |
| Mature humor       | Crude jokes, adult double entendres                         |
| Disturbing themes  | Death, suicide, abuse, grief                                |
| Social themes      | Bullying, discrimination, prejudice                         |
| Moral themes       | Glamorization of dishonesty, revenge, criminal behavior     |
| Intense situations | Threats, peril, frightening imagery                         |

I'd make these fully customizable rather than hard-code what constitutes problematic content. Different families have different preferences, and some themes may simply warrant a conversation rather than an edit.

## **1. Use a local LLM to analyze your existing transcripts**

You already have the hardest prerequisite: timestamped dialogue from Whisper.

I'd introduce a third analysis engine called **Scan Themes**.

**Existing Whisper transcript**

.transcript.json

**Divide into overlapping dialogue segments**

3–5 minutes per segment

**Local LLM — thematic analysis**

Custom categories and parental preferences

**Timestamped findings**

Individual scenes

**Movie-level report**

Recurring themes and context

Since you're reusing the existing transcription, there's no need to process the audio or video again.

## **2. Recommended technology**

I'd use [**Ollama**](https://ollama.com/?utm_source=chatgpt.com) as the initial local LLM inference engine.

| Technology        | Purpose                                |
| ----------------- | -------------------------------------- |
| Ollama            | Local LLM inference                    |
| Ollama Python SDK | Integration with your existing backend |
| Pydantic          | Structured response validation         |
| Qwen3 4B          | Lightweight starting model             |
| Qwen3 8B          | Candidate for more nuanced analysis    |

Ollama supports JSON-schema-constrained responses and integration with Pydantic, making it particularly suitable for automated analysis pipelines.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://docs.ollama.com\&sz=32)

Ollama



I'd benchmark the 4B and 8B models rather than assume either one is sufficiently accurate. Both are available through Ollama.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://ollama.com\&sz=32)

ollama.com



## **3. Example parental review interface**

## **Theme Analysis**

Example Movie · Illustrative results

Findings

# **8**

Categories

# **4**

High priority

# **2**

**Suggestive humor**

Review

00:17:42 – 00:18:05

Two characters exchange jokes containing implied sexual references without explicit language.

**Religious commentary**

Review

00:34:12 – 00:35:08

A character expresses a dismissive attitude toward another character's religious beliefs.

**Alcohol references**

Informational

00:46:18 – 00:47:02

Adult characters discuss drinking at a party.

**Death and grief**

Informational

01:12:08 – 01:14:22

A character discusses the loss of a parent.

**Overall thematic summary**

Occasional adult humor and alcohol references. Grief is a recurring plot element handled sympathetically.

Each finding could have a **Review Scene** action that takes you directly to the relevant portion of the movie in your existing editor.

You could then dismiss the finding, mark it reviewed, or manually create an edit.

## **4. Distinguish content from its portrayal**

This is where an LLM could be considerably more useful than keyword matching.

| Theme               | Context                   |
| ------------------- | ------------------------- |
| Bullying            | Portrayed negatively      |
| Dishonesty          | Played for laughs         |
| Alcohol consumption | Casual reference          |
| Religious beliefs   | Respectfully discussed    |
| Religious beliefs   | Mocked by a character     |
| Revenge             | Presented sympathetically |

Simply containing a theme doesn't necessarily make a movie inappropriate. The manner in which it is presented often matters more.

I'd also distinguish neutral references to people's identities, beliefs, or relationships from explicit sexual content, hostile commentary, and other mature material.

## **5. Allow custom analysis instructions**

Beyond predefined categories, I'd give yourself the ability to enter natural-language review instructions.

For example:

- Flag jokes with sexual double meanings, even when no profanity is used.
- Identify dialogue mocking religious beliefs.
- Identify conversations that might require explanation to a nine-year-old.
- Identify moments where children are encouraged to engage in dangerous behavior.
- Identify unusually dark or mature humor.
- Identify recurring mature themes that cannot reasonably be addressed by muting isolated dialogue.

This would make the application much more flexible than a traditional content-rating system.

## **6. Perform analysis in two passes**

I'd recommend this approach instead of simply feeding an entire movie transcript into an LLM.

**Pass 1 — Scene-level analysis**

- Analyze overlapping, timestamped transcript segments.
- Identify individual findings.
- Require references to actual transcript segment IDs.
- Derive timestamps programmatically from those IDs.
- Deduplicate overlapping findings.

**Pass 2 — Movie-level analysis**

- Analyze the collected findings and segment summaries.
- Identify recurring themes.
- Distinguish isolated incidents from major plot elements.
- Generate an overall parental content report.

Requiring transcript references is particularly important to reduce the likelihood of hallucinated scenes or timestamps.

## **7. Integrate it into your existing architecture**

| Feature         | Engine                 | Cache              |
| --------------- | ---------------------- | ------------------ |
| Scan Language   | faster-whisper + regex | `.transcript.json` |
| Scan Visuals    | NudeNet                | `.visual.json`     |
| **Scan Themes** | **Ollama + local LLM** | `.themes.json`     |

I'd make the theme cache dependent on the transcript, selected model, category definitions, and analysis prompt version.

One limitation is that a transcript-based approach cannot reliably interpret silent visual storytelling, facial expressions, or sarcastic delivery. You could eventually supplement it with a vision-language model, but I wouldn't bother initially.

**My recommendation:** Build Scan Themes as an automated version of an IMDb Parents Guide, customized to your family's preferences, with timestamped findings you can immediately preview. Keep it advisory rather than automatically creating edits.

That would probably save you more time than further investment in visual censorship right now.