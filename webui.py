"""Local web UI for the SRT-timed voice dubbing pipeline (Gradio).

Wraps the same `pipeline.run_pipeline` used by the CLI (main.py) — no
separate implementation of the dubbing logic. Run with:

    python webui.py
"""

from datetime import datetime
from pathlib import Path

import gradio as gr

import tts_engine
from pipeline import run_pipeline

RUNS_DIR = Path(__file__).parent / "webui_runs"


def _lines_to_table(lines) -> list[list]:
    rows = []
    for lr in lines:
        if lr.skipped:
            rows.append([lr.index, f"{lr.start:.2f}", f"{lr.end:.2f}", "--", "--", "--", "", lr.note, lr.text])
            continue
        target = f"{lr.target_duration:.2f}" if lr.target_duration is not None else "--"
        gen = f"{lr.generated_duration:.2f}" if lr.generated_duration is not None else "--"
        ratio = f"{lr.ratio:.2f}" if lr.ratio is not None else "--"
        flag = "FLAG" if lr.flagged else ""
        rows.append([lr.index, f"{lr.start:.2f}", f"{lr.end:.2f}", target, gen, ratio, flag, lr.note, lr.text])
    return rows


TABLE_HEADERS = ["#", "start", "end", "target", "gen", "ratio", "flag", "note", "text"]


def dub(
    srt_file,
    voice_file,
    stretch_engine,
    max_stretch,
    temperature,
    exaggeration,
    endpoint,
    keep_intermediates,
):
    if srt_file is None or voice_file is None:
        yield "error: please provide both an SRT file and a voice sample.", None, None, []
        return

    srt_path = Path(srt_file)
    voice_path = Path(voice_file)

    run_dir = RUNS_DIR / datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    out_path = run_dir / f"{srt_path.stem}_dubbed.wav"
    report_path = run_dir / f"{srt_path.stem}_dubbed_report.json"

    log_lines: list[str] = []

    def render_log() -> str:
        return "\n".join(log_lines)

    try:
        for event in run_pipeline(
            srt_path=str(srt_path),
            voice_path=str(voice_path),
            out_path=str(out_path),
            report_path=str(report_path),
            stretch_engine=stretch_engine,
            max_stretch=max_stretch,
            keep_intermediates=keep_intermediates,
            endpoint=endpoint,
            temperature=temperature,
            exaggeration=exaggeration,
        ):
            if event["type"] == "log":
                log_lines.append(event["text"])
                yield render_log(), None, None, []
            else:
                log_lines.append(f"Done. Output: {event['out_path']}")
                table = _lines_to_table(event["lines"])
                yield render_log(), event["out_path"], event["report_path"], table
    except Exception as e:
        log_lines.append(f"error: {e}")
        yield render_log(), None, None, []


with gr.Blocks(title="SRT Dub Pipeline") as demo:
    gr.Markdown(
        "# SRT-Timed Voice Dubbing\n"
        "Voice-clones each subtitle line via the local Chatterbox instance "
        "and time-fits it to its original SRT timestamp window."
    )

    with gr.Row():
        with gr.Column(scale=1):
            srt_file = gr.File(label="SRT file", file_types=[".srt"], type="filepath")
            voice_file = gr.File(label="Reference voice sample (wav/mp3)", type="filepath")

            with gr.Accordion("Options", open=False):
                stretch_engine = gr.Radio(["atempo", "rubberband"], value="atempo", label="Stretch engine")
                max_stretch = gr.Slider(0.0, 1.0, value=0.20, step=0.01, label="Max stretch ratio deviation")
                temperature = gr.Slider(0.0, 2.0, value=tts_engine.DEFAULT_TEMPERATURE, step=0.05, label="Temperature")
                exaggeration = gr.Slider(0.0, 1.0, value=tts_engine.DEFAULT_EXAGGERATION, step=0.05, label="Exaggeration")
                endpoint = gr.Textbox(value=tts_engine.DEFAULT_ENDPOINT, label="Chatterbox endpoint URL")
                keep_intermediates = gr.Checkbox(value=False, label="Keep per-line intermediate wavs")

            run_btn = gr.Button("Run dubbing pipeline", variant="primary")

        with gr.Column(scale=1):
            log_box = gr.Textbox(label="Log", lines=16, max_lines=30, autoscroll=True)
            output_audio = gr.Audio(label="Dubbed output", type="filepath")
            report_file = gr.File(label="JSON report")

    report_table = gr.Dataframe(headers=TABLE_HEADERS, label="Per-line report", wrap=True)

    run_btn.click(
        fn=dub,
        inputs=[srt_file, voice_file, stretch_engine, max_stretch, temperature, exaggeration, endpoint, keep_intermediates],
        outputs=[log_box, output_audio, report_file, report_table],
    )


if __name__ == "__main__":
    demo.queue().launch()
