# Talaria

Talk to [Hermes Agent](https://github.com/NousResearch/hermes-agent) and let it work on your Mac: it looks at the
screen, clicks, types and tells you what it did.

> Early development, macOS 14 or later only. This repository is private for now.

## What is in here

| Folder | What it is |
|---|---|
| `talaria/` | The Hermes plugin: the `talaria_batch` tool, `/talaria`, the safety rails, the page in Hermes |
| `talaria/app/` | Talaria Live, the Mac app that hears you, sees the screen and moves the mouse (Swift, no dependency) |
| `tests/` | Tests of the rails, the batches and the hooks; no Hermes, no screen and no model needed |
| `scripts/` | `check_mac.sh` builds the app in a temporary folder and runs its offline self-tests |

## Where it is going

Talaria should be used from the Hermes conversation, not beside it. The conversation's own agent, with its model and
its memory, does the work; a small capsule shows up while it acts, then goes away. Voice, model choice and history
belong to Hermes.

## Install

```
hermes plugins install otsoa-dubief/talaria/talaria
hermes talaria setup --apply      # turns on computer_use and browser
hermes talaria app --open         # builds and opens the Mac app (needs xcode-select --install)
```

While the repository is private, git needs an account that can read it. This path has not been tried on a clean Mac yet.

macOS then asks for Screen Recording, Accessibility and Microphone.

## Safety

- Password managers, banks, payment services and tax sites are off limits.
- Card numbers and IBANs are never typed.
- A button that looks like a send, a payment or a deletion waits for your yes.
- In Hermes, these rails cover Talaria's batches and the conversations where it is on. Set `guard_scope: everywhere`
  to cover all of them.

**They are a net, not a wall.** They match names, addresses and button labels. Known gap: in a Hermes conversation, a
click by coordinates carries no label, so a send button clicked that way is not asked about. A test tracks it.

## What leaves your Mac

While it works, screenshots go to the model you chose, and your voice goes to the voice service you chose (GPT-Live or
Gemini Live). Both may cost credits on your account.

## Develop

```
python -m pytest -q tests         # Python 3.11+, pytest and pyyaml
scripts/check_mac.sh              # on a Mac
hermes plugins validate talaria   # Hermes's own checks
```

## License

MIT, © 2026 TBS Distribution.
