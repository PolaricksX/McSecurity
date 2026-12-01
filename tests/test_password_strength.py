import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import main
from password_manager import password_manager_ui
from password_manager.password_strength import is_strong_password
from password_manager.vault import Vault


class PasswordStrengthTests(unittest.TestCase):
    def test_strength_requirements(self):
        self.assertTrue(is_strong_password("Abcdefghij1!"))
        for password in ("Abcdefghi1!", "abcdefghij1!", "ABCDEFGHIJ1!", "Abcdefghijk!", "Abcdefghij1 "):
            with self.subTest(password=password):
                self.assertFalse(is_strong_password(password))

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
                patch("getpass.getpass", return_value="weak"),
                patch("builtins.input", return_value="q"),
            ):
                self.assertEqual(main.main(), 0)

    def test_gui_creates_strong_vault_and_authenticates_existing_vault(self):
        ui = password_manager_ui.PasswordManagerUI.__new__(password_manager_ui.PasswordManagerUI)
        ui.master_password_var = MagicMock()
        ui.root = MagicMock()
        ui.show_main_screen = MagicMock()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            with (
                patch.object(password_manager_ui, "VAULT_FILE", str(path)),
                patch.object(password_manager_ui.messagebox, "showwarning") as warning,
                patch.object(password_manager_ui.messagebox, "showinfo"),
                patch.object(password_manager_ui.messagebox, "showerror") as error,
            ):
                ui.master_password_var.get.return_value = "weak"
                ui.login()
                warning.assert_called_once()
                self.assertFalse(path.exists())

                ui.master_password_var.get.return_value = "Abcdefghij1!"
                ui.login()
                self.assertTrue(path.exists())
                ui.show_main_screen.assert_called_once()
                self.assertEqual(ui.master_password_var.set.call_args.args[0], "")

                ui.show_main_screen.reset_mock()
                ui.master_password_var.get.return_value = "incorrect"
                ui.login()
                error.assert_called_once()
                ui.show_main_screen.assert_not_called()

    def test_clipboard_secret_is_cleared_after_timeout(self):
        ui = password_manager_ui.PasswordManagerUI.__new__(password_manager_ui.PasswordManagerUI)
        ui.root = MagicMock()
        ui._clipboard_after_id = None
        ui._clipboard_secret = None
        ui.copy_to_clipboard("secret")
        self.assertEqual(ui.root.after.call_args.args[0], password_manager_ui.CLIPBOARD_CLEAR_MS)
        callback = ui.root.after.call_args.args[1]
        ui.root.clipboard_get.return_value = "secret"
        callback()
        ui.root.clipboard_clear.assert_called_once()
        self.assertIsNone(ui._clipboard_secret)


if __name__ == "__main__":
    unittest.main()
