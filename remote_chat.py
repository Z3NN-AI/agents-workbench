#!/usr/bin/env python3
"""Agents Workbench — desktop client for an oMLX server (https://github.com/jundot/omlx).

A small local server serves the UI (web/) and bridges it with oMLX:
  /api/...           -> forwarded to oMLX with the API key (streaming)
  /local/config      -> connection settings (GET / POST) and connection test
  /local/state       -> conversations and preferences
  /local/start       -> start oMLX on the server machine over SSH
  /local/files       -> workspace file tools for the model
  /local/skills      -> skills (list / save / delete / tools for the model)
  /local/chat        -> chat with a cloud provider (Claude, ChatGPT, DeepSeek, Gemini)
  /local/providers   -> cloud model lists and API key tests
  /local/browser     -> side browser (open / read pages)
  /local/images      -> images with Apple's Image Playground (Swift helper)
  /local/translate   -> document translation jobs
The UI opens in a native macOS window (pywebview). Every /api and /local request must carry
the per-launch token, so other web pages cannot talk to this local server.
"""
import json
import re
import mimetypes
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import httpx

import asr
import browser
import calc
import decisions
import audiobooks
import notebooks
import photos
import plugins
import cards
import datacard
import animation
import subtitles
import charts
import images
import providers
import quotes
import skills
import translator
import telegram
import tts
import videos
import workspace

APP_NAME = "Agents Workbench"
VERSION = "1.10.1"
HERE = Path(__file__).resolve().parent
WEB = HERE / "web"
DATA = Path.home() / "Library" / "Application Support" / "oMLX Remote Chat"   # the app's first name: existing data stays put
CONFIG = DATA / "config.json"
STATE = DATA / "state.json"
TOKEN = secrets.token_urlsafe(24)
PORT = 0
WS_KEYS = {}  # key -> workspace folder, for files shown in the side browser (/ws/<key>/<path>)

cfg = {}
omlx = None
_lock = threading.Lock()


# ---------- configuration ----------
def migrate_legacy():
    """Carry over data from the first private version ("oMLX Chat")."""
    old = DATA.parent / "oMLX Chat"
    if old.is_dir() and not DATA.exists():
        old.rename(DATA)
    if (DATA / "estado.json").exists() and not STATE.exists():
        (DATA / "estado.json").rename(STATE)
    legacy = HERE / "config.json"
    if legacy.exists() and not CONFIG.exists():
        c = json.loads(legacy.read_text())
        save_config({"url": c.get("url"), "api_key": c.get("api_key"), "ssh_host": c.get("ssh_host"),
                     "ssh_user": c.get("ssh_user"), "ssh_password": c.get("ssh_password"),
                     "default_model": c.get("modelo_por_defecto"),
                     "max_tool_rounds": c.get("max_rondas_herramientas", 50)})


def save_config(new):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: v for k, v in new.items() if v not in (None, "")}, indent=2))
    tmp.chmod(0o600)  # it contains the API key and, optionally, the SSH password
    tmp.replace(CONFIG)
    load_config()


def load_config():
    global cfg, omlx
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    if omlx:
        omlx.close()
    omlx = make_client(cfg.get("url"), cfg.get("api_key")) if cfg.get("url") else None
    providers.PROVIDERS["apple"]["base"] = (cfg.get("apple_url") or "http://127.0.0.1:1976").rstrip("/") + "/v1"
    providers.forget("apple")
    for p in providers.SERVERS:
        if cfg.get(f"{p}_url"):
            providers.PROVIDERS[p]["base"] = server_base(cfg[f"{p}_url"])
    providers.PROVIDERS["litert"]["installed"] = litert_here() and litert_model()


def server_base(url):
    return url.strip().rstrip("/").removesuffix("/v1")


FM_URL = "http://127.0.0.1:1976"
_fm_lock = threading.Lock()


