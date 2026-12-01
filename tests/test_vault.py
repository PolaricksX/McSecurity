import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from password_manager.generator import generate_password
from password_manager.vault import Vault


class VaultTests(unittest.TestCase):
    def test_roundtrip_and_wrong_password(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            vault = Vault(path, "master")
            vault.add("site", "me", "secret-password")
            vault.save()
            self.assertEqual(Vault(path, "master").get("site")["password"], "secret-password")
            self.assertNotIn("secret-password", path.read_text())
            with self.assertRaisesRegex(ValueError, "Wrong master password"):
                Vault(path, "wrong")

    def test_save_uses_private_file_permissions_on_posix(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            Vault(path, "master").save()
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_replace_failure_preserves_existing_vault_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            vault = Vault(path, "master")
            vault.add("site", "me", "original")
            vault.save()
            original = path.read_bytes()
            vault.add("site", "me", "updated")
            with patch("password_manager.vault.os.replace", side_effect=OSError("disk error")):
                with self.assertRaises(OSError):
                    vault.save()
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(directory).glob(".vault.json.*.tmp")), [])

    def test_rejects_malformed_vault_structure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            path.write_text(json.dumps({"salt": "bad", "data": "not-encrypted"}))
            with self.assertRaises(ValueError):
                Vault(path, "master")

    def test_generator(self):
        password = generate_password(20)
        self.assertEqual(len(password), 20)
        with self.assertRaises(ValueError):
            generate_password(4)


if __name__ == "__main__":
    unittest.main()
