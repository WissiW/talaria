# Contributing to Talaria

Thank you for helping. Talaria moves a real mouse in real apps, so every change is held to two rules: it must stay
safe, and it must stay fast.

## Before you start

- For a bug, open an issue with the steps and the end of your trace
  (`~/Library/Application Support/Talaria/trace.log` on a Mac). Read it first: it can hold window titles.
- For a feature, open an issue to talk it through before writing code.

## Making a change

1. Fork the repository and create a branch from `main`.
2. Make your change, with a test when behaviour changes.
3. Run the checks:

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
- **Interface text in English first**, with the French translation beside it.
- **No new dependency** in the Mac app. The plugin keeps to what Hermes already ships.

By contributing, you agree that your contribution is licensed under the [AGPL-3.0](LICENSE).
