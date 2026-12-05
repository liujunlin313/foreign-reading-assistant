import io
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
        assert args[0] == "espeak-ng" and args[args.index("-v") + 1] == "en"
        assert kwargs["input"] == b"A short sentence." and kwargs["timeout"] == 6
        return SimpleNamespace(stdout=bytes(encoded))
    monkeypatch.setattr(speech.subprocess, "run", run)
    reply = speech.speech(speech.Passage(language="en-US", text="A short sentence."))
    assert reply.media_type == "audio/wav" and "no-store" in reply.headers["cache-control"]
    with wave.open(io.BytesIO(reply.body), "rb") as wav:
        assert wav.getnframes() == 500 and len(wav.readframes(500)) == 1000


def test_site_voice_limits_input_and_recovers_capacity_after_failures(monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError
    monkeypatch.setattr(speech.subprocess, "run", unavailable)
    with pytest.raises(ValidationError):
        speech.Passage(text="a" * 241, language="en")
    for lang, status in [("xx", 422), ("en", 503), ("en", 503), ("en", 503)]:
        with pytest.raises(HTTPException) as error:
            speech.speech(speech.Passage(language=lang, text="Hello."))
        assert error.value.status_code == status
    with speech._slots, speech._slots, pytest.raises(HTTPException) as busy:
        speech.speech(speech.Passage(language="en", text="Hello."))
    assert busy.value.status_code == 429
