# Changelog

All notable changes to this project are listed here. Versions follow [semantic versioning](https://semver.org/).

## [Unreleased]

## [1.10.2] - 2026-12-18

### Fixed
- **LiteRT** answered that it could not download videos: it did not have the tools. With room for 32K tokens it now always has the video ones (download, search, transcripts) with Web on, and the rest (charts, cards, transcriptions, notebooks, images, animations…) when the message names them, like the other small models. It also knows what to answer when asked what it can do.

## [1.10.1] - 2026-12-18

### Changed
- **LiteRT**: Gemma 4 E2B now has room for 32K tokens instead of 4K. It reads whole files, keeps long conversations (the older part is summarized, not dropped) and uses about 1.3 GB of memory. The README installs this version; if you had the 4K one, run its last command and open the app again. The first time, macOS takes a few minutes to prepare it.

## [1.10.0] - 2026-12-18

### Added
- **LiteRT (Gemma 4 E2B)**: a small local model for short tasks, on macOS 27 and Apple silicon. The README says how to install it. If it is installed on this Mac (`~/litert-lm-ane`) there is nothing to set up: it is first in the model list, starts by itself when chosen and closes with the app. It works in the chat or as the helper of a coordinator. It has 4096 tokens in all, so it gets a short prompt and a few small tools: search the workspace files by name and content (`find_files`), read them a part at a time, save new ones (it cannot overwrite any) and open them; with Web on, web search and market quotes; and earnings cards and charts when the question names them. The app says when it is loading and when a message does not fit.

## [1.9.1] - 2026-12-17

### Fixed
- Asked to download the video of a link, small models answered that they had no tool for it, however much you insisted: since 1.6 the tool was in a group they had to load first, and they did not think of it. Downloading videos and getting their transcripts are now always there with Web on, and the tool says it works with posts of X, Instagram, TikTok and others.
- The same happened with charts, cards, transcriptions, images, animations and subtitles, notebooks and classifying: now their tools come with a message that mentions them, in Spanish or English.

## [1.9.0] - 2026-12-17

### Added
- **Install with one line** pasted in the Terminal: it needs nothing installed before (it brings its own Python), and the same line updates the app.
- **Ollama and LM Studio** (Connection window): their models appear in the picker next to the oMLX ones, with thinking, images and tools, and the app can be used with them alone. With Ollama the app asks for a 16K context, because by default it gives much less and silently drops whatever does not fit. If a conversation does not fit in a model loaded by LM Studio, the app says what to change.
- `video_search` (always there with Web on): searches YouTube and gives the title, channel, length, views, approximate date and address of each video, of any date or only of the last week, month or year. The model can then get their transcripts, download them or add them to a notebook.
- Private browsing in the side browser (the glasses button): a separate page with no cookies, logins or history of the normal one, thrown away when you leave it or close the panel. A line under the toolbar says so. Meanwhile the model cannot read, see or change what is in the side browser.

### Fixed
- The installer could choose a Python with which some dependencies do not install, and on a Mac without the command line tools it opened a window asking for them. On Macs with Apple silicon it needs macOS 14, not 12: it says so before starting.
- The side browser forgot its cookies and logins every time the app was opened (the window ran in private mode, which wipes them): cookie notices already accepted came back.

## [1.8.0] - 2026-12-16

### Added
- **Phonon voices** (Settings › Voice) for listening to the answers: 13 voices in Spanish of Spain from a tiny model (~75 MB) that runs on the CPU of this Mac, about 15 times faster than speech on a base M1. Accept its terms once at [gradium/phonon-40m-es](https://huggingface.co/gradium/phonon-40m-es).
- **A voice from a recording** (Settings › Voice, Qwen3-TTS): 15 seconds of an audio or video file, from the second you choose, are cut and transcribed on this Mac and kept as a new voice, which notebooks can read with too. The oMLX server gets its transcript with it, so it copies the accent and tone of a real voice far better than a description (designed voices came out with a dubbed, exaggerated Latin American accent even when asked for Castilian Spanish). Use your own voice or that of someone who gave you permission.
- Typing `/` in the message box opens a list: `/compact` and your indexed notebooks, to ask one without opening its window. It filters as you type; arrows and Enter, or a click, choose.
- The conversations column can be hidden and shown with a button at the left of the top bar, like the side browser; the app remembers it.

### Changed
- A closed folder stays closed when a chat or a folder is dropped on it; its number goes up.
- The context meter goes down as soon as a conversation is compacted, not with the next answer.
- The window's title bar has the same color as the rest of the app (macOS painted it gray).
- Dictation mutes the Mac's sound while it listens, so a video or a podcast that is playing no longer gets into the text; the sound comes back as soon as it stops. Enter finishes the dictation and sends it, and pressing the right ⌥ key twice does the same as the microphone button. It no longer adds a made-up "Thank you." when it is stopped in silence.
- Audiobooks use the smaller Qwen3-TTS Base on the oMLX server when it has both: on an M4 the 0.6B reads about 2.2 times faster than speech against 1.6 for the 1.7B (a 10-hour book in about 4.5 hours instead of 6), and a cloned voice sounds just as good.

## [1.7.0] - 2026-12-13

### Changed
- **Notebooks, clearer**: the notebooks are folded, each showing what it holds, and the window explains once, at the top, that each notebook is separate and has three parts: "Books and documents" (each notebook is separate, nothing mixes with another one), "Ask the model" (what the index is, and that deleting it does not touch the books) and "Make an audiobook". Every delete says what goes and what is not touched, and the bin on each book's line, which sent the book to the Trash, is gone: a book's actions are inside it when you unfold it.
- "Make audiobook" no longer has a book chosen by itself (an audiobook already made was started again by mistake), and asks before making again one you already have.

### Added
- One book out of the index (its passages and vectors), keeping the file; it is not indexed again until "Index again". The whole notebook's index, or one book's, cannot be deleted while an audiobook of it is halfway, because it reads the book from the index.
- Move a book to another notebook (made if it does not exist), with its index and its audiobooks.
- "Discard" a half-made audiobook: only that audio goes, never the book or a finished audiobook. Finished audio files can be moved to the Trash one by one.
- Settings › Voice: designed voices can be moved to the Trash, except the one in use and any voice a notebook reads with.

## [1.6.0] - 2026-12-13

### Added
- **Tools on demand**: every request carried about 10,000 tokens of tool descriptions, a "hello" too. Now the everyday tools (files, web, calculator, quotes, browser, skills, MCP) are always there and the rest come in groups (charts, cards, animations and subtitles, notebooks, videos and transcription, images, decisions, your own tools) that the model loads with `use_tools` when a task needs one; a loaded group stays for the rest of the conversation. A call to a tool of a group that is not loaded loads it too, so a skill that names a tool still works. "Try" in Features and "Ask" in Notebooks send the group with the message. A "hello" went from 41 tools and about 10,300 tokens to 19 tools and about 3,600, so a model just loaded answers sooner.
- **Loops are stopped**: a model stuck repeating itself (Qwen writing "Let me check… Let me check…" until the reply limit) is caught while it writes, in its thinking or its answer: long text in short sentences, many starting with "Let me" or with the same three words; tables, lists and headings do not count. The reply is stopped and the model is told to take one step or finish; the third time in a turn, the work stops with the reason. Helpers too. Tested on 307 long saved texts (thinking, answers, web pages) with no false alarm; typical loops are caught after about 3,000 characters.

### Fixed
- Audiobooks no longer stop overnight: while a book is being made the Mac does not go to idle sleep (closing the lid still puts it to sleep), and a piece that fails because the voice server cannot be reached or is busy is tried again every 30 seconds for up to half an hour. A book that was being made when the app closed goes on by itself when the app opens again; one stopped with Stop does not.

## [1.5.1] - 2026-12-12

### Fixed
- Changing the app's language no longer hides your notebooks. Their folder was named after the language (`cuadernos/` in Spanish, `notebooks/` in English), so after switching to English the Notebooks window showed none and offered to make a new one. The app now keeps using the folder that already exists, whatever the language.

## [1.5.0] - 2026-12-11

### Added
- A language button (ES / EN) at the top right switches the whole interface in one click. Models still answer in the language you write in.
- **Context compaction**: past a size (Settings, 50,000 tokens by default and at most 70 % of the model's context; 0 = never) the app makes room before the next request, with any model (oMLX, cloud, Apple). First it shortens older tool results (web pages, PDFs, searches) to a few lines, which loses nothing the user wrote; only if that is not enough, the model writes a summary of the older part (objective, corrections, decisions, exact figures, file paths, next steps) and the current request with its latest steps is sent as it is. A card in the chat shows where it happened and the summary, which can be corrected. The conversation is still kept and shown whole; editing an earlier question undoes it. By hand: type `/compact`, optionally with what to keep in mind (`/compact keep the debt figures`), or click the context meter. "Go on in a new chat" is now only used when compacting cannot make room. Tested with Qwen4-35B-A3B: after compacting, it still answered questions whose answers were only in the summarized part (a figure, a file path, a "do not use pandas", a destination dropped from a trip plan).

### Changed
- New name, **Agents Workbench**, and a new icon. The repository moved to `Z3NN-AI/agents-workbench` (the old address redirects). `install.sh` builds `Agents Workbench.app` and removes the old `oMLX Remote Chat.app`. Your data stays where it was: the folders keep the old name (`~/Documents/oMLX Remote Chat`, `~/Library/Application Support/oMLX Remote Chat`), so conversations, skills, tools and permissions carry on as they were.

## [1.4.0] - 2026-12-11

### Added
- **Chat folders**: the folder button next to "Conversations" makes a folder; drag a conversation onto a folder to put it there, or onto the "Conversations" heading to take it out. Folders can hold folders (Work › Clients), fold up with a click, and show how many conversations they hold and a spinner when one of them is working. Deleting a folder never deletes conversations: what it held moves up one level.
- The sidebar's tool buttons (Translate, Features, Tasks, Skills, Notebooks, Models) fold up under a "Tools" heading, leaving the room for the conversations; the app remembers it.
- **Your own tools**: Python files in `~/Documents/oMLX Remote Chat/Tools` (each with `TOOLS` and `run(name, args, root)`) are loaded when the app opens and offered to the models like the built-in tools, with Web or Folder on. Like the skills, they stay yours and are not part of the app.
- `look_pdf_page` (models that see images): one page of a PDF of the workspace as a picture, for charts and tables that come out as broken text.
- Long PDFs (more than 10 pages) come as a map of their pages, not as all their text: `find_in_pdf` says which pages mention some words, and `read_file` with `pages` reads only those. A 29-page results note went from about 16,000 tokens to under 300, and an annual report of hundreds of pages is read the same way.
- Helpers on the Mac's own server work one after another, even when the coordinator asks for several at once: three at once ran a 32 GB Mac out of GPU memory and all failed. If one still hits the limit, it waits and does the same step again instead of losing its work. Apple's model and cloud helpers still work together.
- A model that spends its whole reply limit thinking, without doing anything, is no longer the end of the work: twice per turn the app tells it so and it goes on with its next step (main chat and helpers).
- Notebooks (sidebar › Notebooks), NotebookLM-style: a notebook is a folder of sources in the workspace (`cuadernos/` in Spanish, `notebooks/` in English) — PDF, EPUB, MOBI, FB2, XPS, Word and PowerPoint (through MarkItDown on oMLX), Markdown, text and CSV, plus web pages and videos (their transcript) added by address. Each source is cut into passages with its page or section, embedded with EmbeddingGemma on oMLX, and summarised by the chat model that is loaded. `notebook_search` mixes exact words (BM25) and meaning (vectors) and returns passages to cite with source and page; `notebook_list`, `notebook_add` and `notebook_audio` (a spoken overview read with the app's voice, saved as audio in the notebook) complete it. Files dropped in a notebook's folder from the Finder are indexed too. From Telegram, an audio overview comes back as a file.
- Audiobooks: any source of a notebook read aloud whole, in one `.m4a` with chapters (from its headings). Each notebook has its own voice: one of the app's designed voices cloned with Qwen3-TTS, or Kokoro, both running on the oMLX server (much faster than a base Mac), or the Mac's voices. It goes piece by piece in the background with progress and time left, and can be stopped and continued, also after closing the app. The audio overview uses the notebook's voice too.
- The Notebooks window follows the order it is used in: 1 · Sources (add files, web pages or videos; delete a source), 2 · Ask, Audiobook (voice, try it, pick the source) and Index (passages, size, re-index, delete the index). A deleted index is not rebuilt by itself until Index is pressed; deleted sources and notebooks go to the Trash. A source can be searched and read aloud as soon as its passages are ready; its summary comes later. The audio overview stays as a tool for the model (e.g. from Telegram), not as a button.
- PDFs on the web are read: oMLX's `fetch_url` only takes web pages, so a PDF (results, reports, filings) is downloaded into `descargas/` in the workspace and read here, page by page. `read_file` reads PDFs of the workspace too.
- **Data cards** (`data_card`): figures the model already has (quotes, results, a comparison) as a card image, made from an HTML page and photographed with WebKit, so the numbers are exactly the ones it got. Asked for "a card", a model used Image Playground, which drew a hand holding a phone with made-up figures; `create_image` now says it is for pictures only. Items go in square boxes (the default) or in lines, and rows can be grouped in blocks, each with its own box colour.
- **Copy images**: a Copy button under every image in the chat (charts, cards, Image Playground), and a "Copy as an image" button in the side browser's bar: it copies the image shown, or the whole page as an image (an HTML card), to paste it anywhere. Videos in the chat and audios in notebooks have a Copy button too: it copies the file itself, as the Finder does, to paste it in Telegram, Mail or a folder (also from the side browser).
- **Animations to video** (`record_animation`): the model writes an HTML page with CSS or SVG animations (boxes, arrows, text that appears) and the app records it as an MP4, frozen at each moment so every frame is exact, plus a sheet of six frames the model can look at to fix what it made. The video plays in the chat. Made for explainer animations of papers and ideas, with a skill (`animacion-explicativa`) and two HTML templates: a light technical one, the default (cards, rows of cells that light up, blocks that fill, growing bars, numbers that count up, pills), and a dark one (layer stacks, lines drawn in one stroke, a dot travelling along them). Drawings made of many points (fractals) use a canvas and `renderFrame(t)`; the frame sheet shows each scene once it is complete; videos longer than ~25 s no longer fail halfway.
- **Subtitles** (`subtitle_video`): the speech of a video is transcribed on this Mac sentence by sentence (cut at the pauses, with when each one starts and ends) and saved as `.srt`; the subtitles are burned into the picture, so they show in Telegram or WhatsApp, and also added as a track players can turn on. Where someone speaks is found with Silero VAD (tells a voice from music, song lyrics and breathing), so each subtitle appears when it is said; lines that are only sounds ("Ooh", "Mmm") are left out. If the video has its own subtitle track, that is used instead of transcribing; subtitles drawn in its picture can be read instead with macOS text recognition (`source: picture`: exact times, and how high they reach to cover them; subtitles that appear word by word are taken whole). To translate, the model gets the `.srt` (`srt_only`, no video made), writes it in another language with the same times and calls it again with that file. The video's own voice stays. Subtitles already drawn in the picture can be hidden under a soft blurred band (`cover`), shown only while there are subtitles. Styled text an editor placed in the middle of the picture (moving, glowing words) is told apart from ordinary subtitles and left uncovered. Words can be coloured in the `.srt` (`<font color="red">muerto</font>`); the skill puts the words with most feeling in red and shouts in capitals. The first step also returns frames with height lines, so the model sees whether there are subtitles drawn in the picture and how high they reach. A skill (`subtitular-video`) gives the order: get the subtitles and look, decide whether to cover, translate with the same times, make the video and check it.
- `edit_file`: the model changes a piece of a file (the exact text, which must appear once) instead of writing it all again. Fixing one scene of a long animation, a model spent its whole answer working out coordinates and typing the page anew, and stopped before saving anything.
- Animations, light template: arrows are drawn by the page between two elements given by `id` (from edge to edge, with their tip), so the model does not work out coordinates; `data-on` lights only the cells given, and cells get their own ids, so what an arrow points at and what lights up are the same.
- Apple's model works without opening Terminal: the app starts `fm serve` when it opens, starts it again whenever Apple's model is needed and it is not running (a chat, a helper, a scheduled task), and stops it when it quits.
- Telegram bot (Settings › Telegram): talk to the app from the phone, with all its tools and skills, while the app is open. Only the Telegram IDs you allow get an answer (anyone else is told their ID, so you can add yourself). Voice notes are transcribed with Cohere Transcribe 2.0; photos, PDFs and documents work as attachments; the charts and files the answer makes come back as photos and documents. `/models` shows the models and `/model N` switches (if it is not loaded, it asks before unloading the one in memory); `/new` starts a new conversation. Scheduled tasks with a notification also send their result to Telegram.
- Telegram: HTML pages (cards, reports) arrive as images, drawn with WebKit, instead of an HTML file that Telegram warns about; downloaded videos and audio arrive playable (up to 50 MB, Telegram's limit for bots), and the model can send a file that already exists with show_file.
- Telegram in groups is off unless Settings › Telegram › "Answer in groups too" is ticked (everyone in a group sees the answers and the files). Writing to the bot in a group while it is off gets a private note saying where to turn it on; strangers in a group are no longer told their ID there.

- Long work goes on in a new chat by itself: past ~40,000 tokens (or half the model's context) the app tells the model, and if its progress is saved in workspace files it calls `continue_in_new_chat` with the message to carry on ("continúa la búsqueda de dividendos"). The new chat has the same model and switches and starts empty, so it is fast again and nothing is forgotten; at most 10 chats in a row. Not offered in Telegram chats or without the Folder switch.

### Fixed
- `browser_open` reads PDFs: the side browser shows a PDF as a picture with no text, so the model got an empty page. The file is now downloaded into `descargas/` and read as `fetch_url` does.
- PDFs from sites that send an incomplete certificate chain (some companies' investor pages) are read: the Mac's own certificate check is used, as browsers do (`truststore`).
- A page that asks to prove you are a person (CAPTCHA, "superhuman speed", Cloudflare) no longer stops the work: a notification with sound asks the user to solve it in the side browser, and the model waits up to 3 minutes and goes on. Helpers working in parallel open pages in the side browser one at a time.
- A coordinator can make a data card (`data_card`) with the figures its helpers brought: a scheduled market report asked for one, and neither the coordinator nor its helper (Apple's model, with only quotes and a calculator) had the tool.
- `stock_quote` and `stock_history` give gold and silver ("oro", "plata", "gold", "silver"): COMEX futures in dollars per troy ounce. Yahoo's search gave an ETF for "oro" and a company called Gold.com for "gold".
- Work left running no longer stops when nobody looks: macOS suspends a web page it cannot see (window covered or minimized, screen off), and the chat loop lives in the page, so a search left at night stopped at 23:35 and went on at 07:20 when the screen woke. The page is kept running, and while a chat works the Mac does not doze off (the screen still turns off).
- A turn that ends without finishing says so: cut by the reply limit (a model thought for four minutes, spent its 8,192 tokens and stopped without doing anything), an empty answer, or all tool rounds used. The message shows why, and if the chat is not on screen a toast and a macOS notification say it stopped without finishing.
- Downloaded PDFs no longer overwrite each other: every document from some sites is `…/ver?t=<id>`, so all were saved as `descargas/ver.pdf`, and a helper reading it found another company's PDF. Each address gets its own file.
- `append_to_file` starts on a new line when the file does not end in one: models often leave out the last line break, and rows appended by helpers came out glued together on one line.
- Every model (and every helper) is told today's date, with the weekday; before, only Research mode was. Without it, a model reviewing dividends spent its first turns working out what day it was from a share quote.
- Fewer tokens spent looking around: `list_files` shows a folder with more than 25 items in one line (the workspace went from ~17,000 to 5,400 characters), and an MCP tool's answer is cut at 8,000 characters (a memory search gave the model 30,000 characters of unrelated notes, twice, to make one card).
- A task (or chat) with a chosen helper no longer swaps it for another model when it is not there. With Apple's model as helper and `fm serve` not running, a task used the loaded oMLX model instead, and the coordinator gave that bigger helper a much wider job (histories, web searches). Now the task waits in its bar saying `fm serve` is not answering, and in a chat the helper says so. The task list also shows each task's own switches, which are apart from the chat's.
- Audiobook chapters: numbered chapters ("## 4", or a bare "4" opening a passage) are now chapters ("Capítulo 4"), and loose sentences an ebook styles as headings ("pulso en la mano.", "—¿Debería?") no longer are. While the file is put together, the window says so instead of "100 %".
- An audiobook stopped for good at a chapter number: Qwen3-TTS sometimes gives no audio for a piece as short as "19.". Such a piece is now said as "Capítulo 19.", or left as half a second of silence, and the book goes on.
- `stock_quote` by name gave secondary listings with stale prices ("Inditex" was Inditex in Milan, a close from weeks before): Spanish companies are found by their usual name in Madrid (ITX.MC), and German regional exchanges, Tradegate, Mexico and OTC listings come last.
- `stock_quote` gave a Swedish bear certificate for "EURSEK=X": currency pairs (`EUR/PLN`, `EURSEK=X`, `eurgbp`) now go straight to Yahoo's exchange rate.
- Quitting the app after reading a PDF or EPUB showed "Python quit unexpectedly": MuPDF printed its pending warnings after Python had gone. They are printed when the window closes.
- A scheduled task checks which models are loaded right before it starts: the list was not refreshed while another conversation was working, so a task could start with a model that was no longer loaded and fail.
- Dictation: a microphone button next to Send. Press it and speak: the text appears in the message box as you speak (about every second; each sentence is kept at a pause), and pressing it again finishes in under a second. The Mac's microphone is recorded with ffmpeg and turned into text on this Mac with Cohere Transcribe 2.0, kept loaded while you speak; the recording is deleted. macOS asks once for access to the microphone.
- Listen to an answer: a speaker button under each answer reads it aloud on this Mac. Settings › Voice chooses the engine and its voice: the Mac's own voices (`say`, instant; the default), Kokoro (a small MLX model, several times faster than speech, ~340 MB) or Qwen3-TTS (MLX, through mlx-audio), the most expressive. Emoji are not read. With Qwen3-TTS: VoiceDesign makes candidate voices from a description in words, you listen to them and keep one, and every answer is read by cloning that voice with Qwen3-TTS Base (from its speaker embedding, faster than speech on a base M1), so it never changes between sentences. It speaks sentence by sentence while the next ones are made; where the Mac makes the voice slower than it is spoken (an M1 needs about 7 s for 5 s of speech), it waits at the start until the rest can be made in time and then reads without pauses. It turns titles, lists and tables into something that can be said, skips code and links, and stops when pressed again. Each reading runs in its own process that gives its memory back at the end; the models (~1.2 GB and ~1 GB) are downloaded the first time.

## [1.3.0] - 2026-12-08

### Changed
- A tool call that already failed 3 times with exactly the same arguments is not run again: the model is told to change something or explain the problem. A model had repeated a failing call 24 times.
- Apple's small models as helpers answer that they cannot do a task outside market quotes and sums, instead of inventing a result, and the coordinator is told not to give them files, PDFs or web pages.
- Looking up a name prefers what matches it exactly and follows Yahoo's order, so "Google" is Alphabet and not an index about it; receipts of other countries and OTC listings come last.

### Added
- `browser_look`: a local model with vision sees the side browser as the user does (a screenshot of the web view, sent as an image after the tool result), for charts, dashboards and images that text does not carry. Not offered to cloud models, since the page may be private.
- Work is not lost when the app closes, the Mac sleeps or the server fails: an answer that was cut shows a **Continue** button (tool calls left halfway are reported to the model, which can run them again); a scheduled task cut while it ran goes back to the pending bar; a translation keeps every translated chunk on disk and, after a restart, shows **Resume** and only translates what was missing.
- `decide`: decision models on the oMLX server (such as Liquid's d1-2B) answer yes/no, one-of-several and scale questions with calibrated probabilities about many texts, images, PDF pages or paragraphs at once, in a fraction of a second each, without writing text. For filtering before reading, finding pages in a report or classifying; the whole table is saved as CSV in `decisions/`. In a scheduled task it never loads a model.
- `decide` on many items (more than 60, a folder of photos, or videos) runs as a background job: a bar in the window shows the progress and the time left, with Stop and Resume, and a macOS notification says when it ends. Each row is saved at once, so nothing is lost if the app closes (the job shows as interrupted, ready to resume), and a job with the name of an existing table only asks about new items (e.g. the new photos of a folder, from a scheduled task). Photos (HEIC from the iPhone too) are sent at low, medium or high detail; low is about 3 times faster. Videos are judged one frame every few seconds, with the time of each frame. `decide_jobs` gives the model the progress and the result.
- `decide` can use EmbeddingGemma 2 (`embeddinggemma-2-bf16` in oMLX) as a zero-shot model: each option is an English sentence, compared with the picture by cosine similarity and softmax; an option called "other" competes with a set of everyday scenes. It is strong at what a picture is about (activities: 20 of 23 on a public test set; dogs: 23 of 23) and weaker than d1 at details such as screenshots or someone far away. It appears with the decision models in the picker.
- `decide` can read the Photos app (the whole library or an album, by dates, iCloud photos too) through a small Swift helper that `install.sh` builds; macOS asks for permission the first time. `limit` (and `random`) tries it on a few photos first. `photos_albums` lists the albums. If nothing could be read, `decide` says so as an error instead of reporting an empty result. `photos_album` puts the photos of a table that meet a condition (e.g. a dog) in an album, created if new, only when the user asks; it never deletes or edits photos.
- Decision models have their own section in the model picker: there you choose which one `decide` uses (or automatic), without changing the chat model, and they no longer appear as chat models. oMLX's own decision models are found by themselves, and so are d1 and D3 ones by their architecture; any other can be marked in Models. Those oMLX cannot run as decision models yet (such as d1-omni) are shown but greyed out.
- "Research" switch: in-depth research with sources. The model splits the question into 3–6 parts, searches each with several queries and languages preferring primary sources, appends what it reads to notes in `research/<name>/` (so a long research does not depend on its memory), cross-checks and writes `report.md` with a summary, a section per part, what is uncertain and numbered sources, and opens it in the side browser. With Coordinate on, one helper per part researches in parallel and the coordinator reads their notes and asks for what is missing. It turns on Web and Folder, and can be used in scheduled tasks.
- `calculate` tool for every model: exact arithmetic (sums, percentages, changes…) instead of doing it "in its head". Only numbers, operators and a few math functions are accepted; the expression is parsed, never run as code.
- `stock_history` (with the Web switch on): closing prices of an index or share over 5 days to its whole history, with start, end, change, highest and lowest close and a short table, using the yfinance library. With `chart` it draws a line chart, saves it as PNG in `charts/` in the workspace and shows it in the chat.
- `company_financials` (with Web on): a company's yearly or quarterly figures from its financial statements (revenue, profits, EBITDA, cash flow, free cash flow, buybacks, dividends, cash, debt, equity, shares and approximate earnings per share) plus market cap and P/E, from Yahoo Finance.
- `earnings_card` (with Web on): a 16:9 image with a company's latest quarterly results, like the ones on market streams: logo, fiscal quarter, price and market cap, and 2 rows of 3 boxes (revenue, net income, EPS against the analysts' estimate, free cash flow, gross margin, debt), each with its change against the same quarter a year before in green or red. Dark or light, in the app's language, saved as PNG and shown in the chat.
- `create_chart` (with the Folder switch on): a bar or line chart from the numbers the model gives, with an optional right axis for series on another scale, saved as PNG in `charts/` (light theme by default, for slides) and shown in the chat.
- `show_file` (with the Folder switch on): the model can open a workspace file in the side browser (an HTML page it wrote, a chart, an image, a PDF). Relative links between files of the folder work.
- Videos with yt-dlp (with Web on), from YouTube and most video sites: `video_download` saves the whole video as MP4 (up to 1080p) in `videos/` or only its audio as MP3 in `audio/`; `video_transcript` gets its transcript with time marks, saved as Markdown in `transcripts/` (a long one is cut in the chat; the file has it all). It uses the author's subtitles, or else transcribes the audio on this Mac, or else the site's automatic subtitles.
- `transcribe_audio` (with Folder on, Apple silicon): transcribes an audio or video file of the workspace on this Mac with Cohere Transcribe 2.0 (4-bit MLX through mlx-audio, 14 languages). The model (~1.6 GB) is downloaded from Hugging Face the first time; each transcription runs in its own process, one at a time, and gives its memory (~1.5 GB) back when it ends.
- `copy_path` workspace tool: copies a file or folder exactly as it is. Before, to "keep the whole text" in another folder a model typed it again from memory and changed it. It never overwrites a file.
- The video and transcription tools take an optional `folder` to save in (e.g. "finance videos").
- "Features" button in the sidebar: everything the app can do, grouped, with the switches each one needs and an example. "Try" switches them on and leaves the example in the message box.
- `stock_quote` is also available to every model with the Web switch on (before, only to Apple's models as helpers). Apple's models as helpers now get `stock_quote` and `calculate`.

## [1.2.0] - 2026-12-08

### Added
- Scheduled tasks (Tasks button in the sidebar): a request sent at a set time on the chosen days, in a new conversation, with its own model, helper and tool switches. Optionally a macOS notification when it ends and the answer saved as .md in the workspace. Tasks run only while the app is open, and a task never loads an oMLX model by itself (the server may be busy): a task that could not run on time (app closed, Mac asleep, model not loaded) waits in a bar at the top until you run it or skip it.
- Side browser inside the app window (WKWebView in a split view) with back, forward, reload, address/search bar, "open in your browser" and close. The model gets `browser_read` (the page the user has open) and `browser_open` (open a URL there and read it), and pages read with `fetch_url` are shown in it (can be turned off in Settings).
- Images with Apple's Image Playground: the model gets a `create_image` tool (with the workspace tools on). Image Playground opens with the model's description, in any language, already filled in; the image you pick is saved as PNG in the workspace and shown in the chat. It uses a small Swift helper (`helper/`) that `install.sh` builds when the Xcode command line tools are installed.
- Apple's own models through `fm serve` (macOS 26+): `system` (on the Mac) and `pcc` (Private Cloud Compute), free and without a key. The address can point to this Mac or another Mac on the network.
- Switch each cloud provider on or off from the model picker; the key is kept, and nothing is sent while it is off.
- "Coordinate" switch: the chosen model plans, delegates self-contained tasks to a helper model with `delegate_task` (several run in parallel) and checks the results. The helper has the web, browser, workspace, skills and MCP tools; its work is shown folded inside each task. Choose the helper in Settings (by default, the model loaded in oMLX).
- Copy a whole conversation as Markdown (button at the top), with thinking, tool calls, results and what the helper did, for example to paste it into a bug report. Long results are shortened.
- Your questions have copy, edit and "send again" buttons; editing or sending again removes everything below that question.
- What the helper did is saved with the conversation and still shown inside its task after the answer ends.
- With Coordinate on, a "Helper" picker appears next to the switch.
- Apple's models (`system`, `pcc`) can be helpers: as they have a tiny context, they get only a `stock_quote` tool (latest price, change and date of an index or share, in one line, from Yahoo Finance; the main index of each market is also found by its country name) and a two-line prompt, and the coordinator gets the tool's own lines with their report.

### Changed
- The tool switches under the message box (Web, Folder, Skills, MCP) are always visible: filled with a tick when on, grey when off, one click toggles them.
- Text in the app window can be selected with the mouse and copied (pywebview turns that off by default).

## [1.1.0] - 2026-12-07

### Added
- Cloud providers: Claude (Anthropic), ChatGPT (OpenAI), DeepSeek and Gemini. Add an API key in the connection dialog and their models appear in the model picker, grouped by provider. The app also works with cloud providers only, without an oMLX server.
- Claude uses the official Anthropic SDK with adaptive thinking, effort levels, prompt caching and the server-side refusal fallback on the models that support it.
- Rename conversations with the pencil button or a double click.
- Composer like the oMLX web chat: a "+" menu (image, document, tools), the model and thinking level next to the send button, and a context meter.

### Changed
- The installer reads the version from `remote_chat.py`.

## [1.0.0] - 2026-12-07

First public release.

[Unreleased]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.10.2...HEAD
[1.10.2]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.10.1...v1.10.2
[1.10.1]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.10.0...v1.10.1
[1.10.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.9.1...v1.10.0
[1.9.1]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.9.0...v1.9.1
[1.9.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.5.1...v1.6.0
[1.5.1]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/Z3NN-AI/agents-workbench/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/Z3NN-AI/agents-workbench/releases/tag/v1.0.0
