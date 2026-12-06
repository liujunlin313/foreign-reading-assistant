"""Generate a short reading passage in memory with the host's offline synthesizer."""
import struct
from typing import Literal
import subprocess
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

router = APIRouter(tags=["learning"])
_slots = BoundedSemaphore(2)
_voices = {tag: tag for tag in ("en", "de", "es", "fr", "it", "nl", "pt", "el", "sv", "cs", "ko",
                                "ja", "ar", "ru", "hi", "pl", "fi", "da", "tr", "uk", "vi")}
# "en" is the installed British voice file. The en-gb alias silently drops +f3
# on Debian's eSpeak NG, producing exactly the male waveform.
_voices.update({"zh": "cmn", "pt-br": "pt-br", "en-us": "en-us", "en-gb": "en"})


class Passage(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    voice_gender: Literal["male", "female"] | None = None
    language: str = Field(pattern=r"^[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,2}$")


@router.post("/reading/speech", response_class=Response)
def speech(passage: Passage):
    language = passage.language.lower()
    voice = _voices.get(language) or _voices.get(language.split("-")[0])
    if not voice:
        raise HTTPException(422, "站点暂无此语种的朗读语音，可在设备上安装对应语音。")
    if passage.voice_gender:
        if language.split("-")[0] != "en":
            raise HTTPException(422, "音色选择仅适用于英语。")
        # eSpeak's base English voices are male; f3 is a bundled female variant.
        if passage.voice_gender == "female":
            voice += "+f3"
    if not passage.text.strip():
        raise HTTPException(422, "所选段落没有可朗读的文字。")
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "朗读服务正忙，请稍后重试。", headers={"Retry-After":"2"})
    try:
        wav = subprocess.run(
            ["espeak-ng", "--stdin", "--stdout", "-b", "1", "-v", voice, "-s", "160"],
            input=passage.text.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=6, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise HTTPException(503, "站点朗读暂不可用，请重试或在系统中安装对应语音。") from None
    finally:
        _slots.release()
    # The streaming encoder writes placeholder lengths; a browser Blob has a
    # finite size and must be seekable for audio pause/resume.
    if len(wav) <= 44 or wav[:4] != b"RIFF" or wav[8:12] != b"WAVE" or wav[36:40] != b"data":
        raise HTTPException(503, "未能生成有效的朗读音频。")
    audio = b"RIFF" + struct.pack("<I", len(wav)-8) + wav[8:40] + struct.pack("<I",len(wav)-44) + wav[44:]
    return Response(audio, media_type="audio/wav", headers={"Cache-Control":"private, no-store"})
