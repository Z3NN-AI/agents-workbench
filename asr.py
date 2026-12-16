"""Speech to text on this Mac with Cohere Transcribe 2.0 (MLX, 4-bit, ~1.5 GB of memory while it works).

Each transcription runs in its own process, one at a time, so the memory is given back when it ends.
The model (~1.6 GB) is downloaded from Hugging Face the first time.
Dictation: the window's microphone button records the Mac's default input with ffmpeg until it is pressed again;
meanwhile a process with the model loaded shows the text as it is said (each sentence is kept at a pause), and
the recording is deleted at the end. The Mac's sound is muted while it records, so a video or a podcast that is
playing does not get into the text.
Run as a script: python asr.py <audio file> <language or auto>  ->  JSON {text, segments: [{start, text}]}
                 python asr.py cues <audio file> <language or auto>  ->  JSON {cues: [{start, end, text}]}
                 (sentence by sentence, cut at the pauses: for subtitles)
                 python asr.py live <growing 16 kHz s16le file> <language or auto>  (dictation; see _live)
"""
import atexit
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

MODEL = "nativ-community/cohere-transcribe-2.0-4bit"
VAD = "mlx-community/silero-vad-v6"   # tells a voice from music and noises (~2 MB, downloaded the first time)
LANGUAGES = {"ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"}
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".opus", ".aiff", ".aif", ".caf",
             ".mp4", ".mov", ".m4v", ".mkv", ".webm"}
_lock = threading.Lock()   # one at a time: each one takes ~1.5 GB

TOOLS = [{"type": "function", "function": {
    "name": "transcribe_audio",
    "description": "Transcribe an audio or video file of the workspace (a voice memo, a recording, a downloaded "
                   "video…) on this Mac with Cohere Transcribe 2.0, with a time mark about every half minute. "
                   "The text is saved as Markdown in transcripts/ and returned (a long one is cut; the file has it all).",
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string", "description": "File in the workspace, e.g. 'audio/meeting.m4a'."},
        "language": {"type": "string", "description": "Language code (es, en, fr, de, it, pt, ja, ko, zh…). "
                                                     "Default: detected."},
            "folder": {"type": "string", "description": "Workspace folder to save it in, e.g. 'finance videos'. "
                                                       "Default: 'transcripts'."}},
        "required": ["path"]}}}]


def available():
    if platform.machine() != "arm64":
        return False
    try:
        import importlib.metadata as md
        major, minor, patch = (int(x) for x in md.version("mlx-audio").split(".")[:3])
        return (major, minor, patch) >= (0, 6, 10)
    except Exception:
        return False


def transcribe(path, language=None, timeout=3600):
    """{text, segments} or raises RuntimeError."""
    lang = (language or "").lower()[:2]
    lang = lang if lang in LANGUAGES else "auto"
    with _lock:
        env = dict(os.environ)   # an app opened from the Finder has a short PATH: mlx-audio needs ffmpeg
        env["PATH"] = ":".join([env.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin"])
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(path), lang],
                           capture_output=True, text=True, timeout=timeout, env=env)
    if r.returncode != 0:
        lines = [x for x in (r.stderr or "").strip().splitlines() if x.strip()]
        raise RuntimeError(lines[-1] if lines else "the transcription failed")
    return json.loads(r.stdout.strip().splitlines()[-1])


_mic = None   # the dictation going on: {rec, live, dir, done, preview, error, thread}


def _ffmpeg():
    from videos import _ffmpeg as folder   # here, not at the top: videos imports this module
    return folder() and str(Path(folder()) / "ffmpeg")


def cues(path, language=None, timeout=3600):
    """The speech of a file sentence by sentence, with when each one starts and ends: [{start, end, text}]."""
    lang = (language or "").lower()[:2]
    with _lock:
        env = dict(os.environ)
        env["PATH"] = ":".join([env.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin"])
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "cues", str(path),
                            lang if lang in LANGUAGES else "auto"], capture_output=True, text=True, timeout=timeout, env=env)
    if r.returncode != 0:
        lines = [x for x in (r.stderr or "").strip().splitlines() if x.strip()]
        raise RuntimeError(lines[-1] if lines else "the transcription failed")
    return json.loads(r.stdout.strip().splitlines()[-1])["cues"]


def mic_available():
    return available() and bool(_ffmpeg())


_muted = False   # the Mac's sound was muted by the dictation (not by the user)


def _mute():
    """Mute the Mac's sound, unless it already is (or the output has no mute, e.g. some HDMI screens)."""
    global _muted
    r = subprocess.run(["osascript", "-e", "output muted of (get volume settings)"], capture_output=True, text=True)
    if r.stdout.strip() == "false":
        _muted = True
        subprocess.run(["osascript", "-e", "set volume output muted true"], capture_output=True)


def _unmute():
    global _muted
    if _muted:
        subprocess.run(["osascript", "-e", "set volume output muted false"], capture_output=True)
        _muted = False


