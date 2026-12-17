"""Videos with yt-dlp (YouTube and many other sites): search YouTube, download the video or only its audio into the workspace,
or get its transcript from the subtitles (the author's or the automatic ones) as a Markdown file.
"""
import re
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import asr
import workspace

SINCE = {"week": "EgQIAxAB", "month": "EgQIBBAB", "year": "EgQIBRAB"}   # YouTube's own filters (videos only)
TOOLS = [
    {"type": "function", "function": {
        "name": "video_search",
        "description": "Search YouTube: title, channel, length, views, approximate date and address of each video. Use "
                       "it, not web_search, to find videos, interviews, talks or tutorials, or which is the most viewed. It says nothing of what a video contains beyond its "
                       "title (which YouTube may translate into English): to know that, get its video_transcript.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "What to look for, as typed in YouTube."},
            "since": {"type": "string", "enum": list(SINCE), "description": "Only videos of the last week, month or "
                                                                           "year. Default: any date."},
            "count": {"type": "integer", "description": "Videos to return, 1-30. Default 10."}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "video_download",
        "description": "Download the video of a link into the workspace: the whole video as MP4 (up to 1080p) or only its "
                       "audio as MP3. Works with YouTube, X (Twitter), Instagram, TikTok, Facebook, Vimeo and most "
                       "sites. Give it the address of the post or page as it is: no direct link to the file is needed, "
                       "nor opening the page first. Only for videos the user may download.",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string", "description": "Address of the video."},
            "kind": {"type": "string", "enum": ["video", "audio"], "description": "Default video."},
            "folder": {"type": "string", "description": "Workspace folder to save it in, e.g. 'finance videos'. "
                                                       "Default: 'videos' or 'audio'."}},
            "required": ["url"]}}},
    {"type": "function", "function": {
        "name": "video_transcript",
        "description": "Get the transcript of a video: from the author's subtitles, or else by transcribing its "
                       "audio on this Mac (Cohere Transcribe), or else from the site's automatic subtitles, with "
                       "time marks. The full text is saved as Markdown in the workspace (transcripts/) and "
                       "returned; a long one is cut, and the file has it all.",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string", "description": "Address of the video."},
            "language": {"type": "string", "description": "Language code, e.g. 'es' or 'en'. Default: the "
                                                         "video's own language (the most accurate)."},
            "folder": {"type": "string", "description": "Workspace folder to save it in, e.g. 'finance videos'. "
                                                       "Default: 'transcripts'."}},
            "required": ["url"]}}},
]
MAX_CHARS = 15_000   # of the transcript returned to the model
FFMPEG_DIRS = ["/opt/homebrew/bin", "/usr/local/bin"]   # an app opened from the Finder has a short PATH


def _ffmpeg():
    found = shutil.which("ffmpeg") or next((f"{d}/ffmpeg" for d in FFMPEG_DIRS if Path(f"{d}/ffmpeg").exists()), None)
    return str(Path(found).parent) if found else None


def _root(root):
    folder = Path(root or workspace.DEFAULT_ROOT).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    return folder.resolve()


def _check(url):
    if urlparse(url).scheme not in ("http", "https"):
        raise ValueError("give the http or https address of the video")


def _folder(args):
    return str(args.get("folder") or "").strip().strip("/") or None


def run(name, root, args):
    import yt_dlp   # only when it is used
    url = str(args.get("url") or "").strip()
    try:
        if name == "video_search":
            return search(yt_dlp, str(args.get("query") or "").strip(), args.get("since"), int(args.get("count") or 10))
        if name != "transcribe_audio":
            _check(url)
        if name == "transcribe_audio":
            return transcribe_file(_root(root), str(args.get("path") or ""), str(args.get("language") or ""),
                                   _folder(args))
        if name == "video_download":
            return download(yt_dlp, _root(root), url, args.get("kind") == "audio", _folder(args))
        return transcript(yt_dlp, _root(root), url, str(args.get("language") or "").strip().lower(), _folder(args))
    except yt_dlp.utils.DownloadError as e:
        return f"Error: {re.sub(r'^ERROR: ', '', str(e))}"
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        return f"Error: {e}"


