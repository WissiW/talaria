<div align="center">

<img alt="Talaria" src="docs/images/orb.webp" width="168">

# Talaria

**Hands for your Hermes agent.**<br>
Press <kbd>⌃</kbd> <kbd>Space</kbd> in any app, say what you need, and watch it happen.

<a href="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml/badge.svg"></a>
<img alt="Version 0.14.0" src="https://img.shields.io/badge/version-0.14.0-3b6fe0">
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

- **Works in every app.** No integrations to install. If you can do it with a mouse and a keyboard, so can Talaria.
- **Voice first, keyboard welcome.** A live voice that answers as it works, or a text field when you would rather type.
- **Your agent, your model.** Any Hermes model that can read images drives it, on your own account.
- **Fast by design.** A whole task is planned in one go and run as one batch; it reacts the instant you ask.
- **Asks before it matters.** Sends, payments and deletions wait for your yes; banking and password apps are off limits.
- **Two ways in.** Call it from any app with the shortcut, or hand it an errand from a Hermes conversation.
- **Goes deep where it helps.** Builds 3D scenes in Blender through Blender's own Python, and pastes whole tables
  into spreadsheets in one move.

## Quick start

From the Talaria page in Hermes, press **Install**. Or from a terminal:

```sh
hermes plugins install otsoa-dubief/talaria/talaria
hermes talaria setup --apply    # turns on computer_use and browser in Hermes
hermes talaria app --open       # installs and opens Talaria Live
```

Then press <kbd>⌃</kbd> <kbd>Space</kbd> (<kbd>Ctrl</kbd> <kbd>Space</kbd> on Windows and Linux) and talk.

| System | Talaria Live | Notes |
|---|---|---|
| macOS 14 or later | Native Swift app, built on your Mac | Needs the command line tools: `xcode-select --install`. macOS asks for Screen Recording, Accessibility and Microphone. |
| Windows 10 or later | Electron app | Electron is downloaded and its checksum verified. Gestures go through Hermes `computer_use`: `hermes computer-use install`. |
| Linux (X11, Wayland) | Electron app | Same as Windows. |

## How it works

```mermaid
flowchart LR
    You(["You<br/>voice or text"]) --> Live["Talaria Live<br/>capsule + live voice"]
    Live -- "screen, request" --> Brain["Hermes brain<br/>your model, memory, approvals"]
    Brain -- "one batch of gestures" --> Live
    Live -- "click, type, keys" --> Apps["Any app<br/>on your computer"]
    Apps -- "what changed" --> Live
```

1. **You ask.** The capsule appears, listens, and shows at once that it is on it.
2. **It looks.** Talaria reads the screen and the controls of the window in front.
3. **It plans.** Your Hermes model plans the whole task and sends it back as a single batch of gestures.
4. **It acts and checks.** Each gesture waits for what it targets, and the result is looked at before the answer.
5. **It tells you.** One short sentence, spoken or written, and the session lands in your Hermes history.

### Inside Hermes

| You type or say | What happens |
|---|---|
| “Book the 4 pm slot and tell Sarah” | Your agent hands the errand to Talaria (`talaria_do`) and keeps the answer in the conversation |
| `/talaria on` | Live mode: the agent acts on the screen directly, with the fast multi-step `talaria_batch` tool |
| `/talaria guide on` | Guided mode: one action at a time, with a pause, so you can follow along |
| `hermes talaria setup` | Shows what Talaria needs turned on in Hermes |

## Choose your brain

Talaria is only as good as the model behind it. The model decides what to do on screen: a strong one plans a whole
task in one go and gets it right; a lighter one takes more steps. Pick yours on the Talaria page in Hermes, along with
its thinking effort (`none` to `high`). Claude Sonnet 5.5 is our pick for everyday use.

The voice is separate: GPT-Live everywhere, or Gemini Live on the Mac.

