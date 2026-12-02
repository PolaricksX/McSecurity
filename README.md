# McSecurity
A simple Python (PyCharm-friendly) password manager with both a CLI and a dark-themed Tkinter GUI sharing one encrypted vault (`vault.json`).

- `main.py` – CLI entry point
- `password_manager/` – `crypto`, `vault`, `generator`, `password_strength`, `audit`, and `password_manager_ui`
- `tests/` – unit tests (`python -m unittest`)
- `docs/flowchart.md` – program flowchart

Setup: `pip install -r requirements.txt`, then run either:
- CLI: `python main.py`
- GUI: `python -m password_manager.password_manager_ui`

## Security Model
- **Key derivation & encryption:** Master passwords derive a key via PBKDF2-HMAC-SHA256 (600,000 iterations, 16-byte random salt) and encrypt the entire credential store (sites, usernames, passwords) with Fernet (AES-128-CBC + HMAC-SHA256). Wrong master passwords fail authentication.
- **Strength policy:** New master passwords must have at least 12 characters and include an uppercase letter, a lowercase letter, a number, and a non-whitespace symbol (confirmed twice in the GUI). Existing vaults can still be opened with their original master password. Saved service passwords show strength feedback and allow weak entries after a reminder.
- **Availability & accounting:** Vault writes use atomic temp-file replacement (`os.replace`) and report corrupted JSON instead of overwriting data. Authentication and lock events are recorded in `audit.log` without logging secrets. The GUI also provides search, edit, password generation, 20s clipboard auto-clear, and 5-minute idle auto-lock.
