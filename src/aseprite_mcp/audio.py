"""Synthesise placeholder sound effects and music loops as 16-bit mono WAV files.

A sound is a list of tones played one after another. The placeholder marker travels in the
file's INFO comment, like the markers on images, and a loop is declared in a `smpl` chunk,
which Godot's WAV importer detects.
"""

from __future__ import annotations

import math
import random
import re
import struct
from typing import Any

RATE = 22050
MAX_MS = 60_000
WAVES = ("square", "triangle", "saw", "sine", "noise")
_NOTES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _t(note: Any, ms: int, wave: str = "square", **extra: Any) -> dict[str, Any]:
    return {"note": note, "ms": ms, "wave": wave, **extra}


PRESETS: dict[str, list[dict[str, Any]]] = {
    "coin": [_t("B5", 70), _t("E6", 220)],
    "jump": [_t(220, 180, to=620)],
    "hit": [_t(900, 50, "noise"), _t(180, 110, to=60)],
    "hurt": [_t(440, 220, "saw", to=110)],
    "explosion": [_t(1800, 500, "noise", to=120)],
    "laser": [_t(1400, 160, to=200)],
    "powerup": [_t("C5", 70), _t("E5", 70), _t("G5", 70), _t("C6", 200)],
    "select": [_t("A5", 60, "triangle")],
    "step": [_t(500, 40, "noise", volume=0.5)],
    "win": [_t("C5", 110), _t("E5", 110), _t("G5", 110), _t("C6", 360)],
    "lose": [_t("G4", 160), _t("E4", 160), _t("C4", 420, "triangle")],
}


def frequency(note: Any) -> float:
    """Hz from a number, a note name such as 'C4' or 'F#5', or 'rest'."""
    if isinstance(note, int | float):
        if not 0 <= note <= RATE / 2:
            raise ValueError(f"frequency {note} must be between 0 and {RATE // 2} Hz")
        return float(note)
    if note == "rest":
        return 0.0
    match = re.fullmatch(r"([A-G])(#|b)?([0-8])", str(note))
    if not match:
        raise ValueError(f"unknown note '{note}' (use e.g. 'C4', 'F#5', 'rest' or a frequency)")
    name, accidental, octave = match.groups()
    semitone = _NOTES[name] + {"#": 1, "b": -1, None: 0}[accidental]
    return 440.0 * 2 ** ((semitone - 9) / 12 + int(octave) - 4)


def synthesize(tones: list[dict[str, Any]], *, volume: float = 0.5, seed: int = 0) -> list[int]:
    """Render tones to 16-bit samples. Each tone is {"note", "ms", "wave"?, "to"?,
    "volume"?}; "to" slides the pitch over the tone."""
    if not tones:
        raise ValueError("a sound needs at least one tone")
    if sum(int(t["ms"]) for t in tones) > MAX_MS:
        raise ValueError(f"sounds are limited to {MAX_MS // 1000} seconds")
    rng = random.Random(seed)
    samples: list[int] = []
    for tone in tones:
        wave = tone.get("wave", "square")
        if wave not in WAVES:
            raise ValueError(f"unknown wave '{wave}' (use {', '.join(WAVES)})")
        start = frequency(tone["note"])
        end = frequency(tone["to"]) if "to" in tone else start
        count = int(RATE * int(tone["ms"]) / 1000)
        level = max(0.0, min(1.0, volume * tone.get("volume", 1.0)))
        attack, release = int(RATE * 0.005), max(1, count // 2)
        phase, held = 0.0, 0.0
        for i in range(count):
            freq = start + (end - start) * i / max(1, count - 1)
            before = phase
            phase += freq / RATE
            if wave == "noise":
                if i == 0 or int(phase * 2) != int(before * 2):
                    held = rng.uniform(-1, 1)
                value = held
            else:
                x = phase % 1.0
                value = {
                    "square": 1.0 if x < 0.5 else -1.0,
                    "triangle": 4 * abs(x - 0.5) - 1,
                    "saw": 2 * x - 1,
                    "sine": math.sin(2 * math.pi * x),
                }[wave]
            if freq == 0:
                value = 0.0
            envelope = min(1.0, (i + 1) / attack, (count - i) / release)
            samples.append(int(value * envelope * level * 32767))
    return samples


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return kind + struct.pack("<I", len(payload)) + payload + b"\0" * (len(payload) % 2)


def wav_bytes(samples: list[int], *, comment: str, loop: bool = False) -> bytes:
    fmt = struct.pack("<HHIIHH", 1, 1, RATE, RATE * 2, 2, 16)
    body = _chunk(b"fmt ", fmt)
    body += _chunk(b"data", struct.pack(f"<{len(samples)}h", *samples))
    if loop:
        head = struct.pack("<9I", 0, 0, 1_000_000_000 // RATE, 60, 0, 0, 0, 1, 0)
        body += _chunk(b"smpl", head + struct.pack("<6I", 0, 0, 0, len(samples) - 1, 0, 0))
    body += _chunk(b"LIST", b"INFO" + _chunk(b"ICMT", comment.encode("latin-1") + b"\0"))
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WAVE" + body


def info(data: bytes) -> dict[str, Any]:
    """Duration and channel count of a PCM WAV file."""
    pos, channels, byte_rate, size = 12, 0, 0, 0
    while pos + 8 <= len(data):
        kind, length = data[pos : pos + 4], struct.unpack("<I", data[pos + 4 : pos + 8])[0]
        if kind == b"fmt ":
            channels, _, byte_rate = struct.unpack("<HII", data[pos + 10 : pos + 20])
        elif kind == b"data":
            size = length
        pos += 8 + length + length % 2
    return {"ms": round(size * 1000 / byte_rate) if byte_rate else 0, "channels": channels}
