import json
import tempfile
import unittest
from pathlib import Path

from password_manager.audit import log_event, read_events
from password_manager.generator import generate_password
from password_manager.password_manager import PasswordManager
from password_manager.vault import Vault


class VaultTests(unittest.TestCase):
    def test_roundtrip_and_wrong_password(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "v.json"
            v = Vault(path, "master")
            v.add("site", "me", "pw")
            v.save()
            self.assertEqual(Vault(path, "master").get("site")["password"], "pw")
            self.assertNotIn("pw", path.read_text(encoding="utf-8"))
            self.assertNotIn("site", path.read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                Vault(path, "wrong")

    def test_corrupted_vault_raises_value_error(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "corrupt.json"
            path.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(ValueError):
                Vault(path, "master")

            path.write_text(json.dumps({"salt": "nothex", "data": "abc"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                Vault(path, "master")

    def test_atomic_save_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "v.json"
            v = Vault(path, "Abcdefghij1!")
            v.add("github.com", "alice", "Secret123!@#")
            v.save()
            files = [p.name for p in Path(d).iterdir()]
            self.assertEqual(files, ["v.json"])

    def test_legacy_password_manager_refuses_to_wipe_corrupt_json(self):
        with tempfile.TemporaryDirectory() as d:
            storage = Path(d) / "passwords.json"
            key = Path(d) / "encryption.key"
            storage.write_text("{broken json", encoding="utf-8")
            with self.assertRaises(ValueError):
                PasswordManager("anything", storage_file=str(storage), key_file=str(key))
            self.assertEqual(storage.read_text(encoding="utf-8"), "{broken json")

    def test_audit_log_records_events_newest_first_and_sanitizes_newlines(self):
        with tempfile.TemporaryDirectory() as d:
            log_path = Path(d) / "audit.log"
            log_event("vault_created", interface="gui", details="vault.json", path=log_path)
            log_event("login_failed", interface="gui", details="bad\nattempt|fake", path=log_path)
            events = read_events(log_path)
            self.assertEqual(len(events), 2)
            self.assertIn("login_failed", events[0])
            self.assertNotIn("\n", events[0])
            self.assertIn("bad attempt/fake", events[0])
            self.assertIn("vault_created", events[1])

    def test_generator(self):
        pw = generate_password(20)
        self.assertEqual(len(pw), 20)
        with self.assertRaises(ValueError):
            generate_password(4)


if __name__ == "__main__":
    unittest.main()
