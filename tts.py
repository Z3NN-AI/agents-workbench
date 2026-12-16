"""Text to speech on this Mac: the answers can be listened to.

Four engines, chosen in Settings › Voice: the Mac's own voices (`say`, instant), Phonon (a tiny model on the CPU,
Spanish of Spain only, ~15x faster than speech on a base M1, voices of its catalog), Kokoro (a small MLX model, several
times faster than speech, ~340 MB) and Qwen3-TTS (MLX, more expressive and with a voice of your own, but slower than
speech on a base M1).
With Qwen3-TTS the voice is chosen once and then kept: Qwen3-TTS VoiceDesign makes candidate voices from a description in
words, the user listens to them and picks one (Settings › Voice), and every answer is read by cloning that voice
with Qwen3-TTS Base. (VoiceDesign alone would invent a different voice for every sentence.) A recording of a real
voice can be used the same way. It clones from the speaker embedding of the voice only, not from the whole recording
and its transcript: on a base M1 that is faster than speech (about 0.8 s per second of speech, against 1-1.4 s).
It speaks sentence by sentence: a process makes one WAV per piece of text while the window plays the ones that are
ready. Some Macs make the voice slower than it is spoken, so the window waits at the start until the rest can be
made in time (measured on the pieces already made), and then reads without pauses. The process ends (and gives its
memory back) when the text is done or the user stops it.
The models (~1.2 GB and ~1 GB) are downloaded from Hugging Face the first time.
Run as a script:  python tts.py speak <out dir> <language> <engine> <voice> < text
                  python tts.py design <out dir> <first number> <how many> < description
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

import asr

DESIGN_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-4bit"
BASE_MODEL = "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit"
KOKORO_MODEL = "mlx-community/Kokoro-82M-bf16"
PHONON_MODEL = "hf://gradium/phonon-40m-es"   # gated: accept its terms on Hugging Face once
PHONON_VOICES = ["Nerea", "Alicia", "Celia", "Alba", "Noa", "Lucía-Sol", "Candela",   # Spanish of Spain
                 "Guillermo", "Iker", "Nuno", "Marcos", "Borja", "Izan"]
KOKORO_VOICES = {"es": ["ef_dora", "em_alex", "em_santa"], "fr": ["ff_siwis"], "it": ["if_sara", "im_nicola"],
                 "pt": ["pf_dora", "pm_alex", "pm_santa"],
                 "en": ["af_heart", "af_bella", "af_nicole", "am_michael", "am_fenrir", "bf_emma", "bm_george"]}
NOVELTY = {"Eddy", "Flo", "Grandma", "Grandpa", "Reed", "Rocko", "Sandy", "Shelley"}   # macOS fun voices: not the default
DESCRIPTION = ("A female news presenter from Madrid, Spain, about 40 years old. Clear, neutral and professional "
               "Castilian Spanish accent with the Spanish 'z' and 'c' sounds. Calm, friendly, matter-of-fact tone, medium pitch.")
SAMPLE = ("Hola, soy la voz de tu asistente. Puedo leerte las respuestas, los informes y las noticias del mercado "
          "con calma y claridad.")   # what every candidate says
SAMPLE_EN = "Hi, I am your assistant's voice. I can read you the answers, the reports and the market news."
LANGUAGES = {"es": "spanish", "en": "english", "fr": "french", "de": "german", "it": "italian", "pt": "portuguese",
             "ja": "japanese", "ko": "korean", "zh": "chinese", "ru": "russian"}
VOICES = None   # set by setup(): candidates/<n>.wav, voice.wav (the chosen one), state.json
MAX_CHARS = 8000
_jobs = {}
_lock = threading.Lock()
_making = {"busy": False, "error": None}


def setup(data_dir):
    global VOICES
    VOICES = Path(data_dir) / "voices"
    (VOICES / "candidates").mkdir(parents=True, exist_ok=True)


def _vstate():
    try:
        return json.loads((VOICES / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def _vsave(**kw):
    (VOICES / "state.json").write_text(json.dumps({**_vstate(), **kw}, ensure_ascii=False))


def engines():
    mlx = asr.available()
    return (["system"] + (["phonon"] if importlib.util.find_spec("ptts") else [])
            + (["kokoro"] if mlx and importlib.util.find_spec("misaki") else []) + (["qwen"] if mlx else []))


def _engine():
    engine = _vstate().get("engine") or "system"
    return engine if engine in engines() else "system"


_system = []


def _system_voices():
    """[(name, locale)] of the Mac's voices, from `say -v ?`."""
    if not _system:
        out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
        for m in re.finditer(r"^(.+?)\s+([a-z]{2,3}_[A-Za-z0-9]+)\s+#", out, flags=re.M):
            if m.group(1) not in [n for n, _ in _system]:
                _system.append((m.group(1), m.group(2)))
    return _system


