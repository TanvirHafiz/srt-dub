"""CLI entrypoint for the SRT-timed voice dubbing pipeline."""

import argparse
import sys
from pathlib import Path

import report
import tts_engine
from pipeline import run_pipeline


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="SRT-timed voice dubbing pipeline")
    p.add_argument("--srt", required=True, help="Path to the SubRip .srt file")
    p.add_argument("--voice", required=True, help="Reference voice sample (wav/mp3)")
    p.add_argument("--out", default=None, help="Output wav path (default: <srt_basename>_dubbed.wav)")
    p.add_argument("--stretch-engine", choices=["atempo", "rubberband"], default="atempo")
    p.add_argument("--max-stretch", type=float, default=0.20, help="Max acceptable stretch ratio deviation (default 0.20)")
    p.add_argument("--keep-intermediates", action="store_true", help="Keep per-line wav files in a working dir")
    p.add_argument("--endpoint", default=tts_engine.DEFAULT_ENDPOINT, help="Chatterbox Gradio endpoint URL")
    p.add_argument("--temperature", type=float, default=tts_engine.DEFAULT_TEMPERATURE)
    p.add_argument("--exaggeration", type=float, default=tts_engine.DEFAULT_EXAGGERATION)
    p.add_argument("--report", dest="report_path", default=None, help="Path for JSON report (default: <out_basename>_report.json)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    srt_path = Path(args.srt)
    if not srt_path.exists():
        print(f"error: SRT file not found: {srt_path}", file=sys.stderr)
        return 1
    voice_path = Path(args.voice)
    if not voice_path.exists():
        print(f"error: voice sample not found: {voice_path}", file=sys.stderr)
        return 1

    out_path = Path(args.out) if args.out else srt_path.with_name(f"{srt_path.stem}_dubbed.wav")
    report_path = Path(args.report_path) if args.report_path else out_path.with_name(f"{out_path.stem}_report.json")

    try:
        for event in run_pipeline(
            srt_path=str(srt_path),
            voice_path=str(voice_path),
            out_path=str(out_path),
            report_path=str(report_path),
            stretch_engine=args.stretch_engine,
            max_stretch=args.max_stretch,
            keep_intermediates=args.keep_intermediates,
            endpoint=args.endpoint,
            temperature=args.temperature,
            exaggeration=args.exaggeration,
        ):
            if event["type"] == "log":
                print(event["text"])
            else:
                result = event
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    report.print_table(result["lines"])
    print(f"\nOutput: {result['out_path']}")
    print(f"Report: {result['report_path']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
