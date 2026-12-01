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

## CLI

```bash
python main.py
```

## GUI

```bash
python -m password_manager.password_manager_ui
```

The GUI and CLI use the same `vault.json` encrypted vault. When no vault exists, a
new master password must contain at least 12 characters and include an uppercase
letter, a lowercase letter, a number, and a non-whitespace symbol.

An existing vault can be opened with its original master password, including weak
legacy passwords. Stored passwords receive the same strength guidance, but weak
passwords are allowed after a reminder.

## GUI Features

- Create and open an encrypted vault
- Add or update site credentials
- View and hide saved passwords
- Copy passwords to the clipboard
- Delete credentials
- List stored sites
- Generate cryptographically secure passwords
- Lock/logout and return to authentication

## Tests

```bash
python -m unittest discover -s tests -v
```