def _options(engine, lang):
    if engine == "phonon":
        return PHONON_VOICES
    if engine == "kokoro":
        return KOKORO_VOICES.get(lang) or KOKORO_VOICES["en"]
    names = [n for n, loc in _system_voices() if loc.startswith(lang + "_")] or [n for n, _ in _system_voices()]
    return sorted(names, key=lambda n: n.split(" (")[0] in NOVELTY)


def _voice(engine, lang):
    """The voice chosen for an engine, or the first one for the language."""
    chosen = _vstate().get(f"{engine}_voice")
    return chosen or next(iter(_options(engine, lang)), "")


def voices(lang=""):
    """For the voice picker."""
    lang = (lang or "")[:2]
    nums = sorted(int(f.stem) for f in (VOICES / "candidates").glob("*.wav") if f.stem.isdigit())
    st = _vstate()
    return {"candidates": nums, "chosen": st.get("chosen") if (VOICES / "voice.wav").exists() else None,
            "labels": {n: _rec(n)["label"] for n in nums if _rec(n).get("label")},   # voices from a recording
            "description": st.get("description") or DESCRIPTION, "making": _making["busy"], "error": _making["error"],
            "engine": _engine(), "engines": engines(),
            "options": {e: _options(e, lang) for e in ("system", "phonon", "kokoro")},
            "picked": {e: _voice(e, lang) for e in ("system", "phonon", "kokoro")}}


def set_engine(engine, voice=None):
    if engine not in engines():
        raise ValueError("that voice engine is not available")
    _vsave(engine=engine, **({f"{engine}_voice": voice} if voice and engine != "qwen" else {}))


def _args(lang):
    """Engine, voice and language for the speaking process."""
    lang, engine = (lang or "")[:2], _engine()
    if engine == "qwen":
        return [engine, str(VOICES / "voice.wav"), LANGUAGES.get(lang, "auto")]
    voice = _voice(engine, lang)
    return [engine, voice, voice[:1] if engine == "kokoro" else ""]


def sample(lang):
    """A sentence in the voice in use, to try it."""
    with tempfile.TemporaryDirectory(prefix="omlx-tts-") as d:
        engine, voice, language = _args(lang)
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "speak", d, language, engine, voice],
                           input=SAMPLE if (lang or "")[:2] == "es" else SAMPLE_EN, capture_output=True, text=True,
                           timeout=600)
        f = Path(d) / "000.wav"
        if not f.exists():
            lines = [x for x in r.stderr.strip().splitlines() if x.strip()]
            raise RuntimeError(lines[-1] if lines else "the voice failed")
        return f.read_bytes()


def to_file(text, lang, out):
    """A whole text read with the voice in use, in one WAV file (audio overviews of notebooks)."""
    import wave
    with tempfile.TemporaryDirectory(prefix="omlx-tts-") as d:
        engine, voice, language = _args(lang)
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "speak", d, language, engine, voice],
                           input=text, capture_output=True, text=True, timeout=7200)
        parts = sorted(Path(d).glob("*.wav"))
        if not parts:
            lines = [x for x in r.stderr.strip().splitlines() if x.strip()]
            raise RuntimeError(lines[-1] if lines else "the voice failed")
        with wave.open(str(parts[0])) as w:
            params = w.getparams()
        with wave.open(str(out), "wb") as o:
            o.setparams(params)
            for p in parts:
                with wave.open(str(p)) as w:
                    o.writeframes(w.readframes(w.getnframes()))
    return Path(out)


