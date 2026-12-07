import string
import wave
from pathlib import Path

import pytest

from aseprite_mcp import audio, font, placeholder


def test_font_covers_printable_ascii_and_fits_its_cell() -> None:
    printable = set(string.printable) - set("\t\n\r\x0b\x0c")
    assert set(font.CHARACTERS) == printable
    for char in font.CHARACTERS[1:]:
        rows = font.glyph(char)
        assert 0 < len(rows) <= font.CELL_H, char
        assert all(len(row) <= font.CELL_W and set(row) <= {"#", "."} for row in rows), char
        assert any(row.startswith("#") for row in rows), char


def test_font_glyphs_are_distinct() -> None:
    shapes = [tuple(font.glyph(c)) for c in font.CHARACTERS[1:]]
    assert len(shapes) == len(set(shapes))


@pytest.mark.parametrize(("note", "hz"), [("A4", 440.0), ("C4", 261.63), ("rest", 0), (100, 100)])
def test_frequency(note: object, hz: float) -> None:
    assert audio.frequency(note) == pytest.approx(hz, abs=0.01)


@pytest.mark.parametrize("name", sorted(audio.PRESETS))
def test_every_preset_is_audible(name: str) -> None:
    samples = audio.synthesize(audio.PRESETS[name])
    assert max(map(abs, samples)) > 3000
    assert abs(samples[-1]) < 500  # fades out without a click


def test_wav_is_valid_and_marked(tmp_path: Path) -> None:
    path = tmp_path / "coin.wav"
    samples = audio.synthesize(audio.PRESETS["coin"])
    path.write_bytes(audio.wav_bytes(samples, comment=placeholder.MARKER, loop=True))
    with wave.open(str(path)) as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, audio.RATE)
        assert wav.getnframes() == len(samples)
    assert placeholder.is_placeholder(path)
    assert placeholder.scan(tmp_path)[0].details == {"ms": 290, "channels": 1}


def test_final_audio_is_not_a_placeholder(tmp_path: Path) -> None:
    path = tmp_path / "final.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 44100, 0, "NONE", "NONE"))
        wav.writeframes(b"\0\0" * 100)
    assert not placeholder.is_placeholder(path)


@pytest.mark.parametrize(
    ("tones", "message"),
    [
        ([], "at least one tone"),
        ([{"note": "H4", "ms": 10}], "unknown note"),
        ([{"note": "A4", "ms": 10, "wave": "organ"}], "unknown wave"),
        ([{"note": "A4", "ms": 61_000}], "limited"),
    ],
)
def test_bad_sounds_are_rejected(tones: list, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        audio.synthesize(tones)
