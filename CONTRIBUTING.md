# Contributing to Talaria

Thank you for helping. Talaria moves a real mouse in real apps, so every change is held to two rules: it must stay
safe, and it must stay fast.

## Before you start

- For a bug, open an issue with the steps and the end of your trace
  (`trace.log`, in `~/Library/Application Support/Talaria` on a Mac, `%APPDATA%\Talaria` on Windows, `~/.local/share/Talaria`
  on Linux). Read it first: it holds the names of the apps and of what was clicked.
- For a feature, open an issue to talk it through before writing code.

## Making a change

1. Fork the repository and create a branch from `main`.
2. Make your change, with a test when behaviour changes.
3. Run the checks (Python 3.11+ with pytest and pyyaml, Node 22):

   ```sh
   python -m pytest -q tests
   scripts/check_mac.sh               # on a Mac
   cd talaria/companion && npm test
   hermes plugins validate talaria
   ```

4. Open a pull request that says what changes for the person using Talaria.

## Guidelines

- **Safety rails are not optional.** A change that weakens a confirmation or a refusal needs a strong reason, stated
  in the pull request.
- **Every model call counts.** Prefer one planned batch to several round trips, and say what a change costs in time.
- **Interface text in four languages:** what is shown or spoken exists in English, French, Spanish and German.
- **The Mac app people download is built by GitHub**, never by hand. Once its sources change, every Mac builds the app itself until
  the next version's app is published (`scripts/mac_release.py`): leave `talaria/app/prebuilt.json` as it is.
- **No new dependency** in the Mac app. The plugin keeps to what Hermes already ships.

By contributing, you agree that your contribution is licensed under the [AGPL-3.0](LICENSE).