def make_voices(description, how_many=4):
    """Make new candidate voices in the background (about 10 s each, plus loading the model)."""
    if _making["busy"]:
        return
    description = (description or "").strip() or DESCRIPTION
    _vsave(description=description)
    first = max([int(f.stem) for f in (VOICES / "candidates").glob("*.wav") if f.stem.isdigit()] or [0]) + 1
    _making.update(busy=True, error=None)

    def run():
        try:
            r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "design", str(VOICES / "candidates"),
                                str(first), str(how_many)], input=description, capture_output=True, text=True, timeout=1800)
            if r.returncode:
                lines = [x for x in r.stderr.strip().splitlines() if x.strip()]
                _making["error"] = lines[-1] if lines else "the voices could not be made"
        except subprocess.TimeoutExpired:
            _making["error"] = "making the voices took too long"
        finally:
            _making["busy"] = False
    threading.Thread(target=run, daemon=True).start()


def candidate(n):
    f = VOICES / "candidates" / f"{int(n)}.wav"
    return f.read_bytes() if f.exists() else None


def delete_voice(n):
    """A voice to the Trash (not the one in use)."""
    f = VOICES / "candidates" / f"{int(n)}.wav"
    if not f.exists():
        raise ValueError("that voice does not exist")
    if _vstate().get("chosen") == int(n):
        raise ValueError("it is the voice in use: choose another one first")
    import workspace
    workspace._trash(f)
    if f.with_suffix(".json").exists():
        workspace._trash(f.with_suffix(".json"))


REC_SECONDS = 15   # of a recording, to clone a real voice (Qwen3-TTS wants a few seconds, not minutes)


def add_recording(data_url, filename, start=0, lang="es"):
    """A real voice from a recording (audio or video): REC_SECONDS of it from `start`, kept as a new voice next to
    the designed ones. Its words are transcribed, because the oMLX server clones better (accent and tone) when it
    knows what the recording says."""
    import base64
    import wave
    import asr
    if not asr.available():
        raise ValueError("the recording has to be transcribed and this Mac has no transcription model")
    ffmpeg = next((p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if Path(p).exists()),
                  shutil.which("ffmpeg"))
    if not ffmpeg:
        raise ValueError("ffmpeg is needed to cut the recording (brew install ffmpeg)")
    n = max([int(f.stem) for f in (VOICES / "candidates").glob("*.wav") if f.stem.isdigit()] or [0]) + 1
    out = VOICES / "candidates" / f"{n}.wav"
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / f"in{Path(str(filename or '')).suffix or '.bin'}"
        src.write_bytes(base64.b64decode(str(data_url or "").split(",", 1)[-1]))
        clip = Path(d) / "clip.wav"
        r = subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-ss", str(max(0, float(start or 0))), "-t",
                            str(REC_SECONDS), "-i", str(src), "-vn", "-ac", "1", "-ar", "24000", str(clip)],
                           capture_output=True, text=True)
        if r.returncode or not clip.exists():
            raise ValueError(f"the recording could not be read: {r.stderr.strip()[-200:]}")
        with wave.open(str(clip)) as w:
            if w.getnframes() / w.getframerate() < 5:
                raise ValueError("there are less than 5 seconds of recording from that second on")
        text = (asr.transcribe(clip, lang).get("text") or "").strip()
        if not text:
            raise ValueError("no speech was heard in those seconds: choose another moment of the recording")
        shutil.copy(clip, out)
    out.with_suffix(".json").write_text(json.dumps({"label": Path(str(filename)).stem[:40], "text": text},
                                                   ensure_ascii=False))
    return n


