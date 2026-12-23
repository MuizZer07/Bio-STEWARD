---
name: video-ideas
description: Offer a short-video idea when a result, finding or study looks surprising during other work. Use also when asked what would make a good video.
---

# Video ideas

Start by saying in one line that you are using this skill and why.

Development produces moments that others would enjoy: a surprise, a failure with a lesson, a study that shows something new.
Notice them, offer one, and let the person decide.

## When
Offer an idea when at least one of these applies, and you can name the file, run, claim or study behind it:
- a result differs clearly from what the project, or most people, expected;
- a study shows something that could not be done before, for example a discovery made with AI;
- a mistake was caught that others also make;
- two things people assume are the same turn out to differ.

**Not** while something is broken or the person is under time pressure, and not for routine progress.

## How
1. `steward video ideas` first. Do not repeat an idea that is there, also when it was dropped.
2. Finish the task. At the end of your message, add **one line**: the question the video would open with, its kind, and
   what it rests on. One idea for each task at most. No answer means no: drop it with the note "no answer".
3. If they like it, keep it. If they say no, keep and drop it, so that nobody offers it again:
   ```bash
   steward video idea "Can a model see what we cannot?" --kind quiz --from results/summary.json --status preliminary --why "…"
   steward video idea --drop idea-3 --note "too early"
   ```
4. When they want the video, use `video-planning`, then `steward-cuts`. Afterwards: `steward video idea --used idea-3 --note <name>`.

## Kinds (shorts, under a minute, unless they ask for a long one)
| Kind | The viewer gets | Example opening |
|---|---|---|
| `informative` | one finding, explained | "This model found a sign that nobody was looking for." |
| `quiz` | a question, time to think, the answer | "One of these is made up. Which?" |
| `interactive` | something to choose, predict or spot, and a reason to comment | "Pause here. Where would you cut?" |
| `what-if` | a hypothetical, labelled as one | "What if every cell had a barcode?" |
| `story` | how it was found, with the dead ends | "Our best result was wrong for a week." |
| `myth-check` | a common belief against the evidence | "More data always helps. Does it?" |
| `comparison` | two methods, results or eras | "Same data, two answers." |

Choose the kind that fits the finding: a clear yes or no makes a quiz, a mechanism is informative, an open question is a
what-if.

## Honest
- Say how sure it is, with `--status`. A preliminary result makes a video about a question, not about a discovery.
- Open a study before you suggest it. Never suggest one from memory or from its title.
- An idea may show unpublished work: say so when you offer it. The list is private, and so is every script.
