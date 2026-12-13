"""Notebooks, NotebookLM-style: folders of sources (books, documents, web pages, video transcripts) that the model
searches and cites.

A notebook is a folder in the workspace, cuadernos/<name>/ (notebooks/<name>/ in English); every supported file in
it is a source, also the ones dropped there from the Finder. Its index lives in <notebook>/.index/: per source, its
passages (with page or section) and one vector per passage (EmbeddingGemma on oMLX), and a short summary made by
the chat model that is loaded (never loaded for this).
Search mixes exact words (BM25: figures, names, codes) and meaning (vectors) with reciprocal rank fusion, so a
question also finds passages that say it with other words. Without an embedding model it uses words only.
An audio overview is a script written by the chat model from the summaries and read with the app's voice.
"""
import base64
import hashlib
import json
import math
import re
import shutil
import subprocess
import threading
import time
import unicodedata
from pathlib import Path

import numpy as np

import audiobooks
import workspace

FOLDERS = {"es": "cuadernos"}            # the notebooks' folder in the workspace, by language
BOOK_EXT = {".pdf", ".epub", ".mobi", ".fb2", ".xps"}   # read here with PyMuPDF, page by page
OFFICE_EXT = {".docx", ".pptx"}          # converted by MarkItDown on the oMLX server
TEXT_EXT = {".txt", ".md", ".markdown", ".csv"}
SUPPORTED = BOOK_EXT | OFFICE_EXT | TEXT_EXT
PASSAGE = 1000          # characters per passage (about 250 words)
EMBED_BATCH = 32
DOC_PREFIX, QUERY_PREFIX = "title: {title} | text: ", "task: search result | query: "   # EmbeddingGemma's prompts
AUDIO = "resumen-audio"  # audio overviews and their scripts (not sources)
SUMMARY_PART = 20000    # characters per piece when a source is summarised in parts
SUMMARY_PARTS = 12      # at most this many pieces (spread over the whole source)
_client_fn = None
_chosen = None          # the chat model chosen in the app: used when none is loaded (oMLX loads it, as in a chat)
_jobs = {}              # notebook folder -> {state, current, done, total, error}
_cache = {}             # source index file -> (mtime, passages, vectors, tokens)
_queue_lock = threading.Lock()   # one notebook indexed at a time (memory on the server)

TOOLS = [{"type": "function", "function": {
    "name": "notebook_search",
    "description": "Search the user's notebooks (folders of books, documents, web pages and video transcripts) and "
                   "get the most relevant passages, each with its source and page or section. Use it for questions "
                   "about the user's documents or books, and answer from the passages, citing them as [1], [2]… with "
                   "the source name. Search again with other words if the passages do not answer it.",
    "parameters": {"type": "object", "properties": {
        "notebook": {"type": "string", "description": "Notebook name (see notebook_list)."},
        "query": {"type": "string", "description": "What to look for, as a question or key words."},
        "count": {"type": "integer", "description": "Passages to return, 1-20. Default 8."}},
        "required": ["notebook", "query"]}}},
    {"type": "function", "function": {
        "name": "notebook_list",
        "description": "List the user's notebooks with their sources and a short summary of each source.",
        "parameters": {"type": "object", "properties": {
            "notebook": {"type": "string", "description": "Only this notebook. Default: all."}}}}},
    {"type": "function", "function": {
        "name": "notebook_add",
        "description": "Add a source to a notebook (it is created if it does not exist) and index it: a web page or a "
                       "video (YouTube and most sites, by its transcript) by URL, or a file of the workspace by path.",
        "parameters": {"type": "object", "properties": {
            "notebook": {"type": "string", "description": "Notebook name."},
            "url": {"type": "string", "description": "Web page or video address."},
            "path": {"type": "string", "description": "File in the workspace, e.g. 'libros/informe.pdf'."}},
            "required": ["notebook"]}}},
    {"type": "function", "function": {
        "name": "notebook_audio",
        "description": "Make an audio overview of a notebook: a spoken summary of its sources, read with the app's "
                       "voice and saved as an audio file in the notebook. It takes a few minutes.",
        "parameters": {"type": "object", "properties": {
            "notebook": {"type": "string", "description": "Notebook name."},
            "focus": {"type": "string", "description": "What to focus on. Default: the main ideas of all sources."},
            "minutes": {"type": "integer", "description": "Approximate length, 2-15 minutes. Default 5."}},
            "required": ["notebook"]}}}]
NAMES = {t["function"]["name"] for t in TOOLS}