def mic_start(language=None):
    """Start recording the Mac's microphone (the default input) until mic_stop; a process with the model loaded
    turns it into text as it is said (mic_state)."""
    global _mic
    mic_cancel()
    lang = (language or "").lower()[:2]
    d = Path(tempfile.mkdtemp(prefix="omlx-mic-"))
    pcm = d / "voice.pcm"   # raw 16 kHz mono, readable while it grows
    _mute()
    rec = subprocess.Popen([_ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "avfoundation", "-i", ":default",
                            "-ac", "1", "-ar", "16000", "-flush_packets", "1", "-f", "s16le", str(pcm)],   # written at once
                           stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    live = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "live", str(pcm),
                             lang if lang in LANGUAGES else "auto"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    state = {"rec": rec, "live": live, "dir": d, "done": [], "preview": "", "error": None}

    def follow():
        for line in live.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("text"):
                state["done"].append(msg["text"])
            state["preview"] = msg.get("preview", "")
        if live.wait():
            lines = [x for x in live.stderr.read().strip().splitlines() if x.strip()]
            state["error"] = lines[-1] if lines else "the transcription failed"
    state["thread"] = threading.Thread(target=follow, daemon=True)
    state["thread"].start()
    _mic = state
    time.sleep(0.5)
    if rec.poll() is not None:   # the microphone could not be opened (or access was denied)
        lines = rec.stderr.read().decode(errors="replace").strip().splitlines()
        mic_cancel()
        raise RuntimeError(lines[-1] if lines else "the microphone could not be opened")


def mic_state():
    """What has been said so far: the finished sentences and, after them, the one being said."""
    if not _mic:
        return {"text": "", "recording": False}
    return {"text": " ".join(_mic["done"] + [_mic["preview"]]).strip(), "recording": True, "error": _mic["error"]}


def mic_stop():
    """Stop recording and return all that was said, as text."""
    if not _mic:
        raise RuntimeError("the microphone is not recording")
    try:
        _mic["rec"].communicate(b"q", timeout=10)   # ffmpeg writes what it still has
    except subprocess.TimeoutExpired:
        _mic["rec"].kill()
    _unmute()   # now, not when the text is ready
    _mic["live"].stdin.close()   # the live process transcribes the rest and ends
    _mic["thread"].join(timeout=120)
    text, error = " ".join(_mic["done"]).strip(), _mic["error"]
    mic_cancel()
    if error and not text:
        raise RuntimeError(error)
    return text


def mic_cancel():
    global _mic
    if _mic:
        for proc in (_mic["rec"], _mic["live"]):
            if proc.poll() is None:
                proc.kill()
        shutil.rmtree(_mic["dir"], ignore_errors=True)
    _mic = None
    _unmute()


atexit.register(mic_cancel)   # never leave the Mac muted


def _speech_end(audio, rate=16000):
    """Where the last sentence ends if a pause of ~0.8 s follows it (else None); -1 if there is no speech at all."""
    import numpy as np
    frame = rate // 10
    n = len(audio) // frame
    if not n:
        return None
    rms = np.sqrt((audio[:n * frame].reshape(n, frame) ** 2).mean(axis=1))
    speech = rms > max(0.006, 0.1 * np.percentile(rms, 95))   # 20 dB under the voice, and above a quiet room
    if not speech.any():   # checked however short it is: from silence the model makes up a "Thank you."
        return -1
    if n < 10:
        return None
    last = int(np.nonzero(speech)[0][-1])
    return (last + 3) * frame if n - 1 - last >= 8 else None


def _live(pcm, lang):
    """Dictation: every ~0.5 s, the text of what has been said since the last pause ({"preview"}); at each pause,
    that sentence for good ({"text"}). When stdin closes, the rest, and it ends."""
    import numpy as np
    from mlx_audio.stt import load
    model = load(MODEL)
    stop = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.read(), stop.set()), daemon=True).start()
    done, shown = 0, None   # samples already turned into sentences; the preview last sent

    def text(audio):
        if len(audio) < 4000:   # under a quarter of a second
            return ""
        return model.generate(audio, language=None if lang == "auto" else lang, transcript_mode="clean",
                              sample_rate=16000).text.strip()

    def say(**msg):
        print(json.dumps(msg, ensure_ascii=False), flush=True)
    while True:
        last = stop.is_set()
        audio = np.fromfile(pcm, dtype="<i2", offset=done * 2).astype(np.float32) / 32768 if Path(pcm).exists() \
            else np.zeros(0, np.float32)
        if last:
            say(text=text(audio) if _speech_end(audio) != -1 else "")
            return
        cut = _speech_end(audio)
        if cut == -1:   # only silence so far: forget it, keeping a little
            done += max(0, len(audio) - 4800)
        elif cut or len(audio) > 20 * 16000:   # a pause, or a long run without one
            cut = cut or len(audio)
            say(text=text(audio[:cut]), preview="")
            done += cut
            shown = ""
            continue
        else:
            preview = text(audio)
            if preview != shown:
                say(preview=preview)
                shown = preview
        stop.wait(0.5)


