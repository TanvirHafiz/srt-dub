"""gradio_client wrapper for the Pinokio Chatterbox instance.

Talks to the already-running Chatterbox Gradio app over HTTP via the
confirmed `/process_audio_only` endpoint. Handles splitting long lines
into a few calls and concatenating the results, since the endpoint has
no confirmed hard character cap but quality/accuracy is unverified on
very long inputs.
"""

import re
import shutil
import subprocess
from pathlib import Path

from gradio_client import Client, handle_file

DEFAULT_ENDPOINT = "http://localhost:7861/"
DEFAULT_TEMPERATURE = 0.7
DEFAULT_EXAGGERATION = 0.5

# Conservative soft cap: split lines longer than this at sentence
# boundaries before sending to the endpoint.
MAX_CHARS = 300

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def make_client(endpoint: str = DEFAULT_ENDPOINT) -> Client:
    return Client(endpoint)


def _split_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    sentences = _SENTENCE_SPLIT_RE.split(text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) > max_chars and current:
            chunks.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        chunks.append(current)

    # A single sentence longer than max_chars: fall back to hard split.
    final_chunks: list[str] = []
    for chunk in chunks:
        if len(chunk) <= max_chars:
            final_chunks.append(chunk)
        else:
            for i in range(0, len(chunk), max_chars):
                final_chunks.append(chunk[i : i + max_chars])
    return final_chunks


def _call_endpoint(
    client: Client,
    text: str,
    voice_path: str,
    temperature: float,
    exaggeration: float,
) -> str:
    result = client.predict(
        story_text=text,
        audio_upload_data=handle_file(voice_path),
        temperature=temperature,
        exaggeration=exaggeration,
        api_name="/process_audio_only",
    )
    status_log, generated_audio_path, download_path = result
    return generated_audio_path


def _concat_wavs(paths: list[str], out_path: str) -> None:
    if len(paths) == 1:
        shutil.copyfile(paths[0], out_path)
        return

    list_file = Path(out_path).with_suffix(".concat.txt")
    with open(list_file, "w", encoding="utf-8") as f:
        for p in paths:
            f.write(f"file '{Path(p).resolve().as_posix()}'\n")

    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(list_file), "-c", "copy", out_path,
        ],
        check=True,
        capture_output=True,
    )
    list_file.unlink(missing_ok=True)


def generate_line(
    client: Client,
    text: str,
    voice_path: str,
    out_path: str,
    temperature: float = DEFAULT_TEMPERATURE,
    exaggeration: float = DEFAULT_EXAGGERATION,
) -> str:
    """Generate speech for `text` and write the result to `out_path`.

    Splits long lines into a few endpoint calls and concatenates them,
    rather than truncating, per spec.
    """
    chunks = _split_text(text)
    chunk_paths = [
        _call_endpoint(client, chunk, voice_path, temperature, exaggeration)
        for chunk in chunks
    ]
    _concat_wavs(chunk_paths, out_path)
    return out_path
