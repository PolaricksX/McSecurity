import contextlib
import io
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from password_manager import password_manager_ui
from password_manager.password_strength import is_strong_password
from password_manager.vault import Vault


class PasswordStrengthTests(unittest.TestCase):
    def test_requirements(self):
        self.assertTrue(is_strong_password("Abcdefghij1!"))
        for password in (
            "Abcdefghi1!",
            "abcdefghij1!",
            "ABCDEFGHIJ1!",
            "Abcdefghijk!",
            "Abcdefghij1 ",
        ):
            with self.subTest(password=password):
                self.assertFalse(is_strong_password(password))

    def test_cli_reprompts_and_saves_weak_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            output = io.StringIO()
            with (
                patch.object(main, "VAULT_FILE", str(path)),
                patch("getpass.getpass", side_effect=["weak", "Abcdefghij1!", "weak"]),
                patch("builtins.input", side_effect=["a", "site", "user", "q"]),
                contextlib.redirect_stdout(output),
            ):
                self.assertEqual(main.main(), 0)
            self.assertEqual(Vault(path, "Abcdefghij1!").get("site")["password"], "weak")
            self.assertIn("Weak master password", output.getvalue())
            self.assertIn("Master password meets strength requirements", output.getvalue())
            self.assertIn("changing it is optional", output.getvalue())

    def test_cli_creates_vault_and_allows_legacy_master_password(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            with (
                patch.object(main, "VAULT_FILE", str(path)),
                patch("getpass.getpass", return_value="Abcdefghij1!"),
                patch("builtins.input", return_value="q"),
            ):
                self.assertEqual(main.main(), 0)
            self.assertTrue(path.exists())
            legacy = Path(directory) / "legacy.json"
            Vault(legacy, "weak").save()
            with (
                patch.object(main, "VAULT_FILE", str(legacy)),
                patch("getpass.getpass", return_value="weak") as password_prompt,
                patch("builtins.input", return_value="q"),
            ):
                self.assertEqual(main.main(), 0)
            password_prompt.assert_called_once()

    def test_cli_reports_generated_password_as_strong(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            output = io.StringIO()
            with (
                patch.object(main, "VAULT_FILE", str(path)),
                patch("getpass.getpass", side_effect=["Abcdefghij1!", ""]),
                patch("builtins.input", side_effect=["a", "site", "user", "q"]),
                contextlib.redirect_stdout(output),
            ):
                self.assertEqual(main.main(), 0)
            self.assertTrue(is_strong_password(Vault(path, "Abcdefghij1!").get("site")["password"]))
            self.assertIn("Password meets strength requirements", output.getvalue())

    def test_gui_enforces_strength_only_for_new_vaults_and_rejects_wrong_password(self):
        with tempfile.TemporaryDirectory() as directory:
            vault_path = Path(directory) / "vault.json"
            audit_path = Path(directory) / "audit.log"
            root = tk.Tk()
            root.withdraw()
            try:
                ui = password_manager_ui.PasswordManagerUI(
                    root, vault_path=vault_path, audit_path=audit_path, idle_timeout_ms=0
                )
                # Weak master password rejected on first-time vault creation
                ui.master_password_var.set("weak")
                ui.confirm_password_var.set("weak")
                self.assertFalse(ui.login())
                self.assertIn("Weak master password", ui.login_error_var.get())
                self.assertFalse(vault_path.exists())

                # Mismatched confirmation rejected
                ui.master_password_var.set("Abcdefghij1!")
                ui.confirm_password_var.set("Different1!")
                self.assertFalse(ui.login())
                self.assertIn("do not match", ui.login_error_var.get())
                self.assertFalse(vault_path.exists())

                # Strong matching password creates vault
                ui.master_password_var.set("Abcdefghij1!")
                ui.confirm_password_var.set("Abcdefghij1!")
                self.assertTrue(ui.login())
                self.assertTrue(vault_path.exists())
                ui.logout()

                # Wrong password rejected on existing vault
                ui.master_password_var.set("WrongPassword1!")
                self.assertFalse(ui.login())
                self.assertIn("Wrong master password", ui.login_error_var.get())

                # Legacy vault with weak password can still be unlocked
                legacy_path = Path(directory) / "legacy.json"
                Vault(legacy_path, "weak").save()
                legacy_ui = password_manager_ui.PasswordManagerUI(
                    root, vault_path=legacy_path, audit_path=audit_path, idle_timeout_ms=0
                )
                legacy_ui.master_password_var.set("weak")
                self.assertTrue(legacy_ui.login())
            finally:
                root.destroy()

    def test_gui_reports_strength_and_stores_password(self):
        for password, expected_tag in (("weak", "weak_even"), ("Abcdefghij1!", "strong_even")):
            with self.subTest(password=password):
                with tempfile.TemporaryDirectory() as directory:
                    vault_path = Path(directory) / "vault.json"
                    audit_path = Path(directory) / "audit.log"
                    Vault(vault_path, "Abcdefghij1!").save()
                    root = tk.Tk()
                    root.withdraw()
                    try:
                        ui = password_manager_ui.PasswordManagerUI(
                            root, vault_path=vault_path, audit_path=audit_path, idle_timeout_ms=0
                        )
                        ui.master_password_var.set("Abcdefghij1!")
                        self.assertTrue(ui.login())

                        with patch.object(password_manager_ui.messagebox, "askyesno", return_value=True):
                            ui.show_add_password_dialog()
                            dialog = ui._open_dialogs[-1]

                            def walk_widgets(widget):
                                for child in widget.winfo_children():
                                    yield child
                                    yield from walk_widgets(child)

                            all_widgets = list(walk_widgets(dialog))
                            entries = [w for w in all_widgets if isinstance(w, tk.Entry)]
                            entries[0].insert(0, "site")
                            entries[1].insert(0, "user")
                            entries[2].insert(0, password)
                            save_btn = [
                                w for w in all_widgets if isinstance(w, tk.Button) and w.cget("text") == "Save Credential"
                            ][0]
                            save_btn.invoke()

                        reloaded = Vault(vault_path, "Abcdefghij1!")
                        self.assertEqual(reloaded.get("site"), {"username": "user", "password": password})
                        self.assertIn(expected_tag, ui.services_tree.item("site", "tags"))
                    finally:
                        root.destroy()


if __name__ == "__main__":
    unittest.main()
