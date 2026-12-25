<div align="center">

<img alt="Talaria" src="docs/images/orb.webp" width="168">

# Talaria

**Voice-driven computer use for Hermes Agent.**<br>
Say what you need, in any app, and watch it happen.

<a href="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml/badge.svg"></a>
<img alt="Version 0.17.1" src="https://img.shields.io/badge/version-0.17.1-3b6fe0">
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

The thinking stays with Hermes. Talaria uses your model, your memory and your approval settings, and writes every
session into your Hermes history.

## Highlights

- **Works with the apps you have.** No integrations to install: it looks at the screen and uses the mouse and the keyboard, as you do.
- **Voice first, keyboard welcome.** A live voice that answers as it works, or a text field when you would rather type.
- **Your agent, your model.** Any Hermes model that can read images drives it, on your own account.
- **Fast by design.** A whole task is planned in one go and run as one batch; it reacts the instant you ask.
- **Asks before it matters.** Sending, publishing, paying, deleting, giving an app or a site access, starting your Hermes
  agent and dangerous commands wait for your yes; banking and password apps are off limits.
- **Asks which one instead of guessing.** Two places with the same name, three apps that can draw: the choices show up numbered in the capsule. Say "the second one", say its name, or click it.
- **Three ways in.** Call it from any app with the shortcut, hold the shortcut and talk to have it done in the background (Mac), or hand it an errand from a Hermes conversation.
- **Whole tables in one move.** Pastes a table into a spreadsheet at once, every value in its cell.

## Quick start

**Before you start**

