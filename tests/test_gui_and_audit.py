import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from password_manager.audit import read_events
from password_manager.password_manager_ui import PasswordManagerUI
from password_manager.vault import Vault


class GuiSecurityTests(unittest.TestCase):
    def test_search_edit_view_delete_and_logout_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            vault_path = Path(directory) / "vault.json"
            audit_path = Path(directory) / "audit.log"
            v = Vault(vault_path, "Abcdefghij1!")
            v.add("github.com", "alice", "StrongPass123!")
            v.add("example.com", "bob", "weak")
            v.save()

            root = tk.Tk()
            root.withdraw()
            try:
                ui = PasswordManagerUI(
                    root, vault_path=vault_path, audit_path=audit_path, idle_timeout_ms=0
                )
                # Failed login is audited
                ui.master_password_var.set("WrongPass123!")
                self.assertFalse(ui.login())

                # Successful login loads entries
                ui.master_password_var.set("Abcdefghij1!")
                self.assertTrue(ui.login())
                self.assertEqual(list(ui.services_tree.get_children()), ["example.com", "github.com"])

                # Search filters entries
                ui.search_var.set("git")
                self.assertEqual(list(ui.services_tree.get_children()), ["github.com"])
                ui.search_var.set("")
                self.assertEqual(len(ui.services_tree.get_children()), 2)

                # View opens dialog with local toggle and closes on logout
                ui.services_tree.selection_set("github.com")
                ui.view_password()
                self.assertEqual(len(ui._open_dialogs), 1)

                # Delete removes selected entry
                ui.services_tree.selection_set("example.com")
                with patch("password_manager.password_manager_ui.messagebox.askyesno", return_value=True):
                    ui.delete_password()
                self.assertEqual(list(ui.services_tree.get_children()), ["github.com"])
                self.assertIsNone(Vault(vault_path, "Abcdefghij1!").get("example.com"))

                # Logout closes open dialogs, clears vault, and logs event
                ui.logout()
                self.assertIsNone(ui.vault)
                self.assertEqual(ui._open_dialogs, [])

                events = read_events(audit_path)
                event_text = "\n".join(events)
                self.assertIn("login_failed", event_text)
                self.assertIn("login_success", event_text)
                self.assertIn("logout", event_text)
            finally:
                root.destroy()

    def test_edit_generator_audit_dialog_and_clipboard_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            vault_path = Path(directory) / "vault.json"
            audit_path = Path(directory) / "audit.log"
            v = Vault(vault_path, "Abcdefghij1!")
            v.add("old.site", "alice", "StrongPass123!")
            v.save()

            root = tk.Tk()
            root.withdraw()
            try:
                ui = PasswordManagerUI(
                    root, vault_path=vault_path, audit_path=audit_path, idle_timeout_ms=0
                )
                ui.master_password_var.set("Abcdefghij1!")
                self.assertTrue(ui.login())

                # Edit existing entry and use Generate button
                ui.services_tree.selection_set("old.site")
                ui.edit_selected_password()
                dialog = ui._open_dialogs[-1]

                def walk(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from walk(child)

                widgets = list(walk(dialog))
                entries = [w for w in widgets if isinstance(w, tk.Entry)]
                entries[0].delete(0, tk.END)
                entries[0].insert(0, "new.site")
                gen_btn = [w for w in widgets if isinstance(w, tk.Button) and w.cget("text") == "Generate"][0]
                gen_btn.invoke()
                generated_pw = entries[2].get()
                self.assertGreaterEqual(len(generated_pw), 16)

                save_btn = [w for w in widgets if isinstance(w, tk.Button) and w.cget("text") == "Save Changes"][0]
                save_btn.invoke()

                reloaded = Vault(vault_path, "Abcdefghij1!")
                self.assertIsNone(reloaded.get("old.site"))
                self.assertEqual(reloaded.get("new.site")["password"], generated_pw)

                # Audit log dialog opens cleanly
                ui.show_audit_log_dialog()
                self.assertEqual(len(ui._open_dialogs), 1)

                # Clipboard copy & auto-clear helper
                ui._copy_secret_to_clipboard("TempSecret123!", "new.site")
                self.assertEqual(root.clipboard_get(), "TempSecret123!")
                ui._clear_clipboard_if_unchanged()
                self.assertIsNone(ui._last_copied_secret)
            finally:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