def search(yt_dlp, query, since=None, count=10):
    if not query:
        raise ValueError("say what to look for")
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "playlistend": max(1, min(count, 30)),
            "extractor_args": {"youtubetab": {"approximate_date": [""]}}}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(f"https://www.youtube.com/results?search_query={quote_plus(query)}"
                              f"&sp={SINCE.get(since, 'EgIQAQ%3D%3D')}", download=False)
    lines = []
    for n, v in enumerate(info.get("entries") or [], 1):
        when = v.get("timestamp") and date.fromtimestamp(v["timestamp"])   # YouTube only says "3 weeks ago", "2 years ago"
        age = (date.today() - when).days if when else 0
        when = "date unknown" if not when else f"about {when:%Y}" if age > 360 else f"about {when:%Y-%m}" if age > 27 else f"about {when}"
        views = f"{v['view_count']:,} views" if v.get("view_count") is not None else "views unknown"
        length = _duration(v["duration"]) if v.get("duration") else "live or length unknown"
        lines.append(f"{n}. {v.get('title')}\n   {v.get('channel') or '?'} · {length} · {views} · {when}\n   {v['url']}")
    return "\n".join(lines) or "No videos found: try other words" + (" or a longer period." if since else ".")


def download(yt_dlp, folder, url, audio, sub=None):
    ffmpeg = _ffmpeg()
    target = workspace._safe(folder, sub or ("audio" if audio else "videos"))
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
            "outtmpl": str(target / "%(title).80s [%(id)s].%(ext)s")}
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    if audio:
        opts["format"] = "ba[ext=m4a]/ba/b"
        if ffmpeg:
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
    elif ffmpeg:   # best video and audio up to 1080p, joined into an MP4
        opts["format"] = "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b"
        opts["merge_output_format"] = "mp4"
    else:          # without ffmpeg only files that already have both
        opts["format"] = "b[ext=mp4]/b"
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
    files = [Path(d["filepath"]) for d in info.get("requested_downloads") or [] if d.get("filepath")]
    out = next((f for f in files if f.exists()), None)
    if not out:
        return "Error: the download finished but the file was not found."
    size = out.stat().st_size / 1e6
    note = "" if ffmpeg or not audio else " (ffmpeg is not installed, so it was kept in its original format)"
    return (f"Downloaded \"{info.get('title')}\" ({_duration(info.get('duration'))}, {size:,.1f} MB) to "
            f"{out.relative_to(folder)}{note}. show_file can play it in the side browser.")


def transcript(yt_dlp, folder, url, language, sub=None):
    base = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True, "skip_download": True}
    with yt_dlp.YoutubeDL(base) as y:
        info = y.extract_info(url, download=False)
    manual, auto = info.get("subtitles") or {}, info.get("automatic_captions") or {}
    manual.pop("live_chat", None)
    own = next((k[:-5] for k in auto if k.endswith("-orig")), None) or info.get("language")
    wanted = [x for x in (language, own, "es", "en") if x]
    pick = next(((k, False) for lang in wanted for k in manual if k == lang or k.startswith(lang + "-")), None)
    if not pick and manual and not asr.available():
        pick = (next(iter(manual)), False)
    text = None
    if pick:
        kind = "subtitles by the author"
    elif asr.available():   # no subtitles by the author: transcribe the audio here (better than automatic ones)
        with tempfile.TemporaryDirectory() as tmp:
            opts = {**base, "skip_download": False, "format": "ba[ext=m4a]/ba/b", "outtmpl": str(Path(tmp) / "a.%(ext)s")}
            if _ffmpeg():
                opts["ffmpeg_location"] = _ffmpeg()
            with yt_dlp.YoutubeDL(opts) as y:   # a fresh request: the first one's links may not be valid for this
                y.extract_info(info.get("webpage_url") or url, download=True)
            audio = next(Path(tmp).glob("a.*"), None)
            if not audio:
                return "Error: the audio of the video could not be downloaded."
            result = asr.transcribe(audio, language or own)
        text = asr.with_marks(result, lambda s: _duration(s, clock=True))
        kind, lang = "transcribed from the audio with Cohere Transcribe 2.0", (language or own or "auto")
    else:
        found = next((k for x in wanted for k in (f"{x}-orig", x) if k in auto), None)
        pick = (found, True) if found else None
        kind = "automatic subtitles"
    if text is None:
        if not pick:
            return "Error: this video has no subtitles, and transcribing audio is not available on this Mac."
        lang, is_auto = pick
        with tempfile.TemporaryDirectory() as tmp:
            opts = {**base, "writesubtitles": not is_auto, "writeautomaticsub": is_auto, "subtitleslangs": [lang],
                    "subtitlesformat": "vtt", "outtmpl": str(Path(tmp) / "sub")}
            with yt_dlp.YoutubeDL(opts) as y:
                y.process_ie_result(info, download=True)
            vtt = next(Path(tmp).glob("*.vtt"), None)
            if not vtt:
                return "Error: the subtitles could not be downloaded."
            text = _vtt_text(vtt.read_text(errors="replace"))
    if not text.strip():
        return "Error: the transcript is empty."
    title = info.get("title") or "video"
    head = (f"# {title}\n\n- Channel: {info.get('channel') or info.get('uploader') or '?'}\n- Address: "
            f"{info.get('webpage_url') or url}\n- Published: {_date(info.get('upload_date'))}\n- Length: "
            f"{_duration(info.get('duration'))}\n- Transcript: {kind}, language {lang.replace('-orig', '')}\n\n")
    return _save(folder, title, info.get("id") or "video", head, text, sub)


