# Steward Cuts

Give Claude an idea, a story, a case, a description or a research result. Claude writes the script and the pictures, asks for your
yes, and Steward Cuts makes the finished short video on your own computer: captions, animation, sound and a voice, in 9:16 and 16:9.
It is part of [Bio-STEWARD](https://github.com/MuizZer07/Bio-STEWARD).

Try: *"Make a 30-second story video about a door that was not there yesterday."*

## What you need

- Claude Code, or Cowork running on your computer. A chat in a browser cannot make the video.
- [uv](https://docs.astral.sh/uv/) and Python 3.11, 3.12 or 3.13.
- FFmpeg, and espeak-ng for the voice. On a Mac with Homebrew: `brew install uv python@3.12 ffmpeg espeak-ng`.

It is tested on macOS. The voice speaks English.

## What it runs

- One local server, `server.py`, started by uv. It runs the Python package `bio-steward-cuts`, whose
  [source is public](https://github.com/MuizZer07/Bio-STEWARD/tree/main/steward-cuts).
- The programs `ffmpeg`, `ffprobe` and `espeak-ng` that you installed.
- The pictures are drawn by the program from shapes and text. No AI model makes images or video. The music is computed.
- The voice is made by an AI speech model, Kokoro-82M, on your computer. A video can also have captions and no voice.

## What it downloads

- On the first start, from PyPI: the package and the packages it needs. `uv.lock` pins each one by its hash.
- Only after your yes, once: the voice files, about 120 MB, from the
  [kokoro-onnx release on GitHub](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0). Each file is checked
  against a known hash.

## What it keeps and sends

- Scripts, videos and your recorded yes stay in the folder `Steward Cuts` in your Movies or Videos folder, or in your Steward project.
- The program sends none of them anywhere, has no account and collects no usage data. It never uploads or posts a video.
- What you write to Claude, and the previews that Claude looks at, go to Claude like the rest of your conversation.

[Privacy](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/steward-cuts-privacy.md) · [Questions and problems](https://github.com/MuizZer07/Bio-STEWARD/issues) · MIT licence
