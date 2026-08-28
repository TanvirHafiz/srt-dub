"""Place fitted clips at their absolute SRT offsets on a silent master
track and mix down to one continuous output wav."""

import numpy as np
import soundfile as sf


def _read_mono(path: str, target_sr: int) -> np.ndarray:
    data, sr = sf.read(path, always_2d=True)
    data = data.mean(axis=1)  # downmix to mono
    if sr != target_sr:
        # Simple linear resample; clips are short so quality loss is negligible.
        duration = len(data) / sr
        n_target = int(round(duration * target_sr))
        x_old = np.linspace(0, duration, num=len(data), endpoint=False)
        x_new = np.linspace(0, duration, num=n_target, endpoint=False)
        data = np.interp(x_new, x_old, data)
    return data.astype(np.float32)


def build_timeline(
    placements: list[tuple[float, str]],
    total_duration: float,
    sample_rate: int,
    out_path: str,
) -> None:
    """placements: list of (start_time_seconds, clip_path).

    Overlapping placements are summed, then the mix is peak-normalized
    if it would otherwise clip.
    """
    n_samples = int(round(total_duration * sample_rate)) + sample_rate  # 1s tail buffer
    master = np.zeros(n_samples, dtype=np.float32)

    for start_time, clip_path in placements:
        clip = _read_mono(clip_path, sample_rate)
        start_sample = int(round(start_time * sample_rate))
        end_sample = start_sample + len(clip)
        if end_sample > len(master):
            pad = end_sample - len(master)
            master = np.pad(master, (0, pad))
        master[start_sample:end_sample] += clip

    peak = np.max(np.abs(master)) if master.size else 0.0
    if peak > 1.0:
        master = master / peak

    sf.write(out_path, master, sample_rate)
