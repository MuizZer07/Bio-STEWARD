# Make a research video you can stand behind (1.5)

A 60-second video has no room for "in our cohort" or "preliminary". The video kit keeps the claims, numbers and labels of
a short video tied to your research files, and keeps the checks apart from your own review.

```mermaid
flowchart LR
    V[(results)] --> N["numbers<br/>R-18"]:::chk
    B[(papers, DOIs)] --> C["claims<br/>R-17"]:::chk
    N --> T["plan and script<br/>R-16 · R-19"]:::chk
    C --> T
    T --> F["the video maker, or your<br/>own tool, makes the file"]:::you
    F --> K["captions R-30<br/>file R-97"]:::chk
    T --> X["description<br/>R-20"]:::chk
    K --> H["a person watches<br/>R-98"]:::you
    X --> H
    H --> S["steward video status"]:::chk
    classDef chk fill:#1f6feb,color:#fff,stroke:#1f6feb
    classDef you fill:#0f766e,color:#fff,stroke:#0f766e
```

🟦 Steward checks · 🟩 you do

**What it does not do.** The kit does not voice or render, and no `steward` command uses the network or a model for a video.
The optional [video maker](#from-an-idea-to-a-finished-short) does that, on your computer. Nothing uploads a video. The
checks do not see the picture or hear the voice.

## From an idea to a finished short
**Steward Cuts**, part of Bio-STEWARD, is the video maker. Install it once:

```bash
uv tool install --with-executables-from bio-steward-cuts "bio-steward[video]"   # in a virtual environment: pip install "bio-steward[video]"
brew install ffmpeg espeak-ng      # Debian or Ubuntu: apt install ffmpeg espeak-ng
steward-cuts setup                # the voice files, about 120 MB
```

Then give your agent the idea: *"Use the steward-cuts skill. A quiz short: can a model see what we cannot?"* It does the rest
and comes back to you twice.

```mermaid
flowchart LR
    I["your idea"]:::you --> P["plan, claims,<br/>numbers, look"]:::ag
    P --> Y{"you say yes<br/>to the script"}:::you
    Y --> M["voice, times, picture,<br/>captions, sound"]:::ag
    M --> C["Steward's checks"]:::ag
    C --> W{"you watch it"}:::you
    W --> D["you publish,<br/>or not"]:::you
    classDef ag fill:#1f6feb,color:#fff,stroke:#1f6feb
    classDef you fill:#0f766e,color:#fff,stroke:#0f766e
```

- **It stays on your computer:** the voice (Kokoro-82M), the drawing and the video file. The setup is the only download.
- **Cards write only words that are in the plan**, and a bar has the height of the number on it. Steward Cuts cannot tell whether a
  drawing is to scale: look at it.
- **A changed word, claim or number asks for a new yes.** The yes names the code of the script you read. A changed look needs none, but a
  look that hides an approved text or label is refused.
- **Ten cards** cover most shorts: title, numbers, bars, grid, document, reference, checklist, end, `drawing` for shapes that
  appear and move, and `custom` for code your agent writes. Read a custom drawing that came from somebody else.
- It speaks English and has been tested on macOS.

The synthetic example is in
[`steward-cuts/example`](https://github.com/MuizZer07/Bio-STEWARD/tree/main/steward-cuts/example).

### A story, a case, a description
Not every video rests on your results. `steward-cuts new lost-door --kind story` starts one with `content = "general"`: it has no
research stage. When it states a real fact, that fact still names a source, and a web address is enough. For a case about real
people, get their permission and change names and details.

### In the Claude and ChatGPT apps
Steward Cuts also works from a desktop chat, without a project. Its [page](https://github.com/MuizZer07/Bio-STEWARD/tree/main/steward-cuts) says how to add
it to the Claude app, Claude Code, the ChatGPT desktop app and Codex. The video is still made on your computer, and the app can
write drawings as shapes, never as code. A chat in a browser cannot do this.

## Ideas along the way
With the video kit installed, your agent offers a short-video idea when a result, a finding or a study surprises it: one line at
the end of a task, for example a quiz, a what-if or a story. You decide.

```bash
steward video idea "Can a model see what we cannot?" --kind quiz --from results/summary.json --status preliminary
steward video ideas                          # the list, newest first
steward video idea --drop idea-1             # not offered again
```

The kinds are `informative`, `quiz`, `interactive`, `what-if`, `story`, `myth-check` and `comparison`. Each idea names the file, run,
claim or study it rests on. The list, `videos/ideas.toml`, is private like the videos.

## 1. Plan
```bash
steward init --video lab-short --skills .agents/skills    # the plan, and the four video skills for your agent
steward video plan lab-short                              # what is missing, the claim ceiling, the scene times
```

| Part of `video.toml` | What you write |
|---|---|
| `stage` | how far the research is; **a person confirms it**, and it limits how strong a claim may be |
| `[[claims]]` | what the video states, with a status and its sources |
| `[[scenes]]` | times, narration, on-screen text, and what the picture is |
| `[[resources]]` | the paper, code or data viewers can open |
| `[disclosures]` | AI voice, AI visuals, your own interest, the platform's question |
| `[[outputs]]` | each file you will render |

Each scene names its claims, or says why it has none. A drawing, a made-up example or a prediction needs an on-screen
label.

## 2. Numbers that cannot drift
First say where each number comes from, in `videos/lab-short/values.toml`:

```toml
schema = "steward.values/0.1"

[values.auroc]
source  = "results/metrics.json"   # holds {"auroc": 0.91}
pointer = "/auroc"
```

Then use its name in the script:

| In the script | Meaning |
|---|---|
| `{v:auroc\|ninety-one percent}` | a result from your files; the spoken words must say the same number |
| `{i:14\|fourteen}` | an invented number, only in a scene that says it is one |
| `{n:3\|three}` | a plain count, listed for you to read |

A number inside a name, such as GPT-4.5, gets a plain-count marker: `GPT-{n:4.5}`. A percent sign or a minus belongs in the
value's `format`, not beside the marker.

```bash
steward video values lab-short            # each number, where it comes from, how it is shown and said
steward video values lab-short --write    # values.json, for your video tool
```

With `paper = "main"` under `[video.lab-short]`, the video uses the paper's values and bibliography. Number words are read
in English.

## 3. Description and captions
```bash
steward video package lab-short --write
```
This drafts the description (sources, resources, disclosures), an end-screen list, and a list of claims with their
sources for your reviewer. It keeps a file you edited, and refreshes the others. Captions are an `.srt` or `.vtt` file. A different
number, or a missing "not", fails R-30. A sound cue such as `[soft music]` is left out when it has at most three words.

## 4. Measure the finished file
```bash
steward video measure lab-short
```
This reads size, frame rate, length, audio and loudness with the [FFmpeg](https://ffmpeg.org/) on your computer, and
records the script, values and captions of that moment. If one of them changes later, the file is **stale** and R-97 says
so. The record says which inputs were current, not that your video tool used them.

## 5. A person watches it
```bash
steward video review lab-short
steward video status
```
`video review` adds a blank entry to `review.toml`: seven questions, for example whether the science is right and whether
every image may be used. Answer in the file, or tell your agent what you think after watching. It then writes down your
answers with your exact words, and asks about the questions you did not answer:

```bash
steward video review lab-short --reviewer "Your Name" --words "The voice is clear, captions fit" \
  --answer narration=approved --answer captions=approved
```

Such an entry says that an agent wrote it down. The record is not signed, so it is as honest as whoever writes it.

| When this changes | Answer again |
|---|---|
| the file, the script or a value | every question |
| the captions | captions |
| the description or a claim | scientific accuracy, claim coverage |

An answer of `changes-needed` can also be settled without a new file, for example when a licence arrives. Run
`steward video review` again and answer that question in the new entry. Never change an old entry.

`video status` keeps the two answers apart:

| Checks | Human review | Publication |
|---|---|---|
| blocked | any | not ready |
| clear | not approved, or lapsed | not ready |
| clear | approved | ready for your decision to publish |

## Private by default
`steward release publish` leaves a video's folder out, and `steward release audit` refuses a package that holds one of its
files, also when the build moved it. To publish some files, name them one by one:

```toml
[publish]
video_public = ["videos/lab-short/final.srt"]
```

- A copy of one of these files elsewhere in the project refuses the publish, as long as nothing in it was changed.
- The review and the claim list open only by their full path, never by a pattern such as `videos/**`.
- An ordinary `git push` still sends every committed file.
- The name in `[video.NAME]` stands in `steward.toml`, which may be public. Do not use an unreleased title as the name.

## The rules
| Rule | Checks | A PASS does not show |
|---|---|---|
| R-16 | the plan is complete and in order | that the plan is good |
| R-17 | each claim has a source and an allowed status | that the source supports it |
| R-18 | each number comes from a file and is said correctly | that the file is right, or the voice says it |
| R-19 | a label is planned where one is needed | that viewers can read it |
| R-20 | the disclosures are in the description | that they meet a platform's policy |
| R-30 | the captions match the script | that they match the audio |
| R-97 | the file matches the plan and its record | what the picture shows |
| R-98 | a review is on record for these files | that the reviewer was right |

A project without a `[video]` table does not see these rules. To try them, open the
[synthetic example](https://github.com/MuizZer07/Bio-STEWARD/tree/main/examples/synthetic-video): change one line and see
which rule notices.
