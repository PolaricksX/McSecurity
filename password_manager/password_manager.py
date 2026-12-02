"""Legacy PasswordManager helper (deprecated in favor of password_manager.vault.Vault)."""
import json
import os
import tempfile
from pathlib import Path
from cryptography.fernet import Fernet


class PasswordManager:
    """Legacy password manager retained for compatibility.

    Note: Stores a raw key in key_file and plaintext service/username metadata.
    Use ``password_manager.vault.Vault`` for master-password key derivation.
    """

    def __init__(self, master_password, storage_file="passwords.json", key_file="encryption.key"):
        self.storage_file = storage_file
        self.key_file = key_file
        self.master_password = master_password
        self.cipher = None
        self._setup_encryption()
        self.passwords = self._load_passwords()

    def _setup_encryption(self):
        """Setup encryption key or load existing one."""
        if os.path.exists(self.key_file):
            with open(self.key_file, "rb") as f:
                key = f.read()
        else:
            key = Fernet.generate_key()
            with open(self.key_file, "wb") as f:
                f.write(key)

        self.cipher = Fernet(key)

    def _load_passwords(self):
        """Load passwords from storage file; fail loudly rather than overwriting corrupt data."""
        if os.path.exists(self.storage_file):
            try:
                with open(self.storage_file, "r", encoding="utf-8") as f:
                    encrypted_data = json.load(f)
                if not isinstance(encrypted_data, dict):
                    raise ValueError(f"Corrupted storage file: {self.storage_file}")
                return encrypted_data
            except (json.JSONDecodeError, OSError) as exc:
                raise ValueError(f"Unable to read storage file {self.storage_file}: {exc}") from exc
        return {}

    def _save_passwords(self):
        """Save passwords atomically to storage file."""
        target = Path(self.storage_file)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = Path(tmp.name)
                json.dump(self.passwords, tmp, indent=2)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_path, target)
        except BaseException:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            raise

    def add_password(self, service, username, password):
        """Add or update a password entry."""
        encrypted_password = self.cipher.encrypt(password.encode()).decode()
        self.passwords[service] = {
            "username": username,
            "password": encrypted_password,
        }
        self._save_passwords()
        return True

    def get_password(self, service):
        """Retrieve a password for a service."""
        if service not in self.passwords:
            return None, None

        entry = self.passwords[service]
        try:
            decrypted_password = self.cipher.decrypt(entry["password"].encode()).decode()
            return entry["username"], decrypted_password
        except Exception as e:
            return None, f"Error decrypting password: {str(e)}"

    def delete_password(self, service):
        """Delete a password entry."""
        if service in self.passwords:
            del self.passwords[service]
            self._save_passwords()
            return True
        return False

    def get_all_services(self):
        """Get list of all stored services."""
        return list(self.passwords.keys())

    def service_exists(self, service):
        """Check if a service entry exists."""
        return service in self.passwords
