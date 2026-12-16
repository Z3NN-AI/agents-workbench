"""Audiobooks: a whole source of a notebook read aloud, in one audio file with chapters.

The voice is chosen per notebook. Qwen3-TTS (one of the app's designed voices, cloned) and Kokoro run on the oMLX
server, which is much faster than this Mac; the Mac's own voices run here. The work is kept on disk piece by piece:
if the app is closed or it is stopped, it goes on from where it was.
"""
import base64
import collections
import io
import json
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

import tts

PIECE = 400             # characters per request (sentences are never cut)
PAUSE = {"piece": 0.25, "passage": 0.6, "chapter": 1.5}   # seconds of silence between them
_client_fn = None
_jobs = {}              # "<notebook>/<source>" -> {state, done, total, error, voice, started}
_lock = threading.Lock()   # one book at a time: the server reads one voice after another anyway


def setup(client_fn):
    global _client_fn
    _client_fn = client_fn


# ---------- voices ----------
def _server_models(client):
    """{'qwen': id, 'kokoro': id} of the voice models on the oMLX server (the smaller Qwen3-TTS Base first: on an
    M4 the 0.6B reads about 2.2x faster than speech against 1.6x for the 1.7B, and clones a voice just as well)."""
    if not client:
        return {}
    try:
        models = [m for m in client.get("/v1/models/status", timeout=15).json().get("models", [])
                  if m.get("engine_type") == "audio_tts"]
    except Exception:
        return {}
    out = {}
    for m in sorted(models, key=lambda m: m.get("estimated_size") or 0):
        kind = f"{m.get('config_model_type') or ''} {m['id']}".lower()   # oMLX does not always know the type
        if ("qwen3_tts" in kind or "qwen3-tts" in kind) and "base" in kind:
            out.setdefault("qwen", m["id"])
        elif "kokoro" in kind:
            out.setdefault("kokoro", m["id"])
    return out


def voices(lang):
    """[{id, label}] of the voices a book can be read with."""
    lang = (lang or "")[:2]
    client = _client_fn() if _client_fn else None
    server = _server_models(client)
    out = []
    if "qwen" in server and tts.VOICES:
        if (tts.VOICES / "voice.wav").exists():
            out.append({"id": "qwen:chosen", "label": "qwen.chosen"})
        nums = sorted(int(f.stem) for f in (tts.VOICES / "candidates").glob("*.wav") if f.stem.isdigit())
        out += [{"id": f"qwen:{n}", "label": "qwen.n", "n": n, "rec": tts._rec(n).get("label")} for n in nums]
    if "kokoro" in server:
        out += [{"id": f"kokoro:{v}", "label": "kokoro", "name": v}
                for v in tts.KOKORO_VOICES.get(lang) or tts.KOKORO_VOICES["en"]]
    out += [{"id": f"system:{v}", "label": "system", "name": v} for v in tts._options("system", lang)[:6]]
    return out


def _speak(client, voice, text, lang):
    """One piece of text -> (sample rate, 16-bit mono frames)."""
    engine, name = voice.split(":", 1)
    if engine == "system":
        with tempfile.TemporaryDirectory() as d:
            tts._say(text, name, Path(d) / "a.wav")
            return _frames((Path(d) / "a.wav").read_bytes())
    model = _server_models(client).get(engine)
    if not model:
        raise RuntimeError(f"the voice model ({engine}) is not on the oMLX server")
    body = {"model": model, "input": text, "response_format": "wav"}
    if engine == "qwen":
        ref = tts.VOICES / ("voice.wav" if name == "chosen" else f"candidates/{name}.wav")
        if not ref.exists():
            raise RuntimeError("that voice no longer exists: choose another one")
        body.update(ref_audio=base64.b64encode(ref.read_bytes()).decode(), ref_text=tts.ref_text(name),
                    language=tts.LANGUAGES.get((lang or "")[:2], "auto"))
    else:
        body.update(voice=name, language=name[:1])
    for attempt in range(3):   # the server may be loading the model or busy
        r = client.post("/v1/audio/speech", json=body, timeout=600)
        if r.status_code == 200:
            return _frames(r.content)
        if attempt == 2 or r.status_code < 500:
            raise RuntimeError(f"the voice server answered {r.status_code}: {r.text[:200]}")
        time.sleep(5)


