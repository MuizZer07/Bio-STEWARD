# Steward Cuts

**Part of [Bio-STEWARD](https://github.com/MuizZer07/Bio-STEWARD).** Give your agent an idea, a story, a case, a description or a research
result. It writes the plan, you say yes to the script, and Steward Cuts makes the finished short video **on your own computer**:
voice, animation, captions and sound, in 9:16 and 16:9.

```bash
uv tool install --with-executables-from bio-steward-cuts "bio-steward[video]"   # in a virtual environment: pip install "bio-steward[video]"
brew install ffmpeg espeak-ng        # or: apt install ffmpeg espeak-ng
steward-cuts setup                  # the voice files, about 120 MB, once
```

Then tell your agent: *"Use the steward-cuts skill. My idea: …"*

| Your app | How |
|---|---|
| Claude desktop app | open `steward-cuts.mcpb` from the [release page](https://github.com/MuizZer07/Bio-STEWARD/releases) |
| Claude Code, Cowork | `claude plugin marketplace add MuizZer07/Bio-STEWARD`, then `claude plugin install steward-cuts@bio-steward` |
| ChatGPT desktop app, Codex | `codex plugin marketplace add MuizZer07/Bio-STEWARD`, then `codex plugin add steward-cuts@bio-steward` |
| Another app with MCP | start `uvx --from bio-steward-cuts steward-cuts mcp` as a local (stdio) server |

These need [uv](https://docs.astral.sh/uv/), FFmpeg and espeak-ng on the computer. A chat in a browser cannot start a program on your
computer, so it cannot make the video. Without a Steward project, videos go into the folder `Steward Cuts` in your Movies or Videos folder.

| Command | What it does |
|---|---|
| `steward-cuts new NAME --kind story` | a new video: `story`, `case`, `description` or `research` |
| `steward-cuts script NAME` | the script, the claims with their sources, and the stage, for you to read |
| `steward-cuts look NAME` | a draft of `look.toml`, which says how each scene is drawn |
| `steward-cuts preview NAME` | voice, times and a contact sheet, without a video file |
| `steward-cuts mcp` | the same steps for a desktop app |
| `steward-cuts make NAME` | the video files; then the kit measures and checks them |

- **Numbers** come from your results files. The built-in cards write only words that are in the plan. A bar has the height of its number.
- **The voice** refuses signs that it would drop, such as `<` or `10⁻³`, and asks for them in words.
- **Times** come from the measured voice.
- **Nothing is made** before a person has said yes to the script. The yes names the script's code, and a changed word asks again.
- **All files or none:** a failed run replaces no video, and a video or caption file that you edited is never replaced.
- **Nothing is uploaded.** Everything stays in the video's private folder. You watch the video and decide.
- **A `drawing`** is a file of shapes, not code. Apps can write only these.
- A `custom` card runs a Python file from the video's folder. It is code: it can do what you can do, and it can get around the rule on
  words above. Read it like any other code from someone else.

Limits: the maker speaks English, and has been tested on macOS. The checks do not hear the voice or see the picture.

Licences: the code is MIT. The fonts Poppins and Inter are under the SIL Open Font License. The voice is Kokoro-82M
(Apache-2.0), downloaded from its release page. FFmpeg and espeak-ng are separate programs that you install.

The folder `example/` holds a synthetic video. Its study, its numbers and its citation are invented.