def setup(client_fn):
    global _client_fn
    _client_fn = client_fn


def prefer(model):
    """The model the user is chatting with, sent with each request from the app."""
    global _chosen
    if model:
        _chosen = str(model)


# ---------- folders ----------
def _base(root, lang):
    """The language's folder, or the one already made in another language: changing the app's language must
    not hide the notebooks."""
    ws = Path(root or workspace.DEFAULT_ROOT).expanduser().resolve()
    name = FOLDERS.get((lang or "")[:2], "notebooks")
    if not (ws / name).is_dir():
        name = next((n for n in {*FOLDERS.values(), "notebooks"} if (ws / n).is_dir()), name)
    return workspace._safe(ws, name)


def _slug(name):
    name = re.sub(r"[\\/:*?\"<>|]+", "-", str(name or "")).strip(" .-")
    if not name:
        raise ValueError("give the notebook a name")
    return name[:80]


def _notebook(root, lang, name, create=False):
    base = _base(root, lang)
    wanted = _slug(name)
    found = next((p for p in base.iterdir() if p.is_dir() and p.name.lower() == wanted.lower()), None) \
        if base.is_dir() else None
    if found:
        return found
    if not create:
        have = ", ".join(sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))) \
            if base.is_dir() else ""
        raise ValueError(f"there is no notebook '{name}'" + (f"; these exist: {have}" if have else ""))
    (base / wanted).mkdir(parents=True, exist_ok=True)
    return base / wanted


def _sources(nb):
    return sorted(p for p in nb.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED
                  and not p.name.startswith((".", AUDIO)))


def _key(f):
    return hashlib.sha1(f.name.encode()).hexdigest()[:16]


def _meta(nb):
    try:
        return json.loads((nb / ".index" / "sources.json").read_text())
    except (OSError, ValueError):
        return {}


def _save_meta(nb, meta):
    (nb / ".index").mkdir(exist_ok=True)
    tmp = nb / ".index" / "sources.tmp"
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    tmp.replace(nb / ".index" / "sources.json")


