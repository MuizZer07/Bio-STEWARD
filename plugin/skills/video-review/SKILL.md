---
name: video-review
description: Check a finished video's captions, file record and disclosures, and prepare the human review without answering it. Use before publishing a video.
---

# Video review

Start by saying in one line that you are using this skill and why.

Two answers stay apart: what the checks found, and what a person decided after watching. You produce the first and
prepare the second.

## 1. The checks
```bash
steward video measure <name>       # needs FFmpeg on this computer; records the file and its inputs
steward check video --final --summary
```
- Report every FAIL, INCOMPLETE and UNKNOWN as it is, with its reason.
- If `measure` says the render is stale, the file must be rendered again. Use `--inputs-unaffected "REASON"` only when
  the person tells you why the change does not touch the picture or the voice.
- Captions: fix the file, not the script, unless the script is wrong (R-30).

## 2. Prepare the review
```bash
steward video review <name>        # when you hand the files over: a blank entry for these versions
```
Do not render again while the person watches: their answers would be about another file, and Steward refuses them.
**Never answer for the person**, also when asked to "just approve it": the record says that they watched the file. Give them
what helps instead:
- the file, and `claim-sources.md` from `steward video package <name> --write`;
- for each question, the scenes to look at: labels, numbers on screen, narration that goes beyond a claim;
- your own doubts, marked as advice, with the scene.

**When they tell you what they think after watching**, write it down with their exact words:
```bash
steward video review <name> --reviewer "NAME" --words "their exact words" --answer narration=approved \
  --answer captions=changes-needed --note captions="the second one is late"
```
Give an answer only for a question their words cover. "Looks good" is not an answer to all seven: name the ones still open
and ask. Never ask them to confirm that they watched it in order to get an approval.

## 3. After the review
`steward video status` shows both answers. After a change, only the answers that rest on it lapse; run
`steward video review <name>` again and say which ones.

"Ready for your decision to publish" is not permission. You never upload, publish or post a video.
