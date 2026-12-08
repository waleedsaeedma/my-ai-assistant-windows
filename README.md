# My AI Assistant

A personal AI agent for Windows that **does things on your computer, safely**. Press **Alt+A** anywhere,
type or talk, and it works with your files, searches and browses the web in a visible browser, keeps tasks
with reminders, writes email drafts and helps with selected text or your screen. Every risky step needs
your approval, and personal files are checked on the laptop before anything reaches the AI model.

Built with **LangGraph** (LangChain 1.x agents and middleware), the free **Gemini** API, **MCP** tool servers
(Desktop Commander, Playwright) and a native-feeling **pywebview** UI. It runs on a 2010 laptop with 4 GB RAM.

## Demo

[![My AI Assistant at work: a visible browser and a private-file check](video/demo-preview.gif)](https://waleedsaeedma.github.io/video/my-ai-assistant-demo.mp4)

▶ **[Watch the full demo (3½ minutes)](https://waleedsaeedma.github.io/video/my-ai-assistant-demo.mp4)**: web search, a visible browser,
files with approvals, a private file with the numbers hidden, a blocked system folder, selected text,
a question about the screen, a reminder notification, and the chats / tasks / activity window.
A real screen recording on a 2010 laptop, with demo files; the AI's thinking time is fast-forwarded (marked ×4).
The video file is also in [video/](video/).

![The pop-up bar](docs/bar.png)

## Highlights

- **Agent with human-in-the-loop:** LangGraph `create_agent` + custom middleware. Each tool call is
  classified 🟢 run / 🟡 ask / 🔴 always ask / ⛔ blocked by local guards; asks pause the graph
  (`interrupt`) and show an approval card the user can approve, edit or reject.
- **Privacy guards before the model:** file and folder names (EN/NL/AR keywords) and contents (IBAN, BSN,
  card numbers, passwords) are checked locally; private files need consent, with an option to mask numbers.
- **Tools:** 47 tools, from MCP servers (allow-listed, telemetry off) and our own: web search + page reader with SSRF
  protection, a visible Edge browser with an "AI" pointer, downloads with Mark-of-the-Web, tasks with
  Windows reminders, Outlook drafts (no send tool exists), screenshots and folder rules (stricter only).
- **Resilient on a free tier:** automatic fallback to a backup model on 429/503/timeouts, call limits,
  summarisation of long chats.
- **A real desktop app:** global hotkeys, tray icon, start with Windows, folder right-click menu,
  saved chats (SQLite checkpointer), activity history with one-click restore from backups, voice input
  (Gemini transcription) and talk-back (Windows voices), light/dark theme following Windows.
- **Tested:** 200+ automated checks, from 102 attacks on the guards to end-to-end agent runs.

![Settings window](docs/settings.png)

## Install

1. Download **MyAIAssistant-Setup-x.y.z.exe** from the [Releases](../../releases) page and run it.
   No admin rights needed: it installs for your Windows user only.
   - Windows may say *"Windows protected your PC"*: the installer isn't code-signed yet (that costs money).
     Click **More info** → **Run anyway**.
2. On first start, paste your own **free Gemini key**. The setup window links to
   [Google AI Studio](https://aistudio.google.com/apikey) where you make one in a minute.
   The key is checked with Google and kept in Windows Credential Manager (never in a file).
3. Press **Alt+A** in any app.

Needs Windows 10 (1809+) or 11, 64-bit, with Microsoft Edge (for the window and the browser tool).
About 600 MB on disk. Read **[PRIVACY.md](PRIVACY.md)** first: your questions go to Google Gemini.
To remove it: Windows Settings > Apps > My AI Assistant > Uninstall (it asks whether to delete your data too).

## How it works

```mermaid
flowchart LR
    U[You: Alt+A bar / voice / selected text] --> A[LangGraph agent]
    A -->|think| G[Gemini, with automatic backup model]
    A -->|tool call| S{Local safety guards}
    S -->|green| T[Tools]
    S -->|yellow / red / private| C[Approval card in the bar]
    C -->|approve / edit| T
    C -->|reject| A
    S -->|never-touch| X[Blocked]
    T --> MCP[MCP: Desktop Commander, Playwright]
    T --> O[Own tools: web, tasks, drafts, screen]
    T --> L[Action log + backups]
    L --> H[Activity page with Restore]
```

## Use it

It starts by itself when you log in to Windows (quietly, in the tray). Otherwise use the
**My AI Assistant** shortcut on the desktop or in the Start menu. Then press **Alt+A** anywhere.

| Key | Action |
|---|---|
| Alt+A | open / hide the bar |
| Enter | send (Shift+Enter = new line) |
| Esc | hide (or click outside the bar) |
| Ctrl+N | new chat |
| Ctrl+Space | talk |
| Alt+Shift+S | ask about the text you selected (in any app) |

**Tray icon** (next to the clock, maybe behind the ^ arrow): click = open the bar. Right-click = menu with
New chat, *Chats, tasks and settings*, Show my work, Talk back, Start with Windows, and **Quit**.

### Chats, tasks and settings

Open it with the ☰ button in the bar or from the tray menu:
- **Chats**: your earlier chats (search, delete). Click one to continue it in the bar. Chats are saved only on
  this laptop (`%LOCALAPPDATA%\MyAgent\chats.db`) and deleted after 30 days (you can change that, or turn saving off).
- **Tasks**: open tasks and reminders, with Done and Delete.
- **Folders**: your *private* folders (it asks before reading) and *never touch* folders (blocked even with your OK).
  Add with a folder picker; remove your own (the built-in places are locked). The assistant itself can't change these lists.
- **Settings**: shortcut key, voice, show my work, snooze time, chats, start with Windows, right-click menu,
  desktop shortcut, and *Remove from Windows*.

### Selected text, screenshots and the morning summary

- **Selected text:** select text in any app (an email, a PDF, a web page) and press **Alt+Shift+S**. The bar
  opens with the text attached: click *Summarise*, *Translate → English / Dutch / Arabic*, *Explain* or
  *Write a reply*, or type your own question. Nothing is sent until you choose. (It uses Ctrl+C for you and
  puts your clipboard text back.)
- **Your screen:** click the 📷 in the bar to attach a picture of your screen to your next question, or ask
  *"what's on my screen?"*: the assistant then asks your OK first (🔒 card). The bar itself is never in the picture.
- **Morning summary:** at 08:00 (change or turn off in Settings) a notification lists today's tasks.
- **New personal folders:** when a folder like *Passport* or *Bank* appears on your Desktop, Documents or
  Downloads, a notification asks whether it should be private.
- **Activity:** the window's *Activity* page shows everything the assistant did, with a **Restore** button
  for files it changed (the version you had is saved first, so a restore can be undone too).
- **Folder rules by chat:** *"make my Taxes folder private"* works (with your OK). The assistant can only
  make rules stricter, never remove them.

### Folder right-click menu

Right-click a folder in File Explorer → **My AI Assistant** (on Windows 10 it's in the normal menu):
- **Ask about this folder**: opens the bar with the folder already filled in; you type the question.
- **Make private** / **Never touch this folder**: added straight away; a notification confirms it.

To take the assistant out of Windows (autostart, shortcuts, right-click menu): Settings → *Remove from Windows*,
or `.venv\Scripts\python.exe main.py --uninstall`. Your chats, tasks and settings stay.

### Voice

Click the 🎤 in the bar (or press **Ctrl+Space**) and talk; it stops by itself when you stop talking.
Your recording is sent to Gemini to turn it into text (English, Dutch or Arabic) and is not kept.
When you asked by voice, the answer is read aloud with the built-in Windows voices (English: Zira,
Arabic: Hoda). For Dutch answers, add the free Dutch voice: Windows Settings > Time & Language > Speech >
Add voices > Nederlands. Esc or the mic stops the voice. Settings: `voice` in `config/settings.json`.

### Email drafts (classic Outlook)

*"Write an email to ... about ..."*: the card shows To, Subject and the text (you can edit it), then the
draft is saved in Outlook's **Drafts** with your signature and opened. **It is never sent**: you press Send.
It never guesses addresses. Needs an activated classic Outlook: if Office says "Unlicensed Product",
Outlook can't make drafts and the assistant gives you the text to copy instead.

### Tasks and reminders

Say things like *"remind me tomorrow at 9 to call the IND"*, *"what are my tasks?"*, *"move it to Friday 2 pm"*
or *"mark it done"*. The card shows the task and time in plain words before anything is saved. At the time,
a Windows notification pops up with **Done** and **Snooze 10 min** (click it to open the bar). Reminders
missed while the laptop was off are shown at start-up. Tasks are stored in `%LOCALAPPDATA%\MyAgent\tasks.db`.
The buttons work while the assistant runs (it starts with Windows, so normally always).

### Watch it work

- **Web:** it searches (Bing results page, no account needed) and reads pages and online PDFs.
- **Browser:** when a page needs clicking or typing, the assistant opens its **own Edge window**
  (a separate, clean profile: none of your logins). A blue pointer marked **AI** shows where it
  moves and clicks, steps are slowed down, and text is typed letter by letter. The bar steps aside
  while you watch and comes back with the answer or a question. The browser closes after 10 idle minutes.
- **Show my work:** when it reads or changes a file, one File Explorer window shows that file
  selected (turn it off in Settings or the tray menu).
- **Downloads** always ask first (file, size, website) and go to `Downloads\Agent`. They get Windows'
  "from the internet" mark, and the assistant can never open or run them.

Click a file path in an answer (or an activity row like "📄 Read notes.txt") to see it in
File Explorer, with the file selected. It only shows the file; it never opens or runs it.

The bar follows Windows light/dark mode and your accent colour. Log: `%LOCALAPPDATA%\MyAgent\logs\app.log`.

## How it works

| Part | Technology |
|---|---|
| Brain | Google Gemini (free tier), Groq as optional backup |
| Agent | LangGraph |
| Tools | MCP servers (Desktop Commander, Playwright) + own tools |
| Screen | Pop-up bar (pywebview, HTML/CSS), tray icon, Windows notifications |
| Voice | Gemini listens; Windows voices talk back |

## Safety

- 🟢 Reading and searching run without asking.
- 🟡 Changing files, downloads, tasks and drafts ask first.
- 🔴 Running commands and stopping programs always ask, with a warning.
- ⛔ System folders, browser data and the assistant's own files are never touched.
- 🔒 Files that look personal (ID, bank, contracts…) are checked **on your laptop** before anything is sent to Gemini.
- 📧 The assistant can save email drafts but **cannot send email**.
- 🌐 Only normal public websites: no `file://`, no browser settings pages, no router or home network.
  Typing, forms, Enter and clicks like buy/pay/send/delete/confirm ask first. It can't run JavaScript
  in pages, upload your files or see network traffic, and web pages can't give it new tools.

Rules live in `config/safety.json` (private, not uploaded). `config/safety.example.json` is the template.
Add your own personal folders in the app (Folders page, or right-click a folder). A keyword that starts with `=` (like `=ind`)
matches only that exact word, so `IND brief.pdf` is private but `index.html` is not. File *names* of
private files stay visible in lists; their *content* needs your OK.

### How approvals look

When the assistant wants to do something risky, a card appears in the bar:
⚠️ changes (yellow), 🛑 commands (red), 🔒 private files (purple), showing exactly what
will happen. Choose **Approve**, **Edit** (change it first), or **Reject**. For private files:
**Allow**, **Allow with numbers hidden** (IBAN/BSN/card numbers/passwords masked) or **Deny**.
Buttons must be clicked: Enter never approves anything.

Every action is logged in `%LOCALAPPDATA%\MyAgent\logs\actions-<date>.jsonl`;
files are backed up before changes in `%LOCALAPPDATA%\MyAgent\backups\` (kept 30 days).

## Developer setup

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
cd mcp_servers; npm ci --ignore-scripts; cd ..   # Desktop Commander + Playwright MCP (pinned versions)
# The browser uses your installed Microsoft Edge; nothing else is downloaded.
copy .env.example .env      # then paste your Gemini key into .env (or start the app and use the setup window)
.venv\Scripts\python.exe scripts\check_setup.py
```

Build the installer (needs the steps above; downloads Inno Setup once, checking its signature):

```powershell
.venv\Scripts\python.exe scripts\build_installer.py   # -> dist\MyAIAssistant-Setup-<version>.exe
```

Installed copies keep settings in `%LOCALAPPDATA%\MyAgent\config` (updates add new settings and only
ever make the safety rules stricter); from the source folder, `config\` is used.

## Tests

```powershell
.venv\Scripts\python.exe scripts\test_safety.py       # 102 attacks on the guards (no AI)
.venv\Scripts\python.exe scripts\test_paths.py        # clickable file paths (no AI)
.venv\Scripts\python.exe scripts\test_files_agent.py  # AI + files + approvals, end to end
.venv\Scripts\python.exe scripts\test_web_agent.py    # AI + web + browser + downloads (Edge opens)
.venv\Scripts\python.exe scripts\test_tasks.py        # tasks + reminders (no AI; shows one notification)
.venv\Scripts\python.exe scripts\test_tasks_agent.py  # AI + tasks by chat
.venv\Scripts\python.exe scripts\test_voice.py        # speech recognition (a Windows voice talks to Gemini), voices, mic
.venv\Scripts\python.exe scripts\test_email_agent.py  # AI + Outlook drafts (makes and deletes one test draft)
.venv\Scripts\python.exe scripts\test_desktop_app.py  # folder lists, settings, autostart/menu/shortcut, tray, saved chats
.venv\Scripts\python.exe scripts\test_extras.py       # activity + restore, folder rules by chat, screen, selected text, folder watch, morning
.venv\Scripts\python.exe scripts\test_brain.py        # the brain
.venv\Scripts\python.exe scripts\test_install.py      # installed mode, settings after updates, key store (no AI)
```

## Try the brain (test chat)

```powershell
.venv\Scripts\python.exe scripts\chat_cli.py     # chat; /new = new chat, /quit = exit
.venv\Scripts\python.exe scripts\test_brain.py   # automatic checks
```

If the main model (`gemini-3.5-flash-lite`) is busy, the assistant answers with the backup
(`gemini-3.1-flash-lite`) and rests the main model for 5 minutes. Change both in `config/settings.json`.

## Folders

```
main.py    start here: small launcher (right-click actions, "already running? open the bar")
app.py     the app: bar, chats window, tray, hotkey, theme, brain
agent/     the brain: brain.py (Gemini + automatic switching),
           graph.py (LangGraph agent), prompts.py (instructions), chats.py (saved chat list)
desktop/   Windows: hotkey.py, theme.py, winfocus.py (focus, taskbar, single copy),
           paths.py (clickable file paths -> File Explorer), watch.py (show my work, browser in front),
           tray.py, windows_setup.py (autostart, shortcuts, right-click menu), ipc.py (second start ->
           running app), commands.py (right-click actions), settings_file.py,
           selection.py (selected-text hotkey), folder_watch.py (new personal folders)
voice/     listen.py (microphone), transcribe.py (Gemini), speak.py (Windows voices)
tasks/     store.py (tasks.db), tools.py (AI task tools), reminders.py (notifications)
safety/    guards.py (allow/ask/block), approvals.py (approval cards),
           folders.py (your private / never-touch lists), activity.py (history + restore), backups.py, audit_log.py
tools/     desktop_commander.py (MCP connection, telemetry off, allow-list),
           web.py (search, read pages, downloads), browser.py + browser_pointer.js (visible Edge),
           outlook.py (email drafts, never sends), protect.py (folder rules by chat), screen.py (screenshot, with OK)
mcp_servers/  pinned Desktop Commander + Playwright MCP install (package.json)
ui/        the pop-up bar: bar.html, style.css, app.js;
           chats/tasks/settings window: home.html, home.css, home.js; icon.png / icon.ico
config/    settings.json, safety rules
scripts/   setup check, test chat, tests
```

Your data (tasks, chats, logs, backups) is stored in `%LOCALAPPDATA%\MyAgent`, outside this folder, and is never uploaded.
