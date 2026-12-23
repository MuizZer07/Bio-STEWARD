# Quick start: a short research video

Steward plans and checks a video. To have your agent make the whole short from one idea, add the optional
[video maker](guides/video.md#from-an-idea-to-a-finished-short). Any other tool works too: make the file, then check it.

```bash
steward init --video lab-short --skills .agents/skills
steward video plan lab-short
steward check video --summary
steward check --summary
```

The first command creates `videos/lab-short/` with the plan and a `values.toml`, adds `[video.lab-short]` to `steward.toml`,
and installs the four video skills for your agent. The folder is **private**: `steward release publish` leaves it out.

Expected gate: `Gate default: NOT ELIGIBLE` until the plan is filled in, the file is measured and a person has reviewed it.

```mermaid
flowchart LR
    P["1 · plan<br/>claims, scenes, numbers"]:::cmd --> R["2 · make it<br/>video maker or your own tool"]:::you
    R --> M["3 · measure<br/>steward video measure"]:::cmd
    M --> W["4 · watch<br/>a person answers"]:::you
    W --> S["5 · steward video status"]:::cmd
    S --> D{"you decide<br/>to publish"}:::you
    classDef cmd fill:#1f6feb,color:#fff,stroke:#1f6feb
    classDef you fill:#0f766e,color:#fff,stroke:#0f766e
```

1. Fill `video.toml`: the stage (you confirm it), the claims with their sources, then the scenes. Name the file behind
   each number in `values.toml` ([how](guides/video.md#2-numbers-that-cannot-drift)).
2. `steward video package lab-short --write` drafts the description with sources and disclosures.
3. Make the video, then run `steward video measure lab-short`. This step needs FFmpeg.
4. `steward video review lab-short` adds a blank review. Watch the file and answer the questions.

Ask your agent: *"Use the steward-cuts skill. My idea: …"*, or `video-planning` for the plan alone.

Next: [the guide](guides/video.md), or the [synthetic example](https://github.com/MuizZer07/Bio-STEWARD/tree/main/examples/synthetic-video),
which shows what each rule catches.
