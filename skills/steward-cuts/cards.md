# Cards and look

```toml
schema = "steward.video_look/0.1"
# theme = "theme.toml"           # optional, see below
key = ["not there"]              # words that the captions show in colour

[voice]
name = "af_heart"                # or am_michael, bf_emma, bm_george …; "none" for captions only
speed = 1.05

[[scenes]]
id = "door"
card = "drawing"
file = "door.json"
full = true                      # the drawing fills the picture; without it, a box of 940 x 860
```

| Card | Items of `on_screen` after the heading |
|---|---|
| `title` | short texts |
| `numbers` | `name \| {v:key} \| unit`, or `{i:12}` for an invented number |
| `bars` | the same, one unit for all; `limit = "name"` draws that item as a line |
| `grid` | `group \| cell cell cell`; `mark` highlights cells |
| `document` | `Abstract \| sentence` and `results.json \| line \| line` |
| `reference` | `title \| authors \| journal, year \| doi` |
| `checklist` | `text \| note`; `sign = "check"`, `"cross"` or `"dot"` |
| `end` | `name \| text \| small text` |
| `drawing` | your shapes, `file = "name.json"`; see drawing.md |
| `custom` | your own Python, `file = "name.py"` with `draw(pen, scene)`; only in a coding agent |

- `mark` and the second heading appear at the answer of a quiz, or at `reveal_sentence = 2`. `tone = "bad"` makes the reveal red.
- `tag` names the `on_screen` text for the pill. `stamp` is `check`, `cross`, `logo` or `none`. `min_s` keeps a scene longer.
- `custom`: the box is `scene.w` by `scene.h`, helpers are in `steward_cuts.pen`, `scene.u` is the time in seconds, `scene.r` the
  time since the reveal. Take numbers from `scene.num("key")` and words from `scene.items`; the pen refuses others. Draw to scale,
  from zero. Never load a drawing that you did not write or read.

Theme (all optional): `background ink accent bad good grey line card` as `"#RRGGBB"`, `series` (2 to 8 colours),
`pattern = "helix"` or `"none"`, `logo`, `heading_font`, `text_font` (files in the video's folder).
