# PolAnon apps

Programs for people who do not write code, built on the PolAnon engine.

| Directory | What it is |
|---|---|
| `ui/` | The interface the apps share: static files, no build step. It talks to an engine through one seam, described at the top of `tool.js` |
| `desktop/` | PolAnon Desktop: a chat with your own AI, in a window on your own computer. It masks your messages and files before they leave, and puts the real data back into the answers |

It is pseudonymisation, not anonymisation: whoever has the table of labels can bring the data back.

## What PolAnon Desktop does

![A chat in PolAnon Desktop: the message and the answer with the real data in them](desktop/docs/chat.png)

- **Connect your AI**: OpenAI, Anthropic, OpenRouter, any server compatible with OpenAI, or a model on
  your own computer in Ollama or LM Studio. You need an API key, or a local model. A ChatGPT Plus or
  Claude Pro or Max subscription cannot be connected, for those plans give no access through an API.
- **Chat**: type and add Word, Excel, PDF, CSV, TXT and JSON files. Before a message leaves the
  computer, labels take the place of personal data, and the answer comes back with the real data in it
  as it is written. "What the AI sees" under each message shows the exact text that was sent.
- **Look before it goes**: the first message with hidden data, and every message with a file, is shown
  as the AI will get it. Hide what PolAnon missed, or uncover what need not be hidden. What was sent
  already cannot be unsent.
- **Come back to it**: conversations stay on your computer, encrypted, until you delete them.
- **Without an AI**: the older tool, under "Without AI: copy and paste", masks a text for you to paste
  into any chat and puts the data back into the answer you paste in.
