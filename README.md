<p align="center"><img src="assets/icon-256.png" width="128" alt=""></p>

# Agents Workbench

**A native macOS chat client for an [oMLX](https://github.com/jundot/omlx) server running on another Mac on your network.**

> Unofficial community project. It is not affiliated with or endorsed by the oMLX project.

[Español](README.es.md)

Run your models on a Mac mini / Mac Studio with oMLX and use them from your laptop as if they were local: chat, images, files, MCP tools, web search, model management, document translation and agents that write files for you.

## Features

- **Chat** with streaming, Markdown, code highlighting, visible thinking and per-message stats (tokens/s, time to first token, cache hits).
- **Thinking level** per model (off / auto / low / medium / high…), the same mapping as the oMLX web chat, plus an optional thinking token budget.
- **Images and files**: drag, paste or attach. Images go to vision models; PDF, DOCX, PPTX, TXT and MD are converted on the server; other text files are inlined.
- **Cloud models too** (optional): add an API key for Claude (Anthropic), ChatGPT (OpenAI), DeepSeek or Gemini and their models appear in the same picker, with thinking levels, images, files, skills and workspace tools. Claude is called through the official Anthropic SDK. Each provider bills you for what you use, and those conversations are sent to them. Web search, MCP and translation still run on oMLX.
- **Images with Image Playground** (Apple Intelligence): ask for "an image of a cat robbing a bank" in your own language. Image Playground opens with the description filled in, you pick the image and it is saved in your workspace and shown in the chat. Needs the Xcode command line tools (`xcode-select --install`) when you run `install.sh`.
- **Apple's models** (macOS 26+): Apple's `system` (on your Mac) and `pcc` (Private Cloud Compute) models appear in the picker, free and without a key. The app starts `fm serve` by itself when they are needed.
- **Ollama and LM Studio** (optional): write their address in the connection window, or press Test connection to find them on this Mac, and the models you have in them appear in the picker, with thinking, images, files, skills and workspace tools. They can be used without oMLX; web search, MCP and translation still run on oMLX. Ollama is asked for a 16K context (by default it gives much less and silently drops the rest); in LM Studio 0.4+, load the model with a context of 16384 or more. Ollama's own cloud models run on Ollama's servers.
- **Gemma 4 E2B on this Mac with [LiteRT-LM](https://github.com/google-ai-edge/LiteRT-LM)** (optional, macOS 27 and Apple silicon): a small model that runs on the Neural Engine, for short tasks: quick questions, sums, quotes, finding and reading workspace files, saving notes, earnings cards. Once installed it is first in the model list, starts by itself when you choose it and stops when the app closes. It has room for 32K tokens, but it is small: long or delicate work is for bigger models. The first time you choose it, macOS takes a few minutes to prepare it; after that, seconds. To install it (3 GB; it needs [uv](https://docs.astral.sh/uv/)), paste this in the Terminal and open the app again:
  ```bash
  uv venv --python 3.13 ~/litert-lm-ane/venv
  uv pip install --prerelease allow --python ~/litert-lm-ane/venv/bin/python litert-lm-nightly==0.21.0.dev20261217 ai-edge-litert-sdk-apple-coreai-nightly==2.6.0.dev20261217
  mkdir -p ~/litert-lm-ane/home
  echo '{"default": {"backend": "npu", "vision_backend": "gpu", "audio_backend": "cpu"}}' > ~/litert-lm-ane/home/config.json
  LITERT_LM_DIR=~/litert-lm-ane/home ~/litert-lm-ane/venv/bin/litert-lm import --from-huggingface-repo litert-community/gemma-4-E2B-it-litert-lm gemma-4-E2B-it_coreai_4k_32k.litertlm gemma4-e2b-32k
  ```
- **Side browser**: a real browser inside the window, to the right of the chat (button at the top right). Browse in it and ask the model about "this page"; when it searches the web, the pages it reads open there so you can follow along. The address bar also searches (DuckDuckGo).
- **Switch cloud providers on and off** from the model picker without deleting the key, so you know nothing is being spent.
- **Rename conversations**: pencil button or double click on a conversation (or on the title at the top).
- **Chat folders**: drag conversations into folders (and folders into folders, e.g. Work › Clients); fold them up, and fold up the sidebar's tool buttons too.
- **Tools**: the MCP servers configured in oMLX, and oMLX's built-in web search and page fetch.
- **Workspace files**: the model can create folders and Markdown files in a folder you choose. It cannot touch anything outside it, and deleted files go to the Trash. Great for building notes or a knowledge base for RAG.
- **Skills** (Claude-style): folders with a `SKILL.md` file. The model sees their names and descriptions, loads the one that matches the task and can create new ones when you ask it to.
- **Your own tools**: Python files in `~/Documents/oMLX Remote Chat/Tools` (each with `TOOLS` and `run(name, args, root)`) are offered to the models like the built-in tools. They stay yours, outside the app.
- **Several tasks at once**: every conversation runs independently, so you can keep a long research task going while you chat in another one (oMLX batches concurrent requests).
- **Research**: a switch for in-depth answers with sources. The model plans the parts of the question, searches each in several languages, keeps notes in files, cross-checks and writes a report with numbered sources in `research/`. With Coordinate on, helpers research the parts in parallel. Works in scheduled tasks too (e.g. "every Monday, what's new about X").
- **Coordinate**: the model you chat with plans and checks, and a helper model (picked next to the switch) does the work, several tasks in parallel. Apple's small `system` model can be the helper for market data: it only gets a `stock_quote` tool that returns one line per index or share, so its tiny context is enough.
- **Scheduled tasks**: e.g. "how are the world's stock markets doing?" every weekday at 9:00, each run in a new conversation, with an optional macOS notification and the answer saved in your workspace. Tasks run only while the app is open and never load an oMLX model by themselves: a task that could not run on time waits for you to run it or skip it.
- **Context compaction**: long conversations make room by themselves (older tool results shortened, then a summary of the older part that you can read and correct); type `/compact` to do it by hand.
- **Copy a whole conversation** as Markdown (with tool calls and results), select text with the mouse, and copy, edit or send again any of your questions.
- **Calculator, markets, company figures and charts**: every model has a `calculate` tool for exact sums. With Web on, it can get the latest price of an index or share, its history (5 days to its whole history) and a company's yearly or quarterly figures (revenue, profits, cash flow, EPS…) from Yahoo Finance through the yfinance library, or make an earnings card: an image with its latest quarter in 6 boxes, each up or down against a year before, like the ones on market streams. With Folder on, it draws bar and line charts as PNG for your slides and can open any file of your workspace (an HTML page it wrote, a chart, a PDF) in the side browser.
- **Videos and audio**: with Web on, search YouTube, download a video (YouTube and most sites) as MP4 or only its audio as MP3, or get its transcript with time marks to pull out the key points. With Folder on, transcribe voice memos, meetings or videos of your workspace on this Mac with Cohere Transcribe 2.0 (Apple silicon; the model, ~1.6 GB, is downloaded the first time).
- **Animations, subtitles and data cards**: the model writes an animated HTML page (boxes, arrows, text that appears) and the app records it as an MP4; it subtitles or translates the subtitles of a video of your workspace (burned in and as a track); and it turns figures it already has into a card image with exactly those numbers.
- **Decision models**: with a decision model on oMLX (such as Liquid's d1-2B), the model can ask yes/no, one-of-several or scale questions about hundreds of texts, images or PDF pages in seconds, e.g. which pages of an annual report hold the cash flow statement. They have their own section in the model picker.
- **Features**: a sidebar button lists everything above with the switches each one needs and an example to try.
- **Notebooks** (like NotebookLM): folders of books, documents, web pages and videos that the model searches and cites by source and page, with a summary of each source, an audio overview, and whole sources turned into audiobooks with chapters (Qwen3-TTS or Kokoro on the oMLX server).
- **Telegram bot**: talk to the app from your phone with all its tools, voice notes and attachments, and choose the model (Settings › Telegram; while the app is open).
- **Dictate**: a microphone button next to Send (or the right ⌥ key pressed twice) turns what you say into text on this Mac, with its sound muted meanwhile; Enter sends it (Cohere Transcribe 2.0; needs ffmpeg).
- **Listen to the answers**: a speaker button reads an answer aloud with a voice on this Mac: the Mac's own voices (instant), Phonon (Spanish of Spain, very fast), Kokoro (fast) or Qwen3-TTS (a voice of your own, slower).
- **Models that see the browser**: a local model with vision can look at the page in the side browser (charts, dashboards), not only read its text.
- **Nothing lost if the power goes**: a cut answer can be continued, a cut task waits in the pending bar, and a translation resumes from the last chunk it finished.
- **Model management**: load and unload models, see memory use, and search and download MLX models from Hugging Face onto the server.
- **Document translation**: translate a PDF or EPUB into any language and get a PDF and/or EPUB back, with images, table of contents and quality checks (detects stray Chinese/Japanese/Korean characters and missing text, and retries).
- **Start oMLX remotely** over SSH when the server Mac is on but oMLX is not running.
- **English and Spanish** interface; adding a language is a single JSON file.

## Requirements

- A Mac running oMLX, reachable on your network (for example `http://192.168.1.10:8000`), which is what everything works with. Without oMLX you can also use Ollama, LM Studio, Apple's models or a cloud provider.
- On the computer where you run this client: macOS 14 or newer (macOS 12 on Intel Macs).
- Optional, to start oMLX remotely: SSH access to the server (Remote Login enabled). SSH keys are recommended; password login needs `sshpass` (`brew install sshpass`).

## Install

Open the Terminal app, paste this line and press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/Z3NN-AI/agents-workbench/main/get.sh | bash
```

It needs nothing installed before and no administrator password. It puts the program, with its own Python, in `~/.agents-workbench` (about 1 GB, a few minutes) and **Agents Workbench.app** in `/Applications` (or `~/Applications` if it cannot write there). Open it, enter the address of oMLX and its API key (you'll find it in its admin panel), or of Ollama or LM Studio, press **Test connection** and **Save**.

The same line updates it. To remove it, delete that folder and the app; your conversations are kept apart (see [Where your data lives](#where-your-data-lives)). Dictation, videos and audiobooks also need ffmpeg (`brew install ffmpeg`).

### From the source code

With Python 3.10+ or [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/Z3NN-AI/agents-workbench.git
cd agents-workbench
./install.sh
```

The app uses that folder: if you move it, run `install.sh` again.

You can also run it without the app bundle: `.venv/bin/python remote_chat.py` (add `--browser` to use your web browser instead of a native window).

## Where your data lives

| What | Where |
|---|---|
| Connection settings (URL, API key, optional SSH password, file readable only by you) | `~/Library/Application Support/oMLX Remote Chat/config.json` |
| Conversations and preferences | `~/Library/Application Support/oMLX Remote Chat/state.json` |
| Workspace for the model's files (configurable) | `~/Documents/oMLX Remote Chat/Workspace` |
| Skills (configurable) | `~/Documents/oMLX Remote Chat/Skills` |
| Translations | `~/Downloads` |

With models on your oMLX server (or in Ollama or LM Studio on your own machines), your conversations stay on your computers. Data leaves them only when you use something that works outside:

- **Cloud models** (Claude, ChatGPT, DeepSeek, Gemini, Apple's Private Cloud Compute, Ollama's cloud models): the conversation is sent to that provider.
- **Web search, web pages, market data and videos**: the search, the address or the company name goes to the site that answers.
- **Telegram bot**: your messages and the answers go through Telegram.
- **MCP servers**: whatever each one you configure sends.

## Skills

A skill is a folder with a `SKILL.md` file:

```markdown
---
name: research-note
description: Research a topic on the web and save a structured Markdown note. Use it when the user asks to research or document something.
---

1. Search the web with several wordings…
2. …
```

Only the name and description are added to the system prompt. The model calls `load_skill` to read the instructions when a task matches, `read_skill_file` to read extra files in the folder (templates, examples), and `create_skill` when you ask it to save a way of working. Manage them from **Skills** in the sidebar, or edit the folders directly. An example skill is copied the first time.

## Adding a language

1. Copy `web/lang/en.json` to `web/lang/<code>.json` (for example `fr.json`).
2. Translate the values (keep the keys and the `{placeholders}`) and set `"_name"` to the language's own name.
3. Restart the app and choose it in **Settings → Language**. Missing keys fall back to English.

Pull requests with new languages are welcome.

## Security notes

- The local server listens only on `127.0.0.1` and requires a random token created at every launch, so other web pages cannot use it.
- The model's file tools are confined to the workspace folder; deletions go to the Trash.
- Cloud API keys are stored only in `config.json` (readable only by your user) and never sent to the interface.
- The side browser keeps the logins you make in it. The model can read the page you have open there and open new pages, so do not log in to sensitive sites (bank, email) in it.
- `stock_quote`, `stock_history`, `company_financials` and `earnings_card` send the index or company name to Yahoo Finance; `earnings_card` also asks Google's icon service for the company website's icon.
- `video_search`, `video_download` and `video_transcript` ask YouTube (or the video's site) with yt-dlp; only download what you may. Transcribing audio runs on this Mac; the first time it downloads the model from Hugging Face.
- **EmbeddingGemma 2 as a decision model**: pick it in the model list to sort photos by activity, main subject or expression with no training (write the options as short English descriptions).
- With the Photos helper, `decide` reads your photo library only when you ask it to classify photos (macOS asks for permission once). The photos go, reduced, to your own oMLX server. `photos_album` adds photos to an album only when you ask; nothing is deleted.
- Workspace files opened in the side browser are served by the local server under a random key for that folder (never the app's token); pages the model writes can run scripts there like any web page.
- Text from web pages and files is passed to the model as data; still, review what agents do with your files.

## Changes

See [CHANGELOG.md](CHANGELOG.md) and the [releases](https://github.com/Z3NN-AI/agents-workbench/releases). To update, paste the install line again (or `git pull && ./install.sh` if you installed it from the source code), then quit the app (⌘Q) and open it again.

## License

[GNU AGPL-3.0](LICENSE). It uses PyMuPDF (AGPL-3.0) for document translation. Third-party components are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
