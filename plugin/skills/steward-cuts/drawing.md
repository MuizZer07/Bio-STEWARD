# Drawings

A `.json` file of shapes, drawn in their order. `x`, `y` is the middle of a shape; `points` count from there.

```json
{"schema": "steward.video_drawing/0.1", "shapes": [
  {"type": "rect", "x": 540, "y": 1500, "w": 1080, "h": 840, "color": "#2B3A67", "enter": "none"},
  {"type": "group", "x": 300, "y": 1000, "sway": 8, "enter": "rise",
   "move": [{"at": "sentence 2", "x": 620, "takes": 1.5}],
   "shapes": [
     {"type": "circle", "y": -120, "r": 60, "color": "#F2C9A1"},
     {"type": "shape", "points": [[-60, 90], [0, -60], [60, 90]], "color": "accent"}]},
  {"type": "line", "x": 760, "y": 1080, "points": [[-90, 0], [-90, -320], [90, -320], [90, 0]], "stroke": 14,
   "color": "series 1", "enter": "draw", "at": 0.8},
  {"type": "text", "item": 1, "x": 540, "y": 1300, "size": 60, "color": "card", "at": 1.5},
  {"type": "text", "item": 2, "x": 540, "y": 560, "size": 52, "at": "sentence 2"}
]}
```

| Field | Values |
|---|---|
| `type` | `circle` (`r`), `rect` (`w`, `h`, `radius`), `line` and `shape` (`points`, `smooth`), `text` (`item`, `part`, `size`, `w`), `sign` (`r`, `sign`), `group` (`shapes`) |
| `color` | `#RRGGBB`, or `background ink accent bad good grey line card`, or `series 1` to `series 8` |
| `stroke` | an outline of this width instead of a filled shape |
| `at`, `until` | seconds since the scene began, `"sentence 2"`, or `"reveal"` |
| `enter` | `fade`, `grow`, `rise`, `draw` (a line draws itself), `none`. Shapes inside a group enter with the group |
| `move` | steps with `at`, `takes` and the new `x`, `y`, `scale`, `turn` or `alpha` |
| `sway` | a slow movement up and down, in pixels |

- `text` takes its words from the scene's `on_screen`: item 1 is the first text after the heading. Other words are refused, and
  so is a drawing that leaves out one of them, covers it, or gives it a colour that cannot be read there.
- With `full = true` the picture is 1080 x 1920 (or 1920 x 1080). The heading is at the top (to y 330), the captions near y 1420:
  draw the main thing between them, keep your own `text` above y 1300, and choose a theme whose `ink` can be read on your background.
- The first frame is the cover: let its main shapes begin with `"enter": "none"`.
- Build a figure from few large shapes and use the same figure in every scene. Let one thing move at a time.
