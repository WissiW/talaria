<div align="center">

<img alt="Talaria" src="docs/images/orb.webp" width="168">

# Talaria

**Voice-driven computer use for Hermes Agent.**<br>
Say what you need, in any app, and watch it happen.

<a href="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml/badge.svg"></a>
<img alt="Version 0.19.0" src="https://img.shields.io/badge/version-0.19.0-3b6fe0">
<img alt="Hermes plugin" src="https://img.shields.io/badge/Hermes-plugin-3b6fe0">
<img alt="macOS, Windows, Linux" src="https://img.shields.io/badge/macOS%20·%20Windows%20·%20Linux-222">
<img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-222">

[Quick start](#quick-start) &nbsp;·&nbsp; [How it works](#how-it-works) &nbsp;·&nbsp; [Safety](#safety-and-privacy) &nbsp;·&nbsp; [Develop](#develop)

</div>

<br>

<p align="center"><img alt="The Talaria capsule: listening, hearing you, working, asking before it sends, answering" src="docs/images/capsule.png" width="500"></p>

Talaria is a plugin for [Hermes Agent](https://github.com/NousResearch/hermes-agent) and a small companion app,
**Talaria Live**. Together they let your agent see your screen and use your computer the way you do: it clicks,
types, opens apps and fills in forms, then tells you what it did. You talk to it, or type, from any app.

The thinking stays with Hermes: your model, your memory and your approval settings, with every session written into your
Hermes history. One exception: on a Mac, the Gemini Live voice [sees the screen and acts by itself](#choose-your-brain).

## Highlights

- **Works with the apps you have.** No integrations to install: it looks at the screen and uses the mouse and the keyboard.
- **Voice first, keyboard welcome.** A live voice that answers as it works, a voice that takes turns with you, or a text field; with no microphone, it goes on in writing. In English, French, Spanish and German.
- **Your agent, your model.** Any Hermes model that can read images drives it, on your own account.
- **Fast by design.** The steps it can foresee are planned in one go and run as one batch.
- **Asks before it matters.** Sending, publishing, paying, deleting, giving an access, starting your Hermes agent and dangerous
  commands wait for your yes; the banking and password apps it knows are off limits.
- **Asks which one instead of guessing.** Two places with the same name, three apps that can draw: the choices show up numbered. Say one, or click it.
- **Three ways in.** Call it from any app, ask from your window and read the answer at the top of the screen, or go through a Hermes conversation.
- **Hands over long jobs.** With your yes, your Hermes agent takes on a report or a whole inbox, and Talaria says when it is done.
- **Shows where it is.** Ask "Show me where the Export button is": a thin rainbow edge goes around it, and nothing is clicked.
- **Whole tables in one move.** Pastes a table into a spreadsheet at once, every value in its cell.

## Quick start

Talaria installs the same way on Mac, Windows and Linux. You need [Hermes Agent](https://hermesagent.com) 1.0.8 or later, and an
account or a key that pays for the model and, if you want one, for a live voice: Talaria itself is free.

1. In Hermes, install a plugin from GitHub and paste `otsoa-dubief/talaria/talaria` (the plugin lives in the
   `talaria` folder: the bare repository address does not work).
2. Open the Talaria page in Hermes Desktop and press **Install**. It turns on Hermes's `computer_use` and
   `browser` tools, gets what your system needs, then installs and opens Talaria Live.
3. On Windows and Linux, the page then gives you a line to paste into **Command Allowlist**, in Hermes's settings: without it, Hermes
   does not let Talaria use the mouse and the keyboard. It holds for every agent of that Hermes profile.

Or from a terminal, the same in two commands:

```sh
hermes plugins install otsoa-dubief/talaria/talaria --enable
hermes talaria app --open
```

Then press <kbd>⌃</kbd> <kbd>Space</kbd> (<kbd>Ctrl</kbd> <kbd>Space</kbd> on Windows and Linux) and talk. If these keys are
already taken, the Talaria page says so and lets you pick others.

To ask without leaving your window, hold them while you talk on a Mac; on Windows and Linux, press <kbd>Ctrl</kbd>
<kbd>Shift</kbd> <kbd>Space</kbd>, talk, then press them again. You carry on, and the answer comes at the top of your screen; one
about you, a mail or a message waits there for a click. An app, a site Talaria knows or the settings simply open.

- **Mac:** to be heard this way, Dictation must be on (System Settings → Keyboard). If not, type the request.
- **Windows and Linux:** Talaria does not write in the page behind yet: it offers to do it in front of you. These keys are its own
  in every app while it runs; its page lets you pick others, or none. Under Wayland, your desktop gives the keys and places the answer.

On a Mac, “Reply that Tuesday suits me” is written in the page or window you were looking at, behind what you are doing. Behind,
it fills empty boxes and presses the button that goes with them (Send, Reply, Publish, Post, Save, Search…). Before it presses, a card
shows you the exact text and the button's exact name, and waits for your yes. For any other button, or when the page speaks of money,
of deleting or of giving an access, it asks for your screen.

### Update

```sh
hermes plugins update talaria
hermes talaria app
```

The first brings the new version, the second puts it in the app, as does **Update** on the Talaria page. Restart Hermes to
refresh that page. The app works for one Hermes profile: the last one that installed or updated it. Hermes does not announce Talaria's new versions yet: look at the [changelog](CHANGELOG.md) from time to time. On
a Mac, macOS then asks for the permissions again: remove Talaria Live from each list with −, then add it back with +.

| System | Talaria Live | Notes |
|---|---|---|
| macOS 14 or later | Native Swift app, downloaded ready to use | Built by GitHub from this repository and [checked before it is installed](#what-talaria-installs-and-runs). It needs Screen Recording, Accessibility ("System & App Protection Override" since macOS 27.3) and Microphone; a small card guides you. |
| Windows 10 or later | Electron app | Electron is [downloaded and checked](#what-talaria-installs-and-runs). Gestures go through Hermes `computer_use`, whose driver Hermes installs on the way. Talaria looks at your main screen only, and cannot act in a window that runs as administrator (it says so). |
| Linux (X11, Wayland) | Electron app | As on Windows, with the same limit to your main screen. Pasting at once needs `wl-clipboard` or `xclip`; else it types. |

### Remove

On Talaria's page in Hermes, turn off **Open with the computer** (**Open with the Mac** on a Mac). Run `hermes plugins remove talaria`,
restart the computer, then delete Talaria's folder, with its settings and history: `%APPDATA%\Talaria` on Windows,
`~/.local/share/Talaria` on Linux, `~/Library/Application Support/Talaria` on a Mac, where the app is in
`~/Applications` (or `/Applications`, if you moved it). Hermes's `computer_use` and `browser` tools stay on.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/flow-dark.svg">
  <img alt="You ask Talaria Live; it sends the screen and your request to the Hermes brain, which answers with a batch of gestures; they are done in your apps, what changed is read back, and Talaria Live tells you what it did" src="docs/images/flow-light.svg" width="100%">
</picture>

1. **You ask.** The capsule appears, listens, and shows at once that it is on it. With nothing left to read it folds into its
   sphere (not on Linux), and opens again when it has something to show or when you point at it. The stop button stops the task
   first (or, in “Turn by turn”, its voice), then the session. A session you forget ends after two minutes, or when the computer locks.
2. **It looks.** Talaria reads the screen and the controls of the window in front.
3. **It plans.** Your Hermes model plans what it can foresee and sends it back as one batch of gestures, then looks again when the
   rest depends on what appears.
4. **It acts and checks.** Each gesture waits for what it targets. When one fails, or leaves a doubt, Talaria looks at the
   screen again before it answers.
5. **It tells you.** One short sentence, spoken or written, and the session lands in your Hermes history.

### Inside Hermes

| You type or say | What happens |
|---|---|
| “Book the 4 pm slot and tell Sarah” | Your agent hands the errand to Talaria (`talaria_do`), once you approve it in Hermes (with approvals off, it does not ask), and keeps the answer in the conversation |
| `/talaria on` | Live mode: the agent goes straight to it. It uses what you have connected first, then hands Talaria the whole errand, once you approve it in Hermes |
| `/talaria on`, then `/talaria guide on` | Guided mode: one action at a time, with a pause, so you can follow along |
| `hermes talaria setup` | Shows what Talaria needs turned on in Hermes; with `--apply`, turns it on (not the driver) |

## Choose your brain

Talaria is only as good as the model behind it: a strong one plans further and gets more right, a lighter one takes more steps.
Pick yours on the Talaria page in Hermes, with its thinking effort (`none` to `xhigh`).

Out of the box, the brain (GPT-5.4 mini) and the voice (GPT-Live) run on your Hermes subscription, within its
included usage; with no account or key for a live voice, it is “Turn by turn”. The brain can run on any other model your Hermes reaches, if it reads images: an API key, or a ChatGPT
subscription (`hermes auth add openai-codex`, then a model such as `gpt-6-luna`). With several API-key services, the effort was
tried on stand-ins, not on the real ones yet ([more](CHANGELOG.md#0183--2026-12-27)).

The voice is yours to pick too, on every system. The keys go in Hermes, under Settings → Plugins → Talaria:

- **GPT-Live** runs on your Nous account, with the voice chosen in Hermes. If Hermes is also signed in to ChatGPT or has
  an OpenAI key, run `hermes config set voice.gpt_live.auth nous` so that the call goes on Nous (it also applies to
  Hermes's own calls). Put an OpenAI API key in Talaria's settings, and it runs on that key instead (a ChatGPT subscription does not
  include it).
- **Gemini Live** runs on a Gemini API key, created at aistudio.google.com: put it there and the next session opens on it, unless you
  picked another voice on Talaria's page. On Windows and Linux it is the voice, and your model does the work. On a Mac it does the
  whole job: it hears, sees the screen and acts, without your agent or its memory; your model then serves requests from a Hermes
  conversation, or made with the shortcut held down. If its connection fails there, the session ends: it does not go on in writing.
- **Turn by turn** needs no key for a live voice. You speak, it answers aloud, then it listens again, ten seconds at most. Your Mac
  writes down what you say; on Windows and Linux, Hermes does. The answers are said by the voice set in Hermes, which counts there as
  it does for Hermes itself, on your Nous subscription for one. That voice is English until you pick another in Hermes. It is slower
  than a live voice, and does not hear you while it speaks or works: use the stop button or <kbd>Esc</kbd>. What somebody says in
  the room while it listens can be taken for a request: turn its microphone off before you talk to someone else.

On a Mac, GPT-Live and “Turn by turn” also answer about your calendar (“What do I have this afternoon?”) with no window opened.

<p align="center"><img alt="The sphere in four accent colours" src="docs/images/colors.webp" width="600"></p>

Pick the colour of the sphere: left on the theme's, it follows Hermes on Talaria's page and stays blue in the capsule. That page
also sets the voice you hear (with an OpenAI key or Gemini Live), whether it greets you, the keys that call it (under Wayland your
desktop decides), opening with the computer, and what is kept in Hermes. You can protect your own sites and apps there, on top of
the built-in ones: added at any time, removed only when no session is open. The history that profile keeps on this computer
can be read and erased there.

## Safety and privacy

Talaria acts in your real apps, with your real mouse when it needs it, so it is careful by default.

- **It waits for your yes.** Sending, publishing, paying, deleting, giving an access, starting your Hermes agent and
  dangerous commands wait for a click, or a yes said or typed after the question. No answer in a minute is a no; a question at
  the top of a Mac's screen, for what is done in the background, waits until the Mac locks or sleeps. Talaria knows these steps by
  the button's name, in English, French, Spanish or German, or by what your model says the click does: a button that neither
  gives away is clicked without a question. The question shows the whole text, to the letter, and your yes is for that text alone:
  if the message changes in between, nothing is sent and Talaria says so. Where it cannot read the box, it does not see such a change, and your yes still
  counts. A form, a command that is not word for word what you said, a site or somebody you did not name are shown
  for three seconds, for you to stop them. With Hermes's approvals off, only those three seconds and the questions about commands
  go away.
- **In live mode, without Talaria Live**, what your agent does itself with `computer_use` goes through Hermes's own approvals: with
  approvals off, nothing is asked. “Always” covers that very button, window and text only, and a call that holds two such steps is
  refused, as is a `computer_use` program. In a script for Hermes's browser (`browser_exec`)
  nothing holds these steps: the agent is only told to ask you first.
- **Nobody there, no errand.** An on-screen errand from a scheduled job, `hermes chat -q`, a webhook, an API call or another
  agent's helper is refused, whatever Hermes's approvals are set to. Other screen actions there follow Hermes's own settings.
- **Hermes's own approval.** On Windows and Linux, Hermes lets Talaria use the mouse and the keyboard once you have added its line to
  the Command Allowlist (or with approvals off). Talaria never writes that list and never answers for you: when Hermes refuses, it
  stops and says so. On the Mac, Talaria uses its own hands.
- **Four things it refuses**, whatever the setting: to open a password manager of its list, to act on a banking, payment or tax
  site of its list (you can add yours to both), to type a card number or an IBAN, and to tick “I'm not a robot” and the like for
  you, when Talaria recognises that box by its name. A number given box after
  box is not completed either, except in a spreadsheet; one you copied yourself can still be pasted. On Windows and Linux, a page
  already open is recognised only by its window's title: if that title does not name the bank, Talaria can act there and the
  picture can leave. Close such a page before you call Talaria.
- **Linked accounts.** If you linked an account in Hermes (Connectors page), Talaria reads its mail, calendar and files
  from a Hermes conversation, with nothing moving on screen. In Hermes Desktop, a send, a creation or a change in a live
  conversation first shows every value on Hermes's approval card, and "Always" covers that exact call only. Read the card itself: a
  system notification shows only the tool's name. A call that says it deletes, pays, shares or moves something, or that carries a
  file, is refused. So is any write where the card would be cut (the terminal, chat apps), or where Hermes would mask part of it (a
  phone number, a key) or answer it by itself (approvals off, `/yolo`).
- **Every click is checked.** The control under it is identified first. Where Talaria can tell that a message is waiting, a button
  that could send it waits for your yes, even with no name. Other buttons with no name may be shown for three seconds first (not
  with approvals off).
- **It takes a page at its word.** Talaria knows a button by the name the page gives it. A badly made or dishonest page can show
  “Cancel” and call it “Send”: the question then says “Send”.
- **You keep the controls.** Press <kbd>Esc</kbd>, say “stop” (not in “Turn by turn”) or press the shortcut again. On a Mac, simply take the mouse: what
  needs it waits up to 15 seconds for you to finish, then asks you.
- **What leaves your computer.** Nothing comes to us. A web search goes through Hermes.
  - To the model you chose, at each step: a picture of your screen, the controls of the window in front (on a Mac, also its title,
    what its fields hold, and the controls of an app you name), the names of your open apps, your request, the last ones with their
    answers, some of the text read on earlier screens, and what your Hermes agent knows about you (the head of its `USER.md` and
    `MEMORY.md`).
  - To the voice service you chose: your voice, what it reads out to you, the choices on screen and, on a Mac with GPT-Live, the
    last step done and the appointments you ask about (the model does not get their titles). Gemini Live on a Mac also gets, while
    the session is open, pictures of your screen, the controls of the window in front with what its fields hold, and what you type
    to it.
  - In “Turn by turn”: what it says goes to the voice set in Hermes. Your own voice stays on a Mac; on Windows and Linux it goes to the
    dictation set in Hermes, on this computer or online, and Talaria does not keep the recording.
  - A password app or a bank's page that Talaria recognises beside your window is taken out of the picture on a Mac; on Windows
    and Linux, no picture leaves while one is visible.
  - Asked from your window on a Mac: your voice stays on it, and your words go to the model. If they are about the window in front,
    its picture goes too, with its app, its title, and the names of the page's empty boxes and of the few buttons Talaria may press. When a question comes up at the top of the screen, the microphone opens by
    itself, ten seconds at most, for your “yes” or your “no”: this stays on your Mac too, and anything else is thrown away. It
    does not open while another app plays sound, nor when you cut the microphone.
  - Asked from your window on Windows and Linux: Hermes transcribes your voice, on this computer or online depending on its voice
    settings; the words go to the model, and Talaria does not keep the recording.
  - Asked from your window, on every system: what your agent knows about you goes only if it is needed. To show you where something
    is, if nothing has that very name, the model gets the names of the controls, with no picture and nothing of what is written in
    the fields.
- **Your numbers and passwords are covered first:** the card numbers, IBANs, keys and passwords Talaria recognises, in what it
  reads on your screen, on a page or in your agent's notes, and sometimes a number that looks like one. The model does not get a
  covered number: it can neither read it out to you nor type it, and it is told not to copy it.
  - On a Mac, the picture is read on the Mac and covered too; one that could not be read does not leave, and what there was no time
    to read is plain grey. Very small or pale text may be missed, a line that an edge hides in part, or a password shown in a
    window behind or in an app Talaria sees for the first times. On the only Intel Mac it was tried on (a slow virtual one, macOS
    15), a card number typed in four boxes was sometimes missed. For up to a minute after an install or a macOS update, Talaria
    works without a picture.
  - On Windows and Linux, the picture is covered only in the window in front, and only where the app declares its text: a
    number that is drawn, or shown in another window, leaves with it. No picture leaves while the title of a window holds one.
  - Not covered: what you say or type to Talaria, what your Hermes agent reads by itself, and the history of your sessions, on
    your computer.

### What Talaria installs and runs

Everything below stays on your computer unless it says otherwise. No telemetry, no account, no server of ours.

| | What | Where |
|---|---|---|
| **Network** | [What is listed above](#safety-and-privacy) goes to the brain model you picked, through Hermes's own provider, and to the voice service you picked (GPT-Live through your Hermes subscription or OpenAI key, Gemini Live, or the voice and dictation set in Hermes). A web search goes through Hermes's own `web_search`. When Nous refuses or does not answer, Talaria checks its portal. | Only while a session is open, or for a request made from your window |
| **Install, macOS** | Downloads Talaria Live already built (about 8 MB) from this repository's GitHub releases, where a [public workflow](.github/workflows/mac-app.yml) builds it, and installs it only if its SHA-256 is the one written in the plugin ([more](SECURITY.md#the-mac-app-you-download)). Apple has not signed it. If it cannot be downloaded, or if you changed the sources, your Mac builds it, once it has Apple's command line tools. It opens with your Mac, with no microphone and no brain running until you call it; turn that off on Talaria's page in Hermes or in System Settings → General → Login Items. | `~/Applications/Talaria Live.app` |
| **Install, Windows and Linux** | Downloads Electron once from its official GitHub release, at a pinned version checked against its SHA-256, and adds Talaria Live to the apps that start with your session (Windows: your user's Run key; Linux: XDG autostart). It keeps its brain, a Hermes process, running. The first time you ask from your window, or speak in “Turn by turn”, Hermes may install Whisper and download its model (about 150 MB), when it transcribes on this computer. No administrator rights. On a Linux system that restricts Chromium's sandbox (Ubuntu 24.04 is one), the app runs without that sandbox; it only loads its own files. | `%APPDATA%\Talaria`, `~/.local/share/Talaria` |
| **Hermes settings** | A first install turns on Hermes's `computer_use` and `browser` toolsets, and nothing else; on Windows and Linux it also runs `hermes computer-use install` when the driver is missing. An update never changes them again. | Your Hermes config |
| **Keys** | The keys are those of your Hermes profile, read there when a voice opens; the Gemini key does not follow a redirect to another address. What Talaria starts (the companion, the Mac app, your agent, the browser, the apps it opens) does not receive them. | Your Hermes profile |
| **Local link** | The app and the plugin talk over a Unix socket only your user can open (Windows: `127.0.0.1` with a random token in a file only your user can read). The app serves one Hermes profile: another one only learns whether it is busy, and can close it to take it over. | Talaria's folder |
| **Files it writes** | Its settings, which Hermes profile it works for, a short history of each session, and `trace.log`, to report a bug: what was decided and done, and when, with the names of the apps and of what was clicked. What you say or type, and what is searched or answered, is there by its length only, an address by its site, and keys are taken out. It stays on your computer unless you send it. A text Talaria pastes for you passes through the clipboard for about two seconds, then what you had copied is back. On a Mac it is marked as temporary and for this Mac only; on Windows and Linux it is not, a clipboard history may keep it, and a text you had copied comes back without its formatting. | `~/Library/Application Support/Talaria` (macOS), the folders above elsewhere |
| **Hermes data it uses** | Reads the head of your agent's `USER.md` and `MEMORY.md` when its brain starts, and at each session on a Mac, so the brain knows you. Writes to your agent's memory what you ask it to remember. Writes each session as a conversation in that profile's Hermes history (turn off with the `journal` setting); with `journal_one`, one long conversation, it also reads its last messages. | Your Hermes profile |
| **Hooks** | `pre_tool_call`: Hermes's approval for each on-screen errand, refused where nobody can say yes; the safety rails on Talaria's own work (on every conversation with `guard_scope: everywhere`); no protected app or site for the agent Talaria hands work to; no screen tools for an agent called with the shortcut held down; the card, or the refusal, for the writes of a linked account, in Talaria's own work only. `transform_tool_result`: a `computer_use` screenshot of a protected site or app is kept from that agent. `post_tool_call`: remembers the last screenshot, to check the next click against it, and what was typed, pasted or pressed since the last send, so that a yes is for that very text. `pre_llm_call`: adds the live-control rules after `/talaria on` (or always, with `always_on`), and recognises an agent called with the shortcut held down. `on_session_finalize`: forgets that conversation's live-mode state. `pre_transcription`: gives Hermes this computer's language for what you say on Windows and Linux, from your window or in “Turn by turn”, unless Hermes is set to a language other than English, its default. | Hermes |
| **macOS permissions** | Screen Recording, Accessibility and Microphone, given by you in System Settings. Speech Recognition, the first time you hold the shortcut or speak in “Turn by turn”: it is done on your Mac, and so is hearing your “yes” or “no” (macOS 14.2 or later). Calendars, at your first question about yours: macOS calls it full access, Talaria only reads. Local Network, for the voice, if macOS asks. While a session is open, or a frame shows you where something is, it watches your mouse and keyboard, only to step back when you take over, to stop on Esc, and to notice a key you press where a command of its own waits. It reads the address of the page in front through Accessibility (from the browser itself only where macOS already allows it), to refuse banking, payment, tax and password-manager sites, and the ones you added. | macOS privacy settings |

## Develop

```sh
python -m pytest -q tests          # Python 3.11+, with pytest and pyyaml
scripts/check_mac.sh               # builds the Mac app and runs its self-tests
cd talaria/companion && npm test   # the Windows and Linux app (Node 22)
hermes plugins validate talaria    # Hermes's own checks
```

CI runs the tests on Ubuntu and Windows (Python 3.11 and 3.13) and installs and self-tests the companion app on
both, with a stand-in brain (on Linux, on a virtual screen). A change to the Mac app is built and self-tested on a Mac.
The Mac app people download comes from another workflow, run by hand for each version: `scripts/mac_release.py` says how.

The plugin is in `talaria/`, with the Mac app (Swift) in `app/`, the Windows and Linux app (Electron) in `companion/` and the page in
Hermes in `desktop/`. [AGENTS.md](AGENTS.md) says where the rest is.

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Found a security issue? See [SECURITY.md](SECURITY.md).

<details>
<summary><b>Hermes internals Talaria relies on</b></summary>

<br>

Where Hermes's plugin API falls short, Talaria imports a Hermes module directly. Each import is loaded only when used, so a Hermes
update can turn a feature off but never stop the plugin from loading. `hermes plugins validate` lists them as private imports.

| Hermes module | What for | If it disappears |
|---|---|---|
| `agent.auxiliary_client.resolve_provider_client` | The brain's model client, with tool calls and streaming (`ctx.llm` has neither) | The brain stops with a clear message |
| `model_tools.get_tool_definitions` | Schemas of web search and memory (`ctx.inventory()` gives names only); on Windows and Linux, also loads `computer_use` | Mac: the brain works without those tools. Windows and Linux: Talaria says it cannot act, and stops |
| `tools.calls.handle_function_call` (`model_tools` in an older Hermes) | Batches go through Hermes's full tool path (hooks, approvals) | Falls back to the public `ctx.dispatch_tool` |
| `tools.context.is_interrupted` | Stop pressed in Hermes stops a batch or an errand | Stop from the capsule still stops an errand, not a batch |
| `hermes_cli.config.load_config` | Hermes's approval mode, allowed commands, voice, dictation language and toolsets | Talaria asks as if approvals were on; no GPT-Live voice on a Nous account |
| `agent.models_dev.get_model_capabilities` | Offers only models that see images | Every model is offered |
| `speech.voice.live.gpt_live_status`, `speech.voice.live_engines` (`create_live_session`, `release_live_session`) | GPT-Live on a Nous account, all of it in `talaria/nous_voice.py` | That voice is unavailable; the others still work |
| `agent.secret_scope`, `hermes_cli.urllib_security.open_credentialed_url` | A live voice on the keys of the Hermes profile | A live voice on a key is unavailable; “Turn by turn” still works |
| `tools.computer_use.cua_backend_capture._linux_x11_active_window_id` | On X11, which window you were in when you asked from it | Talaria asks you to open it, instead of offering to do it in front of you |
| `agent.message_sanitization.reasoning_replay_route` | Which services want the model's thoughts back between two steps | They may refuse the next step |
| `providers.get_provider_profile`, `agent.anthropic_adapter` (`_supports_adaptive_thinking`, `_thinking_kwargs`) | How each service writes the thinking effort | Some services ignore the effort |
| `hermes_constants` (`get_hermes_home`, `hermes_home_key`, `profile_name_for_home`) | Where `USER.md` and `MEMORY.md` are, and which profile the app works for | The brain starts without them; the app is tied to no profile |
| `hermes_cli.plugin_provider_requests.credentialed_provider_request` | The hour the Nous quota comes back (declared with `requires_auth: [nous]`) | The message gives no hour |
| `agent.nous_rate_guard.nous_rate_limit_remaining` | Tells a used-up Nous quota from a missing access | The message speaks of the access |
| `gateway.session_context.get_session_env`, `gateway.session_finite.is_finite_turn` | Whether somebody is there to say yes to an on-screen errand | The process's own environment is read instead |
| `persistence_assembly`, `persistence.conversation.*` | Writes the session into a Hermes conversation | The session is not journaled |
| `approval.gate.is_approval_bypass_active`, `gateway.session_finite.unattended_turn`, `hermes_cli.config.load_config`, `agent.redact.redact_sensitive_text` | Sees when Hermes would answer or mask a linked-account card by itself | Linked-account sends, creations and changes are held |

</details>

## Thanks

- [WissiW](https://github.com/WissiW): the Windows text fixes (#4), faster app launches on Windows and Linux (#9), a microphone
  closed at once when you stop early (#10), negative numbers (#13), clicks in the right place on high-density Windows screens (#14),
  the idea of the calendar (#15), linked accounts (#16, #17), Esc that stops a drag (#20), Windows apps that run as administrator
  (#22), screen readers (#23), the report behind the security advisory
  [GHSA-mj5m-39jp-73vg](https://github.com/otsoa-dubief/talaria/security/advisories/GHSA-mj5m-39jp-73vg), and testing
  on Windows 11.

Built at [Taskaway](https://www.taskaway.fr), an AI agency in Rouen, France.

## License

Copyright © 2026 Otsoa Dubief. Released under the [GNU Affero General Public License v3.0](LICENSE).

You may use, study, change and share Talaria. If you ship a modified version, or run one for others over a network,
offer its source code under the same license.
