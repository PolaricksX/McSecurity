"""Encrypted on-disk store of credentials."""
import json
import os
import tempfile
from pathlib import Path

from . import crypto


class Vault:
    """Fernet-encrypted JSON credential store keyed via PBKDF2-HMAC-SHA256."""

    def __init__(self, path, master_password: str):
        self.path = Path(path)
        self.entries: dict = {}
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                salt_hex = raw["salt"]
                token_str = raw["data"]
                self._salt = bytes.fromhex(salt_hex)
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                raise ValueError("Wrong master password or corrupted vault") from exc
            self._key = crypto.derive_key(master_password, self._salt)
            data = crypto.decrypt(self._key, token_str.encode("utf-8"))
            try:
                parsed = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Wrong master password or corrupted vault") from exc
            if not isinstance(parsed, dict):
                raise ValueError("Wrong master password or corrupted vault")
            self.entries = parsed
        else:
            self._salt = crypto.new_salt()
            self._key = crypto.derive_key(master_password, self._salt)

    def add(self, site: str, username: str, password: str) -> None:
        if not site or not site.strip():
            raise ValueError("Site name cannot be empty")
        self.entries[site] = {"username": username, "password": password}

    def get(self, site: str):
        return self.entries.get(site)

    def delete(self, site: str) -> bool:
        return self.entries.pop(site, None) is not None

    def sites(self):
        return sorted(self.entries)

    def save(self) -> None:
        """Encrypt entries and write atomically to avoid partial-write corruption."""
        if not self._key:
            raise ValueError("Vault is locked")
        token = crypto.encrypt(self._key, json.dumps(self.entries).encode("utf-8"))
        payload = {"salt": self._salt.hex(), "data": token.decode("utf-8")}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = Path(tmp.name)
                json.dump(payload, tmp)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_path, self.path)
        except BaseException:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            raise

    def clear(self) -> None:
        """Clear decrypted entries and key material from memory on lock/logout."""
        self.entries.clear()
        self._key = b""
        self._salt = b""
