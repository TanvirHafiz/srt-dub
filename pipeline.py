"""Core pipeline logic, shared by the CLI (main.py) and the web UI (webui.py).

`run_pipeline` is a generator: it yields {"type": "log", "text": ...} events
as it works, and finishes with a single {"type": "done", ...} event carrying
the output path, report path, and per-line LineReport objects.
"""

import shutil
import tempfile
from pathlib import Path

import report as report_mod
import tts_engine
from duration_fit import fit_to_duration, get_duration
from srt_parser import find_overlaps, parse_srt
from timeline import build_timeline

SAMPLE_RATE = 24000  # Chatterbox model output rate; do not resample unnecessarily
EXAGGERATION_NUDGE = 0.15


def run_pipeline(
    srt_path: str,
    voice_path: str,
    out_path: str,
    report_path: str,
    stretch_engine: str = "atempo",
    max_stretch: float = 0.20,
    keep_intermediates: bool = False,
    endpoint: str = tts_engine.DEFAULT_ENDPOINT,
    temperature: float = tts_engine.DEFAULT_TEMPERATURE,
    exaggeration: float = tts_engine.DEFAULT_EXAGGERATION,
):
    srt_path = Path(srt_path)
    voice_path = Path(voice_path)
    out_path = Path(out_path)
    report_path = Path(report_path)

    entries = parse_srt(str(srt_path))
    if not entries:
        raise ValueError("no subtitle entries found in SRT file")

    for a, b in find_overlaps(entries):
        yield {"type": "log", "text": f"warning: overlapping subtitles: #{a.index} ends {a.end:.2f}s, #{b.index} starts {b.start:.2f}s"}

    if keep_intermediates:
        work_dir = out_path.with_name(f"{out_path.stem}_intermediates")
        work_dir.mkdir(parents=True, exist_ok=True)
        cleanup = False
    else:
        work_dir = Path(tempfile.mkdtemp(prefix="srtdub_"))
        cleanup = True

    yield {"type": "log", "text": f"Connecting to Chatterbox endpoint at {endpoint} ..."}
    client = tts_engine.make_client(endpoint)

    line_reports: list[report_mod.LineReport] = []
    placements: list[tuple[float, str]] = []

    for entry in entries:
        lr = report_mod.LineReport(index=entry.index, start=entry.start, end=entry.end, text=entry.text)

        if entry.is_non_dialogue:
            lr.skipped = True
            lr.note = "non-dialogue cue, left silent"
            line_reports.append(lr)
            continue

        target_duration = entry.duration
        if target_duration <= 0:
            lr.skipped = True
            lr.note = "non-positive duration, skipped"
            line_reports.append(lr)
            continue

        raw_path = str(work_dir / f"line_{entry.index:04d}_raw.wav")
        fitted_path = str(work_dir / f"line_{entry.index:04d}_fitted.wav")

        yield {"type": "log", "text": f"[{entry.index}] {entry.start:.2f}-{entry.end:.2f}s: generating ({len(entry.text)} chars)..."}
        tts_engine.generate_line(
            client, entry.text, str(voice_path), raw_path,
            temperature=temperature, exaggeration=exaggeration,
        )
        generated_duration = get_duration(raw_path)
        ratio = generated_duration / target_duration

        if abs(ratio - 1.0) > max_stretch:
            yield {"type": "log", "text": f"  ratio {ratio:.2f} exceeds max_stretch, retrying with nudged exaggeration..."}
            nudged = max(0.0, min(1.0, exaggeration - EXAGGERATION_NUDGE))
            retry_path = str(work_dir / f"line_{entry.index:04d}_retry.wav")
            tts_engine.generate_line(
                client, entry.text, str(voice_path), retry_path,
                temperature=temperature, exaggeration=nudged,
            )
            retry_duration = get_duration(retry_path)
            retry_ratio = retry_duration / target_duration
            if abs(retry_ratio - 1.0) < abs(ratio - 1.0):
                raw_path = retry_path
                generated_duration = retry_duration
                ratio = retry_ratio

        lr.target_duration = target_duration
        lr.generated_duration = generated_duration

        if abs(ratio - 1.0) <= max_stretch:
            fit_to_duration(raw_path, fitted_path, target_duration, engine=stretch_engine)
            lr.ratio = ratio
            lr.flagged = False
        else:
            # Closest safe stretch: clamp to the edge of the allowed band
            # instead of forcing the full ratio, so the pipeline doesn't stall.
            bound = 1.0 + max_stretch if ratio > 1.0 else 1.0 - max_stretch
            safe_target_duration = generated_duration / bound
            fit_to_duration(raw_path, fitted_path, safe_target_duration, engine=stretch_engine)
            lr.ratio = ratio
            lr.flagged = True
            lr.note = "exceeded max_stretch; applied closest safe stretch, needs manual review"
            yield {"type": "log", "text": f"  FLAGGED: ratio {ratio:.2f} outside +-{max_stretch:.0%}, applied safe stretch instead"}

        placements.append((entry.start, fitted_path))
        line_reports.append(lr)

    total_duration = max(e.end for e in entries)
    yield {"type": "log", "text": f"Mixing down to {out_path} ..."}
    build_timeline(placements, total_duration, SAMPLE_RATE, str(out_path))

    report_mod.write_json(line_reports, str(report_path))

    flagged_count = sum(1 for lr in line_reports if lr.flagged)
    if flagged_count:
        yield {"type": "log", "text": f"{flagged_count} line(s) flagged for manual review."}

    if cleanup:
        shutil.rmtree(work_dir, ignore_errors=True)

    yield {
        "type": "done",
        "out_path": str(out_path),
        "report_path": str(report_path),
        "lines": line_reports,
    }