<p align="center"><img alt="The sphere follows your accent colour" src="docs/images/colors.png" width="560"></p>

Pick the colour of the sphere and the capsule, or let it follow your theme.

## Safety and privacy

Talaria drives your real mouse in your real apps, so it is careful by default.

- **Your approvals rule.** Sends, payments and deletions ask for your yes, following your Hermes approval setting.
- **Three things it never does**, whatever the setting: open a password manager, act on a banking, payment or tax
  site, or type a card number or an IBAN.
- **Every click is checked.** The control under a click is identified first; an unknown target is asked about.
- **You keep the controls.** Say “stop”, press the shortcut again, or simply move the mouse on a Mac: it steps back
  and resumes when you are done.
- **What leaves your computer:** screenshots go to the model you chose, your voice to the voice service you chose.
  Nothing else, and nothing to us.

## Develop

```sh
python -m pytest -q tests          # Python 3.11+, with pytest and pyyaml
scripts/check_mac.sh               # builds the Mac app and runs its self-tests
cd talaria/companion && npm test   # the Windows and Linux app (Node 22)
hermes plugins validate talaria    # Hermes's own checks
```

CI runs the tests on Ubuntu and Windows (Python 3.11 and 3.13) and installs and self-tests the companion app on both.

| Folder | What it holds |
|---|---|
| `talaria/` | The Hermes plugin: tools, `/talaria`, `hermes talaria …`, the brain and the safety rails |
| `talaria/app/` | Talaria Live for macOS, in Swift, with no dependency |
| `talaria/companion/` | Talaria Live for Windows and Linux, in Electron |
| `talaria/blender/` | The Blender bridge and its starting scene |
| `talaria/dashboard/`, `talaria/desktop/` | The Talaria page in Hermes |
| `tests/` | Tests that need no Hermes, screen or model |

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Found a security issue? See [SECURITY.md](SECURITY.md).

<details>
<summary><b>Hermes internals Talaria relies on</b></summary>

<br>

Hermes's plugin API does not cover everything Talaria needs yet. Where it falls short, Talaria imports a Hermes
module directly. Each import is loaded only when used and has a fallback, so a Hermes update can turn a feature off
but never stop the plugin from loading.

Hermes's plugin API does not cover everything Talaria needs yet. Where it falls short, Talaria imports a Hermes module
directly. Each import is loaded only when used and has a fallback, so a Hermes update can turn a feature off but never
stop the plugin from loading. `hermes plugins validate` lists them as private imports.

| Hermes module | What for | If it disappears |
|---|---|---|
| `agent.auxiliary_client.resolve_provider_client` | The brain's model client, with tool calls and streaming (`ctx.llm` has neither) | The brain stops with a clear message |
| `model_tools.get_tool_definitions` | Schemas of web search and memory, so the brain can call them (`ctx.inventory()` gives names only) | The brain works without those tools |
| `tools.calls.handle_function_call` | Batches go through Hermes's full tool path (hooks, approvals) | Falls back to the public `ctx.dispatch_tool` |
| `tools.context.is_interrupted` | Stop pressed in Hermes stops a batch | Stop from the capsule still works |
| `hermes_cli.config.load_config` | Reads Hermes's approval mode, which Talaria follows | Talaria asks before sensitive gestures |
| `agent.models_dev.get_model_capabilities` | Offers only models that see images | Every model is offered |
| `speech.voice.live`, `speech.voice.gemini_live`, `agent.account_usage_nous`, `hermes_cli.urllib_security` | Live voice on the user's own Hermes accounts and quota | Live voice is unavailable; typing still works |
| `persistence_assembly`, `persistence.conversation.*` | Writes the session into a Hermes conversation | The session is not journaled |

</details>

## License

Copyright © 2026 Otsoa Dubief. Released under the [GNU Affero General Public License v3.0](LICENSE).

You may use, study, change and share Talaria. If you ship a modified version, or run one for others over a network,
offer its source code under the same license.