def _speak_piece(client, voice, text, lang, rate):
    """_speak, but a very short piece the voice can't say ("19." alone, a chapter number) doesn't stop the book."""
    try:
        return _speak(client, voice, text, lang)
    except RuntimeError as e:
        if "no audio" not in str(e) or len(text) > 30:
            raise
    if re.fullmatch(r"\d{1,3}\.?", text.strip()):   # Qwen says "Capítulo 19." but not always "19."
        try:
            return _speak(client, voice, f"{'Capítulo' if (lang or 'es')[:2] == 'es' else 'Chapter'} {text.strip(' .')}.", lang)
        except RuntimeError:
            pass
    rate = rate or 24000
    return rate, b"\0\0" * (rate // 2)   # half a second of silence instead


def _frames(data):
    with wave.open(io.BytesIO(data)) as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise RuntimeError("unexpected audio format from the voice")
        return w.getframerate(), w.readframes(w.getnframes())


def sample(voice, lang, text=""):
    """A few seconds in a voice, to try it (WAV bytes)."""
    text = text or (tts.SAMPLE if (lang or "es")[:2] == "es" else tts.SAMPLE_EN)
    rate, frames = _speak(_client_fn() if _client_fn else None, voice, text, lang)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(frames)
    return out.getvalue()


# ---------- the text of a book, in pieces ----------
def _pieces(text):
    """A text -> pieces of up to PIECE characters, cut between sentences (or, in a very long one, at a comma)."""
    out = []
    for para in (x.strip() for x in tts.clean(text).split("\n") if x.strip()):
        cur = ""
        for s in re.split(r"(?<=[.!?…:;])\s+", para):
            while len(s) > PIECE:
                cut = max(s.rfind(", ", 0, PIECE), s.rfind(" ", 0, PIECE)) + 1 or PIECE
                if cur:
                    out.append(cur)
                    cur = ""
                out.append(s[:cut].strip())
                s = s[cut:].strip()
            if cur and len(cur) + len(s) > PIECE:
                out.append(cur)
                cur = ""
            cur = f"{cur} {s}".strip()
        if cur:
            out.append(cur)
    return [x for x in out if re.search(r"\w{2}", x)]   # not bare symbols (e.g. an image's placeholder)


def _chapter(head, lang="es"):
    """The chapter title for a heading, or None. Novels number their chapters ("1", "XIV"), and some ebooks style
    loose sentences as headings ("pulso en la mano.", "—¿Debería?"): those are no chapter."""
    head = (head or "").strip()
    if re.fullmatch(r"\d{1,3}|[IVXLC]{1,7}", head):
        return f"{'Capítulo' if (lang or 'es')[:2] == 'es' else 'Chapter'} {head}"
    if not re.search(r"[^\W\d_]{3}", head) or head[0] in "—–-«\"'(" or head[0].islower() or head[-1] in ".…,;:":
        return None
    return head


def _book(nb, meta_entry, lang="es"):
    """[(text, pause before it, chapter title or None)]: a longer pause between passages, and a chapter where the
    heading changes."""
    with open(nb / ".index" / f"{meta_entry['key']}.jsonl") as f:
        passages = [json.loads(x) for x in f if x.strip()]
    out, seen = [], set()
    for p in passages:
        heads = re.findall(r"(?m)^#{1,6}\s+(.+?)\s*$", p["text"]) or [p.get("head") or ""]   # "## 8" may be inside
        heads[:0] = re.findall(r"\A\s*(\d{1,3}|[IVXLC]{1,7})\s*\n\s*\n", p["text"])   # a bare "4" opening a passage
        new = next((c for h in heads if (c := _chapter(h.strip(" *_"), lang))), None)
        new = new if new not in seen else None   # a heading carried over from an earlier passage
        seen.add(new)
        for i, text in enumerate(_pieces(p["text"])):
            first = PAUSE["chapter"] if new else PAUSE["passage"]
            out.append((text, first if i == 0 else PAUSE["piece"], new if new and i == 0 else None))
    return out


# ---------- the job ----------
def _paths(nb, key):
    return nb / ".index" / f"audiobook-{key}.json", nb / ".index" / f"audiobook-{key}.pcm"


def status(nb, name, key):
    """For the window: running, waiting, paused (with its progress) or None."""
    job = _jobs.get(f"{nb}/{name}")
    if job and job["state"] in ("running", "waiting"):
        return {k: job[k] for k in ("state", "done", "total", "voice", "error", "eta")}
    st, _ = _paths(nb, key)
    try:
        d = json.loads(st.read_text())
        return {"state": "paused", "done": d["done"], "total": d["total"], "voice": d["voice"],
                "error": (job or {}).get("error"), "eta": None}
    except (OSError, ValueError, KeyError):
        return {"state": "failed", "error": job["error"]} if job and job.get("error") else None


def start(nb, name, meta_entry, voice, lang):
    k = f"{nb}/{name}"
    if k in _jobs and _jobs[k]["state"] in ("running", "waiting"):
        return
    job = _jobs[k] = {"state": "waiting", "done": 0, "total": 0, "voice": voice, "error": None, "eta": None,
                      "stop": False}
    threading.Thread(target=_run, args=(nb, name, meta_entry, voice, lang, job), daemon=True).start()


def discard(nb, name, key):
    """The half-made audio of a book, gone (the book and any finished audiobook stay). A book being made stops
    first, and its thread removes the files when it does."""
    job = _jobs.get(f"{nb}/{name}")
    if job and job["state"] in ("running", "waiting"):
        job["stop"] = job["discard"] = True
        return
    for part in (nb / ".index").glob(f"audiobook-{key}.*"):
        part.unlink()


def stop(nb, name):
    job = _jobs.get(f"{nb}/{name}")
    if job:
        job["stop"] = True


def unfinished(nb, key):
    """The voice of a book that was being made when the app closed (or failed), to go on with it; None if it was
    stopped by the user, finished or never started."""
    try:
        st = json.loads(_paths(nb, key)[0].read_text())
    except (OSError, ValueError):
        return None
    return st.get("voice") if st.get("resume") else None


def _awake():
    """While a book is made (often all night): no App Nap and no idle sleep of the Mac. The screen can still turn
    off; closing the lid still puts it to sleep."""
    try:
        from Foundation import NSActivityUserInitiated, NSProcessInfo
        info = NSProcessInfo.processInfo()
        activity = info.beginActivityWithOptions_reason_(NSActivityUserInitiated, "Making an audiobook")
        return lambda: info.endActivity_(activity)
    except Exception:
        return lambda: None


def _patient(job, fn):
    """A piece that fails because the server cannot be reached or is busy (Wi-Fi, the Mac waking up, the server
    restarting) is tried again every 30 seconds for up to half an hour, instead of stopping the book."""
    since = time.time()
    while True:
        try:
            return fn()
        except Exception as e:   # noqa: BLE001
            msg = str(e)
            passing = not isinstance(e, RuntimeError) or "answered 5" in msg or "not on the oMLX server" in msg
            if not passing or job["stop"] or time.time() - since > 1800:
                raise
            job["error"] = f"waiting for the voice server: {msg[:150]}"
            time.sleep(30)
            job["error"] = None


def _run(nb, name, meta_entry, voice, lang, job):
    with _lock:
        if job["stop"]:
            job["state"] = "stopped"
            return
        job["state"] = "running"
        done = _awake()
        try:
            _work(nb, name, meta_entry, voice, lang, job)
            job["state"] = "done" if not job["stop"] else "stopped"
        except Exception as e:   # noqa: BLE001 - shown in the window; the work so far is kept
            job["state"], job["error"] = "failed", str(e)[:300]
        finally:
            done()


def _work(nb, name, meta_entry, voice, lang, job):
    client = _client_fn() if _client_fn else None
    pieces = _book(nb, meta_entry, lang)
    st_path, pcm_path = _paths(nb, meta_entry["key"])
    try:
        st = json.loads(st_path.read_text())
    except (OSError, ValueError):
        st = {}
    if st.get("voice") != voice or st.get("total") != len(pieces):   # another voice, or the source changed
        st = {"voice": voice, "total": len(pieces), "done": 0, "bytes": 0, "rate": None, "chapters": []}
    st["resume"] = True   # if the app closes, it goes on when it opens again (until the user stops it)
    with open(pcm_path, "ab") as pcm:
        pcm.truncate(st["bytes"])   # drop what was written after the last saved piece
    job.update(total=len(pieces), done=st["done"])
    recent = collections.deque([time.time()], maxlen=31)   # time left from the last 30 pieces: the speed now
    with open(pcm_path, "ab") as pcm:
        for i in range(st["done"], len(pieces)):
            if job["stop"]:
                if job.get("discard"):
                    st_path.unlink(missing_ok=True)
                    pcm_path.unlink(missing_ok=True)
                    return
                st["resume"] = False
                st_path.write_text(json.dumps(st, ensure_ascii=False))
                return
            text, pause, chapter = pieces[i]
            rate, frames = _patient(job, lambda: _speak_piece(client, voice, text, lang, st["rate"]))
            if st["rate"] and rate != st["rate"]:
                raise RuntimeError("the voice changed its sample rate halfway")
            st["rate"] = rate
            if chapter or i == 0:
                st["chapters"].append([st["bytes"] // 2 / rate * 1000 if i else 0, chapter or name])
            silence = b"\0\0" * int(rate * pause) if i else b""
            pcm.write(silence + frames)
            pcm.flush()
            st["bytes"] += len(silence) + len(frames)
            st["done"] = job["done"] = i + 1
            tmp = st_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(st, ensure_ascii=False))
            tmp.replace(st_path)
            recent.append(time.time())
            per = (recent[-1] - recent[0]) / (len(recent) - 1)
            job["eta"] = int(per * (len(pieces) - i - 1))
    out = nb / f"{Path(name).stem} (audiolibro).m4a"
    _encode(pcm_path, st, out, Path(name).stem)
    pcm_path.unlink(missing_ok=True)
    st_path.unlink(missing_ok=True)
    job["file"] = out.name


def _ffmpeg():
    return next((str(Path(d) / "ffmpeg") for d in ("/opt/homebrew/bin", "/usr/local/bin")
                 if (Path(d) / "ffmpeg").exists()), shutil.which("ffmpeg"))


def _encode(pcm_path, st, out, title):
    """The raw audio -> an .m4a with its chapters (Apple Books, QuickTime and most players show them)."""
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg is needed to make the audio file (brew install ffmpeg)")
    total = st["bytes"] // 2 / st["rate"] * 1000
    chapters = [c for c in st["chapters"] if c[0] < total]
    meta = [";FFMETADATA1", f"title={_esc(title)}"]
    for n, (at, ttl) in enumerate(chapters):
        end = chapters[n + 1][0] if n + 1 < len(chapters) else total
        meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(at)}", f"END={int(end)}", f"title={_esc(ttl)}"]
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "meta.txt").write_text("\n".join(meta) + "\n")
        tmp = out.with_suffix(".part.m4a")
        r = subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(st["rate"]), "-ac", "1",
                            "-i", str(pcm_path), "-i", str(Path(d) / "meta.txt"), "-map_metadata", "1",
                            "-map_chapters", "1", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(tmp)],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"ffmpeg: {r.stderr.strip()[-300:]}")
        tmp.replace(out)


def _esc(text):
    return re.sub(r"([=;#\\\n])", r"\\\1", str(text))[:200]


def to_file(text, voice, lang, out):
    """A short text (an audio overview) read with a voice, as an .m4a (or .wav without ffmpeg)."""
    client = _client_fn() if _client_fn else None
    rate, chunks = None, []
    for i, t in enumerate(_pieces(text)):
        r, frames = _speak(client, voice, t, lang)
        rate = rate or r
        chunks.append((b"\0\0" * int(rate * PAUSE["piece"]) if i else b"") + frames)
    if not chunks:
        raise RuntimeError("nothing to read")
    with tempfile.TemporaryDirectory() as d:
        pcm = Path(d) / "a.pcm"
        pcm.write_bytes(b"".join(chunks))
        if _ffmpeg():
            _encode(pcm, {"bytes": pcm.stat().st_size, "rate": rate, "chapters": []}, out, out.stem)
            return out
        wav = out.with_suffix(".wav")
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
            w.writeframes(pcm.read_bytes())
        return wav
