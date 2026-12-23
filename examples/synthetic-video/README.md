# Synthetic video (an invented example)

A 24-second video that does not exist, about an experiment that never happened. The study, its numbers and its citation
are **invented**. It shows what the video kit reads and what each rule catches.

| File | What it is |
|---|---|
| `seedling-light/video.toml` | the plan: three scenes, two claims, one resource, the disclosures, one output |
| `seedling-light/values.toml` | where each number comes from (`results/heights.json`) |
| `seedling-light/final.srt` | the captions |
| `seedling-light/description.txt` | the description, drafted by `steward video package`, finished by hand |
| `seedling-light/claim-sources.md` | each claim with its scenes and sources, for a reviewer |

There is no video file here. The rules for a finished file (R-97) and for the human review (R-98) say INCOMPLETE until
you make one.

## Look at it
```bash
cd examples/synthetic-video
steward video plan seedling-light       # the claim ceiling, the scene times, what is missing
steward video values seedling-light     # each number: source, shown form, spoken form
steward check video --summary           # R-16 to R-20 and R-30 pass; R-97 and R-98 are INCOMPLETE
steward video status                    # the checks and the human review, side by side
```

## Make a finished file
This makes a test pattern of the planned size and length. It needs [FFmpeg](https://ffmpeg.org/) on your computer.
```bash
ffmpeg -y -f lavfi -i testsrc2=size=1920x1080:rate=30:duration=24 -f lavfi -i sine=frequency=220:duration=24 \
  -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac seedling-light/final-16x9.mp4
steward video measure seedling-light    # R-97 now passes
steward video review seedling-light     # adds a blank entry, for a person to answer
```

R-97 passes on a test pattern. **It cannot see the picture.** Only the person who watches the file can say that it is
the wrong video.

## Break it
Change one line, then run `steward check video --final --summary`.

| Change | Caught by |
|---|---|
| the second scene starts at `5` instead of `6` | R-16: scenes overlap |
| `value:blue_cm` in the claim becomes `value:green_cm` | R-17: no such source |
| `{v:red_cm}` on the screen becomes `11.2` | R-18: a number without its source |
| the label `Illustration` is removed | R-19: a drawing without a label |
| the AI voice sentence leaves the description | R-20: a disclosure is missing |
| `11.2` in the captions becomes `12.1` | R-30: another number than the script |
| `fps = 30` becomes `60`, after measuring | R-97: the file does not match the plan |
