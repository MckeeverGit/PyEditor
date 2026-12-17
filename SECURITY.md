# Security

## Reporting a problem
If you find a way PyEditor could leak a password, API key or other secret, or run code it
shouldn't, please report it privately: on GitHub, open the repository's **Security** tab
and choose **Report a vulnerability**. Please don't open a public issue for it.

## How PyEditor protects secrets
- The Claude API key lives only in an encrypted system keyring (Secret Service, macOS
  Keychain, Windows Credential Manager, KDE Wallet). Plaintext keyrings are refused; with
  no encrypted keyring the key stays in memory only.
- Everything sent to Claude (open file, selection, output, crash details, learning notes,
  your typed message) passes through `secretguard.py`, which hides secret-looking values.
  Files made for secrets are never sent.
- The live-preview server listens on 127.0.0.1 only, checks the `Host` header, never
  serves hidden files, secret files, symlinks leaving the folder or folder listings, and
  refuses to serve a whole home folder.
- New or changed extensions need your permission before they run.
- Extra libraries install from `data/requirements-*.txt`: exact versions with SHA-256
  checksums (`pip --require-hashes`). Regenerate them with `packaging/make-locks.py`.
- Saved chats and a new notes file are readable only by your user account.

## Known limits
- Detecting secrets by pattern can't catch everything. Don't open real secrets in a
  file you then ask Claude about.
- Extensions you allow run with your full access.
- The Flatpak talks to `org.freedesktop.Flatpak` so the terminal, git and file chooser
  can run on the host; that gives it the same access as a normal app.
