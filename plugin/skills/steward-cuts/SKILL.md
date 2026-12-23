---
name: steward-cuts
description: Make a finished short video from an idea, story, case, description or result, on this computer. Use when asked for a video, short or reel.
---

# Steward Cuts

Part of Bio-STEWARD. Start by saying in one line that you are using this skill and why.

The person gives an idea. You do everything else and come back twice: for a yes to the script, and with the finished file.
Do not send them commands to run.

**Two ways to work, the same steps.** If you have the tools `cuts_start`, `cuts_write` and so on, use them. Else use the command
`steward-cuts` in a terminal. With neither, say so: you can write the script, but not the video.

| Step | Tool | Command |
|---|---|---|
| 1 Ready? | `cuts_start` | `steward-cuts setup --check` |
| 2 Write | `cuts_write` | `steward-cuts new NAME --kind KIND`, edit `video.toml`, then `steward-cuts look NAME` and edit `look.toml` |
| 3 Look | `cuts_preview`, `cuts_status` | `steward-cuts preview NAME`, then open the contact sheet |
| 4 The yes | the script in the answer of `cuts_write` | `steward-cuts script NAME` |
| 5 Make | `cuts_make`, `cuts_status` | `steward-cuts make NAME --by "WHO" --script-approved "their exact words" --code CODE` |
| 6 Verdict | `cuts_verdict` | `steward video review NAME --reviewer "WHO" --words "…" --answer POINT=ANSWER --note POINT="…"` |

If something is missing, say what it is and what it downloads, and install it after their yes: the command
(`uv tool install --with-executables-from bio-steward-cuts "bio-steward[video]"`), FFmpeg, espeak-ng, 120 MB of voice files.
Without a voice, `[voice] name = "none"` in
`look.toml` gives a video with captions only; then set `ai_voice = { used = false }` and `audio = false` in the plan.

## What kind?

| Kind | What it needs |
|---|---|
| `story` | invented: `representation = "fiction"` and a label such as "A story" in every scene |
| `case` | real people: ask for permission, change names and details, and say so in the label |
| `description` | a scene that states a fact names its claim; the claim has a source you opened (`doi:`, `pmid:`, `arxiv:` or `https://`) |
| `research` | results of this project: numbers by key (`{v:key}`) and a research stage that a person confirms; follow `video-planning` |

The first three are `content = "general"` and have no stage. When a story or a case also states a real fact, that fact needs
its claim and source. A scene without a fact says why: `no_claims_reason = "Invented story."`

## The plan, `video.toml`

```toml
[[scenes]]
id = "door"
start_s = 0                      # rough times in order: the voice sets the real ones
end_s = 5
narration = "Mira found a door that was not there yesterday. She opened it."
on_screen = ["The new door", "Mira", "Yesterday: a wall"]
representation = "fiction"
label = "A story"
no_claims_reason = "Invented story."
```

- Something must happen or be asked within 3 seconds. One thought for each scene. 25 to 45 seconds for a short.
- Write for the ear: short sentences, no signs. A number is a marker: `{i:12|twelve}` is shown as 12 and spoken as twelve.
- `on_screen` holds **every word on the picture**: first the heading, then the items of the card, with `|` between parts.
- A quiz scene (`kind = "quiz"`, `min_pause_s = 3`): the question ends with `?`, then the answer. The second `on_screen` text is
  the heading after the answer. A countdown fills the pause.

The text under the video: `about` in `cuts_write`, or `steward video package NAME --write` and then replace its TBD line. It
holds the sources and disclosures.

`look.toml` says how each scene is drawn: cards are in [cards.md](cards.md). For a story, draw: shapes that appear and move
are in [drawing.md](drawing.md).

## The yes

Repair what overlaps, is empty or is hard to read in the contact sheet. Then show the person the whole script, with each
source and the script code, and ask for their yes in one question. **Never write a yes they did not give.** The code ties the
yes to the script they read: do not look up a newer one. A changed word, claim or number needs a new yes; a changed look does not.

## Hand it over

Fix every FAIL and INCOMPLETE except R-98, which is the person's own review. Give them the file and say that you cannot hear it.
`[say]` in `look.toml` corrects a word that the voice says wrong. Edited videos are never replaced: rename them first. After they
watched it, write down only what they said. The points are `scientific_accuracy`, `claim_coverage`, `narration`,
`visual_accuracy`, `label_readability`, `captions` and `asset_rights`; each is `approved`, `changes-needed` or `not-applicable`, and the
last two need a note. You never upload, publish or post a video.

When they call a version final, offer to delete the earlier versions and drafts. Name the files, and delete only after their yes.
