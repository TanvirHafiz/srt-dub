"""Measure clip duration and time-stretch (pitch-preserving) to a target duration."""

import shutil
import subprocess

import soundfile as sf


def get_duration(path: str) -> float:
    info = sf.info(path)
    return info.frames / info.samplerate


def _atempo_chain(factor: float) -> list[str]:
    """Decompose a speed factor into a chain of ffmpeg atempo filters,
    since a single atempo filter only accepts 0.5-2.0."""
    if 0.5 <= factor <= 2.0:
        return [f"atempo={factor:.6f}"]

    filters = []
    remaining = factor
    if remaining > 2.0:
        while remaining > 2.0:
            filters.append("atempo=2.0")
            remaining /= 2.0
        filters.append(f"atempo={remaining:.6f}")
    else:
        while remaining < 0.5:
            filters.append("atempo=0.5")
            remaining /= 0.5
        filters.append(f"atempo={remaining:.6f}")
    return filters


def stretch_atempo(in_path: str, out_path: str, target_duration: float) -> float:
    """Stretch `in_path` so its duration matches `target_duration`.

    Returns the ratio actually applied (generated_duration / target_duration).
    """
    duration = get_duration(in_path)
    ratio = duration / target_duration
    if target_duration <= 0:
        raise ValueError("target_duration must be > 0")

    # ffmpeg atempo factor = playback speed multiplier. To shrink a clip
    # that is too long (duration > target) we need factor > 1 (speed up).
    factor = duration / target_duration
    filters = _atempo_chain(factor)
    filter_arg = ",".join(filters)

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", in_path,
            "-filter:a", filter_arg,
            out_path,
        ],
        check=True,
        capture_output=True,
    )
    return ratio


def stretch_rubberband(in_path: str, out_path: str, target_duration: float) -> float:
    """Stretch using the rubberband CLI (optional, higher quality)."""
    duration = get_duration(in_path)
    ratio = duration / target_duration
    if target_duration <= 0:
        raise ValueError("target_duration must be > 0")
    if shutil.which("rubberband") is None:
        raise RuntimeError("rubberband CLI not found on PATH")

    # rubberband --time <stretch factor>: >1 lengthens, <1 shortens.
    time_factor = target_duration / duration
    subprocess.run(
        ["rubberband", "--time", f"{time_factor:.6f}", in_path, out_path],
        check=True,
        capture_output=True,
    )
    return ratio


def fit_to_duration(
    in_path: str, out_path: str, target_duration: float, engine: str = "atempo"
) -> float:
    if engine == "rubberband":
        return stretch_rubberband(in_path, out_path, target_duration)
    return stretch_atempo(in_path, out_path, target_duration)
