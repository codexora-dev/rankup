import base64
import re
import wave
from io import BytesIO

from fastapi import HTTPException, Response

from .models import MUSIC_LIMIT, MusicTrack


def check_music(data, name):
    if not data or len(data) > MUSIC_LIMIT:
        raise HTTPException(422, "10MB 이하의 MP3 또는 WAV 파일을 선택하세요.")
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        try:
            with wave.open(BytesIO(data), "rb") as sound:
                if not sound.getnframes() or not sound.readframes(1):
                    raise wave.Error("empty WAV")
        except (wave.Error, EOFError) as exc:
            raise HTTPException(422, "재생 가능한 PCM WAV 파일을 선택하세요.") from exc
        kind = "audio/wav"
    elif len(data) >= 10 and (data.startswith(b"ID3") or (data[0] == 255 and data[1] & 224 == 224)):
        kind = "audio/mpeg"
    else:
        raise HTTPException(422, "MP3 또는 WAV 형식의 음악 파일을 선택하세요.")
    title = re.split(r"[/\\]", name)[-1].strip()[:80] or "업로드한 음악"
    return MusicTrack(name=title, media_type=kind, encoded=base64.b64encode(data).decode("ascii"))


def music_response(track, range_header):
    data = base64.b64decode(track.encoded)
    headers = {"Accept-Ranges": "bytes"}
    if not range_header:
        return Response(data, media_type=track.media_type, headers=headers)

    size = len(data)
    match = re.fullmatch(r"bytes=(\d{0,12})-(\d{0,12})", range_header)
    if match and any(match.groups()):
        first, last = match.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(int(last), size - 1) if first and last else size - 1
        if start <= end:
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            return Response(data[start:end + 1], status_code=206, media_type=track.media_type, headers=headers)
    headers["Content-Range"] = f"bytes */{size}"
    return Response(status_code=416, headers=headers)
