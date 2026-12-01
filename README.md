# McSecurity
A simple Python password manager with a command-line interface and Tkinter GUI.

- `main.py` – CLI entry point
- `password_manager/` – shared vault, crypto, password generator, and GUI modules
- `tests/` – unit tests (`python -m unittest`)
- `docs/flowchart.md` – program flowchart

## Setup

```bash
pip install -r requirements.txt
```

## Run

```bash
python main.py
python -m password_manager.password_manager_ui
```

Both interfaces use the same encrypted `vault.json`. A new master password must
contain at least 12 characters with uppercase, lowercase, a number, and a
non-whitespace symbol. Existing vaults continue to use their original master
password. Saved entry passwords receive strength guidance, but weak ones are
still allowed to preserve the CLI's behavior.

## Security notes and limitations

- Vault contents are encrypted with Fernet using a key derived from the master
  password via PBKDF2-HMAC-SHA256. The salt is random and stored with the vault.
- Vault saves use an atomic file replacement and set restrictive file permissions
  on POSIX systems where supported. This reduces partial-write and casual
  same-machine exposure; it does not protect a computer already controlled by
  malware or another user running with equivalent privileges.
- GUI clipboard copies are cleared after 30 seconds when the clipboard still
  contains the copied value, and on logout or app close. Clipboard managers or
  other applications may retain prior clipboard contents, so avoid copying on
  untrusted systems.
- There is no cloud synchronization, automatic backup, or master-password
  recovery. Losing the master password means the encrypted vault cannot be
  recovered; keep a secure, separate backup of `vault.json`.
- Weak saved passwords remain permitted after a warning, matching the console
  version. The application has not undergone a professional security audit and
  should be treated as an educational project rather than audited password
  manager software.

## Tests

```bash
python -m unittest discover -s tests -v
```