- [Hermes Agent](https://hermesagent.com). Its desktop app needs a Mac with Apple silicon or Windows 11 (22H2 or later). On an
  Intel Mac or Windows 10, install Hermes from the terminal.
- **An account that pays for the model and the voice.** Talaria itself is free and open source; what it uses is not always: a paid
  Nous account covers both, within its usage limits, or bring your own [model](#choose-your-brain) and a Gemini or OpenAI key for the voice.
- **On a Mac,** macOS 14 or later. A small card guides you through three permissions. To hold the shortcut and talk, Dictation must
  be on (System Settings → Keyboard).

**Install**

1. In Hermes, install a plugin from GitHub and paste `otsoa-dubief/talaria/talaria` (the plugin lives in the
   `talaria` folder: the bare repository address finds nothing to install).
2. Open the Talaria page in Hermes and press **Install**. That one press does the rest: it turns on Hermes's
   `computer_use` and `browser` tools, gets what your system needs (on a Mac, the app already built, checked before it
   is installed; on Windows and Linux, the driver `computer_use` acts through), then installs and opens Talaria Live.

Or from a terminal, the same in two commands:

```sh
hermes plugins install otsoa-dubief/talaria/talaria --enable
hermes talaria app --open
```

Then press <kbd>⌃</kbd> <kbd>Space</kbd> (<kbd>Ctrl</kbd> <kbd>Space</kbd> on Windows and Linux) and talk.
On a Mac, hold it while you talk and carry on: the answer comes at the top of your screen. “Reply that Tuesday suits me”
is written in the page you were looking at, behind what you are doing. Behind, it fills empty boxes and presses Send, Reply,
Publish, Comment, Save, Add or Search, or the “OK” of the box it has just filled. Before it presses, a card shows you the
exact text, the title or question above the button and its exact name, and waits for your yes. For any other button, to tick
a box, or when the page speaks of money, of deleting or of giving an access there, it asks for your screen.

### Update

```sh
hermes plugins update talaria
hermes talaria app
```

Both are needed: the first brings the new version, the second puts it in the app. With the GPT-Live voice on your Nous
account, an app older than its plugin starts without the voice until you update it too. Restart Hermes to refresh its Talaria
page. Hermes does not announce new versions of a plugin installed from GitHub yet, so look at the
[changelog](CHANGELOG.md) from time to time. After an update on a Mac, macOS may ask for the permissions again: remove
Talaria Live from the list with −, then add it back with +.

| System | Talaria Live | Notes |
|---|---|---|
| macOS 14 or later | Native Swift app, downloaded already built | GitHub builds it from the plugin's own sources; it is [checked before it is installed](#what-talaria-installs-and-runs). Apple does not vouch for it: it has no Apple Developer signature. When it does not come, or when you changed the sources, your Mac builds it with Apple's command line tools. It needs Screen Recording, Accessibility ("System & App Protection Override" since macOS 27.3) and Microphone, and again after each update; a small card guides you through System Settings. macOS ties them to that exact build, so no other program can pass itself off as Talaria to inherit them. |
| Windows 10 or later | Electron app | Electron is downloaded and its checksum verified. Gestures go through Hermes `computer_use`, whose driver Hermes installs on the way. |
| Linux (X11, Wayland) | Electron app | Same as Windows. |

### Remove

1. On Talaria's page in Hermes, turn off **Open with the Mac** (**Open with the computer** on Windows and Linux).
2. Close Talaria Live: on a Mac, **Quit Talaria Live** in the menu of its wing, at the top of the screen; on Windows and Linux, restart the computer.
3. Run `hermes plugins remove talaria`.
4. Delete the app (`~/Applications/Talaria Live.app` on a Mac) and Talaria's folder, which holds its settings, the history of your
   sessions and its Gemini key if you gave it one: `~/Library/Application Support/Talaria` on a Mac, `%APPDATA%\Talaria` on Windows,
   `~/.local/share/Talaria` on Linux.

Hermes keeps the conversations Talaria wrote there, and its `computer_use` and `browser` tools stay on: `hermes tools disable
computer_use browser` turns them off. On a Mac, remove Talaria Live from the permission lists with −.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/flow-dark.svg">
  <img alt="You ask Talaria Live; it sends the screen and your request to the Hermes brain, which returns a batch of gestures; Talaria Live clicks and types in your apps, sees what changed, and tells you what it did" src="docs/images/flow-light.svg" width="100%">
</picture>

1. **You ask.** The capsule appears, listens, and shows at once that it is on it. With nothing left to read it folds
   into its sphere, and opens again as soon as Talaria says, asks or does something, or when you point at it. A question
   stays until you answer, an error until you close it, and the stop button stops the task first, then the session.
   (On Linux the capsule does not fold, and an error that ends the session closes by itself.)
2. **It looks.** Talaria reads the screen and the controls of the window in front.
3. **It plans.** Your Hermes model plans the whole task and sends it back as a single batch of gestures.
4. **It acts and checks.** Each gesture waits for what it targets. When one fails, or leaves a doubt, Talaria looks at the
   screen again before it answers.
5. **It tells you.** One short sentence, spoken or written, and the session lands in your Hermes history.

### Inside Hermes

| You type or say | What happens |
|---|---|
| “Book the 4 pm slot and tell Sarah” | Your agent hands the errand to Talaria (`talaria_do`), once you approve it in Hermes (with approvals off, it does not ask), and keeps the answer in the conversation |
| `/talaria on` | Live mode: the agent goes straight to it. It uses what you have connected first, then hands Talaria the whole errand, once you approve it in Hermes |
| `/talaria guide on` | Guided mode: one action at a time, with a pause, so you can follow along |
| `hermes talaria setup` | Shows what Talaria needs turned on in Hermes |

## Choose your brain

Talaria is only as good as the model behind it. The model decides what to do on screen: a strong one plans a whole
task in one go and gets it right; a lighter one takes more steps. Pick yours on the Talaria page in Hermes, along with
its thinking effort (`none` to `xhigh`, on its own line of the page's settings).

Out of the box, the brain (GPT-5.4 mini) and the voice (GPT-Live) run on your Hermes subscription, within its
included usage. The brain can run on any other model your Hermes reaches: an API key, or a ChatGPT subscription
(`hermes auth add openai-codex`, then a model such as `gpt-6-luna`).

The voice is yours to pick too, on every system:

- **GPT-Live** runs on your Nous account, with the voice chosen in Hermes. If Hermes is also signed in to ChatGPT or has
  an OpenAI key, run `hermes config set voice.gpt_live.auth nous` so that the call goes on Nous (it also applies to
  Hermes's own calls). To run it on an OpenAI API key instead (a ChatGPT subscription does not include it), save the key with
  `hermes config set VOICE_TOOLS_OPENAI_KEY <your key>`, then run
  `hermes config set plugins.entries.talaria.settings.rtc_auth api_key`.
- **Gemini Live** runs on a Gemini API key: create one at aistudio.google.com, run
  `hermes config set GEMINI_API_KEY <your key>`, then pick Gemini Live on the Talaria page.

<p align="center"><img alt="The sphere in four accent colours" src="docs/images/colors.webp" width="600"></p>

Pick the colour of the sphere and the capsule, or let it follow your theme.

On Talaria's page in Hermes you also choose the voice you hear (with an OpenAI key or Gemini Live), whether it greets you, the keys that call it (under
Wayland your desktop decides), opening with the computer, and what is kept in Hermes. You can protect your own
sites and apps there, on top of the built-in ones: added at any time, removed only when no session is open. The
history kept on this computer can be read and erased there.

## Safety and privacy

Talaria acts in your real apps, with your real mouse when it needs it, so it is careful by default.

- **It waits for your yes.** Sending, publishing, paying, deleting, giving an access, starting your Hermes agent and
  dangerous commands wait for your yes: a click, or a yes said or typed after the question. No answer in a minute is a no;
  a question at the top of the screen, for what Talaria does in the background, waits instead. Talaria knows them by the
  button's name, in English, French, Spanish or German, or by what your model says the click does: a button that neither
  gives away is clicked without a question. A form, a command Talaria wrote itself in a terminal, a site you did not name
  and somebody you did not name are shown for three seconds, for you to stop them. Turn approvals off in Hermes and only
  those three seconds and the questions about commands go away. What your Hermes agent does itself in live mode, without
  Talaria Live, goes through Hermes's own approvals when it uses `computer_use`, for the buttons whose name says it, or
  whose window asks it. A `computer_use` program is refused there: it cannot be read before it runs. In a script for
  Hermes's browser (`browser_exec`) nothing holds these steps: the agent is only told to ask you first.
- **Nobody there, no errand.** An on-screen errand from a scheduled job, `hermes chat -q`, a webhook, an API call or
  another agent's helper is refused, whatever Hermes's approvals are set to. Other screen actions there follow Hermes's
  own settings for runs nobody watches.
- **Hermes's own question.** On Windows and Linux, Hermes asks before Talaria uses the mouse and the keyboard. The capsule
  asks you once a session, in Talaria's own words, and Hermes gets your answer; a yes covers Hermes's desktop questions
  until the session ends. With approvals off, Hermes asks nothing. On the Mac, Talaria uses its own hands.
- **Three things it never does**, whatever the setting: open a password manager or act on a banking, payment or tax
  site of its list (you can add yours), or type a card number or an IBAN. One you copied yourself can still be pasted.
- **Linked accounts.** If you linked an account in Hermes (Connectors page), Talaria reads its mail, calendar and files
  from a Hermes conversation, with nothing moving on screen. In Hermes Desktop, a send, a creation or a change in a live
  conversation first shows every value Talaria received on Hermes's approval card, and "Always" covers that exact call
  only. Open the card rather than answering a system notification, which shows only the tool's name. A call that says it
  deletes, pays, shares or sends a file is refused, unless its name says it sends a message, which gets the card: Talaria goes by the tool's name and the values it is given, so read
  the card. Any write is refused too where the card would be cut (the terminal, chat apps), where Hermes would mask part
  of it (a phone number, a key) or where Hermes would answer it by itself (approvals off, `/yolo`).
- **Every click is checked.** The control under a click is identified first. One that could send what you wrote waits for
  your yes, even when it has no name. Others with no name are shown for three seconds, for you to stop them (not with
  approvals off): on a Mac, a button of a dialog, a menu or a toolbar; on Windows and Linux, a spot where nothing is known.
- **It takes a page at its word.** Talaria knows a button by the name the page gives it, not by the word painted on it. A badly
  made or dishonest page can show “Cancel” and call it “Send”: the question then says “Send”.
- **You keep the controls.** Say “stop”, press the shortcut again, or simply take the mouse on a Mac: whatever
  needs it waits until you are done. Opening an app or pressing a button there leaves your pointer alone.
- **What leaves your computer:** at each step, the model you chose gets a picture of your screen, the names of the
  controls on it, your request, and what your Hermes agent knows about you (the head of its `USER.md` and `MEMORY.md`).
  Your voice goes to the voice service you chose, with the answers and questions it reads out to you; Gemini Live on a Mac also gets, for as long as the session is
  open, pictures of your screen, the names of the controls and what you type to it. A password app or a bank's page beside your window is taken out of the picture on a Mac; on Windows
  and Linux, no picture leaves while one is visible. A web search goes through Hermes. On a Mac, with the shortcut held down,
  your voice stays on your Mac; your request goes to the model you chose. When a question comes up at the top of the screen, the
  microphone opens by itself, ten seconds at most, for your “yes” or your “no”: this stays on your Mac too, and anything else is
  thrown away. It does not open while another app plays sound, nor when you cut the microphone. If the request is about the window in front, its
  picture goes too, with the names of the empty boxes of the whole page, even those you have to scroll to, and of the few
  buttons Talaria may press there. What your agent knows about you goes only if it is needed. Nothing comes to us.
- **Your numbers and passwords are covered first:** the card numbers, IBANs, keys and passwords Talaria recognises, in what
  it reads on your screen, on a page or in your agent's notes. A number that looks like one of them may be covered too.
  Talaria can neither read a covered number out to you, nor copy it, nor type it.
  - On a Mac, the picture is read on the Mac and covered too. Very small or pale text may be missed, and so may a line that an
    edge hides in part. A password shown in a field is covered in the window in front; in a window behind, or the first times
    Talaria looks at an app, it may be missed. What there was no time to read is covered in plain grey, and a picture that
    could not be read does not leave. On the only Intel Mac it was tried on (a slow virtual one, macOS 15), a card number typed
    in four boxes was sometimes missed. For up to a minute after an install or a macOS update, Talaria works without a picture
    while the Mac gets ready to read it.
  - On Windows and Linux, the picture is covered only in the window in front, and only where the app declares its text: a
    number that is drawn, or shown in another window, leaves with it. No picture leaves while the title of a window holds one.
  - Not covered: what you say or type to Talaria, and what your Hermes agent reads by itself. The history of your sessions,
    on your computer, keeps the numbers whole.

### What Talaria installs and runs

Everything below stays on your computer unless it says otherwise. No telemetry, no account, no server of ours.

| | What | Where |
|---|---|---|
| **Network** | During a session: the screenshot, the names of on-screen controls and of the open apps, and your request go to the brain model you picked, through Hermes's own provider. Your voice, and what Talaria reads out to you, go to the voice service you picked (GPT-Live through your Hermes subscription or OpenAI key, or Gemini Live). On a Mac with GPT-Live, when you ask about your calendar, that service also gets the appointments it reads out to you; the brain model is not given their titles. A web search goes through Hermes's own `web_search`. | Only while a session is open, or for a request made with the shortcut held down |
| **Install, macOS** | The page's **Install** and **Update**, and `hermes talaria app`, download Talaria Live already built (about 7 MB) from this repository's releases, over HTTPS, from `github.com` and the `githubusercontent.com` hosts it hands files over to, nowhere else. A [public workflow](.github/workflows/mac-app.yml) builds it on GitHub. The plugin says in `talaria/app/prebuilt.json` which sources and commit gave that file, its size and its SHA-256: it is taken only if your copy's sources are those very ones, and a file that differs is deleted, the app you had left as it was. This proves it is the published file; [where it was built](SECURITY.md#the-mac-app-you-download) is for you to check. Its signature is an ad-hoc one, unknown to Apple. If macOS puts its quarantine mark on it, the mark stays and the app is not installed. When your sources are others, your Mac builds the app from them with Apple's command line tools, and a first install opens Apple's own installer window (`xcode-select --install`) if they are missing. When the download fails or is refused, your Mac builds it too if it has those tools; otherwise nothing is installed and you are told why. You can always build it yourself: `bash ~/.hermes/plugins/talaria/app/build.sh` (`build.sh /Applications` if your app is there). To keep the app you built, run this line again after each update of the plugin: **Update** and `hermes talaria app` put the downloaded app in place of one built on your Mac, and macOS then asks for the permissions again. It opens with your Mac, through Apple's own login item: silent, with no microphone and no brain running until you call it. Turn that off on Talaria's page in Hermes or in System Settings → General → Login Items; it never turns itself back on. | `~/Applications/Talaria Live.app` |
| **Install, Windows and Linux** | Downloads Electron once from its official GitHub release, at a pinned version checked against its SHA-256, and adds Talaria Live to the apps that start with your session (Windows: your user's Run key; Linux: XDG autostart). It starts its brain, a Hermes process, at once and keeps it running. No administrator rights. On a Linux system that restricts Chromium's sandbox (Ubuntu 24.04 is one), the app runs without that sandbox; it only loads its own files. | `%APPDATA%\Talaria`, `~/.local/share/Talaria` |
| **Hermes settings** | A first install (the page's **Install**, or `hermes talaria app`) turns on Hermes's `computer_use` and `browser` toolsets, and nothing else; on Windows and Linux it also runs `hermes computer-use install` when the driver is missing. An update never changes them again. `hermes talaria setup --apply` does the same on its own; without `--apply` it only shows what it would change. | Your Hermes config |
| **Keys** | The Gemini key comes from Talaria's own file or from Hermes, and does not follow a redirect to another address. What Talaria starts (the companion, the Mac app, your agent, the apps it opens) does not receive the keys in Hermes's environment. One exception: on Windows, a page is opened by the system, and a browser that was not running yet may receive them. | Hermes and Talaria's folder |
| **Local link** | The app and the plugin talk over a Unix socket only your user can open (Windows: `127.0.0.1` with a random token in a file only your user can read). | Talaria's folder |
| **Files it writes** | Its settings, a short history of each session, and `trace.log`: what was decided and done, and when, to report a bug. What you say or type, and what is searched or answered, is there by its length only, an address by its site, and keys are taken out. It never leaves your computer unless you send it. On a Mac, a text Talaria pastes for you passes through the clipboard for about two seconds, marked as temporary and for this Mac only; then what you had copied is back. | `~/Library/Application Support/Talaria` (macOS) |
| **Hermes data it uses** | Reads the head of your agent's `USER.md` and `MEMORY.md` each time its brain starts, so the brain knows you. Writes to your agent's memory what you ask it to remember. Writes each session as a conversation in your Hermes history (turn off with the `journal` setting). | Your Hermes profile |
| **Desktop approvals** | In a Talaria session on Windows and Linux, Hermes's question about `computer_use` becomes one question in the capsule, in Talaria's words (`set_approval_callback`), and your answer goes back to Hermes for the whole session; without one, it is a no. Hermes's hard blocks and `approvals.deny` rules apply first. | That session only |
| **Hooks** | `pre_tool_call` applies the safety rails to screen actions in Talaria's own work, refuses an on-screen errand where nobody can say yes, refuses to the agent Talaria hands work to a screen action on a protected app and a browser call that names a protected site (in every conversation only if you set `guard_scope: everywhere`), keeps the screen tools from an agent called with the shortcut held down, and shows you or holds the writes of a linked account (in Talaria's own work only, whatever `guard_scope` says); `transform_tool_result` keeps from the agent Talaria hands work to a `computer_use` screenshot that shows a protected site or app; `post_tool_call` remembers the last `computer_use` screenshot, to check the next click against it; `pre_llm_call` adds the live-control rules after `/talaria on` (or always, with `always_on`), and recognises an agent called with the shortcut held down by the last line of its order; `on_session_finalize` forgets that conversation's live-mode state. | Hermes |
| **macOS permissions** | Screen Recording, Accessibility ("System & App Protection Override" since macOS 27.3) and Microphone, given by you in System Settings. Speech Recognition, asked the first time you hold the shortcut: it is done on your Mac. From then on, a question at the top of the screen opens the microphone by itself, ten seconds at most, to hear “yes” or “no” (macOS 14.2 or later). Calendars, read only, asked with GPT-Live at your first question about your calendar. While a session is open, it watches your mouse and keyboard, only to step back when you take over, to stop on Esc, and to notice a key you press where a command of its own waits. It asks browsers for the address of the page in front, to refuse banking, payment, tax and password-manager sites, and the ones you added. | macOS privacy settings |

## Develop

```sh
python -m pytest -q tests          # Python 3.11+, with pytest and pyyaml
scripts/check_mac.sh               # builds the Mac app and runs its self-tests
cd talaria/companion && npm test   # the Windows and Linux app (Node 22)
hermes plugins validate talaria    # Hermes's own checks
```

CI runs the tests on Ubuntu and Windows (Python 3.11 and 3.13) and installs and self-tests the companion app on both.
The Mac app people download comes from another workflow, run by hand for each version: `scripts/mac_release.py` says how.

| Folder | What it holds |
|---|---|
| `talaria/` | The Hermes plugin: tools, `/talaria`, `hermes talaria …`, the brain and the safety rails |
| `talaria/app/` | Talaria Live for macOS, in Swift, with no dependency |
| `talaria/companion/` | Talaria Live for Windows and Linux, in Electron |
| `talaria/dashboard/`, `talaria/desktop/` | The Talaria page in Hermes |
| `tests/` | Tests that need no Hermes, screen or model |

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Found a security issue? See [SECURITY.md](SECURITY.md).

<details>
<summary><b>Hermes internals Talaria relies on</b></summary>

<br>

Hermes's plugin API does not cover everything Talaria needs yet. Where it falls short, Talaria imports a Hermes module
directly. Each import is loaded only when used and has a fallback, so a Hermes update can turn a feature off but never
stop the plugin from loading. `hermes plugins validate` lists them as private imports.

| Hermes module | What for | If it disappears |
|---|---|---|
| `agent.auxiliary_client.resolve_provider_client` | The brain's model client, with tool calls and streaming (`ctx.llm` has neither) | The brain stops with a clear message |
| `model_tools.get_tool_definitions` | Schemas of web search and memory, so the brain can call them (`ctx.inventory()` gives names only) | The brain works without those tools |
| `tools.calls.handle_function_call` | Batches go through Hermes's full tool path (hooks, approvals) | Falls back to the public `ctx.dispatch_tool` |
| `tools.context.is_interrupted` | Stop pressed in Hermes stops a batch | Stop from the capsule still works |
| `hermes_cli.config.load_config`, `reload_env` | Hermes's approval mode and its voice settings | Talaria asks as if approvals were on; no GPT-Live voice |
| `agent.models_dev.get_model_capabilities` | Offers only models that see images | Every model is offered |
| `speech.voice.live` (`gpt_live_status`, `GPT_LIVE_VOICES`), `speech.voice.live_engines` (`create_live_session`, `release_live_session`), `speech.voice.gemini_live` (`GEMINI_LIVE_VOICES`, `resolve_gemini_live_api_key`), `agent.secret_scope.get_secret`, `hermes_cli.urllib_security.open_credentialed_url` | Live voice on the user's own Hermes accounts | Live voice is unavailable; typing still works |
| `hermes_cli.plugin_provider_requests.credentialed_provider_request` | The hour the Nous quota comes back (declared with `requires_auth: [nous]`) | The message gives no hour |
| `agent.nous_rate_guard.nous_rate_limit_remaining` | Tells a used-up Nous quota from a missing access | The message speaks of the access |
| `tools.computer_use.tool.set_approval_callback`, `tools.approval` (`get_current_session_key`, `clear_session`) | On Windows and Linux, Hermes's question about the mouse and the keyboard, once a session in the capsule | The capsule cannot show that question |
| `gateway.session_context.get_session_env`, `gateway.session_finite.is_finite_turn` | Whether somebody is there to say yes to an on-screen errand | The process's own environment is read instead |
| `persistence_assembly`, `persistence.conversation.*` | Writes the session into a Hermes conversation | The session is not journaled |
| `approval.gate.is_approval_bypass_active`, `gateway.session_finite.unattended_turn`, `hermes_cli.config.load_config`, `agent.redact.redact_sensitive_text` | Sees when Hermes would answer or mask a linked-account card by itself | Linked-account sends, creations and changes are held |

</details>

## Thanks

- [WissiW](https://github.com/WissiW): the Windows text fixes (#4), faster app launches on Windows and Linux (#9),
  negative numbers that keep their minus sign (#13), clicks in the right place on high-density Windows screens (#14), linked
  accounts read without the screen and written to with a card (#16, #17), the report behind the security advisory
  [GHSA-mj5m-39jp-73vg](https://github.com/otsoa-dubief/talaria/security/advisories/GHSA-mj5m-39jp-73vg), and testing
  on Windows 11.

## License

Copyright © 2026 Otsoa Dubief. Released under the [GNU Affero General Public License v3.0](LICENSE).

You may use, study, change and share Talaria. If you ship a modified version, or run one for others over a network,
offer its source code under the same license.
