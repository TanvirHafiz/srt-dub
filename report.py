"""Per-line duration/ratio/flag report: console table + JSON dump."""

import json
from dataclasses import asdict, dataclass


@dataclass
class LineReport:
    index: int
    start: float
    end: float
    text: str
    skipped: bool = False          # non-dialogue line, no TTS attempted
    target_duration: float | None = None
    generated_duration: float | None = None
    ratio: float | None = None
    flagged: bool = False
    note: str = ""


def print_table(lines: list[LineReport]) -> None:
    header = f"{'#':>4} {'start':>8} {'end':>8} {'target':>8} {'gen':>8} {'ratio':>7} {'flag':>5}  text"
    print(header)
    print("-" * len(header))
    for line in lines:
        if line.skipped:
            print(f"{line.index:>4} {line.start:>8.2f} {line.end:>8.2f} {'--':>8} {'--':>8} {'--':>7} {'':>5}  [skipped: {line.note}]")
            continue
        target = f"{line.target_duration:.2f}" if line.target_duration is not None else "--"
        gen = f"{line.generated_duration:.2f}" if line.generated_duration is not None else "--"
        ratio = f"{line.ratio:.2f}" if line.ratio is not None else "--"
        flag = "FLAG" if line.flagged else ""
        text_preview = (line.text[:40] + "...") if len(line.text) > 40 else line.text
        print(f"{line.index:>4} {line.start:>8.2f} {line.end:>8.2f} {target:>8} {gen:>8} {ratio:>7} {flag:>5}  {text_preview}")


def write_json(lines: list[LineReport], out_path: str) -> None:
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump([asdict(line) for line in lines], f, indent=2, ensure_ascii=False)
