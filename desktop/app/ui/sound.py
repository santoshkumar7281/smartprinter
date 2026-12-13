import io
import math
import struct
import threading
import wave


def _build_chime_wav_bytes() -> bytes:
    """Synthesize a crisp, pleasant two-tone notification chime (no external audio assets required)."""
    sample_rate = 22050
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        tones = [(880.0, 0.11), (1174.66, 0.16)]  # A5 -> D6 clean chime
        for freq, duration in tones:
            n = int(sample_rate * duration)
            for i in range(n):
                env = min(1.0, i / 400.0) * max(0.0, 1.0 - (i / n))
                val = int(14000 * env * math.sin(2.0 * math.pi * freq * (i / sample_rate)))
                frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


_CHIME_BYTES = _build_chime_wav_bytes()


def play_notification_sound() -> None:
    def _play():
        try:
            import winsound

            winsound.PlaySound(_CHIME_BYTES, winsound.SND_MEMORY)
        except Exception:
            pass

    threading.Thread(target=_play, daemon=True).start()
