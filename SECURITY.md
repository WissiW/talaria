# Security policy

Talaria acts on your computer with your permissions, so security reports get priority.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private reporting instead:
**Security → Report a vulnerability** on this repository.

Include what an attacker could do, the steps to reproduce it, and the version (`hermes plugins list`). You will get
an answer within a few days, and credit in the fix if you wish.

## The Mac app you download

On a Mac, the plugin downloads Talaria Live already built from this repository's releases. What is checked, and what that proves:

- **It is the published file.** `talaria/app/prebuilt.json`, in the plugin, holds its size and SHA-256. A file that differs is
  never installed: your Mac builds the app itself if it has Apple's command line tools; if not, nothing changes. The address is written in the plugin's code (`talaria/mac_app.py`), not in that file.
- **It is for the sources you have.** The same file holds a mark of the sources it was built from. If yours are others, the app is
  built on your Mac instead.
- **It was not damaged on the way.** macOS verifies its signature, and that it is the expected one. It is an ad-hoc signature: it
  says nothing about who made the app, and Apple does not know it.

None of this shows where the app was built. GitHub keeps a signed record of that (the workflow, the commit), which you can check
yourself, with the first 16 characters of `sources` in `prebuilt.json`:

```sh
gh release download app-<those 16 characters> --repo otsoa-dubief/talaria --pattern Talaria-Live-mac.zip
gh attestation verify Talaria-Live-mac.zip --repo otsoa-dubief/talaria \
  --signer-workflow otsoa-dubief/talaria/.github/workflows/mac-app.yml
shasum -a 256 Talaria-Live-mac.zip      # the sha256 of prebuilt.json
```

Or build the app yourself: `bash ~/.hermes/plugins/talaria/app/build.sh`, with Apple's command line tools (`build.sh /Applications`
if your app is there). To keep the app you built, run this line again after each update of the plugin: the page's **Update** and
`hermes talaria app` put the downloaded app in place of one built on your Mac, and macOS then asks for the permissions again.

## In scope

- A way to make Talaria act without the yes it promises (whatever Hermes's approvals are set to), or without the approval
  your setting requires.
- A way around its fixed refusals: password managers, banking, payment and tax sites, card numbers and IBANs.
- Text on screen (a web page, an email, a document) that makes Talaria do something you did not ask for.
- A way to make the install put another app in place than the one that was published.