def start_fm():
    """Apple's models answer only while `fm serve` runs (macOS has `fm`): start it when the app opens and again
    whenever Apple's model is needed and it is not running; stop it on quitting. Not when Settings point to
    another address. True if it is running."""
    fm = shutil.which("fm")
    if not fm or (cfg.get("apple_url") or FM_URL).rstrip("/") != FM_URL:
        return False
    with _fm_lock:
        try:
            httpx.get(f"{FM_URL}/health", timeout=1)
            return True   # already running (by the app or by hand)
        except httpx.HTTPError:
            pass
        proc = subprocess.Popen([fm, "serve", "--port", "1976"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import atexit
        atexit.register(proc.terminate)
        for _ in range(50):   # it is ready in ~0.2 s
            try:
                httpx.get(f"{FM_URL}/health", timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(0.1)
        providers.forget("apple")
        return proc.poll() is None


LITERT_DIR = Path.home() / "litert-lm-ane"
LITERT_URL = "http://127.0.0.1:9379"
_litert_lock = threading.Lock()
_litert = None   # the server, when the app started it


def litert_here():
    """LiteRT is installed on this Mac and Settings do not point to another address: nothing to set up."""
    return (LITERT_DIR / "venv/bin/litert-lm").exists() and server_base(cfg.get("litert_url") or LITERT_URL) == LITERT_URL


def litert_model():
    big = LITERT_DIR / "home/models" / providers.LITERT_BIG / "model.litertlm"
    return providers.LITERT_BIG if big.exists() else providers.LITERT_MODEL


def start_litert(warm=False):
    """Start LiteRT's server when its model is chosen or needed and it is not running. It holds ~2.3 GB, so it is
    closed with the app, however the app ends: the shell waits on a pipe that closes with it. warm: also load the
    model, so the first answer does not wait for it."""
    global _litert
    if not litert_here():
        return
    with _litert_lock:
        if not _litert_up():
            stop_litert()
            _litert = subprocess.Popen(
                ["/bin/sh", "-c", '"$0" serve --host 127.0.0.1 & p=$!; cat >/dev/null; kill $p', str(LITERT_DIR / "venv/bin/litert-lm")],
                env={**os.environ, "LITERT_LM_DIR": str(LITERT_DIR / "home")},
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(300):
                if _litert_up():
                    break
                time.sleep(0.1)
        elif not _litert:
            warm = False   # started by hand: it is the user's
    if warm:
        httpx.post(f"{LITERT_URL}/v1/chat/completions", timeout=900,   # the very first time macOS prepares it for minutes
                   json={"model": litert_model(), "messages": [{"role": "user", "content": "Say ok."}]})


def _litert_up():
    """The port is open. Not a request: it answers none while it loads the model or writes."""
    try:
        socket.create_connection(("127.0.0.1", 9379), timeout=1).close()
        return True
    except OSError:
        return False


def stop_litert():
    global _litert
    if _litert:
        _litert.stdin.close()
        _litert = None


def make_client(url, key):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return httpx.Client(base_url=url.rstrip("/"), headers=headers, timeout=httpx.Timeout(30.0, read=900.0))


def saved_keys():
    keys = {p: k for p, k in (cfg.get("providers") or {}).items() if k and p in providers.PROVIDERS}
    if shutil.which("fm") or cfg.get("apple_url"):  # Apple's models need no key, only `fm serve`
        keys["apple"] = "local"
    for p in providers.SERVERS:   # Ollama, LM Studio and LiteRT: only an address
        if cfg.get(f"{p}_url") or (p == "litert" and litert_here()):
            keys[p] = "local"
    return keys


def provider_keys():
    """Keys of the providers that are switched on (a key can be kept but switched off to avoid spending)."""
    off = set(cfg.get("providers_off") or [])
    return {p: k for p, k in saved_keys().items() if p not in off}


def public_config():
    keys, active = saved_keys(), provider_keys()
    return {
        "configured": bool(omlx or set(keys) - {"apple"} or cfg.get("apple_url")), "omlx": bool(omlx), "version": VERSION, "url": cfg.get("url", ""),
        "providers": {p: {"name": v["name"], "keys_url": v["keys_url"], "has_key": p in keys, "enabled": p in active,
                          "local": bool(v.get("local"))}
                      for p, v in providers.PROVIDERS.items() if not v.get("local") or p in keys},
        "apple_url": cfg.get("apple_url") or "http://127.0.0.1:1976",
        "servers": {p: {"name": providers.PROVIDERS[p]["name"], "url": cfg.get(f"{p}_url", "")} for p in providers.SERVERS},
        "litert": litert_here(), "browser": browser.available(), "browser_tools": browser.TOOLS, "look_tools": browser.LOOK_TOOLS,
        "has_api_key": bool(cfg.get("api_key")), "ssh_host": cfg.get("ssh_host", ""),
        "ssh_user": cfg.get("ssh_user", ""), "has_ssh_password": bool(cfg.get("ssh_password")),
        "default_model": cfg.get("default_model"), "max_rounds": cfg.get("max_tool_rounds", 50),
        "default_workspace": str(workspace.DEFAULT_ROOT), "default_skills": str(skills.DEFAULT_ROOT),
        "file_tools": workspace.TOOLS, "small_file_tools": workspace.SMALL_TOOLS, "pdf_look_tools": workspace.LOOK_TOOLS, "skill_tools": skills.TOOLS, "languages": languages(),
        "images": images.available(), "image_tools": images.TOOLS, "quote_tools": quotes.TOOLS,
        "history_tools": quotes.HISTORY_TOOLS, "plugin_tools": plugins.TOOLS, "calc_tools": calc.TOOLS,
        "chart_tools": charts.TOOLS, "show_tools": browser.SHOW_TOOLS, "card_tools": cards.TOOLS, "datacard_tools": datacard.TOOLS, "animation_tools": animation.TOOLS + subtitles.TOOLS, "notebook_tools": notebooks.TOOLS,
        "video_tools": videos.TOOLS, "decision_tools": (decisions.TOOLS + (decisions.PHOTO_TOOLS if photos.available() else [])) if omlx else [], "asr_tools": asr.TOOLS if asr.available() else [], "tts": tts.available(), "mic": asr.mic_available(),
        "telegram": {"has_token": bool(cfg.get("telegram_token")), "users": cfg.get("telegram_users") or [],
                     "groups": bool(cfg.get("telegram_groups"))},
    }


def show_file(root, args):
    """Open a workspace file in the side browser (show_file tool)."""
    rel = str(args.get("path") or "").strip()
    try:
        folder = Path(root or workspace.DEFAULT_ROOT).expanduser().resolve()
        f = workspace._safe(folder, rel)
        if not f.is_file():
            return f"Error: '{rel}' is not a file in the workspace."
        key = next((k for k, v in WS_KEYS.items() if v == folder), None) or secrets.token_urlsafe(16)
        WS_KEYS[key] = folder
        browser.open_url(f"http://127.0.0.1:{PORT}/ws/{key}/{quote(str(f.relative_to(folder)))}", wait=False)
    except Exception as e:  # shown to the model as the tool result
        return f"Error: {e}"
    return f"Opened {f.relative_to(folder)} in the side browser, next to the chat."


def languages():
    out = []
    for f in sorted((WEB / "lang").glob("*.json")):
        try:
            out.append({"code": f.stem, "name": json.loads(f.read_text()).get("_name", f.stem)})
        except ValueError:
            pass
    return out


def test_connection(url, key):
    try:
        with make_client(url, key) as c:
            r = c.get("/v1/models", timeout=8)
        if r.status_code == 200:
            return {"ok": True, "models": len(r.json().get("data", []))}
        return {"ok": False, "error": "auth" if r.status_code in (401, 403) else f"HTTP {r.status_code}"}
    except (httpx.HTTPError, ValueError) as e:
        return {"ok": False, "error": "unreachable", "detail": str(e)}


def cloud_models(refresh=False):
    """Models of every provider with a key, fetched in parallel. Errors are reported per provider."""
    keys, models, errors = provider_keys(), [], {}

    def fetch(p, k):
        try:
            if p == "apple":
                start_fm()   # not running (closed, crashed): start it again
            models.extend(providers.list_models(p, k, refresh))
        except Exception as e:
            errors[p] = providers._short(e)
    threads = [threading.Thread(target=fetch, args=item) for item in keys.items()]
    for th in threads:
        th.start()
    for th in threads:
        th.join(30)
    return {"models": models, "errors": errors}


# ---------- server start over SSH ----------
def healthy():
    try:
        return bool(omlx) and omlx.get("/health", timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


def start_omlx():
    if healthy():
        return {"ok": True, "code": "already"}
    if not cfg.get("ssh_host") or not cfg.get("ssh_user"):
        return {"ok": False, "code": "no_ssh"}
    cmd = ["ssh", "-n", "-T", "-o", "ConnectTimeout=15"]
    env = os.environ.copy()
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "/usr/bin:/bin")
    if cfg.get("ssh_password"):
        # Password auth via sshpass. Public-key auth is skipped: on some setups it hangs waiting for an agent.
        cmd = ["sshpass", "-e"] + cmd + ["-o", "PreferredAuthentications=password,keyboard-interactive",
                                         "-o", "PubkeyAuthentication=no"]
        env["SSHPASS"] = cfg["ssh_password"]
    else:
        cmd += ["-o", "BatchMode=yes"]
    cmd += [f"{cfg['ssh_user']}@{cfg['ssh_host']}", "open -a oMLX || ~/.omlx/bin/omlx start"]
    try:
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        return {"ok": False, "code": "no_sshpass"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": "ssh_failed", "detail": "timeout"}
    if r.returncode != 0:
        return {"ok": False, "code": "ssh_failed", "detail": (r.stderr or r.stdout).strip()[:300]}
    for _ in range(90):
        if healthy():
            return {"ok": True, "code": "started"}
        time.sleep(1)
    return {"ok": False, "code": "timeout"}


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_DELETE(self):
        self.route("DELETE")

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def json_body(self):
        return json.loads(self.body() or b"{}")

    def send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_audio(self, data, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def route(self, method):
        url = urlsplit(self.path)
        path, q = url.path, {k: v[0] for k, v in parse_qs(url.query).items()}
        # <img> tags cannot send headers, so /local/image takes the token in the URL
        token = q.get("t", "") if path == "/local/image" else self.headers.get("X-Token", "")
        if path.startswith(("/api/", "/local/")) and not secrets.compare_digest(token, TOKEN):
            return self.send_json({"error": {"message": "forbidden"}}, 403)
        if path.startswith("/api/"):
            return self.proxy(method, self.path[4:])
        if path == "/local/config":
            if method == "POST":
                new = self.json_body()
                merged = {**cfg, **{k: v for k, v in new.items() if v is not None}}
                for secret in ("api_key", "ssh_password", "telegram_token"):  # empty = keep the saved one; "-" = remove it
                    if new.get(secret) == "":
                        merged[secret] = cfg.get(secret)
                    elif new.get(secret) == "-":
                        merged[secret] = None
                keys = dict(cfg.get("providers") or {})
                for p, k in (new.get("providers") or {}).items():
                    if p in providers.PROVIDERS and k:
                        keys[p] = None if k == "-" else k.strip()
                        providers.forget(p)
                merged["providers"] = {p: k for p, k in keys.items() if k}
                with _lock:
                    save_config(merged)
                if "litert" in (new.get("providers_off") or []):
                    stop_litert()   # switched off in the model list: its memory is freed
                if "telegram_token" in new or "telegram_users" in new or "telegram_groups" in new:
                    telegram.configure(cfg.get("telegram_token"), cfg.get("telegram_users"), cfg.get("telegram_groups"))
            return self.send_json(public_config())
        if path == "/local/test" and method == "POST":
            req = self.json_body()
            return self.send_json(test_connection(req.get("url", ""), req.get("api_key") or cfg.get("api_key")))
        if path == "/local/state":
            if method == "POST":
                DATA.mkdir(parents=True, exist_ok=True)
                tmp = STATE.with_suffix(".tmp")
                tmp.write_bytes(self.body())
                tmp.replace(STATE)
                return self.send_json({"ok": True})
            return self.send_json(json.loads(STATE.read_text()) if STATE.exists() else {})
        if path == "/local/start" and method == "POST":
            return self.send_json(start_omlx())
        if path == "/local/images/run" and method == "POST":
            req = self.json_body()
            return self.send_json({"result": images.run(req.get("root"), req.get("args") or {})})
        if path == "/local/awake" and method == "POST":   # a chat starts or stops working
            keep_awake(bool(self.json_body().get("on")))
            return self.send_json({"ok": True})
        if path == "/local/notify" and method == "POST":  # a macOS notification (scheduled tasks)
            req = self.json_body()
            notify(req.get("title"), req.get("text"))
            return self.send_json({"ok": True})
        if path == "/local/jobs" and method == "GET":   # background decide jobs, for the progress bar
            return self.send_json({"jobs": decisions.public_jobs()})
        if path in ("/local/jobs/stop", "/local/jobs/resume", "/local/jobs/dismiss") and method == "POST":
            act = {"stop": decisions.stop, "resume": decisions.resume, "dismiss": decisions.dismiss}[path.rsplit("/", 1)[1]]
            return self.send_json({"ok": act(str(self.json_body().get("id") or ""))})
        if path == "/local/jobs/reveal" and method == "POST":   # show the table in the Finder
            job = next((j for j in decisions.public_jobs() if j["id"] == self.json_body().get("id")), None)
            if job and Path(job["csv"]).exists():
                subprocess.run(["open", "-R", job["csv"]])
            return self.send_json({"ok": bool(job)})
        if path == "/local/plugins/run" and method == "POST":   # the user's own tools (Tools folder)
            req = self.json_body()
            return self.send_json({"result": plugins.run(req.get("name"), req.get("args") or {}, req.get("root"))})
        if path == "/local/quotes/run" and method == "POST":
            req = self.json_body()
            return self.send_json({"result": quotes.run(req.get("name"), req.get("root"), req.get("args") or {})})
        if path == "/local/decisions/run" and method == "POST":
            req = self.json_body()
            return self.send_json({"result": decisions.run(omlx, req.get("root"), req.get("args") or {},
                                                           allow_load=not req.get("noLoad"), preferred=req.get("model"),
                                                           lang=req.get("lang") or "en", name=req.get("name") or "decide")})
        if path == "/local/videos/run" and method == "POST":
            req = self.json_body()
            return self.send_json({"result": videos.run(req.get("name"), req.get("root"), req.get("args") or {})})
        if path == "/local/cards/run" and method == "POST":
            req = self.json_body()
            if req.get("name") == "data_card":   # figures the model has, as a card image
                try:
                    result = datacard.run(req.get("root"), req.get("args") or {}, req.get("lang") or "en")
                except Exception as e:   # noqa: BLE001 - shown to the model
                    result = f"Error: the card could not be made ({e})."
                return self.send_json({"result": result})
            return self.send_json({"result": cards.run(req.get("root"), req.get("args") or {}, req.get("lang") or "en")})
        if path.startswith("/local/notebooks"):   # notebooks of sources (NotebookLM-style)
            req = self.json_body() if method == "POST" else q
            root, lang = req.get("root"), req.get("lang") or "en"
            notebooks.prefer(req.get("model"))
            try:
                if path == "/local/notebooks/run" and method == "POST":
                    return self.send_json({"result": notebooks.run(root, lang, req.get("name"), req.get("args") or {})})
                if path == "/local/notebooks/create" and method == "POST":
                    return self.send_json({"name": notebooks.create(root, lang, req.get("name"))})
                if path == "/local/notebooks/upload" and method == "POST":
                    return self.send_json({"name": notebooks.upload(root, lang, req.get("name"), req.get("filename"),
                                                                    req.get("data"))})
                if path == "/local/notebooks/index" and method == "POST":
                    notebooks.index(notebooks._notebook(root, lang, req.get("name")), lang, auto=bool(req.get("auto")))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/remove" and method == "POST":   # one source, to the Trash
                    notebooks.remove_source(root, lang, req.get("name"), req.get("source"))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/clear" and method == "POST":    # passages and vectors
                    notebooks.clear_index(root, lang, req.get("name"))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/unindex" and method == "POST":   # one source out of the index
                    notebooks.unindex_source(root, lang, req.get("name"), req.get("source"))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/reindex" and method == "POST":   # and back in
                    notebooks.reindex_source(root, lang, req.get("name"), req.get("source"))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/move" and method == "POST":   # one source to another notebook
                    return self.send_json({"name": notebooks.move_source(root, lang, req.get("name"), req.get("source"),
                                                                          req.get("to"))})
                if path == "/local/notebooks/discard" and method == "POST":   # a half-made audiobook
                    notebooks.discard_audiobook(root, lang, req.get("name"), req.get("source"))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/delaudio" and method == "POST":   # a finished audio, to the Trash
                    notebooks.delete_audio(root, lang, req.get("name"), req.get("file"))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/resume" and method == "POST":   # when the app opens
                    notebooks.resume_audiobooks(root, lang)
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/delete" and method == "POST":   # the whole notebook, to the Trash
                    notebooks.delete_notebook(root, lang, req.get("name"))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/voices":
                    return self.send_json({"voices": audiobooks.voices(lang)})
                if path == "/local/notebooks/voice" and method == "POST":
                    nb = notebooks._notebook(root, lang, req.get("name"))
                    return self.send_json({"voice": notebooks.voice(nb, str(req.get("voice") or ""))})
                if path == "/local/notebooks/book" and method == "POST":   # a whole source read aloud
                    notebooks.audiobook(root, lang, req.get("name"), req.get("source"), req.get("voice"),
                                        stop=bool(req.get("stop")))
                    return self.send_json({"ok": True})
                if path == "/local/notebooks/sample" and method == "POST":   # a voice, to try it
                    return self.send_audio(audiobooks.sample(str(req.get("voice") or ""), lang), "audio/wav")
                if path == "/local/notebooks/audio":   # an audio overview, for the player
                    f = notebooks._notebook(root, lang, req.get("name")) / Path(req.get("file") or "").name
                    if f.suffix not in (".m4a", ".wav") or not f.is_file():
                        return self.send_json({"error": {"message": "no such audio"}}, 404)
                    if req.get("copy"):   # the file to the clipboard, to paste it in Telegram, Mail, a folder…
                        return self.send_json({"ok": browser.copy_file(f)})
                    if req.get("open"):   # a long audiobook: in the Mac's player (QuickTime, Books…), with its chapters
                        subprocess.run(["open", str(f)])
                        return self.send_json({"ok": True})
                    return self.send_audio(f.read_bytes(), "audio/mp4" if f.suffix == ".m4a" else "audio/wav")
                return self.send_json({"notebooks": notebooks.listing(root, lang)})
            except (ValueError, RuntimeError, OSError) as e:
                return self.send_json({"error": {"message": str(e)}}, 400)
        if path == "/local/charts/run" and method == "POST":
            req = self.json_body()
            return self.send_json({"result": charts.run(req.get("root"), req.get("args") or {})})
        if path.startswith("/local/telegram"):   # the Telegram bot
            if path == "/local/telegram":
                return self.send_json(telegram.status())
            if path == "/local/telegram/inbox":
                return self.send_json({"messages": telegram.inbox()})
            if method == "POST":
                req = self.json_body()
                try:
                    if path == "/local/telegram/send":
                        root = Path(req.get("root") or workspace.DEFAULT_ROOT).expanduser().resolve()
                        photos = [p for p in req.get("photos") or []
                                  if Path(p).suffix.lower() in (".png", ".jpg", ".jpeg") and Path(p).is_file()]
                        docs = [d for d in (workspace._safe(root, r) for r in req.get("docs") or []) if d.is_file()]
                        telegram.send(req.get("chat"), req.get("text") or "", photos, docs)
                    elif path == "/local/telegram/notify":
                        telegram.notify(req.get("text") or "")
                except (RuntimeError, ValueError, OSError, httpx.HTTPError) as e:
                    return self.send_json({"error": {"message": str(e)}}, 500)
                return self.send_json({"ok": True})
        if path == "/local/mic":   # dictation: the text so far
            return self.send_json(asr.mic_state())
        if path.startswith("/local/mic/") and method == "POST":
            try:
                if path == "/local/mic/start":
                    asr.mic_start(self.json_body().get("lang"))
                elif path == "/local/mic/stop":
                    return self.send_json({"text": asr.mic_stop()})
                else:
                    asr.mic_cancel()
            except (RuntimeError, subprocess.TimeoutExpired) as e:
                return self.send_json({"error": {"message": str(e)}}, 500)
            return self.send_json({"ok": True})
        if path.startswith("/local/tts"):   # reading answers aloud
            parts = path.strip("/").split("/")   # local, tts, [stop | voices | id], [piece | n], [choose]
            if parts[2:3] == ["voices"]:   # the voice picker
                if len(parts) == 3 and method == "POST":
                    req = self.json_body()
                    tts.make_voices(req.get("description"), min(int(req.get("n") or 4), 8))
                if parts[3:] == ["record"] and method == "POST":   # a real voice from a recording
                    req = self.json_body()
                    try:
                        return self.send_json({"n": tts.add_recording(req.get("data"), req.get("filename"),
                                                                      req.get("start"), req.get("lang") or "es")})
                    except (ValueError, RuntimeError) as e:
                        return self.send_json({"error": {"message": str(e)}}, 400)
                if len(parts) == 5 and parts[4] == "delete" and method == "POST":   # to the Trash
                    req = self.json_body()
                    try:
                        used = notebooks.voice_user(req.get("root"), req.get("lang") or "en", f"qwen:{parts[3]}")
                        if used:
                            raise ValueError(f"the notebook '{used}' reads with this voice (or has an audiobook halfway "
                                             "with it): choose another voice there first")
                        tts.delete_voice(parts[3])
                    except ValueError as e:
                        return self.send_json({"error": {"message": str(e)}}, 400)
                if len(parts) == 5 and parts[4] == "choose" and method == "POST":
                    try:
                        tts.choose(parts[3])
                    except ValueError as e:
                        return self.send_json({"error": {"message": str(e)}}, 404)
                if len(parts) == 4 and parts[3].isdigit() and (data := tts.candidate(parts[3])):
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return None
                return self.send_json(tts.voices(q.get("lang")))
            if method == "POST" and parts[2:] == ["engine"]:
                req = self.json_body()
                try:
                    tts.set_engine(req.get("engine"), req.get("voice"))
                except ValueError as e:
                    return self.send_json({"error": {"message": str(e)}}, 400)
                return self.send_json({"ok": True})
            if parts[2:] == ["sample"]:
                try:
                    data = tts.sample(q.get("lang"))
                except (RuntimeError, subprocess.TimeoutExpired) as e:
                    return self.send_json({"error": {"message": str(e)}}, 500)
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return None
            if method == "POST" and len(parts) == 2:
                req = self.json_body()
                try:
                    return self.send_json({"id": tts.start(req.get("text") or "", req.get("lang") or "")})
                except ValueError as e:
                    return self.send_json({"error": {"message": str(e)}}, 400)
            if method == "POST" and parts[2:] == ["stop"]:
                tts.stop_all()
                return self.send_json({"ok": True})
            if len(parts) == 3 and (st := tts.state(parts[2])):
                return self.send_json(st)
            if len(parts) == 4 and parts[3].isdigit() and (data := tts.piece(parts[2], parts[3])):
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return None
            return self.send_json({"error": {"message": "not found"}}, 404)
        if path == "/local/calc/run" and method == "POST":
            return self.send_json({"result": calc.run(self.json_body().get("args") or {})})
        if path == "/local/image":  # show an image the model created (image files only)
            p = Path(q.get("path", ""))
            if not p.is_absolute() or p.suffix.lower() not in images.IMAGE_EXT | {".mp4"} or not p.is_file():
                return self.send_json({"error": {"message": "not found"}}, 404)
            data = p.read_bytes()
            rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if rng and p.suffix.lower() == ".mp4":   # a video asks for its bytes in pieces
                start = int(rng.group(1) or 0)
                end = min(int(rng.group(2) or len(data) - 1), len(data) - 1)
                self.send_response(206)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()
                self.wfile.write(data[start:end + 1])
                return None
            self.send_response(200)
            if p.suffix.lower() == ".mp4":
                self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return None
        if path == "/local/pdf/look" and method == "POST":   # a PDF page as a picture, for models that see
            req = self.json_body()
            try:
                text, image = workspace.pdf_page_image(req.get("root"), req.get("args") or {})
            except Exception as e:   # noqa: BLE001 - shown to the model
                text, image = f"Error: {e}", None
            return self.send_json({"result": text, "image": image})
        if path == "/local/fetch-pdf" and method == "POST":   # fetch_url met a PDF: read it here
            req = self.json_body()
            try:
                return self.send_json({"result": workspace.fetch_pdf(req.get("root"), str(req.get("url") or ""))})
            except Exception as e:   # noqa: BLE001 - shown to the model
                return self.send_json({"result": f"Error: the PDF could not be read ({e})."})
        if path == "/local/animation/run" and method == "POST":   # an HTML animation recorded as MP4, or subtitles
            req = self.json_body()
            try:
                tool = subtitles if req.get("name") == "subtitle_video" else animation
                text, sheet = tool.run(req.get("root"), req.get("args") or {})
            except Exception as e:   # noqa: BLE001 - shown to the model
                text, sheet = f"Error: the animation could not be recorded ({e}).", None
            return self.send_json({"result": text, "image": sheet})
        if path == "/local/copy-image" and method == "POST":   # an image (or a video) of the chat to the clipboard
            p = Path(str(self.json_body().get("path") or ""))
            ok = p.is_file() and (browser.copy_image(p) if p.suffix.lower() in browser.IMAGE_EXT
                                  else p.suffix.lower() in browser.MEDIA_EXT and browser.copy_file(p))
            return self.send_json({"ok": bool(ok)})
        if path == "/local/files" and method == "POST":
            req = self.json_body()
            return self.send_json({"result": workspace.run(req.get("root"), req.get("name"), req.get("args") or {}, req.get("small"))})
        if path.startswith("/local/skills"):
            return self.skills(method, path)
        if path == "/local/browser":
            browser.lang = q.get("lang") or browser.lang
            return self.send_json(browser.state())
        if path == "/local/browser/show" and method == "POST":
            return self.send_json(browser.show(bool(self.json_body().get("open"))))
        if path == "/local/browser/open" and method == "POST":  # the UI shows a page the model is reading
            try:
                browser.open_url(self.json_body().get("url", ""), wait=False)
            except Exception as e:
                return self.send_json({"error": {"message": str(e)}}, 400)
            return self.send_json(browser.state())
        if path == "/local/browser/tool" and method == "POST":
            req = self.json_body()
            if req.get("name") == "show_file":
                return self.send_json({"result": show_file(req.get("root"), req.get("args") or {})})
            if req.get("name") == "browser_look":
                try:
                    text, image = browser.look()
                except Exception as e:  # shown to the model as the tool result
                    text, image = f"Error: {e}", None
                return self.send_json({"result": text, "image": image})
            return self.send_json({"result": browser.run(req.get("name"), req.get("args") or {}, req.get("lang") or "en",
                                                         req.get("root"))})
        if path == "/local/litert/start" and method == "POST":   # its model was chosen
            try:
                start_litert(warm=True)
            except (OSError, httpx.HTTPError) as e:
                return self.send_json({"ok": False, "error": providers._short(e)})
            return self.send_json({"ok": True})
        if path == "/local/chat" and method == "POST":
            return self.cloud_chat()
        if path == "/local/providers/models":
            return self.send_json(cloud_models(refresh=q.get("refresh") == "1"))
        if path == "/local/providers/test" and method == "POST":
            req = self.json_body()
            if req.get("provider") in providers.SERVERS:
                return self.send_json(providers.test_server(req["provider"], server_base(req.get("url", ""))))
            key = req.get("api_key") or saved_keys().get(req.get("provider"))
            if req.get("provider") not in providers.PROVIDERS or not key:
                return self.send_json({"ok": False, "error": "no key"})
            return self.send_json(providers.test_key(req["provider"], key))
        if path == "/local/choose-folder" and method == "POST":
            return self.send_json({"path": choose_folder()})
        if path == "/local/open-folder" and method == "POST":
            folder = Path(self.json_body().get("path") or workspace.DEFAULT_ROOT).expanduser()
            folder.mkdir(parents=True, exist_ok=True)
            subprocess.run(["open", str(folder)])
            return self.send_json({"ok": True})
        if path.startswith("/local/translate"):
            return self.translate(method, path, q)
        if path.startswith(("/api/", "/local/")):
            return self.send_json({"error": {"message": "not found"}}, 404)
        if path.startswith("/ws/"):
            return self.workspace_file(path)
        self.static(path)

    def workspace_file(self, path):
        """A workspace file for the side browser. The key in the URL stands for the folder (pages shown there
        never get the app's token), and relative links between files of the folder work."""
        _, _, key, rel = (path.split("/", 3) + [""])[:4]
        root = WS_KEYS.get(key)
        try:
            f = workspace._safe(root, unquote(rel)) if root else None
        except ValueError:
            f = None
        if not f or not f.is_file():
            return self.send_json({"error": "not found"}, 404)
        data = f.read_bytes()
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def cloud_chat(self):
        body = self.json_body()
        provider = body.pop("provider", None)
        key = provider_keys().get(provider)
        if not key:
            off = provider in saved_keys()
            return self.send_json({"error": {"message": f"{provider} is switched off" if off else f"No API key for {provider}"}}, 400)
        if provider == "apple":
            start_fm()
        if provider == "litert":
            start_litert()
        started = False

        def write(data):
            nonlocal started
            if not started:  # headers only once the provider has accepted the request
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                started = True
            self.wfile.write(data)
            self.wfile.flush()
        try:
            providers.chat(provider, key, body, write)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the UI cancelled (stop button)
        except Exception as e:  # provider errors are shown to the user
            msg = providers._short(e)
            if provider in providers.SERVERS and isinstance(e, httpx.ConnectError):
                msg = f"{providers.PROVIDERS[provider]['name']} is not responding at {providers.PROVIDERS[provider]['base']}. Is it open?"
            try:
                if started:
                    write(providers._sse({"error": {"message": msg}}))
                else:
                    self.send_json({"error": {"message": msg}}, 502)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def skills(self, method, path):
        req = self.json_body() if method == "POST" else {}
        try:
            if path == "/local/skills/run":
                return self.send_json({"result": skills.run(req.get("root"), req.get("name"), req.get("args") or {})})
            if path == "/local/skills/save":
                folder = skills.save(req.get("root"), req["name"], req.get("description", ""), req.get("body", ""),
                                     req.get("original"))
                return self.send_json({"ok": True, "folder": folder})
            if path == "/local/skills/delete":
                skills.delete(req.get("root"), req["folder"])
                return self.send_json({"ok": True})
            root = parse_qs(urlsplit(self.path).query).get("root", [None])[0]
            return self.send_json({"skills": skills.list_skills(root)})
        except (OSError, ValueError, KeyError) as e:
            return self.send_json({"error": {"message": str(e)}}, 400)

    def translate(self, method, path, q):
        parts = path.strip("/").split("/")  # local, translate, [id | open | reveal], [cancel]
        if method == "POST" and len(parts) == 2:
            if not omlx:
                return self.send_json({"error": {"message": "not configured"}}, 503)
            job = translator.start(self.body(), q["name"], q.get("lang") or "English", q.get("fmt", "pdf"),
                                   q["model"], json.loads(q.get("extra") or "{}"), omlx)
            return self.send_json(job.info())
        if method == "POST" and len(parts) == 4 and parts[3] == "resume" and parts[2] in translator.JOBS:
            try:
                job = translator.resume(parts[2])
            except RuntimeError as e:
                return self.send_json({"error": {"message": str(e)}}, 503)
            return self.send_json(job.info() if job else {"error": {"message": "cannot resume"}}, 200 if job else 409)
        if method == "POST" and len(parts) == 4 and parts[3] == "cancel" and parts[2] in translator.JOBS:
            job = translator.JOBS[parts[2]]
            job.cancel = True
            job.phase = "cancelling"
            return self.send_json({"ok": True})
        if method == "POST" and len(parts) == 3 and parts[2] in ("open", "reveal"):
            if q.get("path") not in translator.outputs():  # only files produced by the translator
                return self.send_json({"error": {"message": "unknown file"}}, 403)
            subprocess.run(["open", "-R", q["path"]] if parts[2] == "reveal" else ["open", q["path"]])
            return self.send_json({"ok": True})
        jobs = sorted(translator.JOBS.values(), key=lambda j: -j.started)
        return self.send_json([j.info() for j in jobs])

    def static(self, path):
        f = (WEB / (path.lstrip("/") or "index.html")).resolve()
        if not f.is_relative_to(WEB) or not f.is_file():
            return self.send_json({"error": "not found"}, 404)
        data = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def proxy(self, method, path):
        if not omlx:
            return self.send_json({"error": {"message": "not configured"}}, 503)
        headers = {"Content-Type": self.headers.get("Content-Type", "application/json")}
        try:
            with omlx.stream(method, path, content=self.body(), headers=headers) as r:
                # HTTP/1.0 without Content-Length: the body ends when the connection closes (allows streaming).
                self.send_response(r.status_code)
                self.send_header("Content-Type", r.headers.get("content-type", "application/json"))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                for chunk in r.iter_raw():
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # the UI cancelled (stop button): leaving the block closes the connection to oMLX
        except httpx.HTTPError as e:
            try:
                self.send_json({"error": {"message": f"Cannot reach oMLX: {e}"}}, 502)
            except (BrokenPipeError, ConnectionResetError):
                pass


def choose_folder():
    """Native macOS folder picker (None if cancelled)."""
    try:
        import webview
        if webview.windows:
            kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
            res = webview.windows[0].create_file_dialog(kind)
            return res[0] if res else None
    except Exception:
        pass
    r = subprocess.run(["osascript", "-e", "POSIX path of (choose folder)"], capture_output=True, text=True)
    return r.stdout.strip() or None


def dock_identity():
    """Show the app name and icon in the Dock (otherwise macOS shows 'Python')."""
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle
        NSBundle.mainBundle().infoDictionary()["CFBundleName"] = APP_NAME
        icon = HERE / "assets" / "AppIcon.icns"
        if icon.exists():
            NSApplication.sharedApplication().setApplicationIconImage_(NSImage.alloc().initWithContentsOfFile_(str(icon)))
    except Exception:
        pass  # cosmetic only


def no_suspend(window):
    """macOS suspends a web page it cannot see (window covered, minimized or screen off), and the chat loop lives in the
    page: a search left running at night stopped until someone looked at the screen. Keep it running."""
    try:
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView

        def apply():
            prefs = BrowserView.instances[window.uid].webview.configuration().preferences()
            if prefs.respondsToSelector_("setInactiveSchedulingPolicy:"):   # macOS 14+
                prefs.setInactiveSchedulingPolicy_(2)                        # WKInactiveSchedulingPolicyNone
        AppHelper.callAfter(apply)
    except Exception:
        pass


def plain_titlebar(window):
    """The window's title bar in the app's own color (macOS paints it gray), with light text also in light mode."""
    try:
        import AppKit
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView

        def apply():
            win = BrowserView.instances[window.uid].window
            color = BrowserView.nscolor_from_hex(window.background_color)
            win.setAppearance_(AppKit.NSAppearance.appearanceNamed_(AppKit.NSAppearanceNameDarkAqua))
            win.setTitlebarAppearsTransparent_(True)
            win.setBackgroundColor_(color)
            win.contentView().superview().subviews().lastObject().setBackgroundColor_(color)   # pywebview paints it
        AppHelper.callAfter(apply)
    except Exception:
        pass


_awake = None   # macOS activity held while a chat works


def keep_awake(on):
    """While a chat works: no App Nap and no idle sleep of the Mac (the screen can still turn off)."""
    global _awake
    try:
        from Foundation import NSActivityUserInitiated, NSProcessInfo
        info = NSProcessInfo.processInfo()
        if on and _awake is None:
            _awake = info.beginActivityWithOptions_reason_(NSActivityUserInitiated, "A chat is working")
        elif not on and _awake is not None:
            info.endActivity_(_awake)
            _awake = None
    except Exception:
        pass


def notify(title, text):
    """A macOS notification (the texts go as arguments, never inside the script)."""
    subprocess.Popen(["osascript", "-e", "on run argv", "-e",
                      "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run",
                      str(title or APP_NAME)[:100], str(text or "")[:300]])


def main():
    migrate_legacy()
    load_config()
    decisions.setup(DATA, lambda: omlx, notify)   # background decide jobs (resumable)
    translator.setup(DATA, lambda: omlx)          # translations that were cut can resume
    tts.setup(DATA)                               # the chosen voice for reading answers aloud
    notebooks.setup(lambda: omlx)                 # notebooks read Word files and embed on the oMLX server
    audiobooks.setup(lambda: omlx)                # Qwen3-TTS and Kokoro voices run on the oMLX server
    telegram.configure(cfg.get("telegram_token"), cfg.get("telegram_users"), cfg.get("telegram_groups"))   # the bot
    threading.Thread(target=start_fm, daemon=True).start()   # Apple's model, e.g. the helper of a scheduled task
    global PORT
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    PORT = server.server_port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/?t={TOKEN}"
    if "--browser" in sys.argv:
        import webbrowser
        webbrowser.open(url)
        print(f"{APP_NAME} running at {url}  (Ctrl+C to quit)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            return
    import webview
    dock_identity()
    window = webview.create_window(APP_NAME, url, width=1280, height=860, min_size=(820, 560),
                                   background_color="#0f1115", text_select=True)   # text can be selected and copied
    window.events.closing += _quiet_mupdf
    window.events.closing += asr.mic_cancel   # closed while dictating: the Mac's sound comes back
    window.events.shown += lambda: no_suspend(window)
    window.events.shown += lambda: plain_titlebar(window)
    webview.start(private_mode=False)   # private mode wipes every cookie at each start: the side browser's logins too


def _quiet_mupdf():
    """MuPDF keeps repeated warnings to print them when it is torn down; on quitting that happens after Python
    has gone and the app crashes ("Python quit unexpectedly"). Print them now, while Python is alive."""
    if "pymupdf" in sys.modules:
        sys.modules["pymupdf"].mupdf.fz_flush_warnings()


if __name__ == "__main__":
    main()
