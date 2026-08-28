# srt-dub

Local, fully automated SRT-timed voice dubbing pipeline. Takes an SRT
subtitle file and a reference voice sample, and produces one dubbed
`.wav` track with each line voice-cloned and time-fitted to its
original subtitle timestamps.

**What it's for:** turning translated/English subtitles into a spoken
English dub track — the classic "foreign film has an English SRT but no
English audio" problem. Point it at the English subtitle file and a
voice sample, and it generates a full voice-cloned dub where every line
lands in the same time window as its subtitle, ready to mux under the
original video in place of (or alongside) the foreign-language audio.

## Prerequisite

Chatterbox (Resemble AI) must already be running locally via Pinokio,
exposed as a Gradio app at `http://localhost:7861/`. This tool talks to
it as an HTTP API client (`/process_audio_only`) — it does not import
or install Chatterbox/torch/CUDA itself.

## Install

```bash
pip install -r requirements.txt
```

`ffmpeg` must be on PATH (used for the `atempo` stretch engine and for
concatenating split long lines). `rubberband` CLI is optional, only
needed if you pass `--stretch-engine rubberband`.

## Usage

### CLI

```bash
python main.py --srt movie.srt --voice narrator_sample.wav
```

### Web UI

```bash
python webui.py
```

Opens a local Gradio page (default `http://127.0.0.1:7860`) to upload the
SRT and voice sample, tweak options, watch a live log, and get the dubbed
audio, per-line report table, and JSON report download in the browser.
It calls the exact same pipeline as the CLI (`pipeline.py`) — no separate
implementation.

Options:

- `--srt <path>` (required) — subtitle file
- `--voice <path>` (required) — reference voice sample (wav/mp3)
- `--out <path>` — output wav path (default: `<srt_basename>_dubbed.wav`)
- `--stretch-engine [atempo|rubberband]` (default: `atempo`)
- `--max-stretch <float>` — max acceptable stretch ratio deviation before flagging a line (default: `0.20`)
- `--keep-intermediates` — keep per-line wav files in a working dir next to the output, for debugging
- `--endpoint <url>` — Chatterbox Gradio endpoint (default: `http://localhost:7861/`)
- `--temperature <float>` (default: `0.7`)
- `--exaggeration <float>` (default: `0.5`)
- `--report <path>` — JSON report path (default: `<out_basename>_report.json`)

## Output

- `<out>.wav` — the mixed dub track, lines placed at their original SRT offsets.
- `<out>_report.json` — per-line target/generated duration, stretch ratio, and flags.
- A console table with the same summary.

## How it fits lines to time

For each subtitle line: generate speech via Chatterbox, measure its
duration, and compare to the subtitle's `end - start` window.

- If the generated clip is within `--max-stretch` of the target
  duration, it's pitch-preserving time-stretched (via `ffmpeg atempo`
  or `rubberband`) to match exactly.
- If it's further off, one regeneration is tried with `exaggeration`
  nudged down (there's no dedicated pace/`cfg_weight` control on this
  endpoint, so this is a soft secondary lever). If still out of bounds,
  the line is flagged in the report and the closest *safe* stretch
  (at the edge of the allowed band) is applied instead of forcing the
  full ratio, so the pipeline doesn't stall on one bad line.

Lines are placed at their absolute SRT start offset on a silent master
track (not concatenated end-to-end), so per-line drift doesn't
accumulate across the file.

## Edge cases handled

- Long lines are split at sentence boundaries into a few Chatterbox
  calls and concatenated, not truncated.
- Overlapping subtitle windows print a warning; both lines are still
  generated and placed (they'll overlap in the mix).
- Non-dialogue cues (e.g. `[music]`, `(applause)`) are detected and
  skipped — left silent, noted in the report.
- Very short windows (e.g. <0.5s) will almost always exceed
  `--max-stretch` and get flagged rather than force a chipmunk-style
  stretch.

## Out of scope (v1)

- Automatic text shortening/rewriting for flagged lines.
- Multi-speaker voice assignment from diarized subtitles.
- Direct video muxing (output is audio-only; mux separately with ffmpeg).
