"""Encrypted on-disk store of credentials."""

import json
import os
import tempfile
from pathlib import Path

from . import crypto


class Vault:
    """Credential store encrypted as one authenticated Fernet payload."""

    def __init__(self, path, master_password: str):
        self.path = Path(path)
        self.entries: dict[str, dict[str, str]] = {}
        if self.path.exists():
            self._load(master_password)
        else:
            self._salt = crypto.new_salt()
            self._key = crypto.derive_key(master_password, self._salt)

    def _load(self, master_password: str) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("salt"), str) or not isinstance(raw.get("data"), str):
                raise ValueError("Invalid vault format")
            self._salt = bytes.fromhex(raw["salt"])
            if len(self._salt) != 16:
                raise ValueError("Invalid vault salt")
            self._key = crypto.derive_key(master_password, self._salt)
            plaintext = crypto.decrypt(self._key, raw["data"].encode("ascii"))
            entries = json.loads(plaintext)
        except (json.JSONDecodeError, UnicodeDecodeError, UnicodeEncodeError, TypeError) as exc:
            raise ValueError("Vault is malformed or corrupted") from exc
        except (KeyError, OSError) as exc:
            raise ValueError("Vault is malformed or cannot be read") from exc

        if not isinstance(entries, dict) or any(
            not isinstance(site, str)
            or not isinstance(entry, dict)
            or not isinstance(entry.get("username"), str)
            or not isinstance(entry.get("password"), str)
            for site, entry in entries.items()
        ):
            raise ValueError("Vault contains invalid credential entries")
        self.entries = entries

    def add(self, site: str, username: str, password: str) -> None:
        self.entries[site] = {"username": username, "password": password}

    def get(self, site: str):
        return self.entries.get(site)

    def delete(self, site: str) -> bool:
        return self.entries.pop(site, None) is not None

    def sites(self):
        return sorted(self.entries)

    def save(self) -> None:
        """Atomically replace the vault file and restrict its permissions where supported."""
        token = crypto.encrypt(self._key, json.dumps(self.entries).encode("utf-8"))
        payload = json.dumps({"salt": self._salt.hex(), "data": token.decode("ascii")})
        self.path.parent.mkdir(parents=True, exist_ok=True)

        temp_path = None
        try:
            descriptor, temp_name = tempfile.mkstemp(
                prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent
            )
            temp_path = Path(temp_name)
            # Restrict the temporary file before writing secrets to it. On platforms
            # without POSIX permission semantics, chmod is best-effort.
            try:
                os.chmod(temp_path, 0o600)
            except OSError:
                pass
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temp_path, self.path)
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