def _pieces(audio, rate=16000):
    """Where there is speech, as [(start, end)] in samples: cut at pauses of 0.3 s or more, and a piece longer than
    7 s at its quietest moment after 2.5 s, so each one is a subtitle."""
    import numpy as np
    frame = rate // 50   # 20 ms
    n = len(audio) // frame
    if n < 10:
        return []
    rms = np.sqrt((audio[:n * frame].reshape(n, frame) ** 2).mean(axis=1))
    idx = np.nonzero(rms > max(0.006, 0.1 * np.percentile(rms, 95)))[0]
    if not len(idx):
        return []
    runs, start, end = [], idx[0], idx[0]
    for i in idx[1:]:
        if i - end > 15:
            runs.append((start, end + 1))
            start = i
        end = i
    runs.append((start, end + 1))
    out = []
    for start, end in runs:
        while end - start > 350:
            cut = start + 125 + int(np.argmin(rms[start + 125:start + 350]))
            out.append((start, cut))
            start = cut
        out.append((start, end))
    return [(max(0, a - 5) * frame, min(n, b + 5) * frame) for a, b in out if b - a >= 10]


def _voice(audio, rate=16000):
    """Where someone speaks, with Silero VAD: [(start, end)] in samples, or None if it cannot be used. Pieces less
    than half a second apart are one sentence if it stays under 7 s; one longer than 7 s is cut at its quietest moment."""
    import numpy as np
    try:
        from mlx_audio.vad import load as load_vad
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            vad = load_vad(VAD)   # (its 8 kHz half is not in the file: not used here)
        found = vad.get_speech_timestamps(audio, sample_rate=rate, threshold=0.35, min_silence_duration_ms=300,
                                          speech_pad_ms=120)
    except Exception:   # noqa: BLE001 - not downloaded, no network…: the loudness method instead
        return None
    joined = []
    for t in found:
        if joined and t["start"] - joined[-1][1] < rate // 2 and t["end"] - joined[-1][0] <= 7 * rate:   # a breath
            joined[-1][1] = t["end"]
        else:
            joined.append([t["start"], t["end"]])
    frame = rate // 50
    out = []
    for a, b in joined:
        while b - a > 7 * rate:
            win = audio[a + int(2.5 * rate):a + 7 * rate]
            n = len(win) // frame
            rms = np.sqrt((win[:n * frame].reshape(n, frame) ** 2).mean(axis=1))
            cut = a + int(2.5 * rate) + int(np.argmin(rms)) * frame
            out.append((a, cut))
            a = cut
        out.append((a, b))
    return out


NOISE = {"oh", "ooh", "oooh", "ah", "aah", "ahh", "uh", "uhh", "um", "umm", "mm", "mmm", "hmm", "huh", "hm", "eh",
         "ay", "ey", "ha", "haha", "ja", "jaja", "aw", "ow", "whoa", "wow", "shh", "psst"}


def _noise(text):
    """Only sounds (a breath, a groan, «Ooh», «Huuuy»), not words: not a subtitle."""
    import re
    words = re.findall(r"[^\W\d_]+", text.lower())
    return not words or all(w in NOISE or (re.fullmatch(r"[aeiouhy]+", w) and re.search(r"(.)\1\1", w)) for w in words)


def _cues(path, lang):
    import numpy as np
    from mlx_audio.stt import load
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    model = load(MODEL)
    out = []
    pieces = _voice(audio)
    for a, b in pieces if pieces is not None else _pieces(audio):
        text = model.generate(audio[a:b], language=None if lang == "auto" else lang, transcript_mode="clean",
                              sample_rate=16000).text.strip()
        if text and not _noise(text):
            out.append({"start": round(a / 16000, 2), "end": round(b / 16000, 2), "text": text})
    print(json.dumps({"cues": out}, ensure_ascii=False))


def with_marks(result, clock):
    """Text with a [mm:ss] mark at each segment (the model cuts long audio in ~35 s pieces)."""
    parts = [f"[{clock(s.get('start') or 0)}] {s['text'].strip()}" for s in result.get("segments") or []
             if s.get("text", "").strip()]
    return "\n".join(parts) or result.get("text", "")


def _main():
    from mlx_audio.stt import load
    path, lang = sys.argv[1], sys.argv[2]
    model = load(MODEL)
    out = model.generate(path, language=None if lang == "auto" else lang, transcript_mode="clean")
    segments = [{"start": round(float(s.get("start") or 0), 1), "text": s.get("text", "")} for s in out.segments or []]
    print(json.dumps({"text": out.text, "segments": segments}, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "live":
        _live(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "cues":
        _cues(sys.argv[2], sys.argv[3])
    else:
        _main()