- **Claude Code and other tools**: a gateway on your computer that masks what such a tool sends to the
  AI you connected, and restores the answers. See [below](#the-gateway-for-other-tools).

![The first screen, where an AI is connected](desktop/docs/connect.png)

## Apart from the engine

The engine is the Python package in `polanon/`. The apps use it through its public API, as any program
would. Nothing from `apps/` goes into the packages on PyPI, `tests/test_packages.py` checks that, and
the engine never imports anything from here. The apps have their own version numbers, tests and
workflow, `.github/workflows/apps.yml`.

## Installing PolAnon Desktop

Installers are made for tags named `desktop-v1.0.0` and stand on the
[releases page](https://github.com/boromat/polanon/releases) beside those of the engine. None has been
released yet. They hold Python, the engine and the spaCy model, so nothing else has to be installed;
only scans and photos need [Tesseract](https://tesseract-ocr.github.io/).

| System | File | Where it goes | How to remove it |
|---|---|---|---|
| Windows 10 and 11 | `…-windows-x64-setup.exe` | `%LOCALAPPDATA%\Programs\PolAnon`, for your account alone and without an administrator, with an entry in the Start menu and, if you tick it, a shortcut on the desktop | Settings > Apps > Installed apps > PolAnon > Uninstall. It takes away all it installed, and asks whether to delete your chats, settings and keys |
| Windows, no installation | `…-windows-x64-portable.zip` | where you unpack it; start `PolAnon.exe` | delete the folder; your chats stay, see below |
| macOS 14 or newer | `…-macos-arm64.dmg` (Apple processor), `…-macos-x86_64.dmg` (Intel) | where you drag it, usually Applications | drag PolAnon to the Trash; your chats stay, see below |
| Linux, 64-bit | `…-linux-x86_64.AppImage` | it stays the one file you downloaded | delete the file; your chats stay, see below |

**The files are not signed, so the system warns you the first time.** Get past it only for a file from the
releases page whose SHA-256 is the one in `SHA256SUMS.txt`.

- Windows: **More info**, then **Run anyway**. Smart App Control, or a company's administrator, may block
  an unsigned program altogether.
- macOS: try to open it once, then **System Settings > Privacy & Security > Open Anyway**.
- Linux: `chmod +x PolAnon-Desktop-*.AppImage`.

The first start may take half a minute, while the system's antivirus reads the new files. Later ones take
a few seconds.

The installer sends nothing anywhere, and the program only what you send to the AI you connect. Neither
looks for updates. To take away what the program keeps, use **Settings > Delete all data of the program**
in it before you remove it, or start it with `--delete-data`. The uninstaller on Windows asks about that,
and in a silent run, where nobody can answer, it keeps the data.

On Windows the window needs Microsoft's WebView2, which is part of Windows 11 and of an updated Windows 10.
On Linux the page opens in the default browser, and a terminal opens beside it: Ctrl+C there, or closing
it, ends the program and deletes the files of the case.

What signing would take is in [`desktop/packaging/SIGNING.md`](desktop/packaging/SIGNING.md).

### Building the installers

On the system the installer is for, with Python 3.13, from the root of the repository, in an environment
of its own:

```bash
python -m venv .venv-installers && source .venv-installers/bin/activate   # Windows: .venv-installers\Scripts\activate
pip install ".[ner,docs,ocr,gateway]"
pip install "./apps/desktop[window]" -r apps/desktop/packaging/requirements.txt   # on Linux without [window]
python apps/desktop/packaging/build.py --package
python apps/desktop/packaging/smoke.py apps/desktop/dist/PolAnon-Desktop-*
```

The app is installed and not linked (no `-e`), so repeat the two `pip install` lines after a change of the
code. Windows also needs Inno Setup 6, `winget install JRSoftware.InnoSetup`; macOS and Linux need nothing
more, and on Linux `build.py` downloads the tool that makes the AppImage and checks its SHA-256. Without
`--package` it makes and checks only the program's folder. PowerShell does not expand the `*` in the last
line: name the files there.

`smoke.py` unpacks, mounts or installs each file, starts the program with `--self-test`, which also sends a
request through the gateway, opens its page,
chats with an invented AI on this computer, finds the conversation after a restart and deletes it, and looks for tests, caches and the build machine's paths among the files. On Windows it installs and
uninstalls PolAnon for real, and refuses to where it is installed already. `POLANON_CONSOLE=1` makes a
Windows build with a console, to see what a broken one says.

`.github/workflows/desktop-build.yml` does the same for every pull request that touches `apps/`. A release
is a tag on `main` that names the version in `desktop/polanon_desktop/__init__.py`, such as
`desktop-v1.0.0`; `desktop-release.yml` then makes a pre-release on GitHub with every file and its SHA-256.
Started by hand it builds the files and releases nothing.

## Running PolAnon Desktop from the source

From the root of the repository, with Python 3.11 or newer:

```bash
python -m venv .venv && source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install -e ".[ner,docs,ocr,gateway]"
pip install -e "apps/desktop[window]"
python -m spacy download pl_core_news_md
python -m polanon_desktop
```

| Option | |
|---|---|
| `--browser` | open the default browser instead of a window; the app also does that without pywebview |
| `--no-window` | only serve the page, and print its address |
| `--lang pl`, `--lang en` | the language; by default Polish, or English on a system in another language |
| `--data-dir FOLDER` | keep the chats and the settings in that folder; its keys are separate too |
| `--delete-data` | delete the chats, the settings and the keys, and exit |
| `--self-test` | mask an invented text and DOCX file and chat with an invented AI, without a window, and exit with 0 or 1 |

Without the spaCy model the app masks with the rules alone and says so. With
[Tesseract](https://tesseract-ocr.github.io/) and its Polish data installed it reads scans and photos.

## What it does with your data

- It connects to the AI you set up, and to no other computer: no updates, no statistics. The page cannot
  connect anywhere but to the program, and the program refuses every connection to another host, follows
  no redirect, and uses plain HTTP only with a program on this computer. A count on the page shows the
  attempts it blocked, which should be none. It sees what goes through Python's own sockets. The window
  is the system's own web view, WebView2 on Windows; what that component of the system does by itself is
  outside the program, and outside the count. A proxy set in the system is not used.
- The provider gets the text after masking: the whole conversation with every message, as its API works,
  and a standing instruction that says what the labels are. Masking can miss something, so look at the
  text before you send it. The rest of what you write can also give away who it is about. Under each
  message you can read how it went out, with the instruction.
- Right before each message goes, the program looks in all of it once more for every value of the
  conversation that has to stay hidden, and sends nothing when it finds one. It cannot find what was
  never recognised.
- The real names of files are not sent. The AI is told "plik 1.txt" or "file 1.txt", and where it
  mentions that name, you see the real one.
- Text in a message or a file that only looks like a label, such as `<OSOBA_1>`, goes as `[OSOBA_1]`, so
  that it is not taken for a person of this conversation.

### What the chat keeps, and where

| | Where |
|---|---|
| Conversations: messages, labels and their values, names and masked text of files | `history.sqlite3` in the data folder, encrypted with AES-GCM |
| The key to them, and your API keys | the credential store of the system: Credential Manager on Windows, Keychain on macOS, Secret Service or KWallet on Linux. Never a file |
| Settings: which providers, their models, the choices in the settings | `settings.json` in the data folder, in plain text, with nothing secret |

The data folder is `%LOCALAPPDATA%\PolAnon` on Windows, `~/Library/Application Support/PolAnon` on macOS
and `~/.local/share/PolAnon` on Linux.

- The encryption guards the file: a copy of it, in a backup or on a stolen disk, cannot be read without
  the key. It does not guard against a program that runs under your account, which can ask the credential
  store as PolAnon does.
- Deleting a chat deletes it from the file, whose free space is overwritten and given back. What a disk,
  above all an SSD, or a backup still holds of the older file is out of the program's reach; it is
  encrypted. "Delete all chats" destroys the key as well, and then nobody can read such a copy.
- Files you add are read and deleted at once. Until you send the message their text is in the memory of
  the program, and it is masked from the start when you hide or uncover a word. Then the chat keeps
  their names and their masked text.
- Where the system has no credential store, as on some Linux systems, chats and API keys stay in memory
  until the program ends, and the page says so.
- When the key is missing or the file is damaged, the program leaves the file alone, says so, and keeps
  new chats in memory until you delete all chats or the key is back.
- A label never changes its value in a conversation. A word you hide later is hidden in the older
  messages too, each time they go out again; one you uncover shows from the next message on.
  What PolAnon recognises by itself stays hidden when you take it off your own list of words, and a
  name stays hidden in the whole conversation when one of the texts surely uses it for a person.

### The gateway for other tools

![The screen that connects Claude Code and other tools](desktop/docs/gateway.png)

"Claude Code and other tools" in the menu runs the engine's own gateway, `polanon.gateway`, inside the
program, and shows its address and key already written into the settings of Claude Code, n8n, Open WebUI
and LibreChat. It is off until you turn it on, and stops when the program closes.

- It serves one of the connections saved in the program at a time. Claude Code needs the one to
  Anthropic; the others need one that speaks the OpenAI API.
- It listens on `127.0.0.1` alone, port 8788 or another when that one is taken, and answers nobody
  without its random key. It refuses every call a web page makes. The gateway key lies in the credential
  store beside the API keys, and stands in clear text in the settings of the tools you paste it into. It
  opens the gateway only. No tool and no page gets the API key.
- It masks the messages and the results of tools that go to the AI. File names and code are masked only
  where the engine finds personal data. A request with an image, or with anything else it cannot mask, is
  refused. What a tool sends elsewhere by itself, such as telemetry, does not pass through it.
- Nothing of a request is kept or logged. The screen counts requests, and that is all.
- A Claude Pro or Max subscription is not supported. Claude Code can send a subscription's requests
  [through a gateway](https://code.claude.com/docs/en/llm-gateway), but
  [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance) do not let other developers'
  programs pass on a claude.ai sign-in. Whether a gateway on your own computer would be an exception they
  do not say, so the program uses an API key only.

### The tool without an AI

- The table of labels is in memory alone. A label shown once stands for the same value until the case
  ends, so an answer to a text you copied earlier comes back right. "Clear everything" ends the case:
  the text, the files and the labels are gone, and an old answer cannot be restored any more.
- A name known from the text or from any file is masked in all of them, and in the names of the files.
  A copy you downloaded before that is marked as changed. The names of files are read with the rules
  alone, so look at the name before you send a file.
- The files you add lie in a temporary directory, which is deleted when the program ends, also in the
  middle of masking. A program that is killed, or a computer that loses power, cannot do that: the
  files stay on the disk, as you added them, until PolAnon is started again. The next start deletes
  them. The directory is called `polanon-desktop-run-` and something, among the system's temporary
  files.
- The page is served on `127.0.0.1` only, under an address with a secret made for that run. The default
  browser gets an address that works once and for a minute; `--no-window` prints the one with the
  secret, so do not pass that on.
- One page works at a time. Open a second one, and the first stops and its files are deleted.

A text may have 200 000 characters and a file a million, about 400 pages: with the language model the
engine reads some 25 000 characters a second, so that is up to about ten seconds and a minute.

## Tests

```bash
pip install -e "apps/desktop[dev]"
python -m playwright install chromium
python -m pytest apps/desktop/tests
```

`test_ui.py`, `test_chat_ui.py` and `test_gateway_ui.py` drive the page in a browser, and the others need none. Add
`--browser chromium --browser firefox --browser webkit` to try all three. All data in them is invented. No
AI provider is called: `fake_ai.py` stands in for each, and the tests read what it received.

## Licence

`apps/` is licensed under the [GNU General Public License, version 3](LICENSE); the engine is MIT. The
name and logo PolAnon are not covered by the code licences. A contribution to `apps/` needs the
agreement `CONTRIBUTING.md` describes.