def transcribe_file(folder, rel, language, sub=None):
    if not asr.available():
        return "Error: transcribing audio needs mlx-audio 0.6.10 or later on a Mac with Apple silicon."
    f = workspace._safe(folder, rel)
    if not f.is_file():
        return f"Error: '{rel}' is not a file in the workspace."
    if f.suffix.lower() not in asr.AUDIO_EXT:
        return f"Error: '{rel}' is not an audio or video file ({', '.join(sorted(asr.AUDIO_EXT))})."
    result = asr.transcribe(f, language)
    text = asr.with_marks(result, lambda s: _duration(s, clock=True))
    if not text.strip():
        return "Error: no speech was found in the file."
    head = (f"# {f.stem}\n\n- File: {f.relative_to(folder)}\n- Transcript: transcribed with Cohere Transcribe 2.0, "
            f"language {language or 'detected'}\n\n")
    return _save(folder, f.stem, "audio", head, text, sub)


def _save(folder, title, ident, head, text, sub=None):
    name = re.sub(r'[\\/:*?"<>|]+', "-", title)[:80].strip() or "transcript"
    out = workspace._safe(folder, f"{sub or 'transcripts'}/{name} [{ident}].md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(head + text + "\n")
    body = text if len(text) <= MAX_CHARS else (
        text[:MAX_CHARS] + f"\n\n[... cut here: the transcript has {len(text):,} characters. The whole text is in "
                           f"{out.relative_to(folder)} (read_file gives up to 100,000 characters).]")
    return f"Saved to {out.relative_to(folder)}.\n\n{head}{body}"


def _vtt_text(vtt):
    """WebVTT -> plain text with a [mm:ss] mark about every minute. Automatic captions repeat each line in the
    next cue (rolling captions): those repeats are dropped."""
    out, recent, last_mark, secs = [], [], -60, None
    for line in vtt.splitlines():
        if "-->" in line:   # a new cue starts: its time
            m = re.match(r"\s*(?:(\d+):)?(\d\d):(\d\d)\.\d+\s+-->", line)
            secs = (int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))) if m else secs
            continue
        if secs is None:    # header (WEBVTT, Kind, Language)
            continue
        line = re.sub(r"<[^>]+>", "", line).replace("&nbsp;", " ").replace("&amp;", "&").strip()
        if not line or line in recent or re.fullmatch(r"\d+", line):   # empty, repeated, or a cue number
            continue
        if secs - last_mark >= 60:
            out.append(f"\n[{_duration(secs, clock=True)}] ")
            last_mark = secs
        out.append(line + " ")
        recent = (recent + [line])[-3:]
    return re.sub(r"[ \t]+", " ", "".join(out)).strip()


def _duration(secs, clock=False):
    if secs is None:
        return "?"
    secs = int(secs)
    h, m, s = secs // 3600, secs % 3600 // 60, secs % 60
    if clock:
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
    return f"{h} h {m} min" if h else f"{m} min {s} s"


def _date(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}" if d and len(d) == 8 else "?"