def listing(root, lang):
    """For the window: every notebook with its sources and their state."""
    base = _base(root, lang)
    out = []
    for nb in sorted((p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")), key=lambda p: p.name.lower()) \
            if base.is_dir() else []:
        meta = _meta(nb)
        srcs = []
        for f in _sources(nb):
            m = meta.get(f.name) or {}
            fresh = m.get("mtime") == f.stat().st_mtime and m.get("size") == f.stat().st_size
            srcs.append({"name": f.name, "indexed": fresh and not m.get("error") and not m.get("skip"),
                         "skipped": bool(m.get("skip")), "passages": m.get("passages", 0),
                         "summary": m.get("summary", ""), "error": m.get("error"), "words": m.get("words") or False,
                         "book": audiobooks.status(nb, f.name, m["key"]) if m.get("key") else None})
        audio = sorted((p.name for p in nb.iterdir() if p.suffix in (".m4a", ".wav") and ".part." not in p.name),
                       reverse=True)   # audio overviews and audiobooks
        size = sum(f.stat().st_size for f in (nb / ".index").glob("*.*") if f.suffix in (".jsonl", ".npy")) \
            if (nb / ".index").is_dir() else 0
        out.append({"name": nb.name, "path": str(nb.relative_to(_base(root, lang).parent)), "sources": srcs,
                    "audio": audio, "job": _jobs.get(str(nb)), "voice": voice(nb), "paused": _paused(nb),
                    "passages": sum(s["passages"] for s in srcs if s["indexed"]), "size": size,
                    "vectors": any(s["indexed"] and not s["words"] for s in srcs)})
    return out


def _paused(nb):
    return (Path(nb) / ".index" / "paused").exists()


def _busy(nb):
    job = _jobs.get(str(nb))
    if job and job["state"] == "indexing":
        raise ValueError("wait until the notebook finishes indexing")


def remove_source(root, lang, name, source):
    """A source to the Trash, with its passages, vectors and any unfinished audiobook."""
    nb = _notebook(root, lang, name)
    _busy(nb)
    f = nb / Path(str(source or "")).name
    if not f.is_file():
        raise ValueError(f"there is no source '{source}'")
    meta = _meta(nb)
    key = (meta.pop(f.name, None) or {}).get("key") or _key(f)
    audiobooks.discard(nb, f.name, key)   # a half-made audiobook of it (a finished one stays)
    for ext in (".jsonl", ".npy"):
        (nb / ".index" / f"{key}{ext}").unlink(missing_ok=True)
    _save_meta(nb, meta)
    workspace._trash(f)


def _book_halfway(nb, key=None):
    """An audiobook not finished reads its text from the index: the index cannot go while it is there."""
    for st in (nb / ".index").glob(f"audiobook-{key or '*'}.json"):
        raise ValueError("an audiobook of this notebook is halfway: finish it or discard it first, because it "
                         "reads the book from the index")


def unindex_source(root, lang, name, source):
    """One source out of the index (its passages, vectors and summary): the file stays, and it is not indexed
    again until the user asks."""
    nb = _notebook(root, lang, name)
    _busy(nb)
    meta = _meta(nb)
    m = meta.get(Path(str(source or "")).name)
    if not m:
        raise ValueError(f"'{source}' is not in the index")
    _book_halfway(nb, m.get("key"))
    for ext in (".jsonl", ".npy"):
        (nb / ".index" / f"{m.get('key')}{ext}").unlink(missing_ok=True)
    meta[Path(source).name] = {"key": m.get("key"), "mtime": m.get("mtime"), "size": m.get("size"), "skip": True}
    _save_meta(nb, meta)


def reindex_source(root, lang, name, source):
    """A source taken out of the index goes back in."""
    nb = _notebook(root, lang, name)
    meta = _meta(nb)
    meta.pop(Path(str(source or "")).name, None)
    _save_meta(nb, meta)
    (nb / ".index" / "paused").unlink(missing_ok=True)
    index(nb, lang)


def move_source(root, lang, name, source, to):
    """A source to another notebook (made if it does not exist), with its index, its audiobook and any half-made one."""
    nb = _notebook(root, lang, name)
    _busy(nb)
    f = nb / Path(str(source or "")).name
    if not f.is_file():
        raise ValueError(f"there is no source '{source}'")
    dst = _notebook(root, lang, to, create=True)
    _busy(dst)
    if dst == nb:
        raise ValueError("it is already in that notebook")
    if (dst / f.name).exists():
        raise ValueError(f"the notebook '{dst.name}' already has a file called '{f.name}'")
    if (audiobooks.status(nb, f.name, "-") or {}).get("state") in ("running", "waiting"):
        raise ValueError("its audiobook is being made: stop it first")
    meta, meta2 = _meta(nb), _meta(dst)
    m = meta.pop(f.name, None)
    (dst / ".index").mkdir(exist_ok=True)
    shutil.move(str(f), str(dst / f.name))
    book = nb / f"{f.stem} (audiolibro).m4a"
    if book.exists() and not (dst / book.name).exists():
        shutil.move(str(book), str(dst / book.name))
    if m:
        for part in [*(nb / ".index").glob(f"{m.get('key')}.*"), *(nb / ".index").glob(f"audiobook-{m.get('key')}.*")]:
            shutil.move(str(part), str(dst / ".index" / part.name))
        meta2[f.name] = m
        _save_meta(dst, meta2)
    _save_meta(nb, meta)
    return dst.name


def discard_audiobook(root, lang, name, source):
    """Only the half-made audio of a source: never the source, never a finished audiobook."""
    nb = _notebook(root, lang, name)
    m = _meta(nb).get(Path(str(source or "")).name) or {}
    audiobooks.discard(nb, Path(str(source or "")).name, m.get("key"))


def delete_audio(root, lang, name, file):
    """A finished audio of the notebook (an audiobook or an audio overview, with its script) to the Trash."""
    nb = _notebook(root, lang, name)
    f = nb / Path(str(file or "")).name
    if f.suffix.lower() not in (".m4a", ".wav") or not f.is_file():
        raise ValueError(f"there is no audio '{file}'")
    workspace._trash(f)
    if f.with_suffix(".txt").is_file() and f.name.startswith(AUDIO):
        workspace._trash(f.with_suffix(".txt"))


def clear_index(root, lang, name):
    """Delete a notebook's passages, vectors and summaries (the sources stay); it is not indexed again by itself."""
    nb = _notebook(root, lang, name)
    _busy(nb)
    _book_halfway(nb)
    idx = nb / ".index"
    for f in idx.glob("*"):
        if f.is_file() and f.name != "voice.txt" and not f.name.startswith("audiobook-"):
            f.unlink()
    idx.mkdir(exist_ok=True)
    (idx / "paused").touch()


def delete_notebook(root, lang, name):
    """The whole notebook folder (sources, index, audio) to the Trash."""
    nb = _notebook(root, lang, name)
    _busy(nb)
    for f in nb.iterdir():
        if f.is_file():
            audiobooks.stop(nb, f.name)
    workspace._trash(nb)


def voice(nb, new=None):
    """The voice a notebook is read with (audio overviews and audiobooks); None = the app's voice."""
    f = nb / ".index" / "voice.txt"
    if new is not None:
        f.parent.mkdir(exist_ok=True)
        f.write_text(new)
    return (f.read_text().strip() if f.exists() else "") or None


def audiobook(root, lang, name, source, voice_id=None, stop=False):
    nb = _notebook(root, lang, name)
    m = _meta(nb).get(Path(str(source or "")).name)
    if not m or not m.get("passages"):
        raise ValueError("that source is not indexed yet")
    if stop:
        return audiobooks.stop(nb, source)
    voice_id = voice_id or voice(nb)
    if not voice_id:
        raise ValueError("choose a voice for the notebook first")
    audiobooks.start(nb, source, m, voice_id, lang)


def voice_user(root, lang, voice_id):
    """The notebook that reads with this voice or has a half-made audiobook in it, or None."""
    base = _base(root, lang)
    for nb in (p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []:
        if voice(nb) == voice_id:
            return nb.name
        for st in (nb / ".index").glob("audiobook-*.json"):
            try:
                if json.loads(st.read_text()).get("voice") == voice_id:
                    return nb.name
            except (OSError, ValueError):
                pass
    return None


def resume_audiobooks(root, lang):
    """When the app opens: the audiobooks that were being made when it closed go on (not the ones the user stopped)."""
    base = _base(root, lang)
    for nb in (p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []:
        for name, m in _meta(nb).items():
            v = m.get("key") and (nb / name).exists() and audiobooks.unfinished(nb, m["key"])
            if v:
                audiobooks.start(nb, name, m, v, lang)


def create(root, lang, name):
    return _notebook(root, lang, name, create=True).name


def upload(root, lang, name, filename, data_url):
    """A file chosen or dropped in the window: saved in the notebook, then indexed."""
    nb = _notebook(root, lang, name, create=True)
    fname = Path(str(filename or "")).name
    if Path(fname).suffix.lower() not in SUPPORTED:
        raise ValueError(f"'{fname}' is not a format notebooks can read ({', '.join(sorted(SUPPORTED))})")
    (nb / fname).write_bytes(base64.b64decode(str(data_url).split(",", 1)[-1]))
    index(nb, lang)
    return fname


# ---------- reading a source ----------
def _pages(client, f):
    """[(where, markdown)] of a source: one per page for books and PDFs, one for the rest."""
    ext = f.suffix.lower()
    if ext in BOOK_EXT:
        import pymupdf4llm
        pages = pymupdf4llm.to_markdown(str(f), page_chunks=True, show_progress=False, ignore_images=True)
        return [(f"p. {p.get('metadata', {}).get('page', i + 1)}", p.get("text", "")) for i, p in enumerate(pages)]
    if ext in OFFICE_EXT:
        if not client:
            raise RuntimeError("Word and PowerPoint files are read by MarkItDown on the oMLX server, which is not set up")
        kind = {".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}[ext]
        data = f"data:{kind};base64,{base64.b64encode(f.read_bytes()).decode()}"
        r = client.post("/v1/chat/completions", timeout=600, json={"model": "MarkItDown", "stream": False, "messages": [
            {"role": "user", "content": [{"type": "file", "file": {"filename": f.name, "file_data": data}}]}]})
        if r.status_code != 200:
            raise RuntimeError(f"MarkItDown answered {r.status_code}: {r.text[:200]}")
        text = r.json()["choices"][0]["message"].get("content") or ""
        return [("", re.sub(r"^#+ Attached file: .*\n", "", text.lstrip()))]   # MarkItDown's own header
    return [("", f.read_text(errors="replace"))]


def _passages(pages):
    """Pages -> passages of about PASSAGE characters, cut between paragraphs, each with its page and heading."""
    out, head = [], ""
    for where, text in pages:
        cur = ""
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if not para:
                continue
            h = re.match(r"#{1,6}\s+(.+)", para)
            if h:
                head = h.group(1).strip(" *_")[:120]
            while len(para) > PASSAGE * 1.5:   # a very long paragraph: cut at a sentence
                cut = para.rfind(". ", 0, PASSAGE) + 1 or PASSAGE
                cur = _flush(out, cur, para[:cut], where, head)
                para = para[cut:].strip()
            if cur and len(cur) + len(para) > PASSAGE:
                out.append({"where": where, "head": head, "text": cur})
                cur = ""
            cur = f"{cur}\n\n{para}".strip()
        if cur:
            out.append({"where": where, "head": head, "text": cur})
    body = lambda t: re.sub(r"\W", "", re.sub(r"^#{1,6}\s.*$", "", t, flags=re.M))   # without its headings
    return [p for p in out if len(body(p["text"])) > 20]


def _flush(out, cur, piece, where, head):
    out.append({"where": where, "head": head, "text": f"{cur}\n\n{piece}".strip()})
    return ""


# ---------- models on the oMLX server ----------
def _status(client):
    return client.get("/v1/models/status", timeout=15).json().get("models", [])


def _embedder(client):
    """An EmbeddingGemma model on the server (oMLX loads it when asked, it is small), or None."""
    if not client:
        return None
    try:
        models = [m for m in _status(client) if m.get("engine_type") == "embedding"
                  and str(m.get("config_model_type") or "").startswith("embedding_gemma")]
    except Exception:
        return None
    models.sort(key=lambda m: not m.get("loaded"))
    return models[0]["id"] if models else None


def _chat_model(client):
    """The chat model that is loaded; if none is (oMLX unloads idle ones), the one chosen in the app. Or None."""
    try:
        chat = [m for m in _status(client) if m.get("model_type") in ("llm", "vlm")   # as the app tells them
                and not str(m.get("config_model_type") or "").startswith(("d1_", "decision"))]
    except Exception:
        return None
    loaded = [m["id"] for m in chat if m.get("loaded")]
    if loaded:   # never a second one: two big models do not fit in memory
        return loaded[0]
    return _chosen if _chosen in {m["id"] for m in chat} else None


def _embed(client, model, texts):
    r = client.post("/v1/embeddings", json={"model": model, "input": texts}, timeout=600)
    if r.status_code != 200:
        raise RuntimeError(f"the embedding model answered {r.status_code}: {r.text[:200]}")
    v = np.array([d["embedding"] for d in r.json()["data"]], dtype=np.float32)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def _ask(client, model, system, text, max_tokens=1500):
    r = client.post("/v1/chat/completions", timeout=900, json={
        "model": model, "stream": False, "max_tokens": max_tokens, "temperature": 0.3,
        "chat_template_kwargs": {"enable_thinking": False},
        "tool_choice": "none",   # else oMLX adds its MCP tools (e.g. memory) and the model goes off to use them
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]})
    if r.status_code != 200:
        raise RuntimeError(f"oMLX answered {r.status_code}: {r.text[:200]}")
    out = r.json()["choices"][0]["message"].get("content") or ""
    return re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()


def _language(lang):
    return {"es": "Spanish", "en": "English", "fr": "French", "de": "German", "it": "Italian",
            "pt": "Portuguese"}.get((lang or "")[:2], "the language of the source")


def _summary(client, model, name, text, lang):
    parts = [text[i:i + SUMMARY_PART] for i in range(0, len(text), SUMMARY_PART)]
    if len(parts) > SUMMARY_PARTS:   # a long book: pieces spread over all of it
        step = len(parts) / SUMMARY_PARTS
        parts = [parts[int(i * step)] for i in range(SUMMARY_PARTS)]
    ask = (f"Summarise this source for someone deciding whether to read it, in {_language(lang)}: 3-5 sentences "
           "on what it is and its main ideas, then a line 'Temas:' (or 'Topics:') with 4-8 key topics. "
           "Only what the text says; no introduction.")
    if len(parts) == 1:
        return _ask(client, model, ask, f"Source: {name}\n\n{parts[0]}", 600)
    notes = [_ask(client, model, f"Write the key ideas, facts and figures of this part of a longer source, in "
                                 f"{_language(lang)}, in at most 8 short bullet points.", p, 600) for p in parts]
    return _ask(client, model, ask, f"Source: {name}\n\nNotes on its parts, in order:\n\n" + "\n\n".join(notes), 600)


# ---------- indexing ----------
def index(nb, lang="es", wait=False, auto=False):
    """Bring a notebook's index up to date in the background (new, changed and removed sources). `auto`: not asked
    by the user (a look at the folder, a search), so not if the user deleted the index."""
    nb = Path(nb)
    if auto and _paused(nb):
        return
    (nb / ".index" / "paused").unlink(missing_ok=True)
    job = _jobs.get(str(nb))
    if job and job["state"] == "indexing":
        job["again"] = True   # sources changed while it worked: look again at the end
        return
    job = _jobs[str(nb)] = {"state": "indexing", "current": "", "done": 0, "total": 0, "error": None}
    t = threading.Thread(target=_index_run, args=(nb, lang, job), daemon=True)
    t.start()
    if wait:
        t.join()


def _index_run(nb, lang, job):
    with _queue_lock:
        while True:
            job["again"] = False
            try:
                _index_once(nb, lang, job)
            except Exception as e:   # noqa: BLE001 - shown in the window
                job["error"] = str(e)
            if not job.get("again"):
                break
    job["state"], job["current"] = "ready", ""


def _index_once(nb, lang, job):
    client = _client_fn() if _client_fn else None
    meta, idx = _meta(nb), nb / ".index"
    idx.mkdir(exist_ok=True)
    srcs = _sources(nb)
    for gone in set(meta) - {f.name for f in srcs}:   # sources deleted from the folder
        for ext in (".jsonl", ".npy"):
            (idx / f"{meta[gone].get('key', '')}{ext}").unlink(missing_ok=True)
        del meta[gone]
    todo = [f for f in srcs if not (meta.get(f.name) or {}).get("skip") and (
            (meta.get(f.name) or {}).get("mtime") != f.stat().st_mtime
            or meta[f.name].get("size") != f.stat().st_size or meta[f.name].get("error")
            or (not meta[f.name].get("summary") and client))]   # not the ones taken out of the index
    job.update(total=len(todo), done=0)
    embedder = _embedder(client) if todo else None
    chat = _chat_model(client) if todo and client else None
    for f in todo:
        job["current"] = f.name
        old, key = meta.get(f.name) or {}, _key(f)
        st = f.stat()
        entry = {"key": key, "mtime": st.st_mtime, "size": st.st_size}
        try:
            same = old.get("mtime") == st.st_mtime and old.get("size") == st.st_size and not old.get("error")
            if same:   # only the summary was missing
                entry.update({k: old[k] for k in ("passages", "words", "chars") if k in old})
                text = "\n\n".join(p["text"] for p in _read_passages(idx / f"{key}.jsonl"))
            else:
                pages = _pages(client, f)
                text = "\n\n".join(t for _, t in pages)
                passages = _passages(pages)
                if not passages:
                    raise RuntimeError("no text found (a scanned PDF needs OCR first)")
                with open(idx / f"{key}.jsonl", "w") as out:
                    out.writelines(json.dumps(p, ensure_ascii=False) + "\n" for p in passages)
                (idx / f"{key}.npy").unlink(missing_ok=True)
                if embedder:
                    vecs = [_embed(client, embedder, [DOC_PREFIX.format(title=f.stem) + p["text"]
                                                      for p in passages[i:i + EMBED_BATCH]])
                            for i in range(0, len(passages), EMBED_BATCH)]
                    np.save(idx / f"{key}.npy", np.concatenate(vecs).astype(np.float16))
                entry.update(passages=len(passages), words=not embedder, chars=len(text))
            entry["summary"] = old.get("summary", "") if same else ""
        except Exception as e:   # noqa: BLE001 - kept with the source and shown
            entry["error"] = str(e)[:300]
        meta[f.name] = entry
        _save_meta(nb, meta)   # searchable now, and an audiobook can start: the summary comes after, minutes later
        if chat and not entry.get("error") and not entry["summary"]:
            try:
                entry["summary"] = _summary(client, chat, f.name, text, lang)
                _save_meta(nb, meta)
            except Exception:   # noqa: BLE001 - no summary this time; it is tried again on the next look
                pass
        job["done"] += 1


def _read_passages(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------- search ----------
def _norm(text):
    text = unicodedata.normalize("NFKD", text.lower())
    return re.findall(r"[a-z0-9]{2,}", "".join(c for c in text if not unicodedata.combining(c)))


def _load(nb):
    """Every passage of a notebook with its source, the vectors (or None) and the words of each passage."""
    meta, idx = _meta(nb), nb / ".index"
    passages, vectors, tokens, have_all = [], [], [], True
    for name, m in sorted(meta.items()):
        f = idx / f"{m.get('key')}.jsonl"
        if m.get("error") or not f.exists():
            continue
        v = idx / f"{m['key']}.npy"
        mt = (f.stat().st_mtime, v.stat().st_mtime if v.exists() else 0)
        if _cache.get(str(f), (None,))[0] != mt:
            ps = _read_passages(f)
            _cache[str(f)] = (mt, ps, np.load(v).astype(np.float32) if v.exists() else None, [_norm(p["text"]) for p in ps])
        _, ps, vs, tk = _cache[str(f)]
        passages += [{**p, "source": name} for p in ps]
        tokens += tk
        if vs is None or len(vs) != len(ps):
            have_all = False
        else:
            vectors.append(vs)
    return passages, (np.concatenate(vectors) if have_all and vectors else None), tokens


def _bm25(tokens, query, k1=1.4, b=0.75):
    q = set(_norm(query))
    if not q:
        return np.zeros(len(tokens))
    n, avg = len(tokens), sum(map(len, tokens)) / max(len(tokens), 1)
    df = {w: sum(1 for t in tokens if w in t) for w in q}
    scores = np.zeros(n)
    for i, t in enumerate(tokens):
        if not q.intersection(t):
            continue
        for w in q:
            tf = t.count(w)
            if tf:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                scores[i] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(t) / avg))
    return scores


def search(root, lang, name, query, count=8):
    nb = _notebook(root, lang, name)
    meta = _meta(nb)
    stale = [f for f in _sources(nb) if (meta.get(f.name) or {}).get("mtime") != f.stat().st_mtime]
    if stale and not _paused(nb):   # dropped in the folder from the Finder, or changed: index them now
        index(nb, lang, auto=True)
    note = (f"({len(stale)} new or changed sources are being indexed now and are not in these results yet: "
            f"{', '.join(f.name for f in stale[:5])}.)") if stale else ""
    passages, vectors, tokens = _load(nb)
    if not passages:
        job = _jobs.get(str(nb))
        if job and job["state"] == "indexing":
            return f"The notebook '{nb.name}' is still being indexed ({job['done']}/{job['total']}); try again in a while."
        if _paused(nb):
            return (f"The index of the notebook '{nb.name}' was deleted by the user: it cannot be searched until they "
                    f"index it again (Notebooks › Index).")
        return f"The notebook '{nb.name}' has no indexed sources yet."
    count = max(1, min(int(count or 8), 20))
    rank = {}
    lexical = _bm25(tokens, query)
    for r, i in enumerate([i for i in np.argsort(-lexical)[:50] if lexical[i] > 0]):
        rank[i] = rank.get(i, 0) + 1 / (60 + r)
    client = _client_fn() if _client_fn else None
    embedder = _embedder(client) if vectors is not None else None
    if embedder:
        sims = vectors @ _embed(client, embedder, [QUERY_PREFIX + query])[0]
        for r, i in enumerate(np.argsort(-sims)[:50]):
            rank[int(i)] = rank.get(int(i), 0) + 1 / (60 + r)
    best = sorted(rank, key=rank.get, reverse=True)[:count]
    if not best:
        return f"Nothing in '{nb.name}' matches '{query}'. Try other words."
    out = [f"Passages from the notebook '{nb.name}' for: {query}"
           + ("" if embedder else " (search by exact words only: no embedding model on the server)")]
    for n, i in enumerate(best, 1):
        p = passages[i]
        where = " · ".join(x for x in (p["source"], p.get("where"), p.get("head")) if x)
        out.append(f"[{n}] {where}\n{p['text']}")
    out.append("Answer from these passages and cite them as [1], [2]… with the source name (and page if there is one).")
    return "\n\n".join(out + ([note] if note else []))


# ---------- adding web pages and videos ----------
VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com", "dailymotion.com", "twitch.tv", "tiktok.com", "rtve.es")


def add(root, lang, name, url=None, path=None):
    nb = _notebook(root, lang, name, create=True)
    folder = Path(root or workspace.DEFAULT_ROOT).expanduser().resolve()
    if path:
        src = workspace._safe(folder, path)
        if not src.is_file():
            raise ValueError(f"'{path}' is not a file in the workspace")
        if src.suffix.lower() not in SUPPORTED:
            raise ValueError(f"'{src.name}' is not a format notebooks can read ({', '.join(sorted(SUPPORTED))})")
        shutil.copy2(src, nb / src.name)
        added = src.name
    elif url:
        url = url.strip()
        if any(h in url.lower() for h in VIDEO_HOSTS):
            import videos
            res = videos.run("video_transcript", str(folder), {"url": url, "folder": str(nb.relative_to(folder))})
            if res.startswith("Error"):
                raise RuntimeError(res)
            added = f"the transcript of {url}"
        else:
            client = _client_fn() if _client_fn else None
            if not client:
                raise RuntimeError("reading web pages needs the oMLX server")
            d = client.post("/v1/web/fetch", json={"url": url}, timeout=120).json()
            if not d.get("ok"):
                raise RuntimeError((d.get("error") or {}).get("message") or "the page could not be read")
            text = d.get("content") or ""
            title = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("# ")), "") or url
            fname = (re.sub(r"[^\w\s-]", "", title)[:70].strip() or "web") + ".md"
            (nb / fname).write_text(f"# {title}\n\n- Address: {url}\n- Read on: {time.strftime('%Y-%m-%d')}\n\n{text}")
            added = fname
    else:
        raise ValueError("give a url or a path")
    index(nb, lang)
    return f"Added {added} to the notebook '{nb.name}'. It is being indexed now: it can be searched in a moment."


# ---------- audio overview ----------
def audio(root, lang, name, focus="", minutes=5):
    import tts
    nb = _notebook(root, lang, name)
    client = _client_fn() if _client_fn else None
    model = _chat_model(client) if client else None
    if not model:
        raise RuntimeError("an audio overview is written by the chat model: choose one of oMLX in the app")
    meta = _meta(nb)
    summaries = [f"## {n}\n{m['summary']}" for n, m in sorted(meta.items()) if m.get("summary")]
    if not summaries:
        raise RuntimeError("the notebook has no summaries yet: wait until its sources are indexed")
    minutes = max(2, min(int(minutes or 5), 15))
    extra = search(root, lang, nb.name, focus, 12) if focus else ""
    script = _ask(client, model,
                  f"You write the script of a spoken overview of a notebook of documents, in {_language(lang)}, for one "
                  f"narrator, about {minutes * 140} words (≈{minutes} minutes read aloud). Natural spoken style: short "
                  "sentences, no lists, no headings, no symbols or emoji, numbers written as they are said. Start with "
                  "what the notebook is about, go through the main ideas connecting the sources, and end with the "
                  "key points to remember. Only what the material says.",
                  (f"Focus on: {focus}\n\n" if focus else "") + "Summaries of the sources:\n\n" + "\n\n".join(summaries)
                  + (f"\n\nRelevant passages:\n\n{extra}" if extra else ""), max_tokens=minutes * 400)
    stamp = time.strftime("%Y-%m-%d %H%M")
    if voice(nb):   # the notebook's own voice (Qwen3-TTS or Kokoro run on the server)
        out = audiobooks.to_file(script, voice(nb), lang, nb / f"{AUDIO} {stamp}.m4a")
    else:
        out = tts.to_file(script, lang, nb / f"{AUDIO} {stamp}.wav")
    m4a = out.with_suffix(".m4a")
    ffmpeg = next((str(Path(d) / "ffmpeg") for d in ("/opt/homebrew/bin", "/usr/local/bin") if (Path(d) / "ffmpeg").exists()),
                  shutil.which("ffmpeg"))
    if out.suffix == ".wav" and ffmpeg and subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-i", str(out), "-c:a", "aac", "-b:a", "64k",
                                  str(m4a)]).returncode == 0:
        out.unlink()
        out = m4a
    (nb / f"{out.stem}.txt").write_text(script)
    rel = out.relative_to(Path(root or workspace.DEFAULT_ROOT).expanduser().resolve())
    return f"Audio overview ready (workspace file: {rel}). The script is next to it, as a .txt file."