def _rec(n):
    try:
        return json.loads((VOICES / "candidates" / f"{int(n)}.json").read_text())
    except (OSError, ValueError, TypeError):
        return {}


def ref_text(name):
    """What a voice's recording says: the sample sentence for a designed voice, its transcript for a real one."""
    return _rec(_vstate().get("chosen") if name == "chosen" else name).get("text") or SAMPLE


def choose(n):
    f = VOICES / "candidates" / f"{int(n)}.wav"
    if not f.exists():
        raise ValueError("that voice does not exist")
    shutil.copy(f, VOICES / "voice.wav")
    _vsave(chosen=int(n))


def available():
    return shutil.which("say") is not None   # the Mac's voices; Kokoro and Qwen3-TTS also need Apple silicon


def clean(text):
    """Markdown -> what is worth saying aloud."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)                 # code blocks
    text = re.sub(r"<think>.*?</think>", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)                  # images
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)               # links -> their text
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"^[ \t]*\|?[ \t:|-]*-{2,}[ \t:|-]*$", "", text, flags=re.M)   # table rules
    text = re.sub(r"^[ \t]*\|(.*)\|[ \t]*$", lambda m: ", ".join(c.strip() for c in m.group(1).split("|") if c.strip()) + ".",
                  text, flags=re.M)                                    # a table row -> "a, b, c."
    text = re.sub(r"[`*_#>~]+", "", text)
    text = re.sub("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]+", "", text)   # emoji: the Mac's voices read their names
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()[:MAX_CHARS]


def pieces(text):
    """Sentences grouped in pieces of up to ~260 characters; the first one short and the next ones a little longer each
    time, so the voice starts soon and each piece is made while the one before is being heard."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…:;])\s+|\n+", text) if s.strip()]
    sentences = [s if s[-1] in ".!?…:;,)»\"" else s + "." for s in sentences]   # a title or list item: a pause after it
    out, cur = [], ""
    for s in sentences:
        limit = min(260, 100 * 1.15 ** len(out))
        if cur and len(cur) + len(s) > limit:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def start(text, lang):
    """Begin speaking `text`; any earlier speech stops. Returns the job id."""
    stop_all()
    text = clean(text)
    if not text:
        raise ValueError("there is nothing to read aloud")
    job = {"id": uuid.uuid4().hex[:10], "dir": Path(tempfile.mkdtemp(prefix="omlx-tts-")), "ready": 0,
           "done": False, "error": None, "chars": [len(p) for p in pieces(text)], "secs": [], "took": []}
    engine, voice, language = _args(lang)
    job["proc"] = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "speak", str(job["dir"]),
                                    language, engine, voice],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    job["proc"].stdin.write(text)
    job["proc"].stdin.close()

    def follow():
        for line in job["proc"].stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if "n" in d:
                job["secs"].append(d["secs"])
                job["took"].append(d["took"])
                job["at"] = time.time()
                job["ready"] = d["n"] + 1
        job["proc"].wait()
        if job["proc"].returncode and not job["done"]:
            lines = [x for x in job["proc"].stderr.read().strip().splitlines() if x.strip()]
            job["error"] = lines[-1] if lines else "the voice failed"
        job["done"] = True
    threading.Thread(target=follow, daemon=True).start()
    with _lock:
        _jobs[job["id"]] = job
    return job["id"]


def state(job_id):
    job = _jobs.get(job_id)
    if not job:
        return None
    return {"id": job_id, "ready": job["ready"], "done": job["done"], "error": job["error"], "start": _gapless(job)}


def _gapless(job):
    """Whether the pieces ready so far are enough to read the rest without pauses, at the speed measured so far."""
    k = job["ready"]
    if job["done"] or k >= len(job["chars"]):
        return True
    if not k:
        return False
    secs = sum(job["secs"])
    per_char, rate = secs / sum(job["chars"][:k]), sum(job["took"]) / max(secs, 0.1)
    play = secs   # seconds of speech before each next piece is needed
    made = 1.0 - (time.time() - job["at"])   # seconds until it is made (with a margin; the next one is under way)
    for c in job["chars"][k:]:
        made += 1.15 * rate * per_char * c   # a margin: longer pieces take somewhat longer per character
        if made > play:
            return False
        play += per_char * c
    return True


