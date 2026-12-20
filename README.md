<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
    <img alt="Talaria: hands for your Hermes agent" src="docs/images/banner-light.png" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml"><img alt="tests" src="https://github.com/otsoa-dubief/talaria/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="macOS 14+" src="https://img.shields.io/badge/macOS-14%2B-111?logo=apple">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%2B-111">
  <img alt="Linux" src="https://img.shields.io/badge/Linux-X11%20%7C%20Wayland-111?logo=linux">
  <img alt="Hermes plugin" src="https://img.shields.io/badge/Hermes-plugin-5f8df0">
  <img alt="AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-lightgrey">
</p>

Talaria gives your [Hermes](https://github.com/NousResearch/hermes-agent) agent hands on your computer, driven by
voice in the spirit of OpenAI Skydive. Press <kbd>⌃</kbd> <kbd>Space</kbd> (<kbd>Ctrl</kbd> <kbd>Space</kbd> on Windows
and Linux) in any app and say what you need. Your agent looks at the screen, clicks, types, and tells you what it did.
The thinking stays with Hermes: its models, its memory, its approvals.

> **Status: version 0.14.0, early development.** Not in the Hermes catalogue yet; the repository is private until
> issue [#3](https://github.com/otsoa-dubief/talaria/issues/3) is settled.
> macOS is the reference platform. Windows and Linux are checked in CI (real install, app self-test), not yet on a real desk.

## Two ways to call Talaria

<table>
<tr>
<td width="50%" valign="top">

**From any app**

<kbd>⌃</kbd> <kbd>Space</kbd> (<kbd>Ctrl</kbd> <kbd>Space</kbd> elsewhere), then talk. A small capsule stays on screen for
the whole session: it listens, shows what it is doing, and answers. Say “stop” or press the shortcut again to close it.

</td>
<td width="50%" valign="top">

**From a Hermes conversation**

Ask your agent to do something on screen. It hands the errand to Talaria (`talaria_do`), which does the clicks and the
typing. The answer stays in the conversation.

</td>
</tr>
</table>

<p align="center"><img alt="The capsule: listening, hearing you, typing, asking before it sends, answering" src="docs/images/capsule.png" width="560"></p>

## Supported systems

| System | App | How it acts on screen |
|---|---|---|
| macOS 14+ | Talaria Live, Swift, built on your Mac | Its own driver |
| Windows 10+ | Talaria Live, Electron | Hermes `computer_use` |
| Linux | Talaria Live, Electron | Hermes `computer_use` |

## Install

From the Talaria page in Hermes: press **Install**. Or from a terminal:

```
hermes plugins install otsoa-dubief/talaria/talaria
hermes talaria setup --apply      # turns on computer_use and browser
hermes talaria app --open         # installs and opens Talaria Live
```

- **Mac:** the app is built on the spot (needs `xcode-select --install`). macOS then asks for Screen Recording,
  Accessibility and Microphone.
- **Windows and Linux:** Electron 44.12.1 is downloaded and its SHA-256 checksum is verified. Gestures go through
  Hermes's `computer_use`: run `hermes computer-use install`.

## Voice and brain

- **Voice:** GPT-Live on every system. Gemini Live on Mac only.
- **Brain:** any Hermes model that can read images; the default is `openai/gpt-5.4-mini`. Its thinking effort is
  adjustable (`none`, `minimal`, `low`, `medium`, `high`); the default is `low`.
- **Talaria is only as good as the brain you pick.** The model decides what to do on screen: a strong one plans a
  whole task in one go and gets it right; a weaker one takes more steps and can wander off. Claude Sonnet 5.5 worked
  best in our use. Pick yours on the Talaria page in Hermes.
- **Sessions:** each one is written into Hermes. Choose one conversation per session, a single long “Talaria”
  conversation, or nothing.
- **Colours:** pick the colour of the sphere and the capsule, or follow your theme's accent.

<p align="center"><img alt="Talaria's sphere while it speaks" src="docs/images/orb.gif" width="180"></p>

<p align="center"><img alt="The sphere in four accent colours" src="docs/images/colors.png" width="720"></p>

## Safety

Talaria drives your real mouse in your real apps.

- **Confirmations follow Hermes.** A send, payment or deletion asks for your yes according to Hermes's approvals
  setting. With approvals off (YOLO), there is no countdown.
- **Three refusals are fixed**, whatever the setting:
  - password manager apps;
  - bank, payment and tax sites;
  - typing a card number or an IBAN.
- **A click by position is checked.** The control under the point is found from the capture; an unknown point is
  asked about first.

These rails are a net, not a wall: they read names, addresses and button labels.

## What leaves your computer

While it works, screenshots go to the model you use, and your voice goes to the voice service you chose (GPT-Live or
Gemini Live). Both may use credits on your account.

## Limits outside the Mac

- No Gemini Live.
- No taking back the hand by moving the mouse.
- No guided mode.
- Verified in CI (install and app self-test on Windows and Linux runners), not yet on a physical machine.

## What is in here

| Folder | What it is |
|---|---|
| `talaria/` | The Hermes plugin: `talaria_batch` and `talaria_do` tools, `/talaria`, `hermes talaria …`, the safety rails |
| `talaria/app/` | Talaria Live for Mac (Swift, no dependency) |
| `talaria/companion/` | Talaria Live for Windows and Linux (Electron) |
| `talaria/dashboard/`, `talaria/desktop/` | The Talaria page in Hermes: install, voice, brain, colour, sessions |
| `tests/` | Tests of the rails, batches and hooks; no Hermes, screen or model needed |
| `scripts/check_mac.sh` | Builds the Mac app in a temporary folder and runs its offline self-tests |

## Develop

```
python -m pytest -q tests         # Python 3.11+, pytest and pyyaml
scripts/check_mac.sh              # on a Mac
cd talaria/companion && npm test  # the Windows and Linux app (Node 22)
hermes plugins validate talaria   # Hermes's own checks
```

CI runs the Python tests on Ubuntu and Windows (Python 3.11 and 3.13), and the companion install and self-test on both.

## Hermes internals it relies on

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

## License

Copyright © 2026 Otsoa Dubief.

Talaria is free software under the [GNU Affero General Public License v3.0](LICENSE): use it, study it, change it and
share it. If you ship a modified Talaria, or run one for others over a network, you must offer its source code under
the same license.