# ---------- tools ----------
def run(root, lang, name, args):
    try:
        if name == "notebook_search":
            return search(root, lang, args.get("notebook"), str(args.get("query") or ""), args.get("count") or 8)
        if name == "notebook_add":
            return add(root, lang, args.get("notebook"), args.get("url"), args.get("path"))
        if name == "notebook_audio":
            return audio(root, lang, args.get("notebook"), str(args.get("focus") or ""), args.get("minutes") or 5)
        books = listing(root, lang)
        if args.get("notebook"):
            books = [b for b in books if b["name"].lower() == _slug(args["notebook"]).lower()] or \
                [{"name": args["notebook"], "sources": [], "missing": True}]
        if not books:
            return "There are no notebooks yet. Create one with notebook_add, or in the app (Notebooks)."
        lines = []
        for b in books:
            if b.get("missing"):
                lines.append(f"There is no notebook '{b['name']}'.")
                continue
            lines.append(f"# {b['name']} ({len(b['sources'])} sources)")
            for s in b["sources"]:
                state = "error: " + s["error"] if s["error"] else "" if s["indexed"] else "not indexed yet"
                lines.append(f"- {s['name']}" + (f" ({state})" if state else "") + (f"\n  {s['summary']}" if s["summary"] else ""))
        return "\n".join(lines)
    except (ValueError, RuntimeError, OSError) as e:
        return f"Error: {e}"