def piece(job_id, n):
    job = _jobs.get(job_id)
    f = job and job["dir"] / f"{int(n):03d}.wav"
    return f.read_bytes() if f and f.exists() else None


def stop_all():
    with _lock:
        for job in _jobs.values():
            job["done"] = True
            if job["proc"].poll() is None:
                job["proc"].kill()
            shutil.rmtree(job["dir"], ignore_errors=True)
        _jobs.clear()


def _write(path, segs):
    import wave

    import numpy as np
    audio = np.concatenate([np.asarray(x.audio, dtype=np.float32).reshape(-1) for x in segs])
    tmp = Path(path).with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(segs[0].sample_rate)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    tmp.rename(path)
    return len(audio) / segs[0].sample_rate


def _design(out_dir, first, how_many, description):
    import mlx.core as mx
    from mlx_audio.tts.utils import load_model
    model = load_model(DESIGN_MODEL)
    for n in range(first, first + how_many):
        mx.random.seed(n)   # a different voice for each number, and the same one if made again
        _write(Path(out_dir) / f"{n}.wav", list(model.generate_voice_design(text=SAMPLE, instruct=description,
                                                                             language="spanish")))
        print(json.dumps({"made": n}), flush=True)


def _say(text, voice, path):
    import wave
    tmp = Path(path).with_suffix(".tmp")
    subprocess.run(["say", *(["-v", voice] if voice else []), "-o", str(tmp), "--file-format=WAVE",
                    "--data-format=LEI16@24000", "-f", "-"], input=text, text=True, check=True)
    with wave.open(str(tmp)) as w:
        secs = w.getnframes() / w.getframerate()
    tmp.rename(path)
    return secs


def _speak(out_dir, language, engine, voice):
    text = sys.stdin.read()
    if engine == "system":
        def make(t, path):
            return _say(t, voice, path)
    elif engine == "phonon":
        import ptts   # Phonon (Gradium): ~75 MB, on the CPU; about 15x faster than speech on a base M1
        model = ptts.TTS(PHONON_MODEL, lang="es", quant="q8", device="cpu")

        def make(t, path):
            tmp = Path(path).with_suffix(".tmp.wav")
            secs = model.save(str(tmp), t, voice=voice)
            tmp.rename(path)
            return secs
    elif engine == "kokoro":
        from mlx_audio.tts.utils import load_model
        model = load_model(KOKORO_MODEL)

        def make(t, path):
            return _write(path, list(model.generate(text=t, voice=voice, lang_code=language)))
    else:
        from mlx_audio.tts.utils import load_model
        voice = Path(voice)
        if not voice.exists():   # no voice chosen yet: make one and keep it, so every answer sounds the same
            cand = voice.parent / "candidates"
            _design(cand, 1, 1, DESCRIPTION) if not (cand / "1.wav").exists() else None
            shutil.copy(cand / "1.wav", voice)
            st = voice.parent / "state.json"   # keeps the engine and voices chosen
            st.write_text(json.dumps({**(json.loads(st.read_text()) if st.exists() else {}), "chosen": 1}))
        model = load_model(BASE_MODEL)

        def make(t, path):
            return _write(path, list(model.generate(text=t, ref_audio=str(voice), lang_code=language)))   # embedding only
    for i, piece_text in enumerate(pieces(text)):
        t0 = time.time()
        secs = make(piece_text, Path(out_dir) / f"{i:03d}.wav")
        print(json.dumps({"n": i, "secs": secs, "took": time.time() - t0}), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "design":
        _design(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.stdin.read().strip() or DESCRIPTION)
    else:
        _speak(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
