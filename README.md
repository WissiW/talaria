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
  <img alt="MIT" src="https://img.shields.io/badge/license-MIT-lightgrey">
</p>

Talaria gives your [Hermes](https://github.com/NousResearch/hermes-agent) agent hands on your computer. Press
<kbd>⌃</kbd> <kbd>Space</kbd> (<kbd>Ctrl</kbd> <kbd>Space</kbd> on Windows and Linux) in any app and say what you need: it looks at the screen, clicks, types, and tells you
what it did. The thinking stays with your Hermes agent, its model and its memory.

> **Early development.** macOS 14 or later, Windows 10 or later, Linux. Windows and Linux are new: tested by CI,
> not yet on a real desk. Not in the Hermes catalogue yet.

## Two ways in

<table>
<tr>
<td width="50%" valign="top">

**From any app**

<kbd>⌃</kbd> <kbd>Space</kbd>, then talk. A small capsule stays on screen for the whole session: it listens, shows
what it is doing, and answers. Say “stop” or press the shortcut again to close it.

</td>
<td width="50%" valign="top">

**From a Hermes conversation**

Ask your agent to do something on screen. Talaria does the clicks and the typing; the answer stays in the
conversation.

</td>
</tr>
</table>

<p align="center"><img alt="The capsule: listening, hearing you, typing, asking before it sends, answering" src="docs/images/capsule.png" width="560"></p>

## Alive, and in your colours

<p align="center"><img alt="Talaria's sphere while it speaks" src="docs/images/orb.gif" width="180"></p>

The wing in the sphere beats while Talaria listens and speaks, and turns to copper when it is about to send
something. In Hermes the sphere takes your theme's accent colour:

<p align="center"><img alt="The sphere in four accent colours" src="docs/images/colors.png" width="720"></p>

## Safety

Talaria drives your real mouse in your real apps, so a few things are never done, whatever the mode:

- opening a password manager;
- going to a bank, payment or tax site;
- typing a card number or an IBAN.

A button that sends, pays or deletes asks for your yes first. In a Hermes conversation that question goes through
Hermes's own approvals, so it follows your approval mode, YOLO included.

**These rails are a net, not a wall.** They read names, addresses and button labels; a click given by screen
position is checked against what lies under it.

## Install

```
hermes plugins install otsoa-dubief/talaria/talaria
hermes talaria setup --apply      # turns on computer_use and browser
hermes talaria app --open         # Mac: builds the app (needs xcode-select --install)
                                  # Windows, Linux: downloads Talaria Live (Electron, checksum checked)
```

Or press Install on the Talaria page in Hermes. macOS then asks for Screen Recording, Accessibility and Microphone.
On Windows and Linux, Talaria acts through Hermes's own `computer_use` (`hermes computer-use install`). There the
voice is GPT-Live; Gemini Live is Mac only for now.

## What leaves your computer

While it works, screenshots go to the model you use, and your voice goes to the voice service you chose
(GPT-Live or Gemini Live). Both may use credits on your account.

## What is in here

| Folder | What it is |
|---|---|
| `talaria/` | The Hermes plugin: the `talaria_batch` tool, `/talaria`, the safety rails, the page in Hermes |
| `talaria/app/` | Talaria Live, the Mac app that hears you, sees the screen and moves the mouse (Swift, no dependency) |
| `talaria/companion/` | Talaria Live for Windows and Linux: capsule, shortcut, voice (Electron); the plugin acts on screen |
| `tests/` | Tests of the rails, the batches and the hooks; no Hermes, screen or model needed |
| `scripts/check_mac.sh` | Builds the app in a temporary folder and runs its offline self-tests |

## Where it is going

- One Hermes conversation for everything, the capsule included ([#1](https://github.com/otsoa-dubief/talaria/issues/1)).
- The Talaria page in Hermes becomes its presentation and settings: shortcut, voice, colour, safety.
- Taking back the hand on Windows and Linux (touch the mouse, Talaria stops), and the guided mode there.

## Develop

```
python -m pytest -q tests         # Python 3.11+, pytest and pyyaml
scripts/check_mac.sh              # on a Mac
cd talaria/companion && npm test  # the Windows and Linux app (Node 22)
hermes plugins validate talaria   # Hermes's own checks
```

## License

MIT, © 2026 TBS Distribution. If Talaria is useful to you, a ⭐ helps others find it.
