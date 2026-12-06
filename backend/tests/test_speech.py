import io
import shutil
import wave
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import speech


def test_site_voice_returns_seekable_uncached_wav_and_sends_text_on_stdin(monkeypatch):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x01\x00" * 500)
    encoded = bytearray(output.getvalue())
    encoded[4:8] = encoded[40:44] = b"\x00\xff\xff\x7f"
    def run(args, **kwargs):
        assert args[0] == "espeak-ng" and args[args.index("-v") + 1] == "en-us"
        assert kwargs["input"] == b"A short sentence." and kwargs["timeout"] == 6
        return SimpleNamespace(stdout=bytes(encoded))
    monkeypatch.setattr(speech.subprocess, "run", run)
    reply = speech.speech(speech.Passage(language="en-US", text="A short sentence."))
    assert reply.media_type == "audio/wav" and "no-store" in reply.headers["cache-control"]
    with wave.open(io.BytesIO(reply.body), "rb") as wav:
        assert wav.getnframes() == 500 and len(wav.readframes(500)) == 1000


@pytest.mark.parametrize(("language", "gender", "expected"), [
    ("en-GB", "male", "en"), ("en-GB", "female", "en+f3"),
    ("en-US", "male", "en-us"), ("en-US", "female", "en-us+f3"),
])
def test_english_voice_profiles(monkeypatch, language, gender, expected):
    def synth(args, **kwargs):
        assert args[args.index("-v") + 1] == expected
        return SimpleNamespace(stdout=b"RIFF" + bytes(4) + b"WAVE" + bytes(24) + b"data" + bytes(10))
    monkeypatch.setattr(speech.subprocess, "run", synth)
    assert speech.speech(speech.Passage(text="Last summer.", language=language, voice_gender=gender)).body
    with pytest.raises(ValidationError):
        speech.Passage(text="Hello.", language="en", voice_gender="other")


@pytest.mark.skipif(not shutil.which("espeak-ng"), reason="requires installed site synthesizer")
def test_installed_engine_produces_four_distinct_english_recordings():
    waves = set()
    for accent in ("en-GB", "en-US"):
        for gender in ("male", "female"):
            response = speech.speech(speech.Passage(language=accent, voice_gender=gender,
                text="Dr. Reed paid $3.14 for a glass of water."))
            with wave.open(io.BytesIO(response.body)) as audio:
                assert audio.getnframes() > audio.getframerate()
                waves.add(audio.readframes(audio.getnframes()))
    assert len(waves) == 4


def test_site_voice_limits_input_and_recovers_capacity_after_failures(monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError
    monkeypatch.setattr(speech.subprocess, "run", unavailable)
    with pytest.raises(ValidationError):
        speech.Passage(text="a" * 1201, language="en")
    for lang, status in [("xx", 422), ("en", 503), ("en", 503), ("en", 503)]:
        with pytest.raises(HTTPException) as error:
            speech.speech(speech.Passage(language=lang, text="Hello."))
        assert error.value.status_code == status
    with speech._slots, speech._slots, pytest.raises(HTTPException) as busy:
        speech.speech(speech.Passage(language="en", text="Hello."))
    assert busy.value.status_code == 429
